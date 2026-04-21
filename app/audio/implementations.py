from __future__ import annotations

import array
import importlib
import logging
import tempfile
from collections.abc import Iterator
from pathlib import Path
from threading import Event
from typing import Any

from app.audio.interfaces import AudioInput, AudioOutput, SpeechToText, TextToSpeech, VoiceActivityDetector
from app.types import AudioChunk, SpeechSynthesisRequest, Transcript

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Lazy-import helper
# ---------------------------------------------------------------------------

def _lazy_import(module_name: str) -> Any:
    """Import an optional dependency, returning None instead of raising."""
    try:
        return importlib.import_module(module_name)
    except ImportError:
        return None


# ---------------------------------------------------------------------------
# Stubs (always available — no extra dependencies)
# ---------------------------------------------------------------------------

class NullAudioInput(AudioInput):
    def stream(self, stop_event: Event | None = None) -> Iterator[AudioChunk]:
        logger.debug("NullAudioInput.stream called")
        return
        yield  # make this a generator


class ThresholdFreeVAD(VoiceActivityDetector):
    """Always returns False — used in text-only mode."""

    def is_speech(self, chunk: AudioChunk) -> bool:
        return False


class EchoSpeechToText(SpeechToText):
    """Returns an empty transcript — placeholder until a real STT is wired."""

    def transcribe(self, chunks: list[AudioChunk]) -> Transcript:
        logger.debug("EchoSpeechToText.transcribe called with %d chunks", len(chunks))
        return Transcript(text="", is_final=True, confidence=0.0)


class SilentTextToSpeech(TextToSpeech):
    def synthesize(self, request: SpeechSynthesisRequest) -> bytes:
        logger.debug("SilentTextToSpeech.synthesize: %r", request.text)
        return b""


class SilentAudioOutput(AudioOutput):
    def play(self, audio: bytes) -> None:
        logger.debug("SilentAudioOutput.play: %d bytes", len(audio))


# ---------------------------------------------------------------------------
# Real microphone input — requires python-sounddevice
# ---------------------------------------------------------------------------

class SoundDeviceAudioInput(AudioInput):
    """Blocking microphone reader backed by python-sounddevice.

    Uses RawInputStream so raw int16 bytes are yielded directly without any
    numpy dependency in this layer.  The stop_event lets the daemon's main
    loop signal a clean shutdown without killing the whole process.

    Windows note: defaults to the system's default recording device.
    WASAPI exclusive mode is not requested; MME/WASAPI shared work fine for
    voice commands and avoid locking out other apps.
    """

    def __init__(
        self,
        sample_rate_hz: int = 16000,
        chunk_size: int = 1024,
        channels: int = 1,
        device: int | str | None = None,
    ) -> None:
        self._sample_rate_hz = sample_rate_hz
        self._chunk_size = chunk_size
        self._channels = channels
        self._device = device

    def stream(self, stop_event: Event | None = None) -> Iterator[AudioChunk]:
        sd = _lazy_import("sounddevice")
        if sd is None:
            logger.error(
                "sounddevice is not installed; microphone input unavailable. "
                "Install with: pip install sounddevice"
            )
            return

        logger.info(
            "Opening microphone: device=%s rate=%d chunk=%d channels=%d",
            self._device,
            self._sample_rate_hz,
            self._chunk_size,
            self._channels,
        )
        try:
            with sd.RawInputStream(
                samplerate=self._sample_rate_hz,
                blocksize=self._chunk_size,
                channels=self._channels,
                dtype="int16",
                device=self._device,
            ) as stream:
                while stop_event is None or not stop_event.is_set():
                    data, overflowed = stream.read(self._chunk_size)
                    if overflowed:
                        logger.warning("Audio input buffer overflowed — chunk may be stale")
                    yield AudioChunk(
                        data=bytes(data),
                        sample_rate_hz=self._sample_rate_hz,
                        channels=self._channels,
                    )
        except Exception as exc:
            logger.error("Microphone stream error: %s", exc, exc_info=True)


# ---------------------------------------------------------------------------
# Silero VAD — requires torch
# ---------------------------------------------------------------------------

