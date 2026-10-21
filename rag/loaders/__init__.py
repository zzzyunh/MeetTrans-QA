from pathlib import Path
from .text import TextLoader
from .markdown import MarkdownLoader
from .pdf import PDFLoader
from .docx import DOCXLoader


def load_document(path):
    loaders = {".txt": TextLoader, ".md": MarkdownLoader, ".pdf": PDFLoader, ".docx": DOCXLoader}
    path = Path(path).resolve()
    if path.suffix.lower() not in loaders:
        raise ValueError("Supported documents: PDF, DOCX, TXT, Markdown")
    if path.stat().st_size > 20 * 1024 * 1024:
        raise ValueError("Document exceeds 20 MB limit")
    sections = loaders[path.suffix.lower()]().load(path)
    if sum(len(s.text) for s in sections) > 2_000_000:
        raise ValueError("Extracted document exceeds 2 million characters")
    if not any(s.text.strip() for s in sections):
        raise ValueError("No text found; scanned PDFs require OCR outside this MVP")
    return sections
