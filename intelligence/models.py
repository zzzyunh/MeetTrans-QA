from dataclasses import dataclass
from rag.models import RetrievedChunk


@dataclass(slots=True)
class QuestionDetectionResult:
    is_question: bool
    confidence: float
    normalized_question: str | None = None
    detector: str = "rules"
    reason: str | None = None


@dataclass(slots=True)
class AnswerRequest:
    question: str
    persona_context: str
    session_context: str
    recent_conversation: list[str]
    retrieved_chunks: list[RetrievedChunk]
    response_language: str
    target_length: str = "concise"


@dataclass(slots=True)
class AnswerResult:
    answer: str
    confidence: float | None
    sources: list[RetrievedChunk]
    model: str
    latency_ms: float
