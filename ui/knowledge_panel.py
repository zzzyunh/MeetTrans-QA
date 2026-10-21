from PyQt6.QtCore import pyqtSignal, Qt
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem, QPushButton, QFileDialog, QLabel


class KnowledgePanel(QWidget):
    command = pyqtSignal(str, str)

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        self.status = QLabel("添加背景资料，回答会显示相关来源。")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.documents = QListWidget()
        layout.addWidget(self.documents)
        buttons = QHBoxLayout()
        self.buttons = []
        for label, action in [("添加文档", self._add), ("移除", self._remove),
                              ("重新索引", self._reindex), ("刷新", lambda: self.command.emit("list", ""))]:
            button = QPushButton(label)
            button.clicked.connect(action)
            buttons.addWidget(button)
            self.buttons.append(button)
        layout.addLayout(buttons)

    def _add(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "添加知识库文档", "", "Documents (*.pdf *.docx *.txt *.md)")
        for path in paths:
            self.command.emit("index", path)

    def _remove(self):
        item = self.documents.currentItem()
        if item:
            self.command.emit("remove", item.data(Qt.ItemDataRole.UserRole)["id"])

    def _reindex(self):
        item = self.documents.currentItem()
        if item:
            self.command.emit("index", item.data(Qt.ItemDataRole.UserRole)["path"])

    def render(self, event):
        self.status.setText(event.get("status", ""))
        if "documents" in event:
            self.documents.clear()
            for document in event["documents"]:
                item = QListWidgetItem(f"{document['name']} · {document['chunks']} chunks · 已索引")
                item.setData(Qt.ItemDataRole.UserRole, document)
                self.documents.addItem(item)
