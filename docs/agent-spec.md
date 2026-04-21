# Agent Spec

## One-sentence definition

A Windows-native, fully local AI assistant that listens for commands, speaks naturally, performs desktop/browser/system actions, and uses screen parsing only as a fallback for difficult UI tasks.

## User goals

The assistant should:
- feel like a regular AI assistant, not just a macro tool
- remain lightweight while idle
- remember the task it is currently trying to complete
- confirm when an action succeeds
- explain clearly when something is blocked
- avoid unnecessary screen parsing
- support saving the last 30 seconds of desktop/audio to a designated clips folder

## Primary use cases

### Simple tasks
Examples:
- open valorant
- open chrome
- open instagram
- clip that
- what are you doing
- switch to discord

These should not require screen parsing.

### Structured multi-step tasks
Examples:
- download cs2
- connect my airpods
- open steam and search for cs2
- navigate to a settings page and toggle a known option

These should use deterministic planning and automation first.

### Visual fallback tasks
Examples:
- interact with an installer that has poor accessibility labels
- identify a weird custom launcher button
- continue a flow when normal desktop/browser automation cannot detect elements

These may use screenshot reasoning.

## Hard constraints

- Must run locally as the runtime assistant
- Must not rely on cloud inference for normal operation
- Must not run screen parsing continuously
- Must keep task state across interruptions
- Must handle blocked states explicitly
- Must be Windows-first
- Must remain usable while other apps are running

## Behavior requirements

### Idle mode
- microphone open
- VAD running
- replay buffer active if clipping is enabled
- no continuous visual parsing
- no unnecessary model activity

### Voice activation
After speech is detected:
1. transcribe
2. determine whether the request is:
   - conversational only
   - simple action
   - structured multi-step task
   - visual-fallback task
3. execute through the lowest-cost route
4. verify success
5. speak response

### Task state requirements
For every task track:
- task id
- original user utterance
- normalized intent
- current phase
- selected route
- success/failure/blocked status
- last visible reason for failure
- follow-up required from user, if any

## Routing tiers

### Tier A: native/system
Use for:
- launching apps
- opening URLs
- shell/system commands
- clip saving
- basic window focus

### Tier B: browser automation
Use for:
- websites
- searches
- multi-step web navigation
- downloads through standard browser flows

### Tier C: structured desktop automation
Use for:
- Windows settings
- ordinary desktop controls
- known dialogs
- accessibility-tree-driven interaction

### Tier D: visual fallback
Use only when:
- the planner explicitly requires it, or
- a lower tier fails and visual reasoning is needed

## Success criteria

A task is successful only if the target outcome is verified.
Examples:
- app process exists and expected window appears
- intended page has loaded
- clip save reports completion
- target setting visibly changes

## Failure modes

The agent must distinguish:
- failed
- blocked
- timed out
- user confirmation needed
- unsupported
- uncertain visual interpretation

## Out of scope for now

- mobile device control
- custom game automation
- continuous screen understanding
- agent self-modification without review