import time
import uuid
from events import SpeakerAssignment


class TranscriptRepository:
    def __init__(self, database, settings):
        self.database = database
        self.session_id = str(uuid.uuid4())
        with database.lock, database.connection:
            database.connection.execute("INSERT INTO sessions VALUES (?,?,?,?,?,?)",
                (self.session_id, "Realtime session", settings["context"]["persona"], settings["context"]["session"], time.time(), None))

    def submit(self, event):
        if isinstance(event, SpeakerAssignment):
            with self.database.lock, self.database.connection:
                self.database.connection.execute("UPDATE transcripts SET speaker=? WHERE id=?", (event.speaker, event.event_id))
            return
        if event.final:
            with self.database.lock, self.database.connection:
                self.database.connection.execute("INSERT OR IGNORE INTO transcripts "
                    "(id,session_id,text,language,start_time,end_time,source,created_at,speaker) VALUES (?,?,?,?,?,?,?,?,?)",
                    (event.id, self.session_id, event.text, event.language, event.start_time,
                     event.end_time, event.source, event.created_at, event.speaker))

    def save_answer(self, question, result):
        with self.database.lock, self.database.connection:
            self.database.connection.execute("INSERT INTO qa_events VALUES (?,?,?,?,?,?)",
                (str(uuid.uuid4()), self.session_id, question, result.answer, result.confidence, time.time()))

    def close(self):
        with self.database.lock, self.database.connection:
            self.database.connection.execute("UPDATE sessions SET ended_at=? WHERE id=?", (time.time(), self.session_id))
