from __future__ import annotations

from copy import deepcopy
import logging
import re

from app.brain.interfaces import ConversationEngine, IntentRouter, TaskPlanner, TaskStateStore
from app.configuration import AppCatalog
from app.types import (
    ActionResult,
    AppMatch,
    AppTargetKind,
    ChatTurn,
    PlanStep,
    RouteTier,
    TaskPhase,
    TaskPlan,
    TaskRecord,
    TaskStatus,
    Transcript,
    UserIntent,
)

logger = logging.getLogger(__name__)


class RuleBasedConversationEngine(ConversationEngine):
    def reply(
        self,
        history: list[ChatTurn],
        task: TaskRecord,
        action_result: ActionResult | None,
    ) -> str:
        logger.debug("RuleBasedConversationEngine.reply called")
        if task.normalized_intent == "report_status":
            if task.status == TaskStatus.SUCCESS and task.metadata.get("reported_task"):
                reported = task.metadata["reported_task"]
                return (
                    f"I'm currently {reported['phase']} on {reported['intent']} "
                    f"with status {reported['status']}."
                )
            return "I'm idle and ready for the next command."

        if action_result is None:
            return "I processed the command, but there is no action result yet."
        if action_result.success:
            return action_result.message or f"Completed {task.normalized_intent}."
        if task.failure_reason:
            return task.failure_reason
        return action_result.message or "The command failed."


class KeywordIntentRouter(IntentRouter):
    def __init__(self, catalog: AppCatalog) -> None:
        self._catalog = catalog

    def route(self, transcript: Transcript) -> UserIntent:
        logger.debug("KeywordIntentRouter.route called")
        text = _normalize_text(transcript.text)

        # Status queries — check before "open" so "open status" doesn't misfire
        _STATUS_PHRASES = (
            "what are you doing",
            "what's going on",
            "what is going on",
            "report status",
            "status",
            "what are you working on",
        )
        if any(phrase in text for phrase in _STATUS_PHRASES):
            return UserIntent(
                name="report_status",
                confidence=0.9,
                route_tier=RouteTier.NONE,
                normalized_text=text,
            )

        # Open commands: "open <target>"
        if text.startswith("open "):
            raw_target = text[5:].strip()
            if not raw_target:
                return UserIntent(name="chat", confidence=0.1, normalized_text=text)

            matches = _search_catalog(self._catalog, raw_target)
            if matches:
                match = matches[0]
                intent_name = "open_url" if match.kind == AppTargetKind.URL else "open_app"
                return UserIntent(
                    name=intent_name,
                    confidence=1.0,
                    route_tier=RouteTier.NATIVE,
                    target=match.target,
                    normalized_text=text,
                    matches=matches,
                )

            # Not in catalog — pass raw target through; executor will handle it
            return UserIntent(
                name="open_app",
                confidence=0.4,
                route_tier=RouteTier.NATIVE,
                target=raw_target,
                normalized_text=text,
            )

        return UserIntent(name="chat", confidence=0.1, normalized_text=text)


class StubTaskPlanner(TaskPlanner):
    def plan(self, intent: UserIntent) -> TaskPlan:
        logger.debug("StubTaskPlanner.plan called for intent %r", intent.name)
        if intent.name == "open_app":
            steps = [PlanStep(id="step-1", description=f"Launch {intent.target!r} via native executor")]
        elif intent.name == "open_url":
            steps = [PlanStep(id="step-1", description=f"Open URL {intent.target!r} via os.startfile")]
        elif intent.name == "report_status":
            steps = [PlanStep(id="step-1", description="Retrieve and report current task state")]
        else:
            steps = [PlanStep(id="step-1", description=f"Handle intent: {intent.name}")]
        return TaskPlan(
            task_id=f"plan:{intent.name}:{intent.target or 'none'}",
            steps=steps,
        )


class InMemoryTaskStateStore(TaskStateStore):
    def __init__(self) -> None:
        self._records: dict[str, TaskRecord] = {}

    def save(self, record: TaskRecord) -> None:
        logger.debug(
            "TaskStore.save task_id=%s status=%s phase=%s",
            record.task_id,
            record.status,
            record.phase,
        )
        self._records[record.task_id] = record

    def load(self, task_id: str) -> TaskRecord | None:
        logger.debug("TaskStore.load called for %s", task_id)
        return self._records.get(task_id)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _normalize_text(text: str) -> str:
    """Lowercase + collapse whitespace. Does not strip punctuation so that
    URL-like strings survive intact into the executor."""
    return re.sub(r"\s+", " ", text.lower()).strip()


def _search_catalog(catalog: "AppCatalog", query: str) -> list[AppMatch]:
    """Exact-match the query against catalog names and aliases.

    Uses exact matching (not substring) so that 'chrome' does not
    accidentally match 'chromebook' entries added later.
    """
    normalized = query.lower().strip()
    results: list[AppMatch] = []
    for canonical_name, entry in catalog.apps.items():
        terms = [canonical_name.lower(), *[a.lower() for a in entry.aliases]]
        if normalized in terms:
            kind = AppTargetKind.URL if entry.url else AppTargetKind.APP
            target = entry.url if entry.url else canonical_name
            results.append(AppMatch(
                canonical_name=canonical_name,
                kind=kind,
                target=target,
                launch_command=[entry.url] if entry.url else [],
                aliases=entry.aliases,
                matched_alias=query,
                source="catalog",
                confidence=1.0,
                metadata=entry.metadata,
            ))
    return results