from __future__ import annotations

import logging

from app.actions.interfaces import AppDiscoveryIndex, ClipboardController, NativeActionExecutor, ReplayBufferController
from app.types import ActionRequest, ActionResult, AppMatch

logger = logging.getLogger(__name__)


class NoOpNativeActionExecutor(NativeActionExecutor):
    def execute(self, request: ActionRequest) -> ActionResult:
        logger.info("Native action requested but not implemented: %s", request.action_name)
        return ActionResult(success=False, message="Native actions are not implemented yet.")


class MemoryClipboardController(ClipboardController):
    """In-process clipboard stub used in tests and no-op mode."""

    def __init__(self) -> None:
        self._value = ""

    def read_text(self) -> str:
        logger.debug("MemoryClipboardController.read_text called")
        return self._value

    def write_text(self, text: str) -> None:
        logger.debug("MemoryClipboardController.write_text called")
        self._value = text


class NoOpReplayBufferController(ReplayBufferController):
    """Placeholder until OBS WebSocket integration is implemented in M2."""

    def is_active(self) -> bool:
        logger.debug("NoOpReplayBufferController.is_active called")
        return False

    def save_clip(self) -> ActionResult:
        logger.info("save_clip requested but replay buffer is not implemented yet")
        return ActionResult(
            success=False,
            message="Replay buffer is not configured. Connect OBS to enable clipping.",
        )


class AliasBackedAppDiscoveryIndex(AppDiscoveryIndex):
    def __init__(self, aliases: dict[str, list[str]]) -> None:
        self._aliases = aliases

    def search(self, query: str) -> list[AppMatch]:
        logger.debug("AliasBackedAppDiscoveryIndex.search called for %r", query)
        needle = query.lower().strip()
        matches: list[AppMatch] = []
        for canonical_name, aliases in self._aliases.items():
            terms = [canonical_name, *aliases]
            if any(needle in term.lower() for term in terms if needle):
                matches.append(AppMatch(canonical_name=canonical_name, aliases=aliases))
        return matches
