# Dev Setup

## Required installs

- VS Code
- Python
- Git for Windows
- Codex
- Claude Code
- Ollama

## Optional but recommended installs

- OBS Studio for replay-buffer clipping
- Playwright browsers during browser milestone

## Repo setup

1. clone repo
2. create virtual environment
3. install dependencies
4. create `.env` from `.env.example`
5. run initial smoke test

## Local model setup

Use a small local text model first for:
- routing
- short conversational replies
- planning

Do not start with the vision model.

## Development rule

Do not attempt to build all milestones at once.
Complete one milestone, test it, then move on.

## Suggested implementation order

1. scaffold
2. voice + simple actions
3. clipping
4. app discovery
5. browser + Windows structured automation
6. visual fallback

## Testing workflow

Before merging milestone work:
- run tests
- run smoke test
- verify docs
- confirm routing policy was respected

## Notes for Codex

Use Codex for:
- scaffolding
- generic interfaces
- tests
- refactors
- browser module work

## Notes for Claude Code

Use Claude for:
- Windows-specific behavior
- smoke-test planning
- desktop automation debugging
- repo skills