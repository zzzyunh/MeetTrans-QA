import json
import time
import numpy as np
import pytest
from events import TranscriptEvent, SpeakerAssignment, TranscriptAudio, EventDispatcher
from meeting.repository import MeetingRepository
from meeting.service import MeetingService
from meeting.speakers import OnlineSpeakerClusters, SpeakerAnnotator
from meeting.summary import MinutesGenerator, parse_summary, render_summary
from storage.database import Database


class MinutesClient:
    def __init__(self):
        self.calls = []
        self.fail = False

    def chat(self,messages,**kwargs):
        import re
        self.calls.append(messages)
        if self.fail:
            raise TimeoutError("offline")
        refs = list(dict.fromkeys(re.findall(r"\[(T\d+)\]",messages[-1]["content"])))
        return json.dumps({"overview":"讨论了项目进度。","topics":["阈值设置"],
            "decisions":[{"text":"采用阈值 0.73","evidence":refs[:1]}],
            "actions":[{"task":"验证结果","owner":None,"due":None,"evidence":refs[-1:]}],
            "open_questions":["需进一步确认上线时间"]},ensure_ascii=False)


def spin(condition,timeout=4):
    deadline = time.monotonic()+timeout
    while not condition() and time.monotonic()<deadline:
        time.sleep(.01)
    assert condition()


def test_online_speaker_clusters_stability_ambiguity_and_cap():
    cluster = OnlineSpeakerClusters(max_speakers=2)
    assert cluster.assign([1,0,0])[0]=="speaker_1"
    assert cluster.assign([.99,.01,0])[0]=="speaker_1"
    assert cluster.assign([0,1,0])[0]=="speaker_2"
    assert cluster.assign([0,0,1])[0] is None
    assert cluster.assign([1,1,0])[0] is None
    assert cluster.assign([float('nan'),0,0])[0] is None


def test_speaker_audio_unknown_mixed_and_backend_failure():
    class Backend:
        def embed(self,audio):
            return [1,0] if float(audio[0])>0 else [0,1]
    dispatcher = EventDispatcher()
    speaker = SpeakerAnnotator(dispatcher,{"enabled":True},Backend())
    results = []
    dispatcher.subscribe(SpeakerAssignment,results.append)
    speaker.start()
    dispatcher.publish(TranscriptAudio("short",np.ones(500,dtype=np.float32)))
    dispatcher.publish(TranscriptAudio("a",np.ones(24000,dtype=np.float32)))
    dispatcher.publish(TranscriptAudio("mixed",np.concatenate([np.ones(24000),-np.ones(24000)])))
    spin(lambda:len(results)==3)
    assert results[0].status=="unknown"
    assert results[1].speaker=="speaker_1"
    assert results[2].status=="mixed" and results[2].speaker is None
    dispatcher.close()


def test_summary_evidence_validation_and_json_failure():
    value = {"overview":"摘要","decisions":[{"text":"虚构","evidence":["T999"]}],
             "actions":[{"task":"验证","evidence":["T1"],"owner":None,"due":None}]}
    result = render_summary(value,{"T1"})
    assert "虚构" not in result and "负责人：未指定" in result
    with pytest.raises(ValueError):
        parse_summary("not json")


def test_long_minutes_are_batched_and_keep_old_records(tmp_path):
    db = Database(tmp_path/"minutes.db")
    repo = MeetingRepository(db)
    meeting_id = repo.create("长会议")
    for i in range(25):
        repo.append(meeting_id,TranscriptEvent.create(f"第{i}段。"+"讨论项目。"*80,0,1))
    client = MinutesClient()
    generator = MinutesGenerator(client,input_bytes=2000)
    notes,last = generator.generate(repo,meeting_id)
    assert len(client.calls)>2 and last==25 and "## 已确认决策" in notes
    assert all(len(request[-1]["content"].encode("utf-8"))<13000 for request in client.calls)
    assert "第0段" in client.calls[0][-1]["content"]
    assert "第24段" in client.calls[-1][-1]["content"]
    repo.save_summary(meeting_id,notes,True)
    repo.rename(meeting_id,"speaker_1","张三")
    for suffix in (".md",".json"):
        path = tmp_path/("minutes"+suffix)
        repo.export(meeting_id,path)
        assert "第0段" in path.read_text(encoding="utf-8")
        assert "第24段" in path.read_text(encoding="utf-8")
    exported = json.loads((tmp_path/"minutes.json").read_text(encoding="utf-8"))
    assert len(exported["transcripts"])==25
    db.close()


