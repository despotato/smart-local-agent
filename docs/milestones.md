# Milestones

## Milestone 0 - Repo scaffold
Goal:
- create project structure
- define interfaces
- add config loading
- add logging
- add event bus
- add state store
- add tests scaffold

Exit criteria:
- app runs with no-op components
- imports are stable
- docs exist
- tests run

## Milestone 1 - Voice + simple actions
Goal:
- hear command
- transcribe
- route
- reply
- perform simple deterministic actions

Required features:
- microphone abstraction
- VAD abstraction
- STT abstraction
- TTS abstraction
- local brain abstraction
- `open_app`
- `open_url`
- `report_status`

Exit criteria:
- microphone capture works locally
- real VAD and STT feed the shared text-command pipeline
- `open chrome` works
- `open instagram` opens URL
- `what are you doing` returns task state
- assistant can speak replies back when TTS is enabled

## Milestone 2 - Clipping + task state
Goal:
- add replay-buffer support
- allow `clip that`
- improve task tracking

Required features:
- clip controller
- configurable clips folder
- blocked/error responses
- state transitions for active tasks

Exit criteria:
- `clip that` saves last 30 seconds
- assistant reports success/failure clearly
- clip path is available in logs or reply

## Milestone 3 - App discovery
Goal:
- map out apps automatically

Required features:
- app indexing
- alias map
- fuzzy matching
- rebuild-index command

Exit criteria:
- app can resolve known apps without manual hardcoding
- user can still override aliases manually

## Milestone 4 - Structured automation
Goal:
- support multi-step non-visual tasks

Required features:
- browser automation
- Windows structured automation
- planner that decomposes tasks into primitives

Exit criteria:
- `open steam and search for cs2` works
- `connect my airpods` has a first working flow
- actions are verified step by step

## Milestone 5 - Lazy visual fallback
Goal:
- use screen parsing only when needed

Required features:
- capture backend
- VLM backend
- fallback policy
- visual logging

Exit criteria:
- structured automation failure can escalate to visual reasoning
- visual fallback stays off during simple tasks

## Milestone 6 - Polish
Goal:
- reliability
- startup behavior
- settings
- packaging
- diagnostics

Required features:
- tray UX
- config editor or config docs
- better logs
- startup toggle
- smoke test checklist

Exit criteria:
- usable daily on your machine
- obvious failure modes are diagnosable
