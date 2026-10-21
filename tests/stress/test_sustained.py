import gc
import threading
import tracemalloc
import pytest
from config.settings import load_settings
from events import EventDispatcher, TranscriptEvent
from transcript import UtteranceAssembler, TranscriptHistory
from intelligence.answer_generator import AnswerGenerator
from intelligence.pipeline import IntelligencePipeline
from tests.fakes import FakeLLMClient


@pytest.mark.stress
@pytest.mark.parametrize("minutes", [30, 60, 120])
def test_accelerated_sustained_transcripts(minutes):
    """Advance logical audio time; this is not wall-clock audio endurance."""
    now = [0]
    assembler = UtteranceAssembler(clock=lambda: now[0])
    history = TranscriptHistory(max_turns=8)
    count = [0]
    def consume(event):
        for utterance in assembler.submit(event):
            history.add(utterance.text)
            count[0] += 1
    dispatcher = EventDispatcher(capacity=100)
    dispatcher.subscribe(TranscriptEvent, consume)
    tracemalloc.start()
    before = tracemalloc.get_traced_memory()[0]
    for second in range(minutes * 60):
        now[0] = second
        dispatcher.publish(TranscriptEvent.create("The experiment continues.", second, second + .5))
        if second % 50 == 0:
            dispatcher.wait_idle()
    dispatcher.wait_idle()
    assert count[0] == minutes * 60
    assert len(history.snapshot()) == 8
    assert dispatcher.metrics()[0]["pending"] == 0
    dispatcher.close()
    gc.collect()
    growth = tracemalloc.get_traced_memory()[0] - before
    tracemalloc.stop()
    assert growth < 3_000_000


def test_timeout_and_rapid_questions_bound_backlog():
    blocked, release, subtitle = threading.Event(), threading.Event(), threading.Event()
    class Timeout(FakeLLMClient):
        def stream_chat(self, *args, **kwargs):
            blocked.set()
            release.wait(2)
            raise TimeoutError("simulated API timeout")
            yield
    p = IntelligencePipeline(AnswerGenerator(Timeout()), load_settings())
    d = EventDispatcher()
    d.subscribe(TranscriptEvent, lambda e: subtitle.set())
    d.subscribe(TranscriptEvent, p.submit)
    p.ask("Why does ATC work?")
    assert blocked.wait(1)
    for i in range(1000):
        p.ask(f"Why does method {i} work?")
    d.publish(TranscriptEvent.create("Subtitles continue.", 0, .5))
    assert subtitle.wait(.5)
    assert p.metrics()["jobs"] <= 2
    p.stop()
    release.set()
    d.close()
    p.close()
