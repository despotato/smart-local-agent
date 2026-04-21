# Architecture

## Overview

The system is split into six major layers:

1. Daemon layer
2. Audio layer
3. Brain layer
4. Action layer
5. Perception layer
6. State and verification layer

The assistant should not be implemented as one giant loop that sends everything to a model.

## 1. Daemon layer

Responsible for:
- long-running background process
- tray integration
- startup/shutdown lifecycle
- event bus
- health checks
- config loading

Main modules:
- `app/daemon/main_loop.py`
- `app/daemon/event_bus.py`
- `app/daemon/state.py`
- `app/daemon/tray.py`

## 2. Audio layer

Responsible for:
- microphone input
- VAD
- STT
- TTS

Rules:
- VAD remains lightweight and always-on
- STT runs only after activation
- TTS speaks final responses and status updates
- the voice loop must feed recognized text into the same command pipeline used by typed commands
- text-only mode stays available as a debug fallback

Main modules:
- `app/audio/interfaces.py`
- `app/audio/implementations.py`
- `app/audio/runtime.py`

## 3. Brain layer

Responsible for:
- natural assistant replies
- intent routing
- task planning
- choosing the correct execution tier
- maintaining short conversational context

Rules:
- routing should prefer deterministic logic before model reasoning
- planner should output structured action plans
- conversational reply generation should be separate from action routing

Main modules:
- `app/brain/router.py`
- `app/brain/planner.py`
- `app/brain/conversation.py`
- `app/brain/schemas.py`

## 4. Action layer

Responsible for execution of:
- native/system tasks
- browser tasks
- Windows UI tasks
- clip tasks

Rules:
- every action adapter returns structured results
- adapters must be testable independently
- actions should be composable into plans

Main modules:
- `app/actions/native.py`
- `app/actions/clips.py`
- `app/browser/controller.py`
- `app/windows/controller.py`

## 5. Perception layer

Responsible for:
- screenshots
- visual reasoning
- candidate target localization
- fallback interaction support

Rules:
- off by default
- invoked only when necessary
- every fallback invocation must be logged with a reason

Main modules:
- `app/perception/capture.py`
- `app/perception/vlm.py`
- `app/perception/grounding.py`

## 6. State and verification layer

Responsible for:
- current task state
- last task
- last error
- result verification
- retry logic
- blocked-state reporting

Rules:
- success requires verification, not just “input was sent”
- blocked states must be surfaced clearly to the user

Main modules:
- `app/daemon/state.py`
- `app/actions/verification.py`

## Request lifecycle

1. idle daemon waits
2. VAD detects speech
3. STT transcribes utterance
4. router classifies request
5. planner selects route
6. executor runs action plan
7. verifier checks result
8. assistant replies naturally
9. state store updates task record

Text commands enter the same pipeline at step 4, bypassing microphone capture only.

## Execution policy

Always try, in order:
1. native/system
2. browser automation
3. structured desktop automation
4. visual fallback

## Why visual fallback is separate

Screen reasoning is expensive and error-prone compared with:
- direct process launch
- browser DOM control
- accessibility-tree-based desktop control

Therefore it should be the final fallback, not the default interface.

## Observability

The system should log:
- utterance
- chosen route
- steps executed
- verification result
- failure reason
- whether visual fallback was used

## Configurable components

Should be swappable:
- STT backend
- TTS backend
- local model backend
- clip backend
- browser backend
- VLM backend
