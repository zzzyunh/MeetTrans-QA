from concurrent.futures import ThreadPoolExecutor
import threading


class BoundedExecutor:
    """Bound pending translation work without blocking ASR."""
    def __init__(self, max_workers=8, max_pending=50):
        self._executor = ThreadPoolExecutor(max_workers=max_workers)
        self._slots = threading.BoundedSemaphore(max_workers + max_pending)

    def submit(self, fn, *args, **kwargs):
        if not self._slots.acquire(blocking=False):
            raise RuntimeError("translation backlog full")
        try:
            future = self._executor.submit(fn, *args, **kwargs)
        except Exception:
            self._slots.release()
            raise
        future.add_done_callback(lambda _: self._slots.release())
        return future

    def shutdown(self, wait=True):
        self._executor.shutdown(wait=wait, cancel_futures=True)
