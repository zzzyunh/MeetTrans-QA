"""Official DeepSeek test with synthetic meeting data; no secrets in reports."""
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def main():
    import httpx
    from config.settings import load_settings,load_legacy_config,translation_api_key
    from storage.database import Database
    from events import TranscriptEvent
    from meeting.repository import MeetingRepository
    from meeting.summary import MinutesGenerator
    from llm.openai_compatible import OpenAICompatibleClient
    from translator import Translator
    settings = load_settings()
    from config.credentials import validate_api_key_env, resolve_api_key
    from urllib.parse import urlsplit
    config = dict(settings["llm"],retries=0)
    if urlsplit(config["base_url"]).hostname != "api.deepseek.com" or urlsplit(config["base_url"]).scheme != "https":
        raise SystemExit("This test requires the configured official HTTPS DeepSeek endpoint")
    env_name = validate_api_key_env(config["api_key_env"])
    key = resolve_api_key(env_name)
    if not key:
        raise SystemExit("DEEPSEEK_API_KEY is missing")
    results = []
    def record(name,operation):
        start = time.monotonic()
        try:
            details = operation() or {}
            result = {"test":name,"passed":True,"elapsed_ms":round((time.monotonic()-start)*1000,1),**details}
        except Exception as exc:
            result = {"test":name,"passed":False,"error_type":type(exc).__name__}
            if isinstance(exc,httpx.HTTPStatusError):
                result["http_status"] = exc.response.status_code
        results.append(result)
        print(json.dumps(result,ensure_ascii=True),flush=True)

    def auth():
        response = httpx.get("https://api.deepseek.com/models",headers={"Authorization":"Bearer "+key},timeout=20)
        response.raise_for_status()
        return {"http_status":response.status_code,"models":[m["id"] for m in response.json()["data"]]}
    record("official_auth",auth)
    if results[-1]["passed"]:
        def translation():
            defaults = load_legacy_config(ROOT/"config.yaml")["translation"]
            saved = ROOT/"user_settings.json"
            user = json.loads(saved.read_text(encoding="utf-8")) if saved.exists() else {}
            models = user.get("models",[])
            model = models[user.get("active_model",0)] if models else {"api_base":defaults["api_base"],"api_key":"local"}
            resolved = translation_api_key(model,defaults)
            # This test only sends the credential to the official provider.
            client = Translator(api_base="https://api.deepseek.com/v1",api_key=resolved,
                model=config["answer_model"],target_language="zh",streaming=True,thinking_style="auto")
            output = ""
            for partial in client.translate_iter("The retrieval threshold is 0.73.","en"):
                output = partial
            assert "0.73" in output
            return {"translation":output,"saved_model_uses_current_key":resolved==key}
        record("translation_saved_model",translation)
        directory = ROOT/".tmp/minutes-api"
        directory.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=directory) as temporary:
            db = Database(Path(temporary)/"test.db")
            try:
                repo = MeetingRepository(db)
                meeting_id = repo.create("合成会议 API 验证")
                repo.append(meeting_id,TranscriptEvent.create("确认本轮检索阈值采用 0.73。",0,1,speaker="speaker_1"))
                repo.append(meeting_id,TranscriptEvent.create("我负责验证中英文检索，截止时间暂未确定。",1,2,speaker="speaker_2"))
                generator = MinutesGenerator(OpenAICompatibleClient(config))
                def live_summary():
                    notes,last = generator.generate(repo,meeting_id)
                    assert "0.73" in notes and last==2
                    return {"summary":notes,"source_records":last}
                record("live_meeting_minutes",live_summary)
                repo.append(meeting_id,TranscriptEvent.create("补充确认：说话人二在周五前完成测试，并保留阈值 0.73。",2,3,speaker="speaker_1"))
                def final_summary():
                    notes,last = generator.generate(repo,meeting_id)
                    assert "0.73" in notes and "周五" in notes and last==3
                    return {"summary":notes,"source_records":last}
                record("final_full_meeting_minutes",final_summary)
            finally:
                db.close()
    report = {"provider":"DeepSeek official","synthetic_data_only":True,
              "passed":all(item["passed"] for item in results),"results":results}
    (ROOT/"docs/deepseek-minutes-test.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    if not report["passed"]:
        raise SystemExit(1)


if __name__=="__main__":
    main()
