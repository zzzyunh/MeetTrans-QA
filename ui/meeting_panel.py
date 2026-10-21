import time
from PyQt6.QtCore import pyqtSignal, Qt, QSignalBlocker
from PyQt6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QLineEdit,
    QComboBox,QCheckBox,QTabWidget,QTextBrowser,QListWidget,QFileDialog,QInputDialog,QApplication)


class MeetingPanel(QWidget):
    command = pyqtSignal(str,str)
    view_changed = pyqtSignal()

    def __init__(self, settings):
        super().__init__()
        self.view_id = None
        self._current_id = None
        self._names = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16,16,16,16)
        layout.setSpacing(10)
        self.title = QLineEdit()
        self.title.setPlaceholderText("会议名称（可选）")
        layout.addWidget(self.title)
        controls = QHBoxLayout()
        self.start_button = QPushButton("开始会议")
        self.start_button.setProperty("role","primary")
        self.pause_button = QPushButton("暂停")
        self.finish_button = QPushButton("结束并总结")
        for button,action in ((self.start_button,"start"),(self.pause_button,"pause"),(self.finish_button,"finish")):
            button.clicked.connect(lambda checked=False,a=action:self.command.emit(a,self.title.text() if a=="start" else ""))
            controls.addWidget(button)
        layout.addLayout(controls)
        self.diarization = QCheckBox("区分不同说话人（本地模型，首次使用需下载）")
        self.diarization.setChecked(settings.get("diarization",{}).get("enabled",True))
        self.diarization.toggled.connect(lambda enabled:self.command.emit("speakers",str(int(enabled))))
        layout.addWidget(self.diarization)
        self.status = QLabel("开始会议后自动保存转写；实时纪要约每 30 秒更新。")
        self.status.setWordWrap(True)
        self.status.setProperty("role","muted")
        layout.addWidget(self.status)
        history = QHBoxLayout()
        history.addWidget(QLabel("会议记录"))
        self.history = QComboBox()
        self.history.setMinimumContentsLength(14)
        self.history.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.history.currentIndexChanged.connect(self._select)
        history.addWidget(self.history,1)
        layout.addLayout(history)
        speaker_row = QHBoxLayout()
        self.speakers = QComboBox()
        self.speakers.setMinimumContentsLength(8)
        speaker_row.addWidget(self.speakers,1)
        rename = QPushButton("命名说话人")
        rename.clicked.connect(self._rename)
        speaker_row.addWidget(rename)
        layout.addLayout(speaker_row)
        self.tabs = QTabWidget()
        self.transcripts = QListWidget()
        self.live = QTextBrowser()
        self.live.setReadOnly(True)
        self.live.setOpenLinks(False)
        self.live.setPlaceholderText("会议进行时，自动归纳讨论要点、已确认决策、行动项和待确认问题。")
        self.final = QTextBrowser()
        self.final.setReadOnly(True)
        self.final.setOpenLinks(False)
        self.final.setPlaceholderText("结束会议后，基于完整转写生成总结。API 不可用时，转写仍会保存。")
        self.tabs.addTab(self.transcripts,"实时转写")
        self.tabs.addTab(self.live,"实时纪要")
        self.tabs.addTab(self.final,"结束总结")
        layout.addWidget(self.tabs,1)
        buttons = QHBoxLayout()
        self.refresh_button = QPushButton("更新实时纪要")
        self.refresh_button.clicked.connect(lambda:self.command.emit("live",""))
        self.retry_button = QPushButton("重新总结")
        self.retry_button.clicked.connect(lambda:self.command.emit("retry",self.view_id or ""))
        for button in (self.refresh_button,self.retry_button):
            buttons.addWidget(button)
        copy = QPushButton("复制")
        copy.clicked.connect(self.copy)
        buttons.addWidget(copy)
        export = QPushButton("导出")
        export.clicked.connect(self._export)
        buttons.addWidget(export)
        layout.addLayout(buttons)
        note = QLabel("说话人编号仅在本场会议内有效；多人混说或声音过短会标记待确认。界面显示最近 300 条，导出包含完整记录。")
        note.setProperty("role","muted")
        note.setWordWrap(True)
        layout.addWidget(note)
        self.pause_button.setEnabled(False)
        self.finish_button.setEnabled(False)

    def _select(self):
        self.view_id = self.history.currentData()
        self.view_changed.emit()

    def _rename(self):
        speaker = self.speakers.currentData()
        if not speaker or not self.view_id:
            return
        name,ok = QInputDialog.getText(self,"命名说话人","名称",text=self._names.get(speaker,""))
        if ok and name.strip():
            self.command.emit("rename",speaker+"\n"+name.strip())

    def _export(self):
        if not self.view_id:
            return
        path,_ = QFileDialog.getSaveFileName(self,"导出会议纪要","会议纪要.md","Markdown (*.md);;JSON (*.json)")
        if path:
            self.command.emit("export",path)

    def copy(self):
        widget = self.tabs.currentWidget()
        if widget is self.transcripts:
            text = "\n".join(self.transcripts.item(i).text() for i in range(self.transcripts.count()))
        else:
            text = widget.property("minutes_markdown") or widget.toPlainText()
        QApplication.clipboard().setText(text)

    def render(self, snapshot):
        current_id = snapshot["current_id"]
        if current_id!=self._current_id:
            self.view_id = current_id
            self._current_id = current_id
        blocker = QSignalBlocker(self.history)
        self.history.clear()
        labels = {"recording":"进行中","paused":"已暂停","pausing":"暂停收尾","finishing":"总结中",
                  "completed":"已结束","interrupted":"未正常结束"}
        for meeting in snapshot["meetings"]:
            self.history.addItem(meeting["title"]+" · "+labels.get(meeting["state"],meeting["state"]),meeting["id"])
        if self.view_id is None and self.history.count():
            self.view_id = self.history.itemData(0)
        index = self.history.findData(self.view_id)
        self.history.setCurrentIndex(index)
        del blocker
        meeting = snapshot["meeting"]
        active = next((m for m in snapshot["meetings"] if m["id"]==current_id),None)
        state = active["state"] if active else "idle"
        self.start_button.setEnabled(state not in ("recording","paused","pausing","finishing"))
        self.diarization.setEnabled(self.start_button.isEnabled())
        self.pause_button.setEnabled(state in ("recording","paused"))
        self.pause_button.setText("继续" if state=="paused" else "暂停")
        self.finish_button.setEnabled(state in ("recording","paused"))
        self.refresh_button.setEnabled(state in ("recording","paused") and self.view_id==current_id)
        self.retry_button.setEnabled(bool(meeting and meeting["state"] in ("completed","interrupted")))
        self.status.setText(snapshot["status"]+f" · 已保存 {snapshot['count']} 条"+
                            ("\n"+snapshot["speaker_warning"] if snapshot["speaker_warning"] else ""))
        if meeting and meeting["summary_error"] and meeting["summary_error"] not in snapshot["status"]:
            self.status.setText(self.status.text()+"\n"+meeting["summary_error"])
        self._names = snapshot["speakers"]
        previous_speaker = self.speakers.currentData()
        self.speakers.clear()
        for speaker,name in self._names.items():
            self.speakers.addItem(name,speaker)
        index = self.speakers.findData(previous_speaker)
        if index>=0:
            self.speakers.setCurrentIndex(index)
        scroll = self.transcripts.verticalScrollBar()
        at_bottom = scroll.value()>=scroll.maximum()-2
        old_scroll = scroll.value()
        self.transcripts.clear()
        for row in snapshot["rows"]:
            stamp = time.strftime("%H:%M:%S",time.localtime(row["created_at"]))
            speaker = self._names.get(row["speaker"],"多人/不确定" if row["speaker_status"]=="mixed" else "说话人待确认")
            self.transcripts.addItem(f"[T{row['seq']}] {stamp} {speaker}：{row['text']}")
            self.transcripts.item(self.transcripts.count()-1).setData(Qt.ItemDataRole.UserRole,row["event_id"])
        scroll.setValue(scroll.maximum() if at_bottom else old_scroll)
        for editor,key in ((self.live,"live_summary"),(self.final,"final_summary")):
            text = meeting[key] if meeting else ""
            if text!=editor.property("minutes_markdown"):
                editor.setProperty("minutes_markdown",text)
                editor.setMarkdown(text)
