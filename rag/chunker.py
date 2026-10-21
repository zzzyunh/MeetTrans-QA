import uuid
from .models import RetrievedChunk


class Chunker:
    def __init__(self, chunk_size=700, chunk_overlap=120):
        if not 0 <= chunk_overlap < chunk_size:
            raise ValueError("chunk overlap must be smaller than size")
        self.size, self.overlap = chunk_size, chunk_overlap

    def split(self, sections):
        result = []
        for section in sections:
            text = section.text.strip()
            start = 0
            while start < len(text):
                end = min(start + self.size, len(text))
                if end < len(text):
                    boundary = max(text.rfind("\n", start + self.size // 2, end),
                                   text.rfind("。", start + self.size // 2, end),
                                   text.rfind(" ", start + self.size // 2, end))
                    if boundary > start:
                        end = boundary + 1
                content = text[start:end].strip()
                if content:
                    result.append(RetrievedChunk(str(uuid.uuid4()), section.document_id,
                        section.document_name, content, page=section.page, section=section.section))
                if end == len(text):
                    break
                start = max(start + 1, end - self.overlap)
        return result
