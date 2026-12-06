"""Stateless validation, so the form can show the same issues the server enforces on save."""

from fastapi import APIRouter

from app.schemas.licence import Issue, LicenceValues
from app.services.validation import validate

router = APIRouter(prefix="/api/validate", tags=["validation"])


@router.post("", response_model=list[Issue])
def validate_values(values: LicenceValues) -> list[Issue]:
    return validate(values)
