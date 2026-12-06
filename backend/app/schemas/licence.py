"""Licence schemas, in three layers.

1. `*Read`   - the contract Gemini fills in (what it *read*, as printed, plus where it saw it).
2. `Licence` - the same data after normalisation and grounding: each field carries its value,
               the printed text, bounding boxes and a verification status. Sent to the UI.
3. `LicenceValues` - the flat, editable form (ISO dates, plain strings). This is what the user
               edits and saves, and what the validator checks. `Licence.to_values()` bridges 2 -> 3.

Fields cover both sample layouts (Maharashtra smart card, Delhi card). Anything else printed on
a card goes into `other_fields` so nothing is dropped. Class names are kept exactly as printed.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator

from app.schemas.ocr import Box

# ---- 1. What the model returns -----------------------------------------------------------------


class FieldRead(BaseModel):
    raw: str | None = Field(description="Value exactly as printed on the card, or null if absent.")
    lines: list[str] = Field(
        description="The printed text line(s) the value spans, in order, exactly as printed. "
        "For a single-line value this is just [raw]. Empty if the value is absent."
    )
    box_2d: list[int] | None = Field(
        description="[ymin, xmin, ymax, xmax] on a 0-1000 scale around the VALUE text only "
        "(not its label), or null if absent."
    )

    @classmethod
    def absent(cls) -> "FieldRead":
        return cls(raw=None, lines=[], box_2d=None)


class ClassRead(BaseModel):
    code: FieldRead = Field(description="Class of vehicle code as printed, e.g. LMV. No qualifier.")
    issue_date: FieldRead = Field(description="Per-class date of issue if the card prints one.")
    valid_till: FieldRead = Field(description="Per-class validity end date if printed.")
    note: str | None = Field(description="Printed qualifier next to the class, e.g. NT. Else null.")


class OtherRead(BaseModel):
    label: str = Field(description="The printed label, e.g. 'Form'.")
    value: FieldRead


class LicenceRead(BaseModel):
    full_name: FieldRead
    guardian_name: FieldRead = Field(description="Value of the 'S/D/W of' (son/daughter/wife of).")
    licence_number: FieldRead
    date_of_birth: FieldRead
    date_of_issue: FieldRead
    date_of_expiry: FieldRead = Field(description="The 'Valid Till' date for the licence overall.")
    address: FieldRead
    issuing_authority: FieldRead = Field(description="E.g. the RTO or department that issued it.")
    blood_group: FieldRead
    restrictions: FieldRead
    vehicle_classes: list[ClassRead]
    other_fields: list[OtherRead] = Field(
        description="Other printed information not covered above (form references, validity type, "
        "endorsements, ...). Do not repeat fields above."
    )
    date_order: Literal["DMY", "MDY", "YMD"] | None = Field(
        description="Order of day/month/year in the printed dates, if determinable."
    )


class ExtractionResponse(BaseModel):
    """Everything returned by one extraction call."""

    is_driving_licence: bool = Field(
        description="True if the image shows at least one driving licence, even when several "
        "cards are visible. False only if it contains no driving licence at all."
    )
    licence_count: int = Field(description="How many separate licence cards are visible.")
    licence_boxes: list[list[int]] = Field(
        description="One [ymin, xmin, ymax, xmax] (0-1000) box per visible licence card."
    )
    licence: LicenceRead | None = Field(
        description="The extracted licence. Null if there is no driving licence at all, or if more "
        "than one licence card is visible (is_driving_licence stays true in that case)."
    )


# ---- 2. Normalised + grounded ------------------------------------------------------------------

FieldStatus = Literal["verified", "partial", "unverified", "missing"]
BoxSource = Literal["ocr", "model", "none"]


class Field_(BaseModel):
    """A single extracted value with its evidence. (Trailing underscore avoids pydantic's Field.)"""

    value: str | None  # what the form shows; dates are ISO-8601 when parseable
    raw: str | None  # exactly as printed
    boxes: list[Box] = []
    box_source: BoxSource = "none"
    status: FieldStatus = "missing"
    confidence: float | None = None  # OCR match score 0-1, when matched
    page: int = 1


class VehicleClass(BaseModel):
    code: Field_
    issue_date: Field_
    valid_till: Field_
    note: str | None = None


class OtherField(BaseModel):
    label: str
    field: Field_


class Licence(BaseModel):
    full_name: Field_
    guardian_name: Field_
    licence_number: Field_
    date_of_birth: Field_
    date_of_issue: Field_
    date_of_expiry: Field_
    address: Field_
    issuing_authority: Field_
    blood_group: Field_
    restrictions: Field_
    vehicle_classes: list[VehicleClass]
    other_fields: list[OtherField]
    date_order: Literal["DMY", "MDY", "YMD"] = "DMY"

    @classmethod
    def empty(cls) -> "Licence":
        """An all-missing licence: the blank form shown when automatic reading is unavailable."""
        return cls(
            **{name: Field_(value=None, raw=None) for name in SCALAR_FIELDS},
            vehicle_classes=[],
            other_fields=[],
        )

    def to_values(self) -> "LicenceValues":
        def clip(value: str | None) -> str | None:
            # Model output is untrusted too: an absurdly long value must not break the form model.
            return value[:MAX_TEXT] if value else value

        return LicenceValues(
            **{name: clip(getattr(self, name).value) for name in SCALAR_FIELDS},
            vehicle_classes=[
                ClassValues(
                    code=clip(c.code.value),
                    issue_date=clip(c.issue_date.value),
                    valid_till=clip(c.valid_till.value),
                    note=clip(c.note),
                )
                for c in self.vehicle_classes[:MAX_ROWS]
            ],
            other_fields=[
                OtherValues(label=o.label[:200] or "Other", value=clip(o.field.value))
                for o in self.other_fields[:MAX_ROWS]
            ],
        )


# ---- 3. The editable / saved form --------------------------------------------------------------

SCALAR_FIELDS = (
    "full_name",
    "guardian_name",
    "licence_number",
    "date_of_birth",
    "date_of_issue",
    "date_of_expiry",
    "address",
    "issuing_authority",
    "blood_group",
    "restrictions",
)
DATE_FIELDS = ("date_of_birth", "date_of_issue", "date_of_expiry")


MAX_TEXT = 1000
MAX_ROWS = 30

# User-supplied text is trimmed and bounded, and blank means "no value".
Text = Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=MAX_TEXT)]


def _blank_to_none(value: str | None) -> str | None:
    return value or None


class ClassValues(BaseModel):
    code: Text = None
    issue_date: Text = None  # ISO yyyy-mm-dd
    valid_till: Text = None
    note: Text = None

    _blank = field_validator("*", mode="after")(_blank_to_none)


class OtherValues(BaseModel):
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    value: Text = None

    _blank = field_validator("value", mode="after")(_blank_to_none)


class LicenceValues(BaseModel):
    full_name: Text = None
    guardian_name: Text = None
    licence_number: Text = None
    date_of_birth: Text = None  # ISO yyyy-mm-dd
    date_of_issue: Text = None
    date_of_expiry: Text = None
    address: Text = None
    issuing_authority: Text = None
    blood_group: Text = None
    restrictions: Text = None
    vehicle_classes: list[ClassValues] = Field(default=[], max_length=MAX_ROWS)
    other_fields: list[OtherValues] = Field(default=[], max_length=MAX_ROWS)

    _blank = field_validator(*SCALAR_FIELDS, mode="after")(_blank_to_none)


# ---- Validation output -------------------------------------------------------------------------


class Issue(BaseModel):
    severity: Literal["error", "warning"]  # errors block saving; warnings need acknowledgement
    field: str  # e.g. "date_of_expiry" or "vehicle_classes[0].valid_till"
    code: str
    message: str
