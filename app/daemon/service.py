from __future__ import annotations

import logging
from dataclasses import replace
from threading import Event
from uuid import uuid4
from typing import Any

from app.actions.interfaces import AppResolutionService
from app.actions.native import CatalogAppResolutionService, WindowsNativeActionExecutor
from app.audio.implementations import (
    EchoSpeechToText,
    FasterWhisperSpeechToText,
    NullAudioInput,
    Pyttsx3TextToSpeech,
    SileroVAD,
    SilentAudioOutput,
    SilentTextToSpeech,
    SoundDeviceAudioInput,
    ThresholdFreeVAD,
    WinsoundAudioOutput,
)
from app.audio.interfaces import AudioInput, AudioOutput, SpeechToText, TextToSpeech, VoiceActivityDetector
from app.audio.runtime import VoiceCommandLoop
from app.brain.implementations import InMemoryTaskStateStore, KeywordIntentRouter, RuleBasedConversationEngine, StubTaskPlanner
from app.browser.implementations import NoOpBrowserController
from app.configuration import AppCatalog, Settings, load_app_catalog, load_settings
from app.event_bus import EventBus
from app.logging_setup import configure_logging
from app.perception.implementations import NullVisionController
from app.types import ActionRequest, ActionResult, CommandResult, Event, TaskPhase, TaskRecord, TaskStatus, Transcript
from app.windows.implementations import StubWindowsUIController

logger = logging.getLogger(__name__)


