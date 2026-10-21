import re
import time
import uuid
from events.models import Utterance


class UtteranceAssembler:
    def __init__(self, silence_gap_ms=900, max_chars=500, max_duration_ms=15000,
                 clock=time.monotonic):
        if min(silence_gap_ms, max_chars, max_duration_ms) <= 0:
            raise ValueError("assembler limits must be positive")
        self.gap = silence_gap_ms / 1000
        self.max_chars = max_chars
        self.max_duration = max_duration_ms / 1000
        self.clock = clock
        self.reset()

    def reset(self):
        self._events = []
        self._text = ""
        self._received_at = None

    def flush(self):
        if not self._events:
            return None
        first, last = self._events[0], self._events[-1]
        result = Utterance(str(uuid.uuid4()), self._text, first.language,
                           first.start_time, last.end_time,
                           [e.id for e in self._events], first.speaker, first.source)
        self.reset()
        return result

    def flush_due(self):
        if self._received_at is not None and self.clock() - self._received_at >= self.gap:
            return self.flush()
        return None

    def submit(self, event):
        output = []
        if not event.final or not event.text.strip():
            return output
        if self._events:
            last = self._events[-1]
            boundary = (event.start_time - last.end_time >= self.gap or
                        (event.source, event.speaker, event.language) !=
                        (last.source, last.speaker, last.language))
            if boundary:
                output.append(self.flush())
        text = event.text.strip()
        spacer = " " if self._text else ""
        if self._text and re.search(r"[\u3400-\u9fff]$", self._text) and re.match(r"[\u3400-\u9fff]", text):
            spacer = ""
        self._text += spacer + text
        self._events.append(event)
        self._received_at = self.clock()
        if (re.search(r'[.?!。？！][\"\'”’）)]*$', text) or
                len(self._text) >= self.max_chars or
                event.end_time - self._events[0].start_time >= self.max_duration):
            output.append(self.flush())
        return output
