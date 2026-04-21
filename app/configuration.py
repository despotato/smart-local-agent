from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass(slots=True)
class AppConfig:
    name: str = "Smart Local Agent"
    environment: str = "development"
    log_level: str = "INFO"


@dataclass(slots=True)
class AudioConfig:
    sample_rate_hz: int = 16000
    chunk_size: int = 1024
    channels: int = 1
    audio_enabled: bool = False
    text_only_mode: bool = True
    vad_enabled: bool = False
    stt_enabled: bool = False
    tts_enabled: bool = False
    input_backend: str = "sounddevice"
    vad_backend: str = "silero_vad"
    stt_backend: str = "faster_whisper"
    tts_backend: str = "pyttsx3"
    utterance_silence_chunks: int = 8
    max_utterance_chunks: int = 512
    stt_model_name: str = "small"
    stt_device: str = "cpu"
    stt_compute_type: str = "int8"
    tts_voice: str = "default"


@dataclass(slots=True)
class BrainConfig:
    max_history_messages: int = 12


@dataclass(slots=True)
class BrowserConfig:
    default_profile: str = "local"


@dataclass(slots=True)
class AppEntry:
    canonical_name: str
    aliases: list[str] = field(default_factory=list)
    executable_candidates: list[str] = field(default_factory=list)
    launch_args: list[str] = field(default_factory=list)
    url: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class AppCatalog:
    apps: dict[str, AppEntry] = field(default_factory=dict)

    def aliases_map(self) -> dict[str, list[str]]:
        return {name: entry.aliases for name, entry in self.apps.items()}

    def urls_map(self) -> dict[str, str]:
        return {name: entry.url for name, entry in self.apps.items() if entry.url}


@dataclass(slots=True)
class ClipsConfig:
    # Where saved clips are written.  Relative paths are resolved from cwd.
    folder: str = "clips"
    # How many seconds to save when "clip that" is triggered.
    length_seconds: int = 30


@dataclass(slots=True)
class DaemonConfig:
    tick_interval_seconds: float = 1.0


@dataclass(slots=True)
class Settings:
    app: AppConfig = field(default_factory=AppConfig)
    audio: AudioConfig = field(default_factory=AudioConfig)
    brain: BrainConfig = field(default_factory=BrainConfig)
    browser: BrowserConfig = field(default_factory=BrowserConfig)
    clips: ClipsConfig = field(default_factory=ClipsConfig)
    daemon: DaemonConfig = field(default_factory=DaemonConfig)


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Expected mapping in config file: {path}")
    return data


def _merge_settings(data: dict[str, Any]) -> Settings:
    return Settings(
        app=AppConfig(**data.get("app", {})),
        audio=AudioConfig(**data.get("audio", {})),
        brain=BrainConfig(**data.get("brain", {})),
        browser=BrowserConfig(**data.get("browser", {})),
        clips=ClipsConfig(**data.get("clips", {})),
        daemon=DaemonConfig(**data.get("daemon", {})),
    )


def load_settings(config_path: str | Path | None = None) -> Settings:
    resolved = Path(
        config_path
        or os.environ.get("SMART_AGENT_CONFIG_PATH", "config/app_settings.yaml")
    )
    return _merge_settings(_read_yaml(resolved))


def load_app_catalog(path: str | Path | None = None) -> AppCatalog:
    """Load the app catalog from a YAML file.

    Expected format::

        apps:
          chrome:
            aliases: [google chrome, chrome]
            executable_candidates: [chrome.exe]
          instagram:
            aliases: [instagram]
            url: https://www.instagram.com/
    """
    resolved = Path(
        path
        or os.environ.get("SMART_AGENT_ALIASES_PATH")
        or os.environ.get("SMART_AGENT_CATALOG_PATH", "config/app_aliases.yaml")
    )
    data = _read_yaml(resolved)
    apps_raw = data.get("apps", {})
    if not isinstance(apps_raw, dict):
        raise ValueError("'apps' must be a YAML mapping")
    apps: dict[str, AppEntry] = {}
    _known_keys = {"aliases", "executable_candidates", "launch_args", "url"}
    for name, entry_data in apps_raw.items():
        if not isinstance(entry_data, dict):
            raise ValueError(f"apps[{name!r}] must be a YAML mapping")
        extra_meta = {k: v for k, v in entry_data.items() if k not in _known_keys}
        apps[str(name)] = AppEntry(
            canonical_name=str(name),
            aliases=[str(a) for a in entry_data.get("aliases", [])],
            executable_candidates=[str(c) for c in entry_data.get("executable_candidates", [])],
            launch_args=[str(a) for a in entry_data.get("launch_args", [])],
            url=str(entry_data.get("url", "")),
            metadata=extra_meta,
        )
    return AppCatalog(apps=apps)


def load_aliases(path: str | Path | None = None) -> dict[str, list[str]]:
    """Legacy helper — loads the catalog and returns its aliases map."""
    return load_app_catalog(path).aliases_map()