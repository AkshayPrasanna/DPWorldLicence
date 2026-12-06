"""Request/response models for the HTTP API. The OpenAPI spec generated from these is what the
frontend's TypeScript types are built from."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.schemas.licence import Issue, Licence, LicenceValues
from app.schemas.ocr import Box

# extracted:         one licence was read; `extraction` is set.
# multiple_licences: the image holds several cards; `candidates` is set, the user must pick one.
# manual_entry:      automatic reading was unavailable; `extraction` holds a blank form + `notice`.
Outcome = Literal["extracted", "multiple_licences", "manual_entry"]


class DocumentOut(BaseModel):
    id: str
    width: int
    height: int
    created_at: datetime
    saved: bool
    parent_id: str | None = None
    image_url: str


class ExtractionOut(BaseModel):
    licence: Licence
    issues: list[Issue]
    model: str
    prompt_version: str
    ocr_available: bool
    escalated: bool


class DocumentState(BaseModel):
    """Everything the UI needs to show a document. Returned by upload, select and GET."""

    outcome: Outcome
    document: DocumentOut
    extraction: ExtractionOut | None = None
    candidates: list[Box] | None = None
    notice: str | None = None
    saved_values: LicenceValues | None = None
    saved_at: datetime | None = None


class SelectRequest(BaseModel):
    index: int = Field(ge=0, description="Index into the candidates list returned by the upload.")


class SaveRequest(BaseModel):
    values: LicenceValues
    acknowledged_warnings: bool = Field(
        default=False, description="Must be true to save while warnings are outstanding."
    )


class SaveResponse(BaseModel):
    saved_at: datetime
    changed_fields: list[str]  # which fields the user changed relative to the AI reading
    issues: list[Issue]


# needs_selection: an image with several licences that the user has not picked from yet.
# manual_entry:    automatic reading was unavailable; a blank form.
# extracted:       a licence that was read.
DocumentKind = Literal["extracted", "manual_entry", "needs_selection"]


class DocumentSummary(BaseModel):
    """One row of the licence list in the sidebar."""

    id: str
    created_at: datetime
    saved: bool
    kind: DocumentKind
    full_name: str | None  # the saved (corrected) name if saved, otherwise the AI reading
    licence_number: str | None
    date_of_expiry: str | None
    expires_at: datetime | None = None  # drafts only: removed at this time unless saved
    parent_id: str | None = None
    image_url: str


# ---- Chat --------------------------------------------------------------------------------------

Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class ChatRequest(BaseModel):
    question: Question


class Citation(BaseModel):
    """A line of the document that supports an answer, with where to highlight it."""

    line_id: str
    quote: str
    page: int
    box: Box


class ChatAnswer(BaseModel):
    message_id: int
    answer: str
    found: bool = Field(description="False means the document does not state the answer.")
    grounded: bool = Field(description="True when at least one citation points at the document.")
    citations: list[Citation]


class ChatMessageOut(BaseModel):
    id: int
    role: Literal["user", "assistant"]
    content: str
    found: bool | None = None
    citations: list[Citation] = []
    created_at: datetime
