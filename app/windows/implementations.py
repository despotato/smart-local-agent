from __future__ import annotations

import logging

from app.types import ActionResult
from app.windows.interfaces import UIElementInfo, WindowTarget, WindowsUIController

logger = logging.getLogger(__name__)


class StubWindowsUIController(WindowsUIController):
    def focus_window(self, target: WindowTarget) -> ActionResult:
        logger.info("focus_window requested for %r but not implemented", target)
        return ActionResult(success=False, message="Windows UI automation is not implemented yet.")

    def inspect_focused_window(self) -> list[UIElementInfo]:
        logger.debug("inspect_focused_window called")
        return []
