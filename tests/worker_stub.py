import os
import time


class Engine:
    def __init__(self, mode):
        self.mode = mode

    def transcribe(self, audio, word_timestamps=False):
        if self.mode == "crash":
            os._exit(7)
        if self.mode == "hang":
            time.sleep(10)
        return {"text": "What is the retrieval threshold?", "language": "en"}


def worker_entry(conn, config):
    import asr_worker
    asr_worker._load_engine = lambda cfg: Engine(cfg.get("mode"))
    asr_worker._cleanup_engine = lambda engine: None
    asr_worker.worker_main(conn, config)
