"""A deterministic stand-in for the Gemini embedder: hashed bag-of-words vectors."""

import hashlib

from app.core.errors import AppError, ErrorCode
from app.services.library import lexical
from app.services.library.embeddings import unit

DIMENSIONS = 64


class FakeEmbedder:
    model_id = "fake-embed@64"

    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.document_batches: list[list[str]] = []
        self.queries: list[str] = []

    @staticmethod
    def vector(text: str) -> list[float]:
        v = [0.0] * DIMENSIONS
        for token in lexical.tokens(text):
            v[int(hashlib.md5(token.encode()).hexdigest(), 16) % DIMENSIONS] += 1.0
        return unit(v)

    def _check(self) -> None:
        if self.fail:
            raise AppError(ErrorCode.LLM_UNAVAILABLE, "Embeddings are down.")

    def embed_documents(self, texts):
        self._check()
        self.document_batches.append(list(texts))
        return [self.vector(t) for t in texts]

    def embed_query(self, text):
        self._check()
        self.queries.append(text)
        return self.vector(text)
