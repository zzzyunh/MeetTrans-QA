"""Exercise real capture barrier methods without opening hardware or loading a model."""
import ast
import logging
import queue
import threading
import time
from pathlib import Path
from unittest.mock import Mock
import numpy as np
from events import EventDispatcher,TranscriptEvent


def capture_class():
    tree = ast.parse(Path("main.py").read_text(encoding="utf-8"))
    cls = next(node for node in tree.body if isinstance(node,ast.ClassDef) and node.name=="LiveTranslateApp")
    names = {"begin_meeting","flush_for_meeting","_drain_interim_duplicates","_emit_transcript"}
    cls.body = [node for node in cls.body if isinstance(node,ast.FunctionDef) and node.name in names]
    for node in cls.body:
        node.returns = None
        for arg in node.args.args:
            arg.annotation = None
    module = ast.fix_missing_locations(ast.Module(body=[cls],type_ignores=[]))
    namespace = {"time":time,"queue":queue,"np":np,"TranscriptEvent":TranscriptEvent,"log":logging.getLogger("capture-test")}
    exec(compile(module,"main.py","exec"),namespace)
    return namespace["LiveTranslateApp"]


def test_coalescing_interim_work_preserves_vad_and_finish_order():
    app = capture_class()()
    app._asr_queue = queue.Queue()
    for kind in ("interim","interim","vad_flush","meeting_flush"):
        app._asr_queue.put((kind,None,"meeting"))
    app._drain_interim_duplicates()
    assert app._asr_queue.get()[0]=="vad_flush"
    assert app._asr_queue.get()[0]=="meeting_flush"


def test_start_and_finish_barriers_wait_for_recognition_and_persistence():
    app = capture_class()()
    app._vad_lock = threading.RLock()
    app._vad = Mock()
    app._vad.force_flush.return_value = np.ones(16000,dtype=np.float32)
    app._audio = Mock()
    app._audio.audio_queue = queue.Queue()
    app._audio.audio_queue.put("old audio")
    app._asr_queue = queue.Queue()
    app._running,app._asr_ready = True,True
    app._meeting_id = "old"
    app._dispatcher = EventDispatcher()
    seen = []
    app._dispatcher.subscribe(TranscriptEvent,seen.append)
    app.resume = Mock(side_effect=lambda:setattr(app,"_paused",False))
    app._process_segment = lambda audio:app._emit_transcript("最后一句", "zh", duration=1)
    begin_done,end_done = threading.Event(),threading.Event()
    app._asr_thread = Mock()
    app._asr_thread.is_alive.return_value = True
    app.begin_meeting("new",lambda error="":begin_done.set())
    assert app._paused and not begin_done.is_set()
    kind,callback = app._asr_queue.get()
    assert kind=="meeting_begin"
    callback()
    assert begin_done.is_set() and app._meeting_id=="new"
    assert app._audio.audio_queue.empty()
    app._asr_meeting_id = "new"
    app.flush_for_meeting(lambda error="":end_done.set())
    assert not end_done.is_set()
    kind,callback = app._asr_queue.get()
    assert kind=="meeting_flush"
    callback()
    assert end_done.is_set() and len(seen)==1 and seen[0].text=="最后一句"
    assert seen[0].meeting_id=="new"
    app._dispatcher.close()
