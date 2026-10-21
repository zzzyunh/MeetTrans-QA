from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QWidget, QFormLayout, QPlainTextEdit, QComboBox, QPushButton


class ContextPanel(QWidget):
    changed = pyqtSignal(dict)

    def __init__(self, settings):
        super().__init__()
        form = QFormLayout(self)
        self.persona = QPlainTextEdit(settings["context"]["persona"])
        self.persona.setPlaceholderText("你的身份、背景和回答风格")
        self.session = QPlainTextEdit(settings["context"]["session"])
        self.session.setPlaceholderText("本次会议主题、听众和已知信息")
        self.language = QComboBox()
        self.language.addItems(["en", "zh", "ja", "ko", "fr", "de", "es"])
        self.language.setEditable(True)
        self.language.setCurrentText(settings["answer"]["language"])
        self.length = QComboBox()
        self.length.addItems(["concise", "30–60 seconds", "detailed", "bullet points"])
        self.length.setCurrentText(settings["answer"]["target_length"])
        form.addRow("Persona / 身份背景", self.persona)
        form.addRow("Session / 本次会话", self.session)
        form.addRow("回答语言", self.language)
        form.addRow("回答长度", self.length)
        save = QPushButton("保存上下文")
        save.clicked.connect(self._save)
        form.addRow(save)

    def _save(self):
        self.changed.emit({"context": {"persona": self.persona.toPlainText(),
                                       "session": self.session.toPlainText()},
                           "answer": {"language": self.language.currentText(),
                                      "target_length": self.length.currentText()}})
