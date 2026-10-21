from datetime import datetime, timezone
import json
import logging
from logging.handlers import RotatingFileHandler
from config.settings import ROOT


class JsonFormatter(logging.Formatter):
    def __init__(self, session_id):
        super().__init__()
        self.session_id = session_id

    def format(self, record):
        data = {"timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
                "level": record.levelname, "component": record.name,
                "event": record.getMessage(), "session_id": self.session_id}
        if record.exc_info:
            data["error_type"] = record.exc_info[0].__name__
        return json.dumps(data, ensure_ascii=False)


def attach_session_log(session_id):
    directory = ROOT / "logs"
    directory.mkdir(exist_ok=True)
    handler = RotatingFileHandler(directory / "copilot.jsonl", maxBytes=2_000_000,
                                  backupCount=2, encoding="utf-8")
    handler.setFormatter(JsonFormatter(session_id))
    components = ("events.", "intelligence.", "rag.", "llm.", "runtime.", "transcript.", "meeting.")
    handler.addFilter(lambda record: record.name.startswith(components))
    handler.setLevel(logging.INFO)
    logging.getLogger().addHandler(handler)
    return handler
