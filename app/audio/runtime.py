from __future__ import annotations

import logging
from collections import deque
from threading import Event
from typing import Callable

from app.audio.interfaces import AudioInput, AudioOutput, SpeechToText, TextToSpeech, VoiceActivityDetector
from app.types import AudioChunk, CommandResult, SpeechSynthesisRequest, Transcript

logger = logging.getLogger(__name__)


class VoiceCommandLoop:
    """Capture one spoken utterance and feed it into the text command path.

    Design notes
    ------------
    * ``capture_transcript`` maintains a short pre-roll buffer of non-speech
      chunks so the first syllable of an utterance is never clipped.  Silero
      VAD (and most VAD implementations) detect speech a few frames late, so
      without a pre-roll the transcription consistently loses the opening
      consonant or vowel.

    * ``run_once`` is synchronous and blocks the caller until a complete
      utterance has been captured, transcribed, routed, and spoken back.
      For a continuous voice loop, call it in a loop on a dedicated thread
      and use ``stop_event`` to terminate cleanly.

    * TTS synthesis (``self._tts.synthesize``) and playback
      (``self._audio_output.play``) are called from the same thread as
      ``run_once``.  On Windows with pyttsx3/SAPI5, the TTS engine must be
      used from the thread that initialised it.  Run the voice loop on a
      single consistent thread to avoid SAPI5 cross-thread errors.
    """

    def __init__(
        self,
        *,
        audio_input: AudioInput,
        vad: VoiceActivityDetector,
        stt: SpeechToText,
        tts: TextToSpeech,
        audio_output: AudioOutput,
        command_handler: Callable[[str], CommandResult],
        speak_replies: bool,
        silence_chunks: int = 8,
        max_utterance_chunks: int = 512,
        pre_roll_chunks: int = 3,
    ) -> None:
        self._audio_input = audio_input
        self._vad = vad
        self._stt = stt
        self._tts = tts
        self._audio_output = audio_output
        self._command_handler = command_handler
        self._speak_replies = speak_replies
        self._silence_chunks = silence_chunks
        self._max_utterance_chunks = max_utterance_chunks
        self._pre_roll_chunks = pre_roll_chunks

    def run_once(self, stop_event: Event | None = None) -> CommandResult | None:
        transcript = self.capture_transcript(stop_event=stop_event)
        if transcript is None:
            return None
        logger.info("Voice command recognised: %r", transcript.text)
        result = self._command_handler(transcript.text)
        if self._speak_replies and result.reply.strip():
            logger.info("Speaking reply: %r", result.reply)
            audio = self._tts.synthesize(SpeechSynthesisRequest(text=result.reply))
            if audio:
                self._audio_output.play(audio)
        return result

    def capture_transcript(self, stop_event: Event | None = None) -> Transcript | None:
        """Stream microphone chunks until a complete utterance is captured.

        Returns a Transcript, or None if the stream ended with no speech or
        the transcription produced an empty string.
        """
        # Rolling pre-speech buffer — avoids clipping the first syllable.
        pre_roll: deque[AudioChunk] = deque(maxlen=self._pre_roll_chunks)
        utterance_chunks: list[AudioChunk] = []
        capturing = False
        silence_run = 0

        for chunk in self._audio_input.stream(stop_event):
            if stop_event is not None and stop_event.is_set():
                logger.debug("Voice capture stopped by stop_event")
                break

            if self._vad.is_speech(chunk):
                if not capturing:
                    # Flush pre-roll into utterance so first syllable isn't lost
                    utterance_chunks.extend(pre_roll)
                    pre_roll.clear()
                    capturing = True
                    logger.debug("Speech started — pre-rolled %d chunks", len(utterance_chunks))
                silence_run = 0
                utterance_chunks.append(chunk)

            elif capturing:
                utterance_chunks.append(chunk)
                silence_run += 1
                if silence_run >= self._silence_chunks:
                    logger.debug(
                        "Speech ended after %d silence chunks", silence_run
                    )
                    break

            else:
                # Not yet in speech — maintain rolling pre-roll buffer
                pre_roll.append(chunk)

            if capturing and len(utterance_chunks) >= self._max_utterance_chunks:
                logger.warning(
                    "Voice capture hit max utterance length (%d chunks); "
                    "transcribing what was captured",
                    self._max_utterance_chunks,
                )
                break

        if not utterance_chunks:
            return None

        transcript = self._stt.transcribe(utterance_chunks)
        if not transcript.text.strip():
            logger.info("STT returned empty transcript — ignoring")
            return None
        return transcript