def test_meeting_lifecycle_final_flush_failure_retry_and_recovery(tmp_path):
    db = Database(tmp_path/"minutes.db")
    client = MinutesClient()
    service = MeetingService(db,MinutesGenerator(client),{"live_interval_seconds":1000})
    first = service.start("会议一")
    event = TranscriptEvent.create("采用阈值 0.73。",0,1)
    service.handle(event)
    service.handle(event)
    assert service.repository.counts(first)[0]==1
    service.handle(SpeakerAssignment(event.id,"speaker_1",.9,"assigned"))
    service.begin_capture_stop(False)
    service.handle(TranscriptEvent.create("暂停前最后一句。",1,2))
    service.capture_stopped(first,False)
    service.handle(TranscriptEvent.create("暂停期间不记录。",2,3))
    assert service.repository.counts(first)[0]==2
    service.resume()
    service.request_live()
    spin(lambda:bool(service.repository.get(first)["live_summary"]))
    client.fail = True
    service.begin_capture_stop(True)
    service.handle(TranscriptEvent.create("结束前最后一句。",3,4))
    service.capture_stopped(first,True)
    spin(lambda:service.repository.get(first)["state"]=="completed")
    assert service.repository.counts(first)[0]==3
    assert service.repository.get(first)["summary_error"]
    client.fail = False
    service.retry_final(first)
    spin(lambda:bool(service.repository.get(first)["final_summary"]))
    assert service.repository.get(first)["summary_error"]==""
    second = service.start("会议二")
    assert second!=first
    assert service.repository.counts(second)[0]==0
    service.close()
    assert service.repository.get(second)["state"]=="interrupted"
    reopened = MeetingRepository(db)
    reopened.recover()
    assert reopened.get(first)["final_summary"]
    db.close()


def test_stale_speaker_results_do_not_cross_meetings(tmp_path):
    db = Database(tmp_path/"minutes.db")
    repo = MeetingRepository(db)
    one,two = repo.create("一"),repo.create("二")
    event = TranscriptEvent.create("发言",0,1)
    repo.append(one,event)
    assert not repo.assign(two,SpeakerAssignment(event.id,"speaker_9"))
    assert repo.get(two)["revision"]==0
    db.close()


def test_live_generation_uses_a_fixed_snapshot_and_next_run_catches_up(tmp_path):
    db = Database(tmp_path/"minutes.db")
    repo = MeetingRepository(db)
    meeting_id = repo.create("快照测试")
    repo.append(meeting_id,TranscriptEvent.create("原始发言。",0,1))
    class GrowingClient(MinutesClient):
        def chat(self,messages,**kwargs):
            if not self.calls:
                repo.append(meeting_id,TranscriptEvent.create("生成期间新到达的发言。",1,2))
            return super().chat(messages,**kwargs)
    client = GrowingClient()
    generator = MinutesGenerator(client)
    notes,last_seq = generator.generate(repo,meeting_id)
    assert last_seq==1
    assert "新到达" not in client.calls[0][-1]["content"]
    _,new_seq = generator.generate(repo,meeting_id,after=last_seq,previous=notes)
    assert new_seq==2 and "新到达" in client.calls[-1][-1]["content"]
    db.close()


def test_audio_and_transcript_before_start_do_not_leak_into_meeting(tmp_path):
    db = Database(tmp_path/"minutes.db")
    service = MeetingService(db,MinutesGenerator(MinutesClient()),{"live_interval_seconds":1000})
    meeting_id = service.start("边界")
    service.handle(TranscriptEvent.create("开始前仍在识别的音频",0,1,meeting_id="outside"))
    service.handle(TranscriptEvent.create("其他会议音频",0,1,meeting_id="old-meeting"))
    service.handle(TranscriptEvent.create("当前会议音频",0,1,meeting_id=meeting_id))
    assert service.repository.counts(meeting_id)[0]==1
    service.close()
    db.close()


def test_database_migrates_old_transcripts_without_losing_rows(tmp_path):
    import sqlite3
    from transcript.repository import TranscriptRepository
    from config.settings import load_settings
    path = tmp_path/"old.db"
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE transcripts (id TEXT PRIMARY KEY,session_id TEXT,text TEXT NOT NULL,"
                       "language TEXT,start_time REAL,end_time REAL,source TEXT,created_at REAL)")
    connection.execute("INSERT INTO transcripts VALUES ('old','s','旧转写','zh',0,1,'system',0)")
    connection.commit()
    connection.close()
    db = Database(path)
    repo = TranscriptRepository(db,load_settings())
    event = TranscriptEvent.create("新转写",0,1)
    repo.submit(event)
    repo.submit(SpeakerAssignment(event.id,"speaker_1",.9,"assigned"))
    assert db.connection.execute("SELECT text FROM transcripts WHERE id='old'").fetchone()[0]=="旧转写"
    assert db.connection.execute("SELECT speaker FROM transcripts WHERE id=?",(event.id,)).fetchone()[0]=="speaker_1"
    repo.close()
    db.close()
