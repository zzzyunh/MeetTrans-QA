from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QWidget, QFormLayout, QLineEdit, QSpinBox, QCheckBox, QPushButton, QLabel
from config.settings import APIKeyConfigurationError, validate_api_key_env
from config.credentials import save_api_key


class SettingsPanel(QWidget):
    changed = pyqtSignal(dict)

    def __init__(self, settings):
        super().__init__()
        form = QFormLayout(self)
        llm = settings["llm"]
        self.base = QLineEdit(llm["base_url"])
        self.model = QLineEdit(llm["answer_model"])
        self.classifier_model = QLineEdit(llm["classifier_model"])
        self.key_env = QLineEdit(llm["api_key_env"])
        self.key_env.setPlaceholderText("DEEPSEEK_API_KEY（填写变量名）")
        self.api_key = QLineEdit()
        self.api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key.setPlaceholderText("输入后保存到本机；留空保留现有密钥")
        self.timeout = QSpinBox()
        self.timeout.setRange(1, 120)
        self.timeout.setValue(llm["timeout_seconds"])
        self.auto = QCheckBox("自动识别并回答问题")
        self.auto.setChecked(settings["answer"]["enabled"])
        self.fallback = QCheckBox("对模糊提问使用 LLM 分类")
        self.fallback.setChecked(settings["question_detection"]["llm_fallback_enabled"])
        self.rag = QCheckBox("使用知识库")
        self.rag.setChecked(settings["rag"]["enabled"])
        form.addRow("API Base URL", self.base)
        form.addRow("回答模型", self.model)
        form.addRow("分类模型", self.classifier_model)
        form.addRow("API 密钥环境变量名", self.key_env)
        form.addRow("API 密钥", self.api_key)
        form.addRow("超时 / 秒", self.timeout)
        form.addRow(self.auto)
        form.addRow(self.fallback)
        form.addRow(self.rag)
        note = QLabel("密钥保存到当前用户的 Windows 凭据管理器，双击启动仍可读取。环境变量优先。相同变量名的翻译、问答和纪要共用此密钥；留空不会清除已保存密钥。")
        note.setWordWrap(True)
        form.addRow(note)
        self.error = QLabel()
        self.error.setWordWrap(True)
        form.addRow(self.error)
        save = QPushButton("保存设置")
        save.clicked.connect(self._save)
        form.addRow(save)

    def _save(self):
        try:
            validate_api_key_env(self.key_env.text().strip())
            if self.api_key.text().strip():
                save_api_key(self.key_env.text().strip(),self.api_key.text())
        except APIKeyConfigurationError as exc:
            self.error.setText(str(exc))
            self.key_env.setFocus()
            return
        self.error.clear()
        self.api_key.clear()
        self.changed.emit({"llm": {"base_url": self.base.text().strip(),
            "answer_model": self.model.text().strip(), "classifier_model": self.classifier_model.text().strip(),
            "api_key_env": self.key_env.text().strip(), "timeout_seconds": self.timeout.value()},
            "answer": {"enabled": self.auto.isChecked()},
            "question_detection": {"llm_fallback_enabled": self.fallback.isChecked()},
            "rag": {"enabled": self.rag.isChecked()}})
