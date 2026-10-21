"""Interactive offline demonstration; all transcript and LLM data are simulated."""
import sys
import json
import re
from pathlib import Path
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QFontDatabase, QFont
from config.settings import load_settings
from events import EventDispatcher, TranscriptEvent, SpeakerAssignment
from runtime.copilot import CopilotRuntime


class DemoLLMClient:
    model = "offline-demo"

    def stream_chat(self, messages, cancel=None, **kwargs):
        answer = ("This is an offline demonstration. Our retrieval threshold is 0.73. "
                  "Relevant documents and the recent conversation provide the background for a concise spoken answer.")
        for word in answer.split():
            if cancel and cancel.wait(.08):
                return
            yield word + " "

    def chat(self, messages, **kwargs):
        if "会议纪要助手" in messages[0]["content"]:
            refs = list(dict.fromkeys(re.findall(r"\[(T\d+)\]",messages[-1]["content"])))
            return json.dumps({"overview":"本次示例会议讨论了检索配置与验证安排。以下为模拟纪要。",
                "topics":["采用 0.73 作为本轮检索阈值","开展中英文检索验证"],
                "decisions":[{"text":"本轮使用阈值 0.73","evidence":refs[:1]}],
                "actions":[{"task":"完成中英文检索验证","owner":"说话人 2","due":None,"evidence":refs[1:2]}],
                "open_questions":["正式上线日期尚未确定"]},ensure_ascii=False)
        return '{"is_question":false,"confidence":0.5}'


class DemoEmbeddings:
    model_name = "offline-demo"
    dimension = 2
    def embed_documents(self, texts):
        return [[1., 0.] if "threshold" in text.lower() else [0., 1.] for text in texts]
    def embed_query(self, text):
        return self.embed_documents([text])[0]


def main():
    app = QApplication(sys.argv)
    # The offscreen Qt backend does not enumerate native Windows fonts.
    if not QFontDatabase.families():
        font = Path("C:/Windows/Fonts/msyh.ttc")
        if font.exists():
            font_id = QFontDatabase.addApplicationFont(str(font))
            families = QFontDatabase.applicationFontFamilies(font_id)
            if families:
                app.setFont(QFont(families[0], 10))
    dispatcher = EventDispatcher()
    settings = load_settings()
    settings["storage"]["database"] = "data/demo.db"
    runtime = CopilotRuntime(dispatcher, settings=settings, client=DemoLLMClient(), embeddings=DemoEmbeddings(),
                             settings_path=Path(__file__).parent / ".tmp/demo-settings.yaml")
    runtime.window.setWindowTitle("Realtime Context Copilot · OFFLINE DEMO / 模拟数据")
    runtime.show()
    runtime.window.status.setText("离线演示 · 音频识别和模型回答均为模拟数据")
    if "--meeting" in sys.argv:
        runtime._meeting_command("start","离线演示 · 项目例会")
        runtime.window.tabs.setCurrentWidget(runtime.window.meeting_panel)
        lines = ["本轮检索阈值确定为 0.73。","我负责完成中英文检索验证，截止日期还没定。","上线日期留到下次讨论。"]
        def publish_line(index):
            event = TranscriptEvent.create(lines[index],index,index+1,language="zh")
            dispatcher.publish(event)
            dispatcher.publish(SpeakerAssignment(event.id,f"speaker_{1 if index!=1 else 2}",.9,"assigned"))
        for index in range(len(lines)):
            QTimer.singleShot(500+index*400,lambda i=index:publish_line(i))
        QTimer.singleShot(1800,lambda:runtime._meeting_command("live",""))
        QTimer.singleShot(2600,lambda:runtime._meeting_command("finish",""))
        def demo_notice():
            runtime.meeting.status = "离线演示 · 转写、说话人与纪要均为模拟数据"
            runtime._meeting_dirty.set()
        QTimer.singleShot(3500,demo_notice)
    else:
        QTimer.singleShot(700, lambda: dispatcher.publish(
            TranscriptEvent.create("What is the retrieval threshold?", 0, 1, language="en")))
    def shutdown():
        dispatcher.close()
        runtime.close()
    app.aboutToQuit.connect(shutdown)
    if "--screenshot" in sys.argv:
        output = Path(__file__).parent / ("docs/meeting-demo.png" if "--meeting" in sys.argv else "docs/demo.png")
        output.parent.mkdir(exist_ok=True)
        def capture():
            runtime.window.grab().save(str(output))
            app.quit()
        QTimer.singleShot(4500, capture)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
