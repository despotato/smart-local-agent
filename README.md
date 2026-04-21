# Smart Local Agent

A fully local Windows AI assistant that:
- listens for voice commands
- speaks back like a normal assistant
- performs desktop/browser/system actions
- stays lightweight when idle
- only turns on screen parsing for harder UI tasks
- can save the last 30 seconds of desktop/audio as a clip

## Core goals

This project is **not** a cloud-hosted assistant runtime.
Claude Code and Codex are used as implementation partners.
The actual assistant should run locally on the machine.

## Main capabilities

- Always-on idle mode with:
  - microphone open
  - voice activity detection
  - replay-buffer clip support
- Voice-triggered command execution
- Native app launching and URL opening
- Multi-step task planning
- Windows desktop automation
- Browser automation
- Lazy visual screen parsing only when needed
- Task state tracking and spoken confirmations

## Non-goals

- In-game cheating or gameplay automation
- Always-on screenshot parsing
- Sending routine assistant data to cloud services by default
- Building every feature in one milestone

## Routing policy

The assistant must always prefer the cheapest and most reliable path:

1. Native/system action
2. Browser automation
3. Structured desktop automation
4. Visual fallback

Example:
- "open chrome" -> native/system
- "open instagram" -> browser automation
- "connect my airpods" -> structured desktop automation
- "click the weird unlabeled installer button" -> visual fallback

## Project layout

- `app/audio/` microphone, vad, stt, tts
- `app/brain/` routing, planning, conversation
- `app/actions/` native actions, clips, shared action interfaces
- `app/windows/` windows-native automation
- `app/browser/` browser automation
- `app/perception/` capture and visual fallback
- `app/daemon/` long-running app loop, tray, event bus, state
- `docs/` project documentation and milestones
- `.claude/skills/` reusable Claude Code workflows

## Runtime stack

Initial target stack:
- Python
- Ollama for local model serving
- faster-whisper for STT
- Piper for TTS
- Silero VAD
- OBS replay buffer for clipping
- Playwright for browser automation
- pywinauto / UI Automation for desktop automation

## Development workflow

- Use Codex for scaffolding, refactors, tests, and generic subsystem builds.
- Use Claude Code for Windows-specific implementation, debugging, and repo skills.
- Keep each milestone small and runnable.

## Current status

See:
- `docs/milestones.md`
- `docs/architecture.md`
- `docs/dev-setup.md`

## First run goal

Milestone 1 should support:
- voice input
- spoken reply
- `open_app`
- `open_url`
- `save_clip`
- `report_status`