import threading
from runtime.worker import BackgroundWorker


def test_slow_knowledge_operation_does_not_block_shutdown():
    began, release = threading.Event(), threading.Event()
    def slow():
        began.set()
        release.wait(2)
    worker = BackgroundWorker()
    worker.submit(slow)
    assert began.wait(1)
    worker.shutdown()
    assert worker._stop.is_set()
    assert worker._thread.daemon
    release.set()
    worker._thread.join(1)
    assert not worker._thread.is_alive()
