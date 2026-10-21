"""Real API -> real offscreen Qt window smoke, with synthetic question and evidence."""
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    if not os.environ.get("DEEPSEEK_API_KEY"):
        raise SystemExit("Set DEEPSEEK_API_KEY before testing")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    # Import torch before Qt to avoid native DLL conflicts.
    import torch  # noqa: F401
    from PyQt6.QtWidgets import QApplication
    from PyQt6.QtGui import QFontDatabase, QFont
    from config.settings import load_settings
    from events import EventDispatcher
    from llm.openai_compatible import OpenAICompatibleClient
    from runtime.copilot import CopilotRuntime
    from rag.models import RetrievedChunk

    class SourceRetriever:
        # The main API suite verifies actual E5 indexing separately. This test
        # isolates real Qt streaming with known numbered reference data.
        def retrieve(self, question, **kwargs):
            return [RetrievedChunk("fixture", "paper", "acceptance-paper.txt",
                "The ATC retrieval threshold is 0.73.", final_score=.9)]

    app = QApplication.instance() or QApplication([])
    if not QFontDatabase.families():
        font_id = QFontDatabase.addApplicationFont("C:/Windows/Fonts/msyh.ttc")
        families = QFontDatabase.applicationFontFamilies(font_id)
        if families:
            app.setFont(QFont(families[0], 10))
    directory = ROOT / ".tmp/deepseek-test"
    directory.mkdir(parents=True, exist_ok=True)
    settings = load_settings(ROOT / "config/nonexistent-test-settings.yaml")
    settings["storage"]["database"] = str(directory / "ui.db")
    settings["context"]["session"] = "Use only the supplied evidence. Answer in one short sentence."
    settings["answer"]["max_tokens"] = 128
    client = OpenAICompatibleClient(dict(settings["llm"], retries=0))
    dispatcher = EventDispatcher()
    runtime = CopilotRuntime(dispatcher, settings=settings, client=client,
                            settings_path=directory / "ui-settings.yaml")
    runtime.pipeline.retriever = SourceRetriever()
    window = runtime.window
    window.setWindowTitle("Realtime Context Copilot · DeepSeek 官方 API 实测")
    runtime.show()
    start, first_ms, ticks, chunks = time.perf_counter(), None, 0, [0]
    runtime.answer_update.connect(lambda event: chunks.__setitem__(0, chunks[0]+1) if event["kind"] == "chunk" else None)
    try:
        window.input.setText("What is the ATC retrieval threshold?")
        window._ask()
        deadline = time.monotonic() + 35
        while time.monotonic() < deadline:
            app.processEvents()
            ticks += 1
            if window.text.toPlainText() and first_ms is None:
                first_ms = (time.perf_counter()-start)*1000
            if "回答完成" in window.status.text():
                break
            if "Answer failed" in window.status.text():
                raise RuntimeError("Real API answer failed in UI")
            time.sleep(.005)
        text = window.text.toPlainText()
        assert "回答完成" in window.status.text() and "0.73" in text and "[1]" in text
        assert window.sources.count() == 1 and "acceptance-paper.txt" in window.sources.item(0).text()
        window.copy()
        assert app.clipboard().text() == text
        window.grab().save(str(ROOT / "docs/deepseek-ui.png"))
        result = {"test": "real_qt_deepseek_stream_copy_sources", "passed": True,
                  "duration_ms": round((time.perf_counter()-start)*1000, 1), "ttft_ms": round(first_ms, 1),
                  "ui_event_loop_ticks": ticks, "stream_updates": chunks[0], "output": text,
                  "source": window.sources.item(0).text(), "evidence": "Fixed test fixture; E5 tested separately",
                  "screenshot": "docs/deepseek-ui.png"}
        serialized = json.dumps(result, ensure_ascii=False, indent=2)
        if os.environ["DEEPSEEK_API_KEY"] in serialized:
            raise RuntimeError("Secret found in result")
        (ROOT / "docs/deepseek-ui-test.json").write_text(serialized, encoding="utf-8")
        print(serialized)
    finally:
        dispatcher.close()
        runtime.close()


if __name__ == "__main__":
    main()