class SileroVAD(VoiceActivityDetector):
    """Voice activity detector backed by the Silero VAD model.

    Lazy-loads the model from torch hub on the first call to is_speech().
    The model weights are cached in ~/.cache/torch/hub after the first
    download and do not require internet access on subsequent runs.

    Chunk size requirements (at 16 kHz):
      - 512 samples → 32 ms per chunk  (recommended minimum)
      - 1024 samples → 64 ms per chunk (default, works well)

    Requires: pip install torch torchaudio
    """

    def __init__(self, sample_rate_hz: int = 16000, threshold: float = 0.5) -> None:
        self._sample_rate_hz = sample_rate_hz
        self._threshold = threshold
        self._model: Any = None
        self._attempted_load = False

    def _ensure_loaded(self) -> bool:
        if self._attempted_load:
            return self._model is not None
        self._attempted_load = True
        torch = _lazy_import("torch")
        if torch is None:
            logger.error(
                "torch is not installed; SileroVAD unavailable. "
                "Install with: pip install torch"
            )
            return False
        try:
            logger.info("Loading SileroVAD model from torch hub (may download on first run)…")
            model, _ = torch.hub.load(
                "snakers4/silero-vad",
                "silero_vad",
                force_reload=False,
                onnx=False,
                verbose=False,
            )
            self._model = model
            logger.info("SileroVAD model loaded")
            return True
        except Exception as exc:
            logger.error("Failed to load SileroVAD: %s", exc)
            return False

    def is_speech(self, chunk: AudioChunk) -> bool:
        torch = _lazy_import("torch")
        if torch is None or not self._ensure_loaded():
            return False
        try:
            shorts = array.array("h")
            shorts.frombytes(chunk.data)
            waveform = torch.tensor(
                [s / 32768.0 for s in shorts], dtype=torch.float32
            )
            prob: float = self._model(waveform, self._sample_rate_hz).item()
            return prob >= self._threshold
        except Exception as exc:
            logger.warning("SileroVAD.is_speech error: %s", exc)
            return False


# ---------------------------------------------------------------------------
# Faster-Whisper STT — requires faster-whisper (+ numpy)
# ---------------------------------------------------------------------------

class FasterWhisperSpeechToText(SpeechToText):
    """Speech-to-text backed by faster-whisper (CTranslate2-optimised Whisper).

    The model is downloaded from HuggingFace on first use and cached locally.
    On CPU with int8 quantisation, the 'small' model transcribes a 5-second
    utterance in roughly 1–2 seconds on a modern machine.

    Requires: pip install faster-whisper numpy
    """

    def __init__(
        self,
        model_name: str = "small",
        device: str = "cpu",
        compute_type: str = "int8",
    ) -> None:
        self._model_name = model_name
        self._device = device
        self._compute_type = compute_type
        self._model: Any = None
        self._attempted_load = False

    def _ensure_loaded(self) -> bool:
        if self._attempted_load:
            return self._model is not None
        self._attempted_load = True
        WhisperModel = getattr(_lazy_import("faster_whisper"), "WhisperModel", None)
        if WhisperModel is None:
            logger.error(
                "faster_whisper is not installed; STT unavailable. "
                "Install with: pip install faster-whisper"
            )
            return False
        try:
            logger.info(
                "Loading Whisper model %r on %s/%s (may download on first run)…",
                self._model_name,
                self._device,
                self._compute_type,
            )
            self._model = WhisperModel(
                self._model_name,
                device=self._device,
                compute_type=self._compute_type,
            )
            logger.info("Whisper model loaded: %r", self._model_name)
            return True
        except Exception as exc:
            logger.error("Failed to load Whisper model: %s", exc)
            return False

    def transcribe(self, chunks: list[AudioChunk]) -> Transcript:
        if not chunks:
            return Transcript(text="", is_final=True, confidence=0.0)
        if not self._ensure_loaded():
            return Transcript(text="", is_final=True, confidence=0.0)

        np = _lazy_import("numpy")
        if np is None:
            logger.error("numpy is not installed; cannot convert audio for Whisper")
            return Transcript(text="", is_final=True, confidence=0.0)

        try:
            combined = b"".join(c.data for c in chunks)
            shorts = array.array("h")
            shorts.frombytes(combined)
            audio_f32 = np.array(shorts, dtype=np.float32) / 32768.0

            segments, info = self._model.transcribe(
                audio_f32,
                language=None,   # auto-detect
                beam_size=5,
                vad_filter=False,  # we already ran VAD upstream
            )
            text = " ".join(seg.text for seg in segments).strip()
            logger.info(
                "Whisper transcript: %r  lang=%s prob=%.2f",
                text,
                info.language,
                info.language_probability,
            )
            return Transcript(
                text=text,
                is_final=True,
                confidence=float(info.language_probability),
            )
        except Exception as exc:
            logger.error("FasterWhisperSpeechToText.transcribe error: %s", exc, exc_info=True)
            return Transcript(text="", is_final=True, confidence=0.0)


