from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class TaskStatus(str, Enum):
    """Exhaustive set of states a task can be in.

    Using str-mixin so values serialise cleanly to JSON/logs without extra
    boilerplate (str(TaskStatus.PENDING) == 'pending').
    """

    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    BLOCKED = "blocked"       # blocked by OS, UAC, missing permission, etc.
    TIMED_OUT = "timed_out"
    UNSUPPORTED = "unsupported"


class RouteTier(str, Enum):
    """Execution tier chosen by the planner (mirrors routing policy)."""

    NATIVE = "native"
    BROWSER = "browser"
    DESKTOP = "desktop"
    VISUAL = "visual"
    NONE = "none"


class TaskPhase(str, Enum):
    RECEIVED = "received"
    ROUTED = "routed"
    PLANNED = "planned"
    EXECUTING = "executing"
    VERIFYING = "verifying"
    COMPLETED = "completed"


class AppTargetKind(str, Enum):
    APP = "app"
    URL = "url"


@dataclass(slots=True)
class AudioChunk:
    data: bytes
    sample_rate_hz: int
    channels: int = 1


@dataclass(slots=True)
class Transcript:
    text: str
    is_final: bool = True
    confidence: float = 0.0


@dataclass(slots=True)
class SpeechSynthesisRequest:
    text: str
    voice: str = "default"


@dataclass(slots=True)
class UserIntent:
    name: str
    confidence: float = 0.0
    route_tier: RouteTier = RouteTier.NONE
    target: str = ""
    normalized_text: str = ""
    kind: str = "chat"
    parameters: dict[str, Any] = field(default_factory=dict)
    matches: list["AppMatch"] = field(default_factory=list)
    slots: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class PlanStep:
    id: str
    description: str
    status: str = "pending"


@dataclass(slots=True)
class TaskPlan:
    task_id: str
    steps: list[PlanStep] = field(default_factory=list)


@dataclass(slots=True)
class TaskRecord:
    task_id: str
    status: TaskStatus
    phase: TaskPhase = TaskPhase.RECEIVED
    route_tier: RouteTier = RouteTier.NONE
    input_mode: str = "text"
    utterance: str = ""
    normalized_intent: str = ""
    target: str = ""
    failure_reason: str = ""
    follow_up_required: str = ""
    updated_at: datetime = field(default_factory=utc_now)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ActionRequest:
    action_name: str
    parameters: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ActionResult:
    success: bool
    message: str = ""
    payload: dict[str, Any] = field(default_factory=dict)
    pid: int | None = None
    verified: bool = False


@dataclass(slots=True)
class AppMatch:
    canonical_name: str
    kind: AppTargetKind = AppTargetKind.APP
    target: str = ""
    launch_command: list[str] = field(default_factory=list)
    aliases: list[str] = field(default_factory=list)
    matched_alias: str = ""
    source: str = "config"
    confidence: float = 1.0
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class BrowserCommand:
    command: str
    url: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class UIElement:
    role: str
    name: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class VisionObservation:
    summary: str
    objects: list[str] = field(default_factory=list)
    screenshot_path: str | None = None


@dataclass(slots=True)
class ChatTurn:
    speaker: str
    text: str
    created_at: datetime = field(default_factory=utc_now)


@dataclass(slots=True)
class Event:
    name: str
    payload: dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=utc_now)


@dataclass(slots=True)
class CommandResult:
    """Returned by AssistantDaemon.process_text_command.

    Bundles the final task record, the spoken reply, and the raw action
    result so callers (CLI, future voice loop, tests) can inspect all
    three without digging into task metadata.
    """

    task: TaskRecord
    reply: str
    action_result: ActionResult | None = None