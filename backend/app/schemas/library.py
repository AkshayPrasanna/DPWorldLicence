"""API models for "Ask your licences": the answer, what supports it, and how it was found."""

from typing import Literal

from pydantic import BaseModel

from app.schemas.api import Question


class LibraryRequest(BaseModel):
    question: Question


class LibraryCitation(BaseModel):
    """A saved licence that supports an answer. The UI links it to that licence's page."""

    ref: str
    document_id: str
    holder: str | None
    licence_number: str | None
    date_of_expiry: str | None


class RetrievedLicence(LibraryCitation):
    """A licence the answering model was shown, with how it ranked."""

    rank: int
    similarity: float | None  # cosine similarity to the question; None without embeddings
    matched_by: Literal["both", "semantic", "keyword", "none"]


class RetrievalInfo(BaseModel):
    """How the answer was found, so a reader can tell what it did and did not look at."""

    total: int  # saved licences in the library
    matching: int  # left after the question's hard filters (== total when there are none)
    shown: int  # given to the model
    complete: bool  # True when every matching licence was shown
    semantic: bool  # False when the search used keywords only (embeddings unavailable)
    filters: list[str]  # human-readable, e.g. "expires before 2030-01-01"
    retrieved: list[RetrievedLicence]


class LibraryAnswer(BaseModel):
    answer: str
    found: bool  # False: the saved licences do not state the answer
    grounded: bool  # True when at least one real licence is cited
    citations: list[LibraryCitation]
    retrieval: RetrievalInfo
