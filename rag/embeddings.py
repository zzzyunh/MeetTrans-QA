from typing import Protocol
import threading
import logging

log = logging.getLogger(__name__)


class EmbeddingProvider(Protocol):
    @property
    def dimension(self) -> int: ...
    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...


class SentenceTransformerEmbeddings:
    def __init__(self, model="intfloat/multilingual-e5-small", cache_folder="models/embeddings", device="auto"):
        self.model_name, self.cache_folder = model, cache_folder
        self.device = device
        self._model = None
        self._lock = threading.Lock()

    def _get_model(self):
        if self._model is None:
            import torch
            from sentence_transformers import SentenceTransformer
            device = self.device
            if device == "auto":
                device = "cuda" if torch.cuda.is_available() else "cpu"
            self._model = SentenceTransformer(self.model_name, cache_folder=self.cache_folder, device=device)
            log.info("embedding_loaded model=%s device=%s", self.model_name, self._model.device)
        return self._model

    @property
    def dimension(self):
        with self._lock:
            return self._get_model().get_sentence_embedding_dimension()

    def embed_documents(self, texts):
        with self._lock:
            prefix = "passage: " if "e5" in self.model_name else ""
            return self._get_model().encode([prefix + t for t in texts], normalize_embeddings=True,
                                           show_progress_bar=False).tolist()

    def embed_query(self, text):
        with self._lock:
            prefix = "query: " if "e5" in self.model_name else ""
            return self._get_model().encode(prefix + text, normalize_embeddings=True).tolist()
