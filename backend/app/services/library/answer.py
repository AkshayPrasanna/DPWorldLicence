"""Ask your licences: retrieval-augmented answers across everything the user has saved.

Why retrieval here and not for a single card (see services/qa.py): one licence always fits in the
prompt, so there is nothing to retrieve. A *library* of licences is different: no one licence
holds the answer to "who holds an HMV class?", and the library keeps growing. So we index every
saved licence, retrieve the relevant ones for each question, and let the model answer from only
those, citing which licence each fact came from.

Steps: sync the index -> (big libraries only) turn the question into hard filters -> hybrid
retrieval -> generate from the retrieved licences -> resolve citations against what was shown.
"""

import logging
from collections.abc import Sequence
from datetime import UTC, date, datetime
from pathlib import Path

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.schemas.library import (
    LibraryAnswer,
    LibraryCitation,
    RetrievalInfo,
    RetrievedLicence,
)
from app.services.library.embeddings import Embedder
from app.services.library.index import LibraryItem, load_items, sync_index
from app.services.library.planning import apply_plan, plan_question
from app.services.library.retrieval import Candidate, Hit, rank
from app.services.llm import LlmClient
from app.services.untrusted import escape

logger = logging.getLogger(__name__)

LIBRARY_QA_PROMPT_VERSION = "library-qa-v1"
_PROMPT_DIR = Path(__file__).resolve().parent.parent.parent / "prompts"
_SYSTEM_PROMPT = (_PROMPT_DIR / "library_qa.md").read_text()
MAX_ANSWER_CHARS = 2000

EMPTY_LIBRARY = "You have no saved licences yet. Save a licence, then ask questions across them."


class LibraryModelAnswer(BaseModel):
    """What the model returns."""

    found: bool = Field(description="True only if the licences shown answer the question.")
    answer: str = Field(description="One to three sentences, or a short list. No preamble.")
    citations: list[str] = Field(
        description="Refs of the licences used, e.g. ['R1', 'R3']. Empty if none apply."
    )


def ask_library(
    db: Session,
    *,
    llm: LlmClient,
    embedder: Embedder | None,
    session_id: str,
    question: str,
    model: str,
    top_k: int,
    today: date | None = None,
) -> LibraryAnswer:
    today = today or datetime.now(UTC).date()
    items = load_items(db, session_id)
    if not items:  # nothing to search: no point calling a model
        return _empty(EMPTY_LIBRARY, total=0)

    entries = sync_index(db, session_id, items, embedder)

    # Only big libraries need hard filters: a small one is shown to the model in full.
    matching, filters = items, []
    if len(items) > top_k:
        try:
            matching, filters = apply_plan(
                items, plan_question(llm, model=model, question=question, today=today)
            )
        except AppError as exc:
            logger.warning("Could not plan filters, searching everything: %s", exc.code.value)
        if not matching:
            described = " and ".join(filters)
            return _empty(
                f"None of your {len(items)} saved licences match: {described}.",
                total=len(items),
                found=True,
                filters=filters,
            )

    candidates = [
        Candidate(i.document_id, i.text, i.values.licence_number, entries[i.document_id].embedding)
        for i in matching
        if i.document_id in entries
    ]
    query_vector = _embed_query(embedder, question)
    hits = rank(question, candidates, query_vector, top_k)

    by_id = {i.document_id: i for i in items}
    refs = {f"R{h.rank}": h for h in hits}
    raw = llm.generate_structured(
        model=model,
        system=_SYSTEM_PROMPT,
        prompt=_build_prompt(
            question,
            hits,
            by_id,
            total=len(items),
            matching=len(matching),
            filters=filters,
            today=today,
        ),
        schema=LibraryModelAnswer,
    )

    citations = [] if not raw.found else _resolve(raw.citations, refs, by_id)
    retrieval = RetrievalInfo(
        total=len(items),
        matching=len(matching),
        shown=len(hits),
        complete=len(hits) == len(matching),
        semantic=query_vector is not None and any(h.similarity is not None for h in hits),
        filters=filters,
        retrieved=[_retrieved(h, by_id) for h in hits],
    )
    return LibraryAnswer(
        answer=raw.answer.strip()[:MAX_ANSWER_CHARS] or "The saved licences do not state this.",
        found=raw.found,
        grounded=bool(citations),
        citations=citations,
        retrieval=retrieval,
    )


def _embed_query(embedder: Embedder | None, question: str) -> list[float] | None:
    if embedder is None:
        return None
    try:
        return embedder.embed_query(question)
    except AppError as exc:  # keyword search still works, so degrade instead of failing
        logger.warning("Could not embed the question, using keyword search: %s", exc.code.value)
        return None


def _build_prompt(
    question: str,
    hits: Sequence[Hit],
    by_id: dict[str, LibraryItem],
    *,
    total: int,
    matching: int,
    filters: Sequence[str],
    today: date,
) -> str:
    header = [f"Today's date: {today.isoformat()}", f"Saved licences in the library: {total}."]
    if filters:
        header.append(
            f"Filters already applied exactly by the system: {'; '.join(filters)}. "
            f"Licences satisfying them: {matching}."
        )
    if len(hits) < matching:
        header.append(
            f"Shown below: the {len(hits)} most relevant of {matching}. "
            f"{matching - len(hits)} matching licences are NOT shown."
        )
    else:
        header.append(f"Shown below: all {len(hits)}.")
    cards = "\n\n".join(f"[R{h.rank}]\n{escape(by_id[h.candidate.document_id].text)}" for h in hits)
    return f"<licences>\n{chr(10).join(header)}\n\n{cards}\n</licences>\n\nQuestion: {question}"


def _resolve(
    cited: Sequence[str], refs: dict[str, Hit], by_id: dict[str, LibraryItem]
) -> list[LibraryCitation]:
    """Keep only citations of licences the model was actually shown (others are hallucinated)."""
    seen: set[str] = set()
    out: list[LibraryCitation] = []
    for ref in cited:
        key = ref.strip().strip("[]").upper()
        hit = refs.get(key)
        if hit is None or key in seen:
            continue
        seen.add(key)
        out.append(_citation(key, by_id[hit.candidate.document_id]))
    return out


def _citation(ref: str, item: LibraryItem) -> LibraryCitation:
    v = item.values
    return LibraryCitation(
        ref=ref,
        document_id=item.document_id,
        holder=v.full_name,
        licence_number=v.licence_number,
        date_of_expiry=v.date_of_expiry,
    )


def _retrieved(hit: Hit, by_id: dict[str, LibraryItem]) -> RetrievedLicence:
    base = _citation(f"R{hit.rank}", by_id[hit.candidate.document_id])
    return RetrievedLicence(
        **base.model_dump(),
        rank=hit.rank,
        similarity=hit.similarity,
        matched_by=hit.matched_by,
    )


def _empty(
    message: str, *, total: int, found: bool = False, filters: list[str] | None = None
) -> LibraryAnswer:
    return LibraryAnswer(
        answer=message,
        found=found,
        grounded=False,
        citations=[],
        retrieval=RetrievalInfo(
            total=total,
            matching=0,
            shown=0,
            complete=True,
            semantic=False,
            filters=filters or [],
            retrieved=[],
        ),
    )
