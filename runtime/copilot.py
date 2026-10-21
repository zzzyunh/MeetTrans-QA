from pathlib import Path
import copy
import logging
import threading
from PyQt6.QtCore import QObject, pyqtSignal, QTimer
from config.settings import load_settings, save_settings, ROOT
from events import TranscriptEvent, SpeakerAssignment
from meeting.service import MeetingService
from meeting.speakers import SpeakerAnnotator
from meeting.summary import MinutesGenerator
from intelligence.answer_generator import AnswerGenerator
from intelligence.pipeline import IntelligencePipeline
from intelligence.question_classifier import LLMQuestionClassifier
from intelligence.question_detector import QuestionDetector
from llm.openai_compatible import OpenAICompatibleClient
from rag.embeddings import SentenceTransformerEmbeddings
from rag.retriever import Retriever
from storage.database import Database
from transcript.repository import TranscriptRepository
from ui.answer_overlay import AnswerOverlay
from .worker import BackgroundWorker
from .observability import attach_session_log

log = logging.getLogger(__name__)


class CopilotRuntime(QObject):
    answer_update = pyqtSignal(dict)
    knowledge_update = pyqtSignal(dict)
    capture_finished = pyqtSignal(str,str,str)
    credentials_changed = pyqtSignal()

    def __init__(self, dispatcher, *, settings=None, client=None, embeddings=None,
                 settings_path=None, minutes_client=None, speaker_backend=None):
        super().__init__()
        self._closed = False
        self._close_event = threading.Event()
        self.dispatcher = dispatcher
        self.settings_path = settings_path
        self.settings = settings or load_settings(settings_path)
        db_path = Path(self.settings["storage"]["database"])
        self.database = Database(db_path if db_path.is_absolute() else ROOT / db_path)
        self.repository = TranscriptRepository(self.database, self.settings)
        self._log_handler = attach_session_log(self.repository.session_id)
        self.retriever = Retriever(self.database, embeddings or SentenceTransformerEmbeddings(
            self.settings["embedding"]["model"], str(ROOT / "models/embeddings"),
            device=self.settings["embedding"].get("device", "auto")), self.settings["rag"])
        self.window = AnswerOverlay(self.settings)
        self.answer_update.connect(self.window.render)
        self.knowledge_update.connect(self.window.knowledge_panel.render)
        self.pipeline = IntelligencePipeline(AnswerGenerator(client or OpenAICompatibleClient(self.settings["llm"]),
            self.settings["answer"]["max_tokens"]), self.settings, self.answer_update.emit,
            self.retriever, self.repository, detector=self._detector(self.settings))
        dispatcher.subscribe(TranscriptEvent, self.pipeline.submit, capacity=20)
        dispatcher.subscribe((TranscriptEvent,SpeakerAssignment), self.repository.submit, capacity=100)
        self.capture_handler = None
        self._meeting_dirty = threading.Event()
        self.speaker_annotator = SpeakerAnnotator(dispatcher,self.settings["diarization"],speaker_backend)
        self.meeting = MeetingService(self.database,MinutesGenerator(
            minutes_client or client or OpenAICompatibleClient(self.settings["llm"]),
            self.settings["meeting"]["summary_input_bytes"],self.settings["meeting"]["summary_max_tokens"]),
            self.settings["meeting"],self._meeting_dirty.set,self.speaker_annotator)
        self.meeting.subscription = dispatcher.subscribe((TranscriptEvent,SpeakerAssignment),self.meeting.handle,capacity=1000)
        self.window.meeting_panel.command.connect(self._meeting_command)
        self.window.meeting_panel.view_changed.connect(self._meeting_dirty.set)
        self.capture_finished.connect(self._capture_finished)
        self._meeting_timer = QTimer(self)
        self._meeting_timer.setInterval(300)
        self._meeting_timer.timeout.connect(self._refresh_meeting)
        self._meeting_timer.start()
        self._meeting_dirty.set()
        self._knowledge_executor = BackgroundWorker(capacity=10)
        self.window.ask_requested.connect(self.pipeline.ask)
        self.window.stop_requested.connect(self.pipeline.stop)
        self.window.regenerate_requested.connect(self.pipeline.regenerate)
        self.window.context_panel.changed.connect(self.update_settings)
        self.window.settings_panel.changed.connect(self.update_settings)
        self.window.knowledge_panel.command.connect(self.knowledge_command)
        self._metrics_timer = QTimer(self)
        self._metrics_timer.timeout.connect(self._log_metrics)
        self._metrics_timer.start(30000)
        self.knowledge_command("list", "")

    def show(self):
        self.window.show()
        self.window.raise_()

    def _refresh_meeting(self):
        if self._closed or not self._meeting_dirty.is_set():
            return
        self._meeting_dirty.clear()
        panel = self.window.meeting_panel
        before = panel.view_id
        panel.render(self.meeting.snapshot(panel.view_id))
        if before!=panel.view_id:
            self._meeting_dirty.set()

    def _capture(self, action, meeting_id):
        def done(error=""):
            self.capture_finished.emit(meeting_id,action,error)
        if self.capture_handler:
            self.capture_handler(action,meeting_id,done)
        else:
            done()

    def _capture_finished(self, meeting_id, action, error):
        if self._closed:
            return
        if error:
            self.meeting.abort_capture(meeting_id,error)
        elif action in ("pause","finish"):
            self.meeting.capture_stopped(meeting_id,action=="finish")

    def _meeting_command(self, command, argument):
        if self._closed:
            return
        try:
            panel = self.window.meeting_panel
            if command=="start":
                panel.view_id = self.meeting.start(argument)
                self._capture("start",panel.view_id)
            elif command=="pause":
                current = self.meeting.repository.get(self.meeting.current_id)
                if current and current["state"]=="paused":
                    self.meeting.resume()
                    self._capture("resume",self.meeting.current_id)
                else:
                    meeting_id = self.meeting.begin_capture_stop(False)
                    if meeting_id:
                        self._capture("pause",meeting_id)
            elif command=="finish":
                meeting_id = self.meeting.begin_capture_stop(True)
                if meeting_id:
                    self._capture("finish",meeting_id)
                    panel.tabs.setCurrentWidget(panel.final)
            elif command=="live":
                self.meeting.request_live()
                panel.tabs.setCurrentWidget(panel.live)
            elif command=="retry":
                self.meeting.retry_final(argument)
                panel.tabs.setCurrentWidget(panel.final)
            elif command=="rename" and panel.view_id:
                speaker,name = argument.split("\n",1)
                self.meeting.rename(panel.view_id,speaker,name)
            elif command=="export" and panel.view_id:
                self.meeting.repository.export(panel.view_id,argument)
                self.meeting.status = "会议记录已导出"
            elif command=="speakers":
                self.settings["diarization"]["enabled"] = argument=="1"
                self.speaker_annotator.settings["enabled"] = argument=="1"
                save_settings(self.settings,self.settings_path)
            self._meeting_dirty.set()
            self._refresh_meeting()
        except Exception as exc:
            log.exception("meeting_command_failed")
            self.window.meeting_panel.status.setText(f"操作失败：{exc}")

    @staticmethod
    def _detector(settings):
        question = settings["question_detection"]
        classifier = None
        if question["llm_fallback_enabled"]:
            config = dict(settings["llm"], retries=0)
            config["timeout_seconds"] = min(config["timeout_seconds"], 8)
            classifier = LLMQuestionClassifier(OpenAICompatibleClient(config, config["classifier_model"]))
        return QuestionDetector(question["rule_accept_threshold"], question["rule_reject_threshold"], classifier)

    def _log_metrics(self):
        import psutil
        memory_mb = psutil.Process().memory_info().rss / 1024 / 1024
        log.info("rss_mb=%.1f pipeline_queues=%s subscriber_queues=%s", memory_mb,
                 self.pipeline.metrics(), self.dispatcher.metrics())

    def update_settings(self, changes):
        settings = copy.deepcopy(self.settings)
        for key, values in changes.items():
            settings[key].update(values)
        try:
            save_settings(settings, self.settings_path)
            self.pipeline.stop()
            self.settings = settings
            self.pipeline.settings = settings
            self.pipeline.detector = self._detector(settings)
            if "llm" in changes:
                self.pipeline.generator = AnswerGenerator(OpenAICompatibleClient(settings["llm"]),
                                                            settings["answer"]["max_tokens"])
                self.meeting.generator = MinutesGenerator(OpenAICompatibleClient(settings["llm"]),
                    settings["meeting"]["summary_input_bytes"],settings["meeting"]["summary_max_tokens"])
                self.credentials_changed.emit()
            self.window.status.setText("设置已保存")
        except Exception as exc:
            self.window.status.setText(f"保存失败：{type(exc).__name__}")

    def knowledge_command(self, command, argument):
        if self._closed:
            return
        self.window.knowledge_panel.status.setText("正在处理文档…首次索引可能需要下载嵌入模型。")
        try:
            self._knowledge_executor.submit(self._knowledge_work, command, argument)
        except RuntimeError:
            self.window.knowledge_panel.status.setText("文档任务队列已满，请稍后重试。")

    def _knowledge_work(self, command, argument):
        try:
            if command == "index":
                self.retriever.index(argument, cancel=self._close_event)
            elif command == "remove":
                self.retriever.remove(argument)
            if not self._closed:
                self.knowledge_update.emit({"status": "知识库已更新", "documents": self.retriever.documents()})
        except Exception as exc:
            log.error("knowledge_operation_failed type=%s", type(exc).__name__)
            if not self._closed:
                self.knowledge_update.emit({"status": f"文档处理失败：{exc}"})

    def close(self):
        if self._closed:
            return
        self._closed = True
        self._close_event.set()
        self._metrics_timer.stop()
        self._meeting_timer.stop()
        self.meeting.close()
        self.speaker_annotator.stop()
        self.pipeline.close()
        self._knowledge_executor.shutdown()
        self.repository.close()
        self.database.close()
        logging.getLogger().removeHandler(self._log_handler)
        self._log_handler.close()
        self.window.hide()
