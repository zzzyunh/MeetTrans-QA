import threading
from events import EventDispatcher, TranscriptEvent


def test_isolation_and_once():
    dispatcher = EventDispatcher()
    received = []
    def broken(event):
        raise RuntimeError("expected")
    dispatcher.subscribe(TranscriptEvent, broken)
    dispatcher.subscribe(TranscriptEvent, received.append)
    event = TranscriptEvent.create("hello", 0, 1)
    dispatcher.publish(event)
    dispatcher.wait_idle()
    assert received == [event]
    dispatcher.close()


def test_backpressure_is_nonblocking():
    gate, started = threading.Event(), threading.Event()
    def slow(event):
        started.set()
        gate.wait(2)
    dispatcher = EventDispatcher(capacity=2)
    dispatcher.subscribe(TranscriptEvent, slow)
    event = TranscriptEvent.create("hello", 0, 1)
    dispatcher.publish(event)
    assert started.wait(1)
    for _ in range(1000):
        dispatcher.publish(event)
    assert dispatcher.metrics()[0]["pending"] <= 2
    assert dispatcher.metrics()[0]["dropped"] > 0
    gate.set()
    dispatcher.wait_idle()
    dispatcher.close()
