from events import TranscriptEvent
from transcript import UtteranceAssembler


def event(text, start=0, end=0.1, **kw):
    return TranscriptEvent.create(text, start, end, **kw)


def test_fragmented_question():
    a = UtteranceAssembler()
    events = [event("Could you explain"), event("why ATC works better", .2, .3),
              event("than the baseline?", .4, .5)]
    assert a.submit(events[0]) == a.submit(events[1]) == []
    result = a.submit(events[2])[0]
    assert result.text == "Could you explain why ATC works better than the baseline?"
    assert result.source_event_ids == [e.id for e in events]
    assert (result.start_time, result.end_time) == (0, .5)


def test_silence_without_next_event():
    now = [0]
    a = UtteranceAssembler(clock=lambda: now[0])
    a.submit(event("explain this"))
    now[0] = 1
    assert a.flush_due().text == "explain this"
    assert a.flush_due() is None


def test_gap_limits_chinese_reset_partial():
    a = UtteranceAssembler(max_chars=10)
    assert not a.submit(event("partial", final=False))
    assert not a.submit(event(""))
    a.submit(event("这是"))
    assert a.submit(event("什么？", .2, .3))[0].text == "这是什么？"
    a.submit(event("one"))
    assert a.submit(event("two", 2, 3))[0].text == "one"
    a.reset()
    assert a.flush() is None
    assert a.submit(event("0123456789"))[0].text == "0123456789"
    a = UtteranceAssembler(max_duration_ms=100)
    assert a.submit(event("long", 0, 1))[0].text == "long"
