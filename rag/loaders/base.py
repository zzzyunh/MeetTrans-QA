from typing import Protocol
from rag.models import DocumentSection
from pathlib import Path
import uuid


class DocumentLoader(Protocol):
    def load(self, path: str) -> list[DocumentSection]: ...


def section(path, text, page=None, heading=None):
    path = Path(path).resolve()
    document_id = str(uuid.uuid5(uuid.NAMESPACE_URL, str(path).casefold()))
    return DocumentSection(document_id, path.name, text, page, heading)
