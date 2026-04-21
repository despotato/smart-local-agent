# Project instructions for Claude Code

This repository is building a fully local Windows AI assistant.

## Ground rules

- Claude Code is an implementation partner, not the runtime assistant.
- Do not redesign the whole project without being asked.
- Prefer the smallest working change over broad rewrites.
- Keep modules typed and composable.
- Keep interfaces clean and easy to mock.

## Core routing rule

Always prefer:
1. native/system action
2. browser automation
3. structured desktop automation
4. visual fallback

Do not add screenshot reasoning where a deterministic route exists.

## Windows-first requirements

This project targets Windows first.
Be careful about:
- app launching
- process verification
- window focus
- accessibility-tree differences
- background service behavior
- replay-buffer integration
- blocked states and task verification

## Milestone discipline

Only implement the requested milestone.
Do not jump ahead and add major future systems unless explicitly asked.

For each milestone:
- finish the code
- add/update tests
- update the relevant docs
- list the remaining known risks

## Logging and verification

Every executed action should:
- return structured success/failure output
- log what it tried
- log the verification result
- log the failure reason if it failed

## Conversation and planning rules

- keep conversational reply generation separate from routing
- keep routing outputs structured
- keep planning outputs explicit and machine-readable
- avoid vague agent loops

## Visual fallback rules

Visual fallback must:
- stay off unless required
- explain why it was used
- return structured outputs
- never become the default path

## When reviewing code

Focus on:
- Windows-native practicality
- routing correctness
- unnecessary complexity
- testability
- whether success is actually verified