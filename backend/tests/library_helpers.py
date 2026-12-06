"""Build saved licences directly in the database (no upload, no model) for library tests."""

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.db.models import Document, Record
from app.schemas.licence import ClassValues, LicenceValues


def values(
    name: str,
    number: str,
    expiry: str | None = "2034-06-15",
    classes: tuple[str, ...] = ("LMV",),
    blood: str | None = "O+",
    **extra,
) -> LicenceValues:
    return LicenceValues(
        full_name=name,
        licence_number=number,
        date_of_birth="1990-08-12",
        date_of_issue="2019-06-16",
        date_of_expiry=expiry,
        blood_group=blood,
        vehicle_classes=[ClassValues(code=c) for c in classes],
        **extra,
    )


def add_saved(
    db: Session, session_id: str, vals: LicenceValues, *, saved_at: datetime | None = None
) -> str:
    """Insert a saved licence (document + record) and return its id."""
    doc_id = uuid.uuid4().hex
    db.add(
        Document(
            id=doc_id,
            session_id=session_id,
            image_key=f"{uuid.uuid4().hex}.jpg",
            sha256=uuid.uuid4().hex,
            mime="image/jpeg",
            width=10,
            height=10,
        )
    )
    db.flush()
    db.add(
        Record(
            document_id=doc_id,
            extracted_json={},
            corrected_json=vals.model_dump(),
            diff_json={},
            saved_at=saved_at or datetime.now(UTC),
        )
    )
    db.commit()
    return doc_id
