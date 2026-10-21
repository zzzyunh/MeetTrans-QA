import threading
from config.settings import load_settings
from events import EventDispatcher, TranscriptEvent
from intelligence.pipeline import IntelligencePipeline
from intelligence.answer_generator import AnswerGenerator
from tests.fakes import FakeLLMClient


def test_detect_context_stream():
    updates, done = [], threading.Event()
    def notify(event):
        updates.append(event)
        if event["kind"] == "done":
            done.set()
    client = FakeLLMClient()
    settings = load_settings()
    settings["context"]["persona"] = "Author of ATC paper"
    pipeline = IntelligencePipeline(AnswerGenerator(client), settings, notify)
    pipeline.submit(TranscriptEvent.create("Why does ATC work?", 0, 1))
    assert done.wait(2)
    assert [e["kind"] for e in updates] == ["start", "sources", "chunk", "chunk", "done"]
    assert "Author of ATC paper" in client.requests[0][1]["content"]
    pipeline.close()


def test_failure_does_not_block_subtitles():
    failed, subtitle = threading.Event(), threading.Event()
    pipeline = IntelligencePipeline(AnswerGenerator(FakeLLMClient(failure=TimeoutError())),
        load_settings(), lambda e: failed.set() if e["kind"] == "error" else None)
    dispatcher = EventDispatcher()
    dispatcher.subscribe(TranscriptEvent, pipeline.submit)
    dispatcher.subscribe(TranscriptEvent, lambda e: subtitle.set())
    dispatcher.publish(TranscriptEvent.create("Why does ATC work?", 0, 1))
    assert subtitle.wait(.5)
    assert failed.wait(2)
    dispatcher.close()
    pipeline.close()


def test_latest_question_cancels_active_stream():
    began, release, done = threading.Event(), threading.Event(), threading.Event()
    class Slow(FakeLLMClient):
        def stream_chat(self, messages, **kw):
            if not began.is_set():
                began.set()
                release.wait(2)
                yield "stale"
            else:
                yield "latest"
    updates = []
    def notify(e):
        updates.append(e)
        if e["kind"] == "done":
            done.set()
    p = IntelligencePipeline(AnswerGenerator(Slow()), load_settings(), notify)
    p.ask("First question?")
    assert began.wait(1)
    p.ask("Latest question?")
    release.set()
    assert done.wait(2)
    assert [e["text"] for e in updates if e["kind"] == "chunk"] == ["latest"]
    assert p.metrics()["jobs"] <= 2
    p.close()


def test_silence_triggers_question():
    done = threading.Event()
    settings = load_settings()
    settings["utterance"]["silence_gap_ms"] = 50
    p = IntelligencePipeline(AnswerGenerator(FakeLLMClient()), settings,
        lambda e: done.set() if e["kind"] == "done" else None)
    p.submit(TranscriptEvent.create("Please explain the method", 0, .1))
    assert done.wait(2)
    p.close()
