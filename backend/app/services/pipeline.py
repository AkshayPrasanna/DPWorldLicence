"""The extraction pipeline: OCR -> Gemini -> assemble (normalise + ground) -> validate.

Possible outcomes for one image:
  * "extracted"          a single licence was read; `licence` and `issues` are set.
  * "multiple_licences"  several cards are in the image; `candidates` holds one box per card so
                         the user can pick one (the chosen crop is re-run with expect_single=True).
Anything else raises `AppError` (NOT_A_LICENCE, LLM_*), which the API turns into a clear message.

Resilience: if OCR is unavailable we carry on with the model alone (no verification, no OCR
boxes); if the primary model returns unusable output, or a poor read, we try the escalation
model once when one is configured.
"""

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from app.core.errors import AppError, ErrorCode
from app.schemas.licence import ExtractionResponse, Issue, Licence
from app.schemas.ocr import Box, OcrLine
from app.services.assemble import assemble
from app.services.extraction import EXTRACTION_PROMPT_VERSION, extract
from app.services.image_io import NormalisedImage
from app.services.llm import LlmClient
from app.services.ocr import run_ocr
from app.services.validation import validate

MAX_CANDIDATES = 4
MIN_CANDIDATE_AREA = 0.05  # fraction of the image; smaller boxes are treated as noise
POOR_READ_MISSING = 3  # this many missing required fields triggers one escalation retry

OcrFn = Callable[[bytes], list[OcrLine]]


@dataclass
class PipelineResult:
    outcome: Literal["extracted", "multiple_licences"]
    ocr: list[OcrLine]
    ocr_available: bool
    model: str
    prompt_version: str
    latency_ms: int
    licence: Licence | None = None
    issues: list[Issue] = field(default_factory=list)
    candidates: list[Box] = field(default_factory=list)
    escalated: bool = False
    raw: dict | None = None  # what the model returned, for traceability


def process_image(
    image: NormalisedImage,
    *,
    llm: LlmClient,
    extraction_model: str,
    escalation_model: str | None = None,
    expect_single: bool = False,
    ocr_fn: OcrFn = run_ocr,
    today: date | None = None,
) -> PipelineResult:
    started = time.perf_counter()

    ocr, ocr_available = _read_ocr(image, ocr_fn)

    def call(model: str, single: bool) -> ExtractionResponse:
        return extract(llm, model=model, image=image, ocr=ocr, expect_single=single)

    model, escalated = extraction_model, False
    try:
        response = call(model, expect_single)
    except AppError as exc:
        if exc.code != ErrorCode.LLM_BAD_OUTPUT or not escalation_model:
            raise
        model, escalated = escalation_model, True
        response = call(model, expect_single)

    if not response.is_driving_licence:
        raise AppError(ErrorCode.NOT_A_LICENCE, "This does not look like a driving licence.")

    single = expect_single  # once true, every further call asks for one licence
    if not single and response.licence_count >= 2:
        candidates = _usable_candidates(response)
        if candidates:
            return PipelineResult(
                outcome="multiple_licences",
                ocr=ocr,
                ocr_available=ocr_available,
                model=model,
                prompt_version=EXTRACTION_PROMPT_VERSION,
                latency_ms=_elapsed_ms(started),
                candidates=candidates,
                escalated=escalated,
                raw=response.model_dump(),
            )
        # Count said "several" but the boxes are unusable: read it as a single licence instead.
        single = True
        response = call(model, single)

    licence, issues = _build(response, ocr, today)

    if escalation_model and not escalated and _missing_count(issues) >= POOR_READ_MISSING:
        retry = call(escalation_model, single)
        if retry.is_driving_licence and retry.licence is not None:
            retry_licence, retry_issues = _build(retry, ocr, today)
            if _missing_count(retry_issues) < _missing_count(issues):
                response, licence, issues = retry, retry_licence, retry_issues
                model, escalated = escalation_model, True

    return PipelineResult(
        outcome="extracted",
        ocr=ocr,
        ocr_available=ocr_available,
        model=model,
        prompt_version=EXTRACTION_PROMPT_VERSION,
        latency_ms=_elapsed_ms(started),
        licence=licence,
        issues=issues,
        escalated=escalated,
        raw=response.model_dump(),
    )


def _read_ocr(image: NormalisedImage, ocr_fn: OcrFn) -> tuple[list[OcrLine], bool]:
    try:
        return ocr_fn(image.data), True
    except AppError as exc:
        if exc.code != ErrorCode.OCR_UNAVAILABLE:
            raise
        return [], False  # degrade: model-only reading, nothing can be verified


def _build(
    response: ExtractionResponse, ocr: Sequence[OcrLine], today: date | None
) -> tuple[Licence, list[Issue]]:
    if response.licence is None:
        raise AppError(ErrorCode.LLM_BAD_OUTPUT, "The AI did not return a licence.")
    licence = assemble(response.licence, ocr)
    return licence, validate(licence.to_values(), today)


def _missing_count(issues: Sequence[Issue]) -> int:
    return sum(1 for i in issues if i.code == "MISSING_FIELD")


def _usable_candidates(response: ExtractionResponse) -> list[Box]:
    boxes = [Box.from_box_2d(b) for b in response.licence_boxes]
    boxes = [b for b in boxes if b and (b.x1 - b.x0) * (b.y1 - b.y0) >= MIN_CANDIDATE_AREA]
    if not 2 <= len(boxes) <= MAX_CANDIDATES:
        return []
    return sorted(boxes, key=lambda b: (round(b.y0 * 10), b.x0))  # reading order


def _elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)
