from __future__ import annotations

from system.kernel.event_bus import EventBus


def test_subscribe_emit_and_unsubscribe() -> None:
    bus = EventBus()
    received: list[int] = []

    def callback(value: int) -> None:
        received.append(value)

    bus.subscribe("on_tool_executed", callback)
    bus.emit("on_tool_executed", value=7)
    assert received == [7]

    bus.unsubscribe("on_tool_executed", callback)
    bus.emit("on_tool_executed", value=9)
    assert received == [7]


def test_emit_isolates_subscriber_exceptions() -> None:
    bus = EventBus()
    calls: list[str] = []

    def bad_callback(**_kwargs) -> None:
        calls.append("bad")
        raise RuntimeError("subscriber failed")

    def good_callback(**_kwargs) -> None:
        calls.append("good")

    bus.subscribe("custom_event", bad_callback)
    bus.subscribe("custom_event", good_callback)

    bus.emit("custom_event")

    assert calls == ["bad", "good"]
