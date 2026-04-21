from __future__ import annotations

import logging

from app.perception.interfaces import VisionController
from app.types import VisionObservation

logger = logging.getLogger(__name__)


class NullVisionController(VisionController):
    def describe_visible_state(self) -> VisionObservation:
        logger.debug("NullVisionController.describe_visible_state called")
        return VisionObservation(
            summary="Vision controller is connected, but screenshot parsing is intentionally not implemented."
        )
