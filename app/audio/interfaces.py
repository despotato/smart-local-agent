from __future__ import annotations

from collections.abc import Iterable, Iterator
from threading import Event
from typing import Protocol

from app.types import AudioChunk, SpeechSynthesisRequest, Transcript


class AudioInput(Protocol):
    def stream(self, stop_event: Event | None = None) -> Iterator[AudioChunk]:
        """Yield chunks from the microphone or another local source.

        `stop_event` lets long-running Windows microphone loops exit
        cleanly without tearing down the whole process.
        """


class VoiceActivityDetector(Protocol):
    def is_speech(self, chunk: AudioChunk) -> bool:
        """Return True when a chunk likely contains speech."""


class SpeechToText(Protocol):
    def transcribe(self, chunks: list[AudioChunk]) -> Transcript:
        """Convert a buffered utterance into text."""


class TextToSpeech(Protocol):
    def synthesize(self, request: SpeechSynthesisRequest) -> bytes:
        """Generate local audio bytes for a response."""


class AudioOutput(Protocol):
    """Play synthesised audio through a local output device.

    Kept separate from TextToSpeech so the synthesis backend and the
    playback backend can be swapped independently (e.g. Pyttsx3 TTS +
    WinsoundAudioOutput, or a future streaming variant).
    """

    def play(self, audio: bytes) -> None:
        """Block until the audio has finished playing."""