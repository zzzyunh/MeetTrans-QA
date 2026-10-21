from PyQt6.QtCore import pyqtSignal, Qt
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPlainTextEdit,
                            QPushButton, QLineEdit, QListWidget, QTabWidget, QApplication)
from .context_panel import ContextPanel
from .knowledge_panel import KnowledgePanel
from .settings_dialog import SettingsPanel
from .theme import LIGHT_THEME
from .meeting_panel import MeetingPanel


class AnswerOverlay(QWidget):
    ask_requested = pyqtSignal(str)
    regenerate_requested = pyqtSignal()
    stop_requested = pyqtSignal()
    clear_requested = pyqtSignal()

    def __init__(self, settings):
        super().__init__()
        self._active_id = None
        self._answer = ""
        self.setWindowTitle("Realtime Context Copilot")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.resize(700, 820)
        self.setMinimumSize(430, 450)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(12)
        title = QLabel("会议助手")
        title.setProperty("role", "heading")
        layout.addWidget(title)
        subtitle = QLabel("实时翻译 · 上下文问答 · 资料检索")
        subtitle.setProperty("role", "muted")
        layout.addWidget(subtitle)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        answer_tab = QWidget()
        answer_layout = QVBoxLayout(answer_tab)
        answer_layout.setContentsMargins(18, 18, 18, 18)
        answer_layout.setSpacing(12)
        self.status = QLabel("就绪 · 等待问题，或手动输入")
        self.status.setWordWrap(True)
        self.status.setProperty("role", "muted")
        answer_layout.addWidget(self.status)
        ask_row = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText("输入问题，或从悬浮字幕选择“主动提问”…")
        self.input.setMaxLength(1500)
        self.input.returnPressed.connect(self._ask)
        ask_row.addWidget(self.input)
        ask_button = QPushButton("提问")
        ask_button.setProperty("role", "primary")
        ask_button.clicked.connect(self._ask)
        ask_row.addWidget(ask_button)
        answer_layout.addLayout(ask_row)
        self.question = QLabel("当前问题")
        self.question.setWordWrap(True)
        self.question.setTextFormat(Qt.TextFormat.PlainText)
        self.question.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        answer_layout.addWidget(self.question)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setPlaceholderText("建议回答将在这里流式显示。")
        answer_layout.addWidget(self.text, 1)
        answer_layout.addWidget(QLabel("参考资料"))
        self.sources = QListWidget()
        self.sources.setMaximumHeight(100)
        answer_layout.addWidget(self.sources)
        row = QHBoxLayout()
        for label, callback in [("复制", self.copy), ("重新生成", self.regenerate_requested.emit),
                                ("停止", self._stop), ("清空", self.clear)]:
            button = QPushButton(label)
            button.clicked.connect(callback)
            row.addWidget(button)
        answer_layout.addLayout(row)
        self.context_panel = ContextPanel(settings)
        self.knowledge_panel = KnowledgePanel()
        self.settings_panel = SettingsPanel(settings)
        self.meeting_panel = MeetingPanel(settings)
        self.tabs.addTab(answer_tab, "建议回答")
        self.tabs.addTab(self.meeting_panel, "会议纪要")
        self.tabs.addTab(self.context_panel, "上下文")
        self.tabs.addTab(self.knowledge_panel, "知识库")
        self.tabs.addTab(self.settings_panel, "设置")
        self.setStyleSheet(LIGHT_THEME)

    def prepare_question(self, text):
        """Let the user edit a subtitle before submitting it as a question."""
        self.tabs.setCurrentIndex(0)
        self.input.setText(text)
        self.show()
        self.raise_()
        self.activateWindow()
        self.input.setFocus()
        self.input.selectAll()
        self.status.setText("已填入字幕原文 · 可编辑后点击提问")

    def _ask(self):
        text = self.input.text().strip()
        if text:
            self.ask_requested.emit(text)

    def copy(self):
        QApplication.clipboard().setText(self.text.toPlainText())

    def _stop(self):
        self._active_id = None
        self.stop_requested.emit()
        self.status.setText("已停止")

    def clear(self):
        self._stop()
        self._answer = ""
        self.text.clear()
        self.sources.clear()
        self.question.setText("当前问题")
        self.clear_requested.emit()

    def render(self, event):
        kind = event["kind"]
        if kind == "start":
            self._active_id = event["id"]
            self._answer = ""
            self.question.setText(event["question"])
            self.text.clear()
            self.sources.clear()
            self.status.setText("正在生成建议回答…")
            return
        if kind == "stopped":
            self._active_id = None
            self.status.setText("已停止")
            return
        if event.get("id") != self._active_id:
            return
        if kind == "chunk":
            self._answer += event["text"]
            self.text.setPlainText(self._answer)
            self.text.verticalScrollBar().setValue(self.text.verticalScrollBar().maximum())
        elif kind == "sources":
            self.sources.clear()
            for index, source in enumerate(event["sources"], 1):
                suffix = f" · p.{source.page}" if source.page else ""
                suffix += f" · §{source.section}" if source.section else ""
                self.sources.addItem(f"[{index}] {source.document_name}{suffix}")
            if not event["sources"]:
                self.sources.addItem("无相关知识库资料 · 使用预设与近期上下文")
        elif kind == "done":
            self.status.setText(f"回答完成 · {event['result'].latency_ms / 1000:.1f}s")
        elif kind in ("error", "warning"):
            self.status.setText(event["text"])

    def closeEvent(self, event):
        self.hide()
        event.ignore()
