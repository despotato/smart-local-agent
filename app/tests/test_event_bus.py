from __future__ import annotations

from app.event_bus import EventBus
from app.types import Event


def test_event_bus_calls_subscriber() -> None:
    bus = EventBus()
    seen: list[str] = []

    bus.subscribe("assistant.started", lambda event: seen.append(event.name))
    bus.publish(Event(name="assistant.started"))

    assert seen == ["assistant.started"]
