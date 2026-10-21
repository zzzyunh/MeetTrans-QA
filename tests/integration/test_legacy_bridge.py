import ast
from pathlib import Path
from datetime import datetime
import time
import logging
from unittest.mock import Mock
import numpy as np
from events import EventDispatcher, TranscriptEvent


def legacy_class():
    # Test the real bridge methods without importing GPU/audio DLLs or loading models.
    tree = ast.parse(Path("main.py").read_text(encoding="utf-8"))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "LiveTranslateApp")
    methods = {"_process_segment", "_process_segment_text", "_emit_transcript", "_handle_transcript"}
    cls.body = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in methods]
    for fn in cls.body:
        fn.returns = None
        for arg in fn.args.args:
            arg.annotation = None
    module = ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[]))
    namespace = {"datetime": datetime, "time": time, "log": logging.getLogger("bridge-test"),
                 "TranscriptEvent": TranscriptEvent}
    exec(compile(module, "main.py", "exec"), namespace)
    return namespace["LiveTranslateApp"]


def test_full_and_incremental_asr_publish_once():
    app = legacy_class()()
    app._panel = None
    app._asr_count = app._msg_id = 0
    app._overlay, app._transcript, app._tl_executor = Mock(), Mock(), Mock()
    app._subwin = None
    app._target_language = "zh"
    app._translate_async = Mock()
    app._run_asr = lambda *a: ({"text": "Why does ATC work?", "language": "en"}, 25)
    app._dispatcher = EventDispatcher()
    events = []
    app._dispatcher.subscribe(TranscriptEvent, app._handle_transcript)
    app._dispatcher.subscribe(TranscriptEvent, events.append)
    app._process_segment(np.zeros(16000))
    app._process_segment_text("Explain the baseline.", "en", 20)
    app._dispatcher.wait_idle()
    assert len(events) == 2 and len({e.id for e in events}) == 2
    assert app._overlay.add_message.call_count == 2
    assert app._transcript.write_original.call_count == 2
    assert app._tl_executor.submit.call_count == 2
    app._tl_executor.submit.side_effect = RuntimeError("overload")
    app._process_segment_text("What is the threshold?", "en")
    app._dispatcher.wait_idle()
    assert app._transcript.finalize_no_translation.call_count == 1
    app._dispatcher.close()
