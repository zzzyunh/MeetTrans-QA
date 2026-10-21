import numpy as np
import pytest
import asr_client
from tests.worker_stub import worker_entry


def client(monkeypatch, mode="normal"):
    monkeypatch.setattr(asr_client, "worker_main", worker_entry)
    result = asr_client.ASRClient({"engine_type": "test", "mode": mode},
        ready_timeout=10, request_timeout=.5, shutdown_timeout=.2)
    result.start()
    result.wait_ready()
    return result


def test_worker_crash_then_restart_without_orphan(monkeypatch):
    broken = client(monkeypatch, "crash")
    process = broken._process
    with pytest.raises(asr_client.ASRWorkerExited):
        broken.transcribe(np.zeros(512, dtype=np.float32))
    broken.shutdown()
    assert not process.is_alive()
    restarted = client(monkeypatch)
    process = restarted._process
    assert restarted.transcribe(np.zeros(512, dtype=np.float32))["language"] == "en"
    restarted.shutdown()
    assert not process.is_alive()


def test_worker_timeout_terminates_process(monkeypatch):
    hung = client(monkeypatch, "hang")
    process = hung._process
    with pytest.raises(asr_client.ASRWorkerTimeout):
        hung.transcribe(np.zeros(512, dtype=np.float32))
    hung.shutdown()
    assert not process.is_alive()
