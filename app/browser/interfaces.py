from __future__ import annotations

from typing import Protocol

from app.types import BrowserCommand


class BrowserController(Protocol):
    def dispatch(self, command: BrowserCommand) -> None:
        """Execute a browser-related command."""
