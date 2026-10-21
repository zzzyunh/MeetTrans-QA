from pathlib import Path
import sqlite3
import threading


class Database:
    def __init__(self, path="data/app.db"):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.executescript(Path(__file__).with_name("schema.sql").read_text())
        columns = {row[1] for row in self.connection.execute("PRAGMA table_info(transcripts)")}
        if "speaker" not in columns:
            self.connection.execute("ALTER TABLE transcripts ADD COLUMN speaker TEXT")
            self.connection.commit()

    def close(self):
        with self.lock:
            self.connection.close()
