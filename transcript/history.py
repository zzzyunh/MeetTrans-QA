from collections import deque
import threading


class TranscriptHistory:
    def __init__(self, max_turns=8, max_chars_per_turn=2000):
        if max_turns < 1:
            raise ValueError("max_turns must be positive")
        self._turns = deque(maxlen=max_turns)
        self._lock = threading.Lock()
        self.max_chars = max_chars_per_turn

    def add(self, text, role="speaker"):
        with self._lock:
            self._turns.append(f"{role}: {text[:self.max_chars]}")

    def snapshot(self):
        with self._lock:
            return list(self._turns)

    def reset(self):
        with self._lock:
            self._turns.clear()
