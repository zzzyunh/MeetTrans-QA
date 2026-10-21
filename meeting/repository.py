import json
import time
import uuid


class MeetingRepository:
    def __init__(self, database):
        self.db = database

    def create(self, title):
        meeting_id = str(uuid.uuid4())
        with self.db.lock, self.db.connection:
            self.db.connection.execute("INSERT INTO meetings(id,title,state,started_at) VALUES (?,?,?,?)",
                                       (meeting_id, title, "recording", time.time()))
        return meeting_id

    def state(self, meeting_id, state):
        with self.db.lock, self.db.connection:
            self.db.connection.execute("UPDATE meetings SET state=?,ended_at=CASE WHEN ?='completed' "
                "THEN COALESCE(ended_at,?) ELSE ended_at END WHERE id=?", (state, state, time.time(), meeting_id))

    def recover(self):
        # An interrupted process cannot still be recording after a restart.
        with self.db.lock, self.db.connection:
            self.db.connection.execute("UPDATE meetings SET state='interrupted',ended_at=COALESCE(ended_at,?) "
                                       "WHERE state IN ('recording','paused','finishing')", (time.time(),))

    def end_capture(self, meeting_id):
        with self.db.lock,self.db.connection:
            self.db.connection.execute("UPDATE meetings SET ended_at=COALESCE(ended_at,?) WHERE id=?",(time.time(),meeting_id))

    def append(self, meeting_id, event):
        with self.db.lock, self.db.connection:
            cursor = self.db.connection.execute("INSERT OR IGNORE INTO meeting_transcripts "
                "(meeting_id,event_id,text,language,created_at,speaker,speaker_status) VALUES (?,?,?,?,?,?,?)",
                (meeting_id,event.id,event.text,event.language,event.created_at,event.speaker,
                 "assigned" if event.speaker else "pending"))
            if cursor.rowcount:
                self.db.connection.execute("UPDATE meetings SET revision=revision+1 WHERE id=?", (meeting_id,))
            return bool(cursor.rowcount)

    def assign(self, meeting_id, assignment):
        with self.db.lock, self.db.connection:
            cursor = self.db.connection.execute("UPDATE meeting_transcripts SET speaker=?,confidence=?,speaker_status=? "
                "WHERE meeting_id=? AND event_id=?", (assignment.speaker,assignment.confidence,assignment.status,
                                                      meeting_id,assignment.event_id))
            if cursor.rowcount:
                self.db.connection.execute("UPDATE meetings SET revision=revision+1 WHERE id=?", (meeting_id,))
            return bool(cursor.rowcount)

    def rows_for_event(self, meeting_id, event_id):
        with self.db.lock:
            return [dict(row) for row in self.db.connection.execute(
                "SELECT * FROM meeting_transcripts WHERE meeting_id=? AND event_id=?", (meeting_id,event_id))]

    def rename(self, meeting_id, speaker, name):
        name = " ".join(name.split())[:60]
        if not name:
            raise ValueError("请输入说话人名称")
        with self.db.lock, self.db.connection:
            self.db.connection.execute("INSERT OR REPLACE INTO meeting_speakers VALUES (?,?,?)", (meeting_id,speaker,name))
            self.db.connection.execute("UPDATE meetings SET revision=revision+1 WHERE id=?", (meeting_id,))

    def get(self, meeting_id):
        with self.db.lock:
            row = self.db.connection.execute("SELECT * FROM meetings WHERE id=?", (meeting_id,)).fetchone()
            return dict(row) if row else None

    def list(self):
        with self.db.lock:
            return [dict(row) for row in self.db.connection.execute("SELECT * FROM meetings ORDER BY started_at DESC LIMIT 100")]

    def speakers(self, meeting_id):
        with self.db.lock:
            result = {row[0]:row[1] for row in self.db.connection.execute(
                "SELECT speaker,name FROM meeting_speakers WHERE meeting_id=?", (meeting_id,))}
            for row in self.db.connection.execute("SELECT DISTINCT speaker FROM meeting_transcripts "
                    "WHERE meeting_id=? AND speaker IS NOT NULL", (meeting_id,)):
                result.setdefault(row[0], row[0].replace("speaker_", "说话人 "))
            return result

    def rows(self, meeting_id, *, after=0, limit=None):
        sql = "SELECT * FROM meeting_transcripts WHERE meeting_id=? AND seq>? ORDER BY seq"
        args = [meeting_id, after]
        if limit is not None:
            sql += " LIMIT ?"
            args.append(limit)
        with self.db.lock:
            return [dict(row) for row in self.db.connection.execute(sql, args)]

    def recent(self, meeting_id, limit=300):
        with self.db.lock:
            rows = self.db.connection.execute("SELECT * FROM meeting_transcripts WHERE meeting_id=? "
                "ORDER BY seq DESC LIMIT ?", (meeting_id,limit)).fetchall()
            return [dict(row) for row in reversed(rows)]

    def counts(self, meeting_id):
        with self.db.lock:
            row = self.db.connection.execute("SELECT COUNT(*),MAX(seq) FROM meeting_transcripts WHERE meeting_id=?", (meeting_id,)).fetchone()
            return row[0], row[1] or 0

    def save_summary(self, meeting_id, summary, final=False):
        column = "final_summary" if final else "live_summary"
        with self.db.lock, self.db.connection:
            self.db.connection.execute(f"UPDATE meetings SET {column}=?,summary_error='' WHERE id=?", (summary,meeting_id))

    def error(self, meeting_id, message):
        with self.db.lock, self.db.connection:
            self.db.connection.execute("UPDATE meetings SET summary_error=? WHERE id=?", (message,meeting_id))

    def export(self, meeting_id, path):
        from pathlib import Path
        meeting = self.get(meeting_id)
        if not meeting:
            raise ValueError("会议不存在")
        names = self.speakers(meeting_id)
        target = Path(path)
        # Stream transcript rows rather than duplicating an entire long meeting in memory.
        if target.suffix.lower() == ".json":
            with target.open("w", encoding="utf-8") as output:
                output.write('{"meeting":' + json.dumps(meeting,ensure_ascii=False) + ',"speakers":' +
                             json.dumps(names,ensure_ascii=False) + ',"transcripts":[')
                first, after = True, 0
                while rows := self.rows(meeting_id,after=after,limit=100):
                    for row in rows:
                        output.write(("" if first else ",") + json.dumps(row,ensure_ascii=False))
                        first = False
                    after = rows[-1]["seq"]
                output.write("]}")
        else:
            with target.open("w", encoding="utf-8") as output:
                started = time.strftime("%Y-%m-%d %H:%M:%S",time.localtime(meeting["started_at"]))
                ended = time.strftime("%Y-%m-%d %H:%M:%S",time.localtime(meeting["ended_at"])) if meeting["ended_at"] else "进行中"
                output.write(f"# {meeting['title']}\n\n开始：{started}\n\n结束：{ended}\n\n"+
                             "说话人标签："+("、".join(names.values()) or "未区分")+"\n\n"+
                             (meeting["final_summary"] or meeting["live_summary"] or "暂无生成纪要。") +
                             "\n\n## 完整转写记录\n\n")
                after = 0
                while rows := self.rows(meeting_id,after=after,limit=100):
                    for row in rows:
                        speaker = names.get(row["speaker"], "多人/不确定" if row["speaker_status"] == "mixed" else "说话人待确认")
                        stamp = time.strftime("%H:%M:%S", time.localtime(row["created_at"]))
                        output.write(f"[T{row['seq']}] {stamp} {speaker}：{row['text']}\n\n")
                    after = rows[-1]["seq"]
