"""Hybrid retrieval: rank licences by meaning (embeddings) and by words (BM25), then fuse.

Fusion is reciprocal rank fusion: each ranking gives a licence 1/(60+rank), and the two are added.
It needs no score calibration (cosine similarity and BM25 are on unrelated scales) and a licence
that both rankings like beats one that only a single ranking likes.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from app.services.library import lexical

_RRF_K = 60

MatchedBy = Literal["both", "semantic", "keyword", "none"]


@dataclass(frozen=True)
class Candidate:
    document_id: str
    text: str
    licence_number: str | None
    embedding: Sequence[float] | None  # None when the licence could not be embedded


@dataclass(frozen=True)
class Hit:
    candidate: Candidate
    rank: int  # 1 = most relevant
    similarity: float | None  # cosine similarity to the question, when both have a vector
    matched_by: MatchedBy


def rank(
    question: str,
    candidates: Sequence[Candidate],
    query_vector: Sequence[float] | None,
    k: int,
) -> list[Hit]:
    """The `k` most relevant candidates, best first. Candidates neither ranking likes are still
    returned (last, in their original order) so a small library is always shown in full."""
    if not candidates:
        return []

    similarity: dict[int, float] = {}
    if query_vector is not None:
        for i, c in enumerate(candidates):
            if c.embedding is not None:
                similarity[i] = sum(a * b for a, b in zip(query_vector, c.embedding, strict=False))
    semantic_order = sorted(similarity, key=lambda i: -similarity[i])

    keyword_scores = lexical.scores(
        lexical.query_tokens(question),
        [lexical.document_tokens(c.text, c.licence_number) for c in candidates],
    )
    keyword_order = sorted(
        (i for i, s in enumerate(keyword_scores) if s > 0), key=lambda i: -keyword_scores[i]
    )

    fused = [0.0] * len(candidates)
    for order in (semantic_order, keyword_order):
        for position, i in enumerate(order, start=1):
            fused[i] += 1 / (_RRF_K + position)

    ordered = sorted(range(len(candidates)), key=lambda i: (-fused[i], i))[:k]
    semantic_set, keyword_set = set(semantic_order), set(keyword_order)
    hits: list[Hit] = []
    for position, i in enumerate(ordered, start=1):
        matched: MatchedBy = (
            "both"
            if i in semantic_set and i in keyword_set
            else "semantic"
            if i in semantic_set
            else "keyword"
            if i in keyword_set
            else "none"
        )
        hits.append(
            Hit(
                candidate=candidates[i],
                rank=position,
                similarity=round(similarity[i], 3) if i in similarity else None,
                matched_by=matched,
            )
        )
    return hits