# ---------------------------------------------------------------------------
# Pyttsx3 TTS — requires pyttsx3 (uses SAPI5 on Windows)
# ---------------------------------------------------------------------------

class Pyttsx3TextToSpeech(TextToSpeech):
    """Text-to-speech using pyttsx3 (SAPI5 on Windows).

    Writes audio to a temporary WAV file and returns the bytes so the
    caller can route them to any AudioOutput implementation.

    Thread note: pyttsx3's SAPI5 driver must be called from the thread
    that initialised the engine.  Keep TTS calls on a single consistent
    thread (the voice loop thread or the main thread).

    Requires: pip install pyttsx3
    """

    def __init__(self, voice: str = "default") -> None:
        self._voice = voice
        self._engine: Any = None
        self._attempted_init = False

    def _ensure_engine(self) -> bool:
        if self._attempted_init:
            return self._engine is not None
        self._attempted_init = True
        pyttsx3 = _lazy_import("pyttsx3")
        if pyttsx3 is None:
            logger.error(
                "pyttsx3 is not installed; TTS unavailable. "
                "Install with: pip install pyttsx3"
            )
            return False
        try:
            self._engine = pyttsx3.init()
            if self._voice and self._voice != "default":
                voices = self._engine.getProperty("voices")
                for v in voices:
                    if self._voice.lower() in v.name.lower():
                        self._engine.setProperty("voice", v.id)
                        logger.info("TTS voice selected: %s", v.name)
                        break
            return True
        except Exception as exc:
            logger.error("Failed to init pyttsx3: %s", exc)
            return False

    def synthesize(self, request: SpeechSynthesisRequest) -> bytes:
        if not self._ensure_engine():
            return b""
        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                tmp_path = Path(f.name)
            self._engine.save_to_file(request.text, str(tmp_path))
            self._engine.runAndWait()
            data = tmp_path.read_bytes() if tmp_path.exists() else b""
            tmp_path.unlink(missing_ok=True)
            if not data:
                logger.warning("Pyttsx3TextToSpeech: synthesized empty audio for %r", request.text)
            return data
        except Exception as exc:
            logger.error("Pyttsx3TextToSpeech.synthesize error: %s", exc, exc_info=True)
            return b""


# ---------------------------------------------------------------------------
# WinsoundAudioOutput — Windows built-in, no extra dependencies
# ---------------------------------------------------------------------------

class WinsoundAudioOutput(AudioOutput):
    """Play WAV audio using the Windows winsound module (SND_MEMORY).

    Blocks until playback finishes, which is the correct behaviour for a
    voice assistant — the assistant should finish speaking before it starts
    listening again.

    Expects WAV-format bytes (as produced by Pyttsx3TextToSpeech / SAPI5).
    Only available on Windows; logs a warning and no-ops on other platforms.
    """

    def play(self, audio: bytes) -> None:
        if not audio:
            return
        winsound = _lazy_import("winsound")
        if winsound is None:
            logger.warning(
                "winsound is not available (non-Windows platform); audio not played"
            )
            return
        try:
            winsound.PlaySound(audio, winsound.SND_MEMORY)
        except Exception as exc:
            logger.error("WinsoundAudioOutput.play error: %s", exc)
