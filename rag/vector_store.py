from typing import Protocol
import numpy as np


class VectorStore(Protocol):
    def add(self, ids: list[str], vectors: list[list[float]]) -> None: ...
    def search(self, query_vector: list[float], k: int) -> list[tuple[str, float]]: ...


class NumPyVectorStore:
    def __init__(self):
        self.ids, self.matrix = [], None

    def add(self, ids, vectors):
        if not ids:
            return
        matrix = np.asarray(vectors, dtype=np.float32)
        if matrix.ndim != 2 or len(ids) != len(matrix) or not np.isfinite(matrix).all():
            raise ValueError("invalid embeddings")
        matrix /= np.maximum(np.linalg.norm(matrix, axis=1, keepdims=True), 1e-12)
        self.matrix = matrix if self.matrix is None else np.concatenate([self.matrix, matrix])
        self.ids.extend(ids)

    def search(self, query_vector, k):
        if self.matrix is None or k <= 0:
            return []
        query = np.asarray(query_vector, dtype=np.float32)
        if query.ndim != 1 or query.shape[0] != self.matrix.shape[1] or not np.isfinite(query).all():
            raise ValueError("query embedding dimension/model mismatch; reindex knowledge")
        query /= max(float(np.linalg.norm(query)), 1e-12)
        scores = self.matrix @ query
        indices = np.argsort(-scores)[:k]
        return [(self.ids[i], float(scores[i])) for i in indices]
