"""Ask the document: grounded Q&A over one licence.

Approach (a deliberate choice for a one-card document): *full-context prompting*. Every question
is answered from the whole document at once: the image, all OCR lines (numbered so the model can
cite them), and the automatic field reading. A licence is a few hundred tokens of text, so
retrieval would add moving parts and a way to miss the answer, with nothing to gain. Context
building is isolated in `build_context` so a retriever could be slotted in for longer documents.

The model returns `found` + `citations` (OCR line ids). The server resolves ids to boxes, drops
ids it did not provide, and refuses to present an answer as sourced if no valid citation remains.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, Field

from app.schemas.api import Citation
from app.schemas.licence import SCALAR_FIELDS, Licence
from app.schemas.ocr import OcrLine
from app.services.image_io import NormalisedImage
from app.services.llm import ImagePart, LlmClient
from app.services.untrusted import escape

QA_PROMPT_VERSION = "qa-v1"

_SYSTEM_PROMPT = (Path(__file__).resolve().parent.parent / "prompts" / "qa.md").read_text()
MAX_HISTORY_TURNS = 6  # messages replayed to the model for follow-up questions
MAX_HISTORY_CHARS = 500
MAX_ANSWER_CHARS = 2000
_MAX_CONTEXT_LINES = 200


class QaModelAnswer(BaseModel):
    """What the model returns."""

    found: bool = Field(description="True only if the document itself states the answer.")
    answer: str = Field(description="One or two sentences. If not found, say it is not stated.")
    citations: list[str] = Field(
        description="Ids of the OCR lines used, e.g. ['L07']. Empty if none apply."
    )


@dataclass(frozen=True)
class HistoryTurn:
    role: str  # "user" | "assistant"
    content: str


@dataclass(frozen=True)
class QaResult:
    answer: str
    found: bool
    citations: list[Citation]

    @property
    def grounded(self) -> bool:
        """True when the answer points at at least one real line of the document."""
        return bool(self.citations)


def build_context(ocr: Sequence[OcrLine], licence: Licence | None) -> str:
    """The document, as text. This is the only place that decides what the model may rely on."""
    parts = ["<document>"]
    if ocr:
        lines = "\n".join(f"[{line.id}] {escape(line.text)}" for line in ocr[:_MAX_CONTEXT_LINES])
        parts.append(f"OCR text lines (may contain misreadings):\n{lines}")
    else:
        parts.append("OCR text lines: none available. Rely on the image.")

    reading = _describe_reading(licence)
    if reading:
        parts.append(
            "Automatic reading of the card (may contain mistakes; the image and OCR text "
            f"are authoritative):\n{reading}"
        )
    parts.append("</document>")
    return "\n\n".join(parts)


def _describe_reading(licence: Licence | None) -> str:
    if licence is None:
        return ""
    rows = [
        f"- {name.replace('_', ' ')}: {escape(getattr(licence, name).raw)}"
        for name in SCALAR_FIELDS
        if getattr(licence, name).raw
    ]
    for c in licence.vehicle_classes:
        bits = [escape(c.code.raw or "")]
        if c.note:
            bits.append(f"({escape(c.note)})")
        if c.issue_date.raw:
            bits.append(f"issued {escape(c.issue_date.raw)}")
        if c.valid_till.raw:
            bits.append(f"valid till {escape(c.valid_till.raw)}")
        rows.append("- vehicle class: " + " ".join(b for b in bits if b))
    rows += [
        f"- {escape(o.label)}: {escape(o.field.raw)}" for o in licence.other_fields if o.field.raw
    ]
    return "\n".join(rows)


def _build_prompt(context: str, question: str, history: Sequence[HistoryTurn]) -> str:
    parts = [context]
    recent = history[-MAX_HISTORY_TURNS:]
    if recent:
        convo = "\n".join(
            f"{'User' if t.role == 'user' else 'Assistant'}: {t.content[:MAX_HISTORY_CHARS]}"
            for t in recent
        )
        parts.append(f"Conversation so far (for follow-up questions only):\n{convo}")
    parts.append(f"Question: {question}")
    return "\n\n".join(parts)


def ask(
    llm: LlmClient,
    *,
    model: str,
    image: NormalisedImage | ImagePart,
    ocr: Sequence[OcrLine],
    licence: Licence | None,
    question: str,
    history: Sequence[HistoryTurn] = (),
) -> QaResult:
    picture = image if isinstance(image, ImagePart) else ImagePart(image.data, image.mime)
    raw = llm.generate_structured(
        model=model,
        system=_SYSTEM_PROMPT,
        prompt=_build_prompt(build_context(ocr, licence), question, history),
        schema=QaModelAnswer,
        image=picture,
    )
    return _resolve(raw, ocr)


def _resolve(raw: QaModelAnswer, ocr: Sequence[OcrLine]) -> QaResult:
    answer = raw.answer.strip()[:MAX_ANSWER_CHARS] or "The document does not state this."
    if not raw.found:
        return QaResult(
            answer=answer, found=False, citations=[]
        )  # nothing to cite for "not stated"

    by_id = {line.id: line for line in ocr}
    seen: set[str] = set()
    citations: list[Citation] = []
    for line_id in raw.citations:
        line = by_id.get(line_id.strip().strip("[]"))  # tolerate "[L07]"
        if line is None or line.id in seen:
            continue  # an id we never offered is a hallucinated citation: drop it
        seen.add(line.id)
        citations.append(Citation(line_id=line.id, quote=line.text, page=line.page, box=line.box))
    return QaResult(answer=answer, found=True, citations=citations)
