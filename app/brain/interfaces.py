from __future__ import annotations

from typing import Protocol

from app.types import ActionResult, ChatTurn, TaskPlan, TaskRecord, Transcript, UserIntent


class ConversationEngine(Protocol):
    def reply(
        self,
        history: list[ChatTurn],
        task: TaskRecord,
        action_result: ActionResult | None,
    ) -> str:
        """Produce an assistant response from conversation state."""


class IntentRouter(Protocol):
    def route(self, transcript: Transcript) -> UserIntent:
        """Map user speech to a coarse-grained intent."""


class TaskPlanner(Protocol):
    def plan(self, intent: UserIntent) -> TaskPlan:
        """Create a task plan for the selected intent."""


class TaskStateStore(Protocol):
    def save(self, record: TaskRecord) -> None:
        """Persist task progress state."""

    def load(self, task_id: str) -> TaskRecord | None:
        """Load task progress state."""