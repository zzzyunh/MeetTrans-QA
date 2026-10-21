from dataclasses import dataclass, field
import time
import uuid


@dataclass(slots=True)
class TranscriptEvent:
    id: str
    text: str
    language: str | None
    start_time: float
    end_time: float
    final: bool
    source: str = "system"
    speaker: str | None = None
    created_at: float = field(default_factory=time.time)
    # Optional compatibility metadata for the existing subtitle renderer.
    message_id: int | None = None
    asr_latency_ms: float = 0
    meeting_id: str | None = None

    @classmethod
    def create(cls, text, start_time, end_time, *, language=None, final=True,
               source="system", speaker=None, **metadata):
        return cls(str(uuid.uuid4()), text, language, start_time, end_time,
                   final, source, speaker, **metadata)


@dataclass(slots=True)
class Utterance:
    id: str
    text: str
    language: str | None
    start_time: float
    end_time: float
    source_event_ids: list[str]
    speaker: str | None = None
    source: str = "system"


@dataclass(slots=True)
class TranscriptAudio:
    """Transient audio for speaker analysis; never persisted with the transcript."""
    event_id: str
    audio: object
    sample_rate: int = 16000
    meeting_id: str | None = None


@dataclass(slots=True)
class SpeakerAssignment:
    event_id: str
    speaker: str | None
    confidence: float = 0.0
    status: str = "unknown"
