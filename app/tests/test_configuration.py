from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from app.configuration import load_aliases, load_app_catalog, load_settings


def test_load_settings_reads_yaml() -> None:
    scratch_dir = _scratch_dir("settings")
    try:
        config_file = scratch_dir / "settings.yaml"
        config_file.write_text(
            "\n".join(
                [
                    "app:",
                    "  name: Test Agent",
                    "  log_level: DEBUG",
                    "audio:",
                    "  audio_enabled: true",
                    "  text_only_mode: false",
                    "  vad_enabled: true",
                    "  stt_enabled: true",
                    "  tts_enabled: true",
                    "  stt_model_name: base",
                    "daemon:",
                    "  tick_interval_seconds: 2.5",
                ]
            ),
            encoding="utf-8",
        )

        settings = load_settings(config_file)

        assert settings.app.name == "Test Agent"
        assert settings.app.log_level == "DEBUG"
        assert settings.audio.audio_enabled is True
        assert settings.audio.text_only_mode is False
        assert settings.audio.vad_enabled is True
        assert settings.audio.stt_model_name == "base"
        assert settings.daemon.tick_interval_seconds == 2.5
    finally:
        shutil.rmtree(scratch_dir, ignore_errors=True)


def test_load_app_catalog_reads_apps_and_urls() -> None:
    scratch_dir = _scratch_dir("aliases")
    try:
        catalog_file = scratch_dir / "aliases.yaml"
        catalog_file.write_text(
            "\n".join(
                [
                    "apps:",
                    "  chrome:",
                    "    aliases:",
                    "      - google chrome",
                    "      - chrome",
                    "    executable_candidates:",
                    "      - chrome.exe",
                    "  instagram:",
                    "    aliases:",
                    "      - instagram",
                    "    url: https://www.instagram.com/",
                ]
            ),
            encoding="utf-8",
        )

        catalog = load_app_catalog(catalog_file)

        assert "chrome" in catalog.apps
        assert "instagram" in catalog.apps
        assert catalog.apps["instagram"].url == "https://www.instagram.com/"
        assert "google chrome" in catalog.apps["chrome"].aliases
        assert "chrome.exe" in catalog.apps["chrome"].executable_candidates
    finally:
        shutil.rmtree(scratch_dir, ignore_errors=True)


def test_load_aliases_is_backward_compatible() -> None:
    scratch_dir = _scratch_dir("aliases-compat")
    try:
        catalog_file = scratch_dir / "aliases.yaml"
        catalog_file.write_text(
            "\n".join([
                "apps:",
                "  vlc:",
                "    aliases: [vlc, media player]",
                "    executable_candidates: [vlc.exe]",
            ]),
            encoding="utf-8",
        )
        aliases = load_aliases(catalog_file)
        assert "vlc" in aliases
        assert "media player" in aliases["vlc"]
    finally:
        shutil.rmtree(scratch_dir, ignore_errors=True)


def _scratch_dir(label: str) -> Path:
    path = Path.cwd() / ".test_artifacts" / f"{label}-{uuid.uuid4().hex}"
    path.mkdir(parents=True, exist_ok=True)
    return path
