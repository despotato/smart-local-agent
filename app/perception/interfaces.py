from __future__ import annotations

from typing import Protocol

from app.types import VisionObservation


class VisionController(Protocol):
    def describe_visible_state(self) -> VisionObservation:
        """Return a high-level local observation without screenshot parsing."""
