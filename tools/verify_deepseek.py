"""Small real-API acceptance suite. Secrets are read only from the environment.

Calls DeepSeek official endpoints with synthetic test context and documents.
Writes sanitized JSON/Markdown reports, never request headers or credentials.
"""
import concurrent.futures
from datetime import datetime
import json
import os
from pathlib import Path
import sys
import threading
import time
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    if not os.environ.get("DEEPSEEK_API_KEY"):
        raise SystemExit("Set DEEPSEEK_API_KEY in this process before running the test")
    # Torch must precede Qt if the optional UI test is enabled later.
    from model_manager import apply_cache_env
    apply_cache_env()
    from config.settings import load_settings
    from events import EventDispatcher, TranscriptEvent
    from intelligence.answer_generator import AnswerGenerator
    from intelligence.context_builder import ContextBuilder
    from intelligence.pipeline import IntelligencePipeline
    from intelligence.question_classifier import LLMQuestionClassifier
    from intelligence.question_detector import QuestionDetector
    from llm.openai_compatible import OpenAICompatibleClient
    from rag.embeddings import SentenceTransformerEmbeddings
    from rag.retriever import Retriever
    from storage.database import Database
    from translator import Translator
    import httpx

    directory = ROOT / ".tmp/deepseek-test"
    directory.mkdir(parents=True, exist_ok=True)
    records = []
    settings = load_settings(ROOT / "config/nonexistent-test-settings.yaml")
    config = dict(settings["llm"], base_url="https://api.deepseek.com/v1",
                  retries=0, timeout_seconds=30, thinking_style="deepseek")

    class MeasuredClient(OpenAICompatibleClient):
        def stream_chat(self, messages, **kwargs):
            kwargs["stream_options"] = {"include_usage": True}
            yield from super().stream_chat(messages, **kwargs)

    def record(name, operation):
        start = time.perf_counter()
        try:
            details = operation() or {}
            item = {"test": name, "passed": True, "duration_ms": round((time.perf_counter()-start)*1000, 1), **details}
        except Exception as exc:
            item = {"test": name, "passed": False, "duration_ms": round((time.perf_counter()-start)*1000, 1),
                    "error_type": type(exc).__name__}
            if isinstance(exc, httpx.HTTPStatusError):
                item["http_status"] = exc.response.status_code
                try:
                    error = exc.response.json().get("error", {})
                    item["api_error_code"] = error.get("code")
                    item["api_error_type"] = error.get("type")
                except (ValueError, AttributeError):
                    pass
            elif isinstance(exc, AssertionError):
                # Test assertions contain synthetic expected values only.
                item["assertion"] = str(exc)
        records.append(item)
        print(json.dumps(item, ensure_ascii=False), flush=True)
        return item

    def models():
        with httpx.Client(timeout=20) as http:
            response = http.get("https://api.deepseek.com/models", headers={
                "Authorization": "Bearer " + os.environ["DEEPSEEK_API_KEY"]})
            response.raise_for_status()
        ids = [item["id"] for item in response.json()["data"]]
        assert "deepseek-flash" in ids
        return {"http_status": response.status_code, "models": ids}
    record("official_auth_and_models", models)
    config["answer_model"] = config["classifier_model"] = "deepseek-flash"
    settings["llm"] = config
    settings["context"]["persona"] = "You are the author of the ATC method. Use only the supplied test facts."
    settings["context"]["session"] = "Technical Q&A. Answer in one short sentence."

    def legacy_model():
        client = OpenAICompatibleClient(dict(config, answer_model="deepseek-chat"))
        reply = client.chat([{"role": "user", "content": "Reply with exactly OK"}], max_tokens=16)
        assert reply.strip() == "OK"
        return {"response": reply, "resolved_model": client.last_response_model, "usage": client.last_usage}
    legacy = record("legacy_deepseek_chat_compatibility", legacy_model)
    legacy["informational"] = True

    def translate(text, expected_number=None):
        translator = Translator(api_base=config["base_url"], api_key=os.environ["DEEPSEEK_API_KEY"],
            model="deepseek-flash", target_language="zh", max_tokens=96, timeout=30,
            streaming=True, thinking_style="deepseek")
        pieces, first, start = [], None, time.perf_counter()
        try:
            for partial in translator.translate_iter(text, "en"):
                if first is None:
                    first = (time.perf_counter()-start)*1000
                pieces.append(partial)
            result = pieces[-1] if pieces else ""
            assert any("\u3400" <= c <= "\u9fff" for c in result), "Expected Chinese translation"
            if expected_number:
                assert expected_number in result, "Translation must preserve the threshold"
            return {"output": result, "ttft_ms": round(first or 0, 1), "updates": len(pieces),
                    "usage": {"prompt_tokens": translator.last_usage[0], "completion_tokens": translator.last_usage[1]}}
        finally:
            translator._client.close()
    record("streaming_translation", lambda: translate("The retrieval threshold is 0.73.", "0.73"))

    classification_client = OpenAICompatibleClient(config)
    classifier = LLMQuestionClassifier(classification_client)
    detector = QuestionDetector(classifier=classifier)
    for index, (text, expected) in enumerate([
        ("I'm curious about why the retrieval step is needed.", True),
        ("我想了解这个方法为什么更准确。", True),
        ("I'm curious about the results, but please do not answer now.", False),
        ("我想了解更多，但现在不需要你回答。", False)], 1):
        def classify(text=text, expected=expected):
            result = detector.detect(text)
            assert result.is_question == expected, f"Expected is_question={expected}"
            assert result.detector == "llm", "Ambiguous question should reach the real classifier"
            return {"input": text, "is_question": result.is_question, "confidence": result.confidence,
                    "usage": classification_client.last_usage}
        record(f"real_question_classifier_{index}", classify)

    database = Database(directory / "knowledge.db")
    retriever = Retriever(database, SentenceTransformerEmbeddings(cache_folder=str(ROOT / "models/embeddings")), settings["rag"])
    document = directory / "acceptance-paper.txt"
    document.write_text("The ATC retrieval threshold is 0.73. We filter irrelevant evidence before generation. "
                        "The validation dataset contains 128 samples.", encoding="utf-8")
    record("index_real_multilingual_knowledge", lambda: {"document_id": retriever.index(document)})
    builder = ContextBuilder()

    def answer(question, language):
        evidence = retriever.retrieve(question)
        assert evidence, "Relevant evidence was not retrieved"
        request = builder.build(question, persona_context=settings["context"]["persona"],
            session_context=settings["context"]["session"], retrieved_chunks=evidence,
            response_language=language, target_length="one sentence")
        client, chunks = MeasuredClient(config), []
        start, first = time.perf_counter(), [None]
        def on_chunk(token):
            if first[0] is None:
                first[0] = (time.perf_counter()-start)*1000
            chunks.append(token)
        result = AnswerGenerator(client, max_tokens=128).generate(request, on_chunk, threading.Event())
        assert result and "0.73" in result.answer, "Answer must use the supplied threshold"
        assert "[1]" in result.answer, "Answer must cite the supplied evidence"
        if language == "zh":
            assert any("\u3400" <= c <= "\u9fff" for c in result.answer)
        return {"output": result.answer, "ttft_ms": round(first[0], 1), "updates": len(chunks),
                "source": result.sources[0].document_name, "usage": client.last_usage,
                "resolved_model": client.last_response_model}
    record("english_rag_streaming_answer", lambda: answer("What is the ATC retrieval threshold?", "en"))
    record("chinese_rag_streaming_answer", lambda: answer("ATC的检索阈值是多少？", "zh"))

    def parallel():
        start, updates, completed = time.perf_counter(), [], threading.Event()
        subtitle_delays = []
        client = MeasuredClient(config)
        def notify(event):
            updates.append({"kind": event["kind"], "at_ms": round((time.perf_counter()-start)*1000, 1),
                            "text": event.get("text", "")})
            if event["kind"] in ("done", "error"):
                completed.set()
        pipeline = IntelligencePipeline(AnswerGenerator(client, max_tokens=128), settings, notify, retriever)
        dispatcher = EventDispatcher()
        dispatcher.subscribe(TranscriptEvent, pipeline.submit)
        def subtitle(event):
            subtitle_delays.append((time.perf_counter() - event.created_at) * 1000)
        dispatcher.subscribe(TranscriptEvent, subtitle)
        question = TranscriptEvent.create("What is the ATC retrieval threshold?", 0, .1)
        # This test uses perf_counter consistently for callback latency.
        question.created_at = time.perf_counter()
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                translated = executor.submit(translate, "We evaluate on 128 samples.")
                dispatcher.publish(question)
                for i in range(10):
                    time.sleep(.02)
                    event = TranscriptEvent.create("The experiment continues.", .2 + i, .3 + i)
                    event.created_at = time.perf_counter()
                    dispatcher.publish(event)
                assert completed.wait(40), "Answer pipeline timed out"
                translation_result = translated.result(timeout=40)
            dispatcher.wait_idle()
            answers = "".join(item["text"] for item in updates if item["kind"] == "chunk")
            assert "0.73" in answers and not any(e["kind"] == "error" for e in updates)
            assert len(subtitle_delays) == 11
            assert max(subtitle_delays) < 500, "Subtitle callbacks blocked on answer API"
            return {"answer": answers, "translation": translation_result["output"],
                    "subtitle_callbacks": len(subtitle_delays), "max_subtitle_latency_ms": round(max(subtitle_delays), 2),
                    "answer_ttft_ms": next(e["at_ms"] for e in updates if e["kind"] == "chunk"),
                    "answer_usage": client.last_usage, "translation_usage": translation_result["usage"]}
        finally:
            dispatcher.close()
            pipeline.close()
    record("parallel_translation_answer_and_subtitles", parallel)

    def cancellation():
        cancel = threading.Event()
        request = builder.build("What is the ATC retrieval threshold?", retrieved_chunks=retriever.retrieve("ATC retrieval threshold"))
        chunks = []
        def on_chunk(token):
            chunks.append(token)
            cancel.set()
        result = AnswerGenerator(MeasuredClient(config), 128).generate(request, on_chunk, cancel)
        assert result is None and len(chunks) == 1, "Stop must ignore all subsequent chunks"
        return {"delivered_chunks": len(chunks), "result_discarded": result is None}
    record("real_stream_cancellation", cancellation)
    database.close()

    report = {"date": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(), "base_url": config["base_url"],
              "model": "deepseek-flash", "thinking": "disabled", "tests": records,
              "passed": all(r["passed"] for r in records if not r.get("informational")),
              "limitations": ["Transcript events are synthetic; no real ASR used.",
                              "No 30-minute or 2-hour endurance test.", "API calls may be billed by the provider."]}
    # Refuse to write if any serialized data unexpectedly contains the secret.
    serialized = json.dumps(report, ensure_ascii=False, indent=2)
    if os.environ["DEEPSEEK_API_KEY"] in serialized:
        raise RuntimeError("Secret detected in report; refusing to write")
    (ROOT / "docs/deepseek-test.json").write_text(serialized, encoding="utf-8")
    rows = ["# DeepSeek 官方 API 实测", "", f"模型：deepseek-flash；显式关闭思考。时间：{report['date']}",
            "", "| 测试 | 结果 | 耗时 ms |", "|---|---|---|"]
    for r in records:
        outcome = "通过" if r["passed"] else "失败"
        if r.get("informational"):
            outcome += "（旧模型兼容性信息）"
        rows.append(f"| {r['test']} | {outcome} | {r['duration_ms']} |")
    rows += ["", "详细输出、首字延迟、Token用量见 deepseek-test.json。",
             "测试仅使用人工构造的会议内容和资料，未上传私人文档。密钥未落盘。",
             "这不替代真实ASR或两小时音频运行验收。"]
    (ROOT / "docs/deepseek-test.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print("REPORT: docs/deepseek-test.md", flush=True)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