class AssistantDaemon:
    def __init__(
        self,
        settings: Settings,
        catalog: AppCatalog,
        *,
        audio_input: AudioInput | None = None,
        vad: VoiceActivityDetector | None = None,
        stt: SpeechToText | None = None,
        tts: TextToSpeech | None = None,
        audio_output: AudioOutput | None = None,
    ) -> None:
        self.settings = settings
        self.catalog = catalog
        self.events = EventBus()
        self._running = False
        self._last_task_id: str | None = None

        # Audio pipeline defaults to text-only stubs unless voice mode is enabled.
        self.audio_input = audio_input or self._build_audio_input()
        self.vad = vad or self._build_vad()
        self.stt = stt or self._build_stt()
        self.tts = tts or self._build_tts()
        self.audio_output = audio_output or self._build_audio_output()
        self.voice_loop = VoiceCommandLoop(
            audio_input=self.audio_input,
            vad=self.vad,
            stt=self.stt,
            tts=self.tts,
            audio_output=self.audio_output,
            command_handler=lambda text: self.process_text_command(text, input_mode="voice"),
            speak_replies=self.settings.audio.audio_enabled and not self.settings.audio.text_only_mode and self.settings.audio.tts_enabled,
            silence_chunks=self.settings.audio.utterance_silence_chunks,
            max_utterance_chunks=self.settings.audio.max_utterance_chunks,
        )

        # Brain
        self.conversation = RuleBasedConversationEngine()
        self.router = KeywordIntentRouter(catalog)
        self.planner = StubTaskPlanner()
        self.tasks = InMemoryTaskStateStore()

        # Action and resolution layers
        self.app_resolution: AppResolutionService = CatalogAppResolutionService(catalog)
        self.native_actions = WindowsNativeActionExecutor(self.app_resolution)

        # Placeholders preserved for future milestones.
        self.browser = NoOpBrowserController()
        self.windows = StubWindowsUIController()
        self.vision = NullVisionController()

    def start(self) -> None:
        self._running = True
        logger.info("Starting %s in %s mode", self.settings.app.name, self.settings.app.environment)
        self.events.publish(Event(name="assistant.started", payload={"environment": self.settings.app.environment}))

    def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        logger.info("Stopping %s", self.settings.app.name)
        self.events.publish(Event(name="assistant.stopped"))

    def process_text_command(self, text: str, *, input_mode: str = "text") -> CommandResult:
        utterance = text.strip()
        task = self._new_task(utterance, input_mode=input_mode)

        transcript = Transcript(text=utterance, is_final=True, confidence=1.0)
        intent = self.router.route(transcript)
        task = self._transition(
            task,
            status=TaskStatus.RUNNING,
            phase=TaskPhase.ROUTED,
            normalized_intent=intent.name,
            route_tier=intent.route_tier,
            target=intent.target,
            metadata={"intent": intent.name, "normalized_text": intent.normalized_text},
        )

        plan = self.planner.plan(intent)
        task = self._transition(
            task,
            status=TaskStatus.RUNNING,
            phase=TaskPhase.PLANNED,
            metadata={
                **task.metadata,
                "plan": [step.description for step in plan.steps],
                "matches": [m.canonical_name for m in intent.matches],
            },
        )

        action_result: ActionResult | None = None

        if intent.name == "report_status":
            last_task: TaskRecord | None = None
            if self._last_task_id:
                last_task = self.tasks.load(self._last_task_id)
            task = self._transition(
                task,
                status=TaskStatus.SUCCESS,
                phase=TaskPhase.COMPLETED,
                metadata={
                    **task.metadata,
                    "reported_task": {
                        "intent": last_task.normalized_intent,
                        "phase": last_task.phase,
                        "status": last_task.status,
                    } if last_task else None,
                },
            )

        elif intent.name in ("open_app", "open_url"):
            task = self._transition(task, status=TaskStatus.RUNNING, phase=TaskPhase.EXECUTING)
            action_request = ActionRequest(
                action_name=intent.name,
                parameters={"query": intent.target, "url": intent.target},
            )
            logger.info("Executing %s for target %r", intent.name, intent.target)
            action_result = self.native_actions.execute(action_request)

            task = self._transition(task, status=TaskStatus.RUNNING, phase=TaskPhase.VERIFYING)

            if action_result.success:
                task = self._transition(
                    task,
                    status=TaskStatus.SUCCESS,
                    phase=TaskPhase.COMPLETED,
                    metadata={
                        **task.metadata,
                        "pid": action_result.pid,
                        "verified": action_result.verified,
                    },
                )
            else:
                task = self._transition(
                    task,
                    status=TaskStatus.FAILED,
                    phase=TaskPhase.COMPLETED,
                    failure_reason=action_result.message,
                )

        else:
            task = self._transition(
                task,
                status=TaskStatus.UNSUPPORTED,
                phase=TaskPhase.COMPLETED,
                failure_reason=f"Intent not yet supported: {intent.name}",
            )
            action_result = ActionResult(success=False, message=task.failure_reason)

        self._last_task_id = task.task_id
        reply = self.conversation.reply([], task, action_result)

        logger.info(
            "Command complete: intent=%s status=%s pid=%s reply=%r",
            task.normalized_intent,
            task.status,
            action_result.pid if action_result else None,
            reply,
        )
        self.events.publish(Event(
            name="assistant.command_completed",
            payload={
                "task_id": task.task_id,
                "intent": task.normalized_intent,
                "status": task.status,
                "reply": reply,
                "input_mode": task.input_mode,
            },
        ))
        return CommandResult(task=task, reply=reply, action_result=action_result)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _new_task(self, utterance: str, *, input_mode: str = "text") -> TaskRecord:
        from app.types import utc_now
        task = TaskRecord(
            task_id=str(uuid4()),
            status=TaskStatus.PENDING,
            utterance=utterance,
            input_mode=input_mode,
        )
        self.tasks.save(task)
        return task

    def _transition(self, task: TaskRecord, **kwargs: Any) -> TaskRecord:
        from app.types import utc_now
        updated = replace(task, updated_at=utc_now(), **kwargs)
        self.tasks.save(updated)
        logger.debug(
            "Task %s: %s->%s  %s->%s",
            task.task_id[:8],
            task.phase,
            updated.phase,
            task.status,
            updated.status,
        )
        return updated

    # ------------------------------------------------------------------
    # Audio backend factory methods
    # ------------------------------------------------------------------

    def _build_audio_input(self) -> AudioInput:
        a = self.settings.audio
        if not a.audio_enabled or a.text_only_mode:
            return NullAudioInput()
        if a.input_backend == "sounddevice":
            return SoundDeviceAudioInput(
                sample_rate_hz=a.sample_rate_hz,
                chunk_size=a.chunk_size,
                channels=a.channels,
            )
        logger.warning(
            "Unknown audio input backend %r; falling back to NullAudioInput",
            a.input_backend,
        )
        return NullAudioInput()

    def _build_vad(self) -> VoiceActivityDetector:
        a = self.settings.audio
        if not a.audio_enabled or not a.vad_enabled:
            return ThresholdFreeVAD()
        if a.vad_backend == "silero_vad":
            return SileroVAD(sample_rate_hz=a.sample_rate_hz)
        logger.warning(
            "Unknown VAD backend %r; falling back to ThresholdFreeVAD",
            a.vad_backend,
        )
        return ThresholdFreeVAD()

    def _build_stt(self) -> SpeechToText:
        a = self.settings.audio
        if not a.audio_enabled or not a.stt_enabled:
            return EchoSpeechToText()
        if a.stt_backend == "faster_whisper":
            return FasterWhisperSpeechToText(
                model_name=a.stt_model_name,
                device=a.stt_device,
                compute_type=a.stt_compute_type,
            )
        logger.warning(
            "Unknown STT backend %r; falling back to EchoSpeechToText",
            a.stt_backend,
        )
        return EchoSpeechToText()

    def _build_tts(self) -> TextToSpeech:
        a = self.settings.audio
        if not a.audio_enabled or not a.tts_enabled:
            return SilentTextToSpeech()
        if a.tts_backend == "pyttsx3":
            return Pyttsx3TextToSpeech(voice=a.tts_voice)
        logger.warning(
            "Unknown TTS backend %r; falling back to SilentTextToSpeech",
            a.tts_backend,
        )
        return SilentTextToSpeech()

    def _build_audio_output(self) -> AudioOutput:
        import os as _os
        a = self.settings.audio
        if not a.audio_enabled or a.text_only_mode:
            return SilentAudioOutput()
        if _os.name == "nt":
            return WinsoundAudioOutput()
        logger.info("Non-Windows platform: using SilentAudioOutput")
        return SilentAudioOutput()


def build_daemon(
    settings_path: str | None = None,
    catalog_path: str | None = None,
) -> AssistantDaemon:
    settings = load_settings(settings_path)
    configure_logging(settings.app.log_level)
    catalog = load_app_catalog(catalog_path)
    return AssistantDaemon(settings=settings, catalog=catalog)
