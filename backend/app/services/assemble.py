"""Turn the model's raw reading into the UI-facing `Licence`: normalise values, ground in OCR.

Pure functions only (no I/O), so the whole step is testable with fixture OCR output.
"""

from collections.abc import Sequence

from app.schemas.licence import (
    DATE_FIELDS,
    ClassRead,
    Field_,
    FieldRead,
    Licence,
    LicenceRead,
    OtherField,
    OtherRead,
    VehicleClass,
)
from app.schemas.ocr import Box, OcrLine
from app.services.grounding import ground_lines
from app.services.validation import parse_date


def assemble(read: LicenceRead, ocr: Sequence[OcrLine]) -> Licence:
    order = read.date_order or "DMY"

    def field(source: FieldRead, *, is_date: bool = False) -> Field_:
        return _build_field(source, ocr, order if is_date else None)

    scalars = {
        name: field(getattr(read, name), is_date=name in DATE_FIELDS)
        for name in (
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
    }
    return Licence(
        **scalars,
        vehicle_classes=[_build_class(c, ocr, order) for c in read.vehicle_classes if _has_code(c)],
        other_fields=[_build_other(o, ocr) for o in read.other_fields if _has_value(o.value)],
        date_order=order,
    )


def _build_class(c: ClassRead, ocr: Sequence[OcrLine], order: str) -> VehicleClass:
    return VehicleClass(
        code=_build_field(c.code, ocr, None),
        issue_date=_build_field(c.issue_date, ocr, order),
        valid_till=_build_field(c.valid_till, ocr, order),
        note=(c.note or "").strip() or None,
    )


def _build_other(o: OtherRead, ocr: Sequence[OcrLine]) -> OtherField:
    return OtherField(label=o.label.strip(), field=_build_field(o.value, ocr, None))


def _has_code(c: ClassRead) -> bool:
    return _has_value(c.code)


def _has_value(f: FieldRead) -> bool:
    return bool(f.raw and f.raw.strip())


def _build_field(source: FieldRead, ocr: Sequence[OcrLine], date_order: str | None) -> Field_:
    raw = " ".join(source.raw.split()) if source.raw else None
    if not raw:
        return Field_(value=None, raw=None, status="missing")

    value = raw
    if date_order is not None:
        parsed = parse_date(raw, date_order)
        value = parsed.isoformat() if parsed else raw  # unparseable stays raw -> validator flags it

    grounding = ground_lines(source.lines or [raw], ocr)
    if grounding and grounding.boxes:
        return Field_(
            value=value,
            raw=raw,
            boxes=grounding.boxes,
            box_source="ocr",
            status=grounding.status,  # type: ignore[arg-type]
            confidence=round(grounding.score / 100, 3),
        )

    # OCR could not locate it. Fall back to the model's own box, but never call it verified.
    model_box = Box.from_box_2d(source.box_2d)
    return Field_(
        value=value,
        raw=raw,
        boxes=[model_box] if model_box else [],
        box_source="model" if model_box else "none",
        status="unverified",
        confidence=round(grounding.score / 100, 3) if grounding else None,
    )
