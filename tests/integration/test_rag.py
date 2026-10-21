import pytest
from config.settings import load_settings
from storage.database import Database
from rag.retriever import Retriever
from rag.loaders import load_document
from intelligence.context_builder import ContextBuilder
from transcript.repository import TranscriptRepository
from events import TranscriptEvent


class Embeddings:
    model_name = "deterministic-test"
    dimension = 3
    def embed_query(self, text):
        if "threshold" in text.lower() or "阈值" in text:
            return [1., 0., 0.]
        return [0., 1., 0.]
    def embed_documents(self, texts):
        return [self.embed_query(text) for text in texts]


def test_retrieval_persistence_remove_and_atomic_reindex(tmp_path):
    path = tmp_path / "paper.txt"
    path.write_text("The retrieval threshold is 0.73.", encoding="utf-8")
    db = Database(tmp_path / "app.db")
    retriever = Retriever(db, Embeddings(), load_settings()["rag"])
    document_id = retriever.index(path)
    result = retriever.retrieve("What is the retrieval threshold?")
    assert len(result) == 1 and "0.73" in result[0].text
    assert result[0].document_name == "paper.txt"
    assert retriever.retrieve("What is the capital of France?") == []
    request = ContextBuilder().build("threshold?", retrieved_chunks=result)
    assert "[Evidence 1]" in ContextBuilder.messages(request)[1]["content"]
    path.write_text("", encoding="utf-8")
    with pytest.raises(ValueError):
        retriever.index(path)
    assert retriever.retrieve("threshold?")
    db.close()
    db = Database(tmp_path / "app.db")
    retriever = Retriever(db, Embeddings(), load_settings()["rag"])
    assert retriever.retrieve("阈值是多少？")
    retriever.remove(document_id)
    assert retriever.documents() == [] and retriever.retrieve("threshold?") == []
    db.close()


def test_markdown_docx_pdf_metadata(tmp_path):
    path = tmp_path / "notes.md"
    path.write_text("# Method\nThe threshold is 0.73.\n# Limitations\nLimited data", encoding="utf-8")
    assert [s.section for s in load_document(path)] == ["Method", "Limitations"]
    from docx import Document
    doc = Document()
    doc.add_heading("Method", level=1)
    doc.add_paragraph("threshold")
    doc.add_table(rows=1, cols=1).cell(0, 0).text = "0.73"
    path = tmp_path / "paper.docx"
    doc.save(path)
    assert "0.73" in load_document(path)[0].text
    from reportlab.pdfgen import canvas
    path = tmp_path / "paper.pdf"
    c = canvas.Canvas(str(path))
    c.drawString(50, 700, "The retrieval threshold is 0.73.")
    c.save()
    assert load_document(path)[0].page == 1


def test_session_repository(tmp_path):
    db = Database(tmp_path / "app.db")
    repo = TranscriptRepository(db, load_settings())
    event = TranscriptEvent.create("hello", 0, 1)
    repo.submit(event)
    repo.submit(event)
    assert db.connection.execute("SELECT COUNT(*) FROM transcripts").fetchone()[0] == 1
    repo.close()
    assert db.connection.execute("SELECT ended_at FROM sessions").fetchone()[0]
    db.close()
