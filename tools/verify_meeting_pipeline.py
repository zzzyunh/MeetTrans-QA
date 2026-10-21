"""Real local ASR + CAM++ with public audio; minutes use a clearly marked offline fixture."""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


class OfflineMinutes:
    def chat(self,messages,**kwargs):
        return json.dumps({"overview":"离线接口验证：真实转写已送入纪要上下文，本段并非真实模型总结。",
                           "topics":[],"decisions":[],"actions":[],"open_questions":[]},ensure_ascii=False)


def main():
    import numpy as np
    import soundfile as sf
    from model_manager import apply_cache_env
    apply_cache_env()
    from config.settings import load_settings
    from asr_client import ASRClient
    from events import EventDispatcher,TranscriptEvent,TranscriptAudio,SpeakerAssignment
    from meeting.speakers import CampPlusEmbeddings,SpeakerAnnotator
    from meeting.summary import MinutesGenerator
    from meeting.service import MeetingService
    from storage.database import Database
    settings = load_settings()
    directory = ROOT/".tmp/meeting-pipeline"
    directory.mkdir(parents=True,exist_ok=True)
    db = Database(directory/"test.db")
    dispatcher = EventDispatcher()
    backend = CampPlusEmbeddings()
    speaker = SpeakerAnnotator(dispatcher,settings["diarization"],backend)
    service = MeetingService(db,MinutesGenerator(OfflineMinutes()),settings["meeting"],speakers=speaker)
    service.subscription = dispatcher.subscribe((TranscriptEvent,SpeakerAssignment),service.handle)
    worker = ASRClient({"engine_type":"funasr","funasr_model":"sensevoice-small",
                        "device":"cuda","hub":"ms","language":"zh","pad_seconds":.5})
    try:
        backend.embed(np.random.default_rng(0).normal(0,.02,32000).astype("float32"))
        model_dir = Path(backend.model.kwargs["model_path"])
        worker.start()
        worker.wait_ready()
        meeting_id = service.start("公开样本端到端验证")
        for name in ("speaker1_a_cn_16k.wav","speaker1_b_cn_16k.wav","speaker2_a_cn_16k.wav"):
            audio,rate = sf.read(next(model_dir.rglob(name)),dtype="float32")
            assert rate==16000
            if audio.ndim>1:
                audio = audio.mean(axis=1)
            result = worker.transcribe(audio)
            assert result and result["text"].strip()
            now = time.monotonic()
            event = TranscriptEvent.create(result["text"],now-len(audio)/rate,now,
                language=result["language"],meeting_id=meeting_id)
            dispatcher.publish(event)
            dispatcher.publish(TranscriptAudio(event.id,audio,meeting_id=meeting_id))
        dispatcher.wait_idle()
        service.begin_capture_stop(True)
        service.capture_stopped(meeting_id,True)
        deadline = time.monotonic()+20
        while service.repository.get(meeting_id)["state"]!="completed" and time.monotonic()<deadline:
            time.sleep(.02)
        meeting = service.repository.get(meeting_id)
        rows = service.repository.rows(meeting_id)
        assert len(rows)==3 and meeting["final_summary"]
        assert rows[0]["speaker"]==rows[1]["speaker"] and rows[0]["speaker"]
        assert rows[2]["speaker"] and rows[0]["speaker"]!=rows[2]["speaker"]
        report = {"asr":"Real SenseVoice GPU worker","speakers":"Real CAM++ GPU",
            "minutes":"Offline fixture, not a real LLM quality test","passed":True,
            "transcripts":[{"text":r["text"],"speaker":r["speaker"],"status":r["speaker_status"]} for r in rows]}
        (ROOT/"docs/meeting-pipeline-smoke.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
        print(json.dumps(report,ensure_ascii=False,indent=2))
    finally:
        worker.shutdown()
        dispatcher.close()
        service.close()
        db.close()


if __name__=="__main__":
    main()
