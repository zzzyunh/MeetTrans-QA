import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import time
from PyQt6.QtWidgets import QApplication
from config.settings import load_settings
from events import EventDispatcher
from runtime.copilot import CopilotRuntime
from tests.fakes import FakeLLMClient
from tests.integration.test_rag import Embeddings


def spin(app, condition, timeout=3):
    deadline = time.monotonic() + timeout
    while not condition() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(.005)
    assert condition()


def test_window_stream_copy_regenerate_stop_clear_and_knowledge(tmp_path):
    app = QApplication.instance() or QApplication([])
    settings = load_settings()
    settings["storage"]["database"] = str(tmp_path / "app.db")
    dispatcher = EventDispatcher()
    runtime = CopilotRuntime(dispatcher, settings=settings, client=FakeLLMClient(),
                            embeddings=Embeddings(), settings_path=tmp_path / "settings.yaml")
    window = runtime.window
    runtime.show()
    window.input.setText("What is the retrieval threshold?")
    window._ask()
    spin(app, lambda: "0.73" in window.text.toPlainText())
    window.copy()
    assert "0.73" in app.clipboard().text()
    window.regenerate_requested.emit()
    spin(app, lambda: "回答完成" in window.status.text())
    old_id = window._active_id
    window._stop()
    window.render({"kind": "chunk", "id": old_id, "text": "stale"})
    assert "stale" not in window.text.toPlainText()
    window.clear()
    assert window.text.toPlainText() == ""
    document = tmp_path / "paper.txt"
    document.write_text("The retrieval threshold is 0.73.", encoding="utf-8")
    runtime.knowledge_command("index", str(document))
    spin(app, lambda: window.knowledge_panel.documents.count() == 1)
    window.input.setText("What is the retrieval threshold?")
    window._ask()
    spin(app, lambda: "paper.txt" in window.sources.item(0).text() if window.sources.count() else False)
    window.context_panel.persona.setPlainText("Test author")
    window.context_panel._save()
    assert runtime.pipeline.settings["context"]["persona"] == "Test author"
    assert (tmp_path / "settings.yaml").exists()
    dispatcher.close()
    runtime.close()
