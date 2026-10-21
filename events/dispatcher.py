import logging
import queue
import threading

log = logging.getLogger(__name__)


class _Subscription:
    def __init__(self, event_type, handler, capacity):
        self.event_type, self.handler = event_type, handler
        self.queue = queue.Queue(maxsize=capacity)
        self.stop = threading.Event()
        self.dropped = 0
        self.thread = threading.Thread(target=self._run, daemon=True,
                                       name=f"event-{handler.__name__}")
        self.thread.start()

    def _run(self):
        while not self.stop.is_set():
            try:
                event = self.queue.get(timeout=0.05)
            except queue.Empty:
                continue
            try:
                self.handler(event)
            except Exception:
                log.exception("subscriber_failed handler=%s", self.handler.__name__)
            finally:
                self.queue.task_done()

    def submit(self, event):
        try:
            self.queue.put_nowait(event)
        except queue.Full:
            try:
                self.queue.get_nowait()
                self.queue.task_done()
                self.dropped += 1
            except queue.Empty:
                pass
            try:
                self.queue.put_nowait(event)
            except queue.Full:
                self.dropped += 1


class EventDispatcher:
    """One bounded mailbox per subscriber; publishing never runs user code."""

    def __init__(self, capacity=100):
        if capacity < 1:
            raise ValueError("capacity must be positive")
        self.capacity = capacity
        self._subscriptions = []
        self._lock = threading.RLock()
        self._closed = False

    def subscribe(self, event_type, handler, *, capacity=None):
        with self._lock:
            if self._closed:
                raise RuntimeError("dispatcher closed")
            size = self.capacity if capacity is None else capacity
            if size < 1:
                raise ValueError("capacity must be positive")
            sub = _Subscription(event_type, handler, size)
            self._subscriptions.append(sub)
            return sub

    def publish(self, event):
        with self._lock:
            if self._closed:
                return
            for sub in self._subscriptions:
                if isinstance(event, sub.event_type):
                    sub.submit(event)

    def metrics(self):
        with self._lock:
            return [{"handler": s.handler.__name__, "pending": s.queue.qsize(),
                     "capacity": s.queue.maxsize, "dropped": s.dropped}
                    for s in self._subscriptions]

    def wait_idle(self):
        for sub in self._subscriptions:
            sub.queue.join()

    def close(self, timeout=2):
        with self._lock:
            self._closed = True
            for sub in self._subscriptions:
                sub.stop.set()
        for sub in self._subscriptions:
            sub.thread.join(timeout=timeout)
