from __future__ import annotations

import logging

from app.browser.interfaces import BrowserController
from app.types import BrowserCommand

logger = logging.getLogger(__name__)


class NoOpBrowserController(BrowserController):
    def dispatch(self, command: BrowserCommand) -> None:
        logger.info("Browser command ignored until implementation exists: %s", command.command)
