from pathlib import Path
import logging
import time
import numpy as np
from .chunker import Chunker
from .fts_store import FTSStore, tokens
from .loaders import load_document
from .models import RetrievedChunk
from .vector_store import NumPyVectorStore

log = logging.getLogger(__name__)


class Retriever:
    def __init__(self, database, embeddings, settings):
        self.database, self.embeddings = database, embeddings
        self.settings = settings
        self.chunker = Chunker(settings.get("chunk_size", 700), settings.get("chunk_overlap", 120))
        self.fts = FTSStore(database)
        a, b = settings.get("vector_weight", .75), settings.get("keyword_weight", .25)
        if a < 0 or b < 0 or abs(a + b - 1) > 1e-6:
            raise ValueError("retrieval weights must sum to 1")
        self.a, self.b = a, b
        self.threshold = settings.get("min_relevance_score", .35)
        if not 0 <= self.threshold <= 1:
            raise ValueError("relevance threshold outside 0..1")
        with database.lock:
            self._reload()

    def _reload(self):
        self.vectors = NumPyVectorStore()
        rows = self.database.connection.execute("SELECT id,vector_blob FROM chunks").fetchall()
        if rows:
            self.vectors.add([r["id"] for r in rows],
                             [np.frombuffer(r["vector_blob"], dtype=np.float32) for r in rows])

    def _fingerprint(self):
        return getattr(self.embeddings, "model_name", type(self.embeddings).__name__)

    def index(self, path, cancel=None):
        if cancel and cancel.is_set():
            return None
        path = Path(path).resolve()
        sections = load_document(path)
        chunks = self.chunker.split(sections)
        vectors = np.asarray(self.embeddings.embed_documents([c.text for c in chunks]), dtype=np.float32)
        if cancel and cancel.is_set():
            return None
        if vectors.ndim != 2 or len(vectors) != len(chunks) or not np.isfinite(vectors).all():
            raise ValueError("Embedding provider returned invalid vectors")
        document_id, now = sections[0].document_id, time.time()
        db = self.database
        with db.lock, db.connection:
            if cancel and cancel.is_set():
                return None
            existing = db.connection.execute("SELECT value FROM metadata WHERE key='embedding_model'").fetchone()
            if existing and existing[0] != self._fingerprint() and len(self.documents()) > 0:
                raise ValueError("Embedding model changed: remove old documents before rebuilding")
            self._delete(document_id)
            db.connection.execute("INSERT INTO documents VALUES (?,?,?,?,?,?)",
                                   (document_id, path.name, str(path), path.suffix, now, now))
            for chunk, vector in zip(chunks, vectors):
                db.connection.execute("INSERT INTO chunks VALUES (?,?,?,?,?,?,?)",
                    (chunk.chunk_id, document_id, chunk.text, chunk.page, chunk.section, vector.tobytes(), now))
                db.connection.execute("INSERT INTO chunks_fts VALUES (?,?,?,?)", (chunk.chunk_id,
                    " ".join(tokens(path.name)), " ".join(tokens(chunk.section or "")), " ".join(tokens(chunk.text))))
            db.connection.execute("INSERT OR REPLACE INTO metadata VALUES ('embedding_model',?)", (self._fingerprint(),))
        with db.lock:
            self._reload()
        log.info("document_indexed chunks=%d", len(chunks))
        return document_id

    def _delete(self, document_id):
        db = self.database.connection
        db.execute("DELETE FROM chunks_fts WHERE chunk_id IN (SELECT id FROM chunks WHERE document_id=?)", (document_id,))
        db.execute("DELETE FROM documents WHERE id=?", (document_id,))

    def remove(self, document_id):
        with self.database.lock, self.database.connection:
            self._delete(document_id)
        with self.database.lock:
            self._reload()

    def documents(self):
        with self.database.lock:
            return [dict(r) for r in self.database.connection.execute(
                "SELECT documents.*,COUNT(chunks.id) AS chunks FROM documents LEFT JOIN chunks ON document_id=documents.id GROUP BY documents.id ORDER BY documents.name")]

    def retrieve(self, query, *, top_k=5):
        start = time.perf_counter()
        if top_k <= 0:
            return []
        with self.database.lock:
            if self.vectors.matrix is None:
                return []
            fingerprint = self.database.connection.execute("SELECT value FROM metadata WHERE key='embedding_model'").fetchone()
            if fingerprint and fingerprint[0] != self._fingerprint():
                raise ValueError("Embedding model changed; reindex required")
        query_vector = self.embeddings.embed_query(query)
        with self.database.lock:
            vector = dict(self.vectors.search(query_vector, max(top_k * 5, 50)))
            keyword = dict(self.fts.search(query, max(top_k * 5, 50)))
            result = []
            for chunk_id in vector.keys() | keyword.keys():
                cosine = vector.get(chunk_id, 0)
                # Absolute calibration retains the threshold for unrelated queries;
                # query-relative min/max normalization would make every top hit 1.
                normalized_vector = max(0, min(1, (cosine - .5) / .5))
                score = self.a * normalized_vector + self.b * keyword.get(chunk_id, 0)
                if score < self.threshold:
                    continue
                row = self.database.connection.execute(
                    "SELECT chunks.*,documents.name FROM chunks JOIN documents ON documents.id=chunks.document_id WHERE chunks.id=?", (chunk_id,)).fetchone()
                if row:
                    result.append(RetrievedChunk(chunk_id, row["document_id"], row["name"], row["text"],
                        cosine, keyword.get(chunk_id), score, row["page"], row["section"]))
        log.info("rag_latency_ms=%.1f hits=%d", (time.perf_counter()-start)*1000, len(result))
        return sorted(result, key=lambda c: (-c.final_score, c.chunk_id))[:top_k]
