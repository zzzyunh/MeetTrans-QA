from dataclasses import dataclass


@dataclass(slots=True)
class DocumentSection:
    document_id: str
    document_name: str
    text: str
    page: int | None = None
    section: str | None = None


@dataclass(slots=True)
class RetrievedChunk:
    chunk_id: str
    document_id: str
    document_name: str
    text: str
    vector_score: float | None = None
    keyword_score: float | None = None
    final_score: float = 0
    page: int | None = None
    section: str | None = None
