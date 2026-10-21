import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import time
import numpy as np
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication
from config.settings import load_settings
from events import EventDispatcher,TranscriptEvent,TranscriptAudio
from runtime.copilot import CopilotRuntime
from tests.fakes import FakeLLMClient
from tests.integration.test_rag import Embeddings
from tests.unit.test_meetings import MinutesClient


def spin(app,condition,timeout=5):
    deadline = time.monotonic()+timeout
    while not condition() and time.monotonic()<deadline:
        app.processEvents()
        time.sleep(.01)
    assert condition()


def test_meeting_ui_live_final_speakers_export_history(tmp_path):
    class SpeakerBackend:
        def embed(self,audio):
            return [1.,0.] if float(audio[0])>0 else [0.,1.]
    app = QApplication.instance() or QApplication([])
    settings = load_settings()
    settings["storage"]["database"] = str(tmp_path/"app.db")
    settings["answer"]["enabled"] = False
    settings["meeting"]["live_interval_seconds"] = 1000
    dispatcher = EventDispatcher()
    runtime = CopilotRuntime(dispatcher,settings=settings,client=FakeLLMClient(),embeddings=Embeddings(),
        minutes_client=MinutesClient(),speaker_backend=SpeakerBackend(),settings_path=tmp_path/"settings.yaml")
    runtime.show()
    panel = runtime.window.meeting_panel
    runtime.window.tabs.setCurrentWidget(panel)
    panel.title.setText("项目例会")
    QTest.mouseClick(panel.start_button,Qt.MouseButton.LeftButton)
    meeting_id = runtime.meeting.current_id
    assert meeting_id
    event = TranscriptEvent.create("确定采用阈值 0.73。",0,1)
    dispatcher.publish(event)
    dispatcher.publish(TranscriptAudio(event.id,np.ones(24000,dtype=np.float32)))
    event2 = TranscriptEvent.create("我来验证结果。",1,2)
    dispatcher.publish(event2)
    dispatcher.publish(TranscriptAudio(event2.id,-np.ones(24000,dtype=np.float32)))
    spin(app,lambda:panel.transcripts.count()==2 and "说话人 2" in panel.transcripts.item(1).text())
    runtime.meeting.rename(meeting_id,"speaker_1","张三")
    spin(app,lambda:"张三" in panel.transcripts.item(0).text())
    QTest.mouseClick(panel.refresh_button,Qt.MouseButton.LeftButton)
    spin(app,lambda:"0.73" in panel.live.toPlainText())
    QTest.mouseClick(panel.pause_button,Qt.MouseButton.LeftButton)
    spin(app,lambda:runtime.meeting.repository.get(meeting_id)["state"]=="paused")
    dispatcher.publish(TranscriptEvent.create("暂停时不记录。",2,3))
    dispatcher.wait_idle()
    assert runtime.meeting.repository.counts(meeting_id)[0]==2
    QTest.mouseClick(panel.pause_button,Qt.MouseButton.LeftButton)
    spin(app,lambda:runtime.meeting.repository.get(meeting_id)["state"]=="recording")
    QTest.mouseClick(panel.finish_button,Qt.MouseButton.LeftButton)
    spin(app,lambda:bool(panel.final.toPlainText()))
    panel.tabs.setCurrentWidget(panel.final)
    panel.copy()
    assert "## 已确认决策" in app.clipboard().text()
    output = tmp_path/"minutes.md"
    panel.command.emit("export",str(output))
    assert "我来验证结果" in output.read_text(encoding="utf-8")
    QTest.mouseClick(panel.start_button,Qt.MouseButton.LeftButton)
    assert runtime.meeting.current_id!=meeting_id
    panel.history.setCurrentIndex(panel.history.findData(meeting_id))
    spin(app,lambda:panel.transcripts.count()==2)
    assert panel.final.toPlainText()
    dispatcher.close()
    runtime.close()
