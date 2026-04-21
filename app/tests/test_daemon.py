from __future__ import annotations

import sys
import uuid
from pathlib import Path

from app.audio.interfaces import AudioOutput, SpeechToText, TextToSpeech, VoiceActivityDetector
from app.configuration import AppCatalog, AppEntry, AudioConfig, Settings
from app.daemon.service import AssistantDaemon
from app.types import AudioChunk, SpeechSynthesisRequest, TaskStatus, Transcript


def test_daemon_updates_task_state_for_open_app() -> None:
    """Full path from process_text_command -> router -> executor -> TaskRecord."""
    scratch_dir = _scratch_dir("daemon-open-app")
    script = scratch_dir / "sleep.py"
    script.write_text("import time\ntime.sleep(3)\n", encoding="utf-8")

    catalog = AppCatalog(
        apps={
            "demo": AppEntry(
                canonical_name="demo",
                aliases=["demo"],
                executable_candidates=[sys.executable],
                launch_args=[str(script)],
            )
        }
    )
    daemon = AssistantDaemon(settings=Settings(), catalog=catalog)
    daemon.start()

    result = daemon.process_text_command("open demo")

    assert result.task.status == TaskStatus.SUCCESS, (
        f"Expected SUCCESS, got {result.task.status}: {result.task.failure_reason}"
    )
    assert result.task.normalized_intent == "open_app"
    assert result.task.route_tier.value == "native"
    assert result.task.input_mode == "text"
    assert result.action_result is not None
    assert result.action_result.pid is not None
    assert result.reply


def test_daemon_returns_failure_for_unknown_app() -> None:
    catalog = AppCatalog(apps={})
    daemon = AssistantDaemon(settings=Settings(), catalog=catalog)
    daemon.start()

    result = daemon.process_text_command("open __nonexistent_app__")

    # Unknown app resolves to open_app with no catalog match;
    # executor should fail cleanly with a structured result.
    assert result.task.status == TaskStatus.FAILED
    assert result.reply


def test_daemon_report_status_when_idle() -> None:
    catalog = AppCatalog(apps={})
    daemon = AssistantDaemon(settings=Settings(), catalog=catalog)
    daemon.start()

    result = daemon.process_text_command("what are you doing")

    assert result.task.normalized_intent == "report_status"
    assert result.task.status == TaskStatus.SUCCESS
    assert result.task.input_mode == "text"
    assert result.reply


def test_voice_path_feeds_text_command_pipeline() -> None:
    """Spoken transcript must flow through the same pipeline as typed commands."""
    from threading import Event
    from app.audio.implementations import (
        EchoSpeechToText, SilentAudioOutput, SilentTextToSpeech, ThresholdFreeVAD,
    )
    from app.audio.interfaces import AudioInput
    from app.types import AudioChunk, Transcript
    from collections.abc import Iterator

    class _SingleChunkInput(AudioInput):
        def stream(self, stop_event: Event | None = None) -> Iterator[AudioChunk]:
            # One audio chunk; VAD stub below marks it as speech.
            yield AudioChunk(data=b"\x00" * 2048, sample_rate_hz=16000, channels=1)

    class _FixedSTT(EchoSpeechToText):
        def transcribe(self, chunks: list[AudioChunk]) -> Transcript:
            return Transcript(text="what are you doing", is_final=True, confidence=1.0)

    class _AlwaysSpeechVAD(ThresholdFreeVAD):
        def is_speech(self, chunk: AudioChunk) -> bool:
            return True

    catalog = AppCatalog(apps={})
    daemon = AssistantDaemon(
        settings=Settings(audio=AudioConfig(audio_enabled=True, text_only_mode=False)),
        catalog=catalog,
        audio_input=_SingleChunkInput(),
        vad=_AlwaysSpeechVAD(),
        stt=_FixedSTT(),
        tts=SilentTextToSpeech(),
        audio_output=SilentAudioOutput(),
    )
    daemon.start()

    result = daemon.voice_loop.run_once()

    assert result is not None, "voice_loop.run_once() returned None — no transcript produced"
    assert result.task.normalized_intent == "report_status"
    assert result.task.input_mode == "voice"
    assert result.reply


def _scratch_dir(label: str) -> Path:
    path = Path.cwd() / ".test_artifacts" / f"{label}-{uuid.uuid4().hex}"
    path.mkdir(parents=True, exist_ok=True)
    return path
