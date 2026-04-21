from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Callable
from typing import DefaultDict

from app.types import Event

logger = logging.getLogger(__name__)

EventHandler = Callable[[Event], None]


class EventBus:
    def __init__(self) -> None:
        self._subscribers: DefaultDict[str, list[EventHandler]] = defaultdict(list)

    def subscribe(self, event_name: str, handler: EventHandler) -> None:
        self._subscribers[event_name].append(handler)

    def publish(self, event: Event) -> None:
        """Deliver event to all subscribers.

        Each handler is wrapped in a try/except so that one misbehaving
        subscriber cannot prevent the remaining subscribers from receiving
        the event and cannot crash the daemon's main loop.
        """
        for handler in list(self._subscribers.get(event.name, [])):
            try:
                handler(event)
            except Exception:
                logger.exception(
                    "EventBus handler %r raised an unhandled exception for event %r",
                    getattr(handler, "__qualname__", repr(handler)),
                    event.name,
                )
