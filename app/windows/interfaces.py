from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from app.types import ActionResult, UIElement


@dataclass(slots=True)
class WindowTarget:
    """Enough information to locate a window on Windows unambiguously.

    All fields are optional so callers can supply whatever they have.
    The real implementation (pywinauto / UIA) will try them in priority
    order: pid > title_exact > title_contains.
    """

    title_exact: str | None = None
    title_contains: str | None = None
    process_name: str | None = None   # e.g. "chrome.exe"
    pid: int | None = None            # most reliable when available


@dataclass(slots=True)
class UIElementInfo:
    """Richer element descriptor matching what pywinauto / UIA actually exposes.

    The existing UIElement in types.py is too thin for reliable automation;
    this extended version carries the fields that matter for targeting.
    Keeping UIElement in types.py as a lightweight public type and using
    UIElementInfo only inside the windows layer avoids a wide blast radius.
    """

    role: str
    name: str
    automation_id: str = ""        # AutomationId — most stable across sessions
    control_type: str = ""         # UIA ControlType name e.g. "Button"
    bounding_rect: tuple[int, int, int, int] | None = None  # (left, top, right, bottom)
    metadata: dict = field(default_factory=dict)


class WindowsUIController(Protocol):
    def focus_window(self, target: WindowTarget) -> ActionResult:
        """Bring the described window to the foreground."""

    def inspect_focused_window(self) -> list[UIElementInfo]:
        """Return a lightweight UI tree snapshot for the active window."""
