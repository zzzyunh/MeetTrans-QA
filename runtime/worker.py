import logging
import queue
import threading

log = logging.getLogger(__name__)


class BackgroundWorker:
    """Serial bounded daemon worker for potentially slow document downloads."""
    def __init__(self, capacity=10):
        self._queue = queue.Queue(maxsize=capacity)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True, name="knowledge")
        self._thread.start()

    def submit(self, fn, *args):
        if self._stop.is_set():
            raise RuntimeError("worker closed")
        try:
            self._queue.put_nowait((fn, args))
        except queue.Full as exc:
            raise RuntimeError("worker backlog full") from exc

    def _run(self):
        while not self._stop.is_set():
            try:
                fn, args = self._queue.get(timeout=.05)
            except queue.Empty:
                continue
            try:
                if not self._stop.is_set():
                    fn(*args)
            except Exception:
                log.exception("background_task_failed")
            finally:
                self._queue.task_done()

    def shutdown(self):
        self._stop.set()
        self._thread.join(timeout=.1)
