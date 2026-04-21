from __future__ import annotations

from typing import Protocol

from app.types import ActionRequest, ActionResult, AppMatch


class NativeActionExecutor(Protocol):
    def execute(self, request: ActionRequest) -> ActionResult:
        """Execute a local machine action."""


class ClipboardController(Protocol):
    """Read and write system clipboard text.

    Named explicitly 'Clipboard' so it cannot be confused with
    ReplayBufferController (which saves desktop/audio clips).
    """

    def read_text(self) -> str:
        """Read text from the system clipboard."""

    def write_text(self, text: str) -> None:
        """Write text to the system clipboard."""


class ReplayBufferController(Protocol):
    """Control an external replay-buffer backend (e.g. OBS).

    Milestone 2 will wire in a real OBS WebSocket implementation.
    Until then the daemon holds a NoOpReplayBufferController.
    """

    def is_active(self) -> bool:
        """Return True if the replay buffer is currently recording."""

    def save_clip(self) -> ActionResult:
        """Flush the last N seconds to the configured clips folder.

        Returns a structured result so callers can verify the file was
        actually written and report the clip path in the spoken reply.
        """


class AppResolutionService(Protocol):
    """Resolve a free-text query to an AppMatch ready for execution.

    Extends AppDiscoveryIndex with a single-result resolve() that also
    handles bare URL strings that are not in the catalog.
    """

    def search(self, query: str) -> list[AppMatch]:
        """Return all catalog entries that match the query."""

    def resolve(self, query: str) -> AppMatch | None:
        """Return the best single match, or None if nothing fits.

        Implementations may fall back to treating the query as a raw URL
        when no catalog entry matches.
        """


class AppDiscoveryIndex(Protocol):
    def search(self, query: str) -> list[AppMatch]:
        """Search locally known applications."""
