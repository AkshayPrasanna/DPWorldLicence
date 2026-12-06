"""Deterministic validation and date handling. No LLM involved.

Runs twice: on the AI-extracted values (to flag problems in the pre-filled form) and again on
the server when the user saves their edits. It works on the flat `LicenceValues`, where dates
are expected as ISO `YYYY-MM-DD`.

Severity: `error` blocks saving (the data is nonsensical or unparseable); `warning` is shown
and must be acknowledged but does not block (e.g. an expired licence is a real thing to record).
"""

import re
from datetime import date

from app.schemas.licence import DATE_FIELDS, ClassValues, Issue, LicenceValues

# Unanchored on purpose: a card may print "15-06-2034 (NT)". The digit look-arounds stop us from
# matching part of a longer number.
_NUMERIC_DATE = re.compile(r"(?<!\d)(\d{1,4})[\s\-/.](\d{1,2})[\s\-/.](\d{1,4})(?!\d)")
_NAMED_MONTH_DATE = re.compile(r"(?<!\d)(\d{1,2})[\s\-/.]([A-Za-z]{3,9})[\s\-/.,]+(\d{4})(?!\d)")
_MONTHS = {
    m: i
    for i, m in enumerate(
        ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1
    )
}

# Indian DL numbers: 2-letter state code, 2-digit RTO code, 4-digit year, 7-digit serial.
_IN_LICENCE_NUMBER = re.compile(r"^[A-Z]{2}\d{13}$")

MIN_DRIVING_AGE = 16
REQUIRED_FIELDS = ("full_name", "licence_number", "date_of_birth", "date_of_expiry")


def parse_date(raw: str | None, order: str = "DMY") -> date | None:
    """Parse a printed date.

    Qualifiers around the date are ignored ("15-06-2034 (NT)"), but text containing two dates is
    ambiguous and rejected. Two-digit years are rejected rather than guessed.
    """
    if not raw:
        return None
    found = [("named", m) for m in _NAMED_MONTH_DATE.finditer(raw)]
    found += [("numeric", m) for m in _NUMERIC_DATE.finditer(raw)]
    if len(found) != 1:
        return None
    kind, m = found[0]

    if kind == "named":
        month = _MONTHS.get(m.group(2)[:3].lower())
        return _safe_date(int(m.group(3)), month, int(m.group(1))) if month else None

    a, b, c = m.groups()
    if len(a) == 4:  # year first, unambiguous
        return _safe_date(int(a), int(b), int(c))
    if len(c) != 4:
        return None
    if order == "MDY":
        return _safe_date(int(c), int(a), int(b))
    return _safe_date(int(c), int(b), int(a))  # DMY (default)


def _safe_date(year: int, month: int | None, day: int) -> date | None:
    try:
        return date(year, month or 0, day)
    except ValueError:
        return None


def _iso(value: str | None) -> date | None:
    """The form stores strict ISO dates."""
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def normalise_licence_number(value: str | None) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", value or "").upper()


def licence_key(value: str | None) -> str | None:
    """The identity of a licence number for duplicate detection.

    "MH12 20190001234", "mh12-2019-0001234" and "MH1220190001234" are the same licence, so spacing,
    punctuation and case are ignored. A blank number has no identity (None), so documents without a
    number never collide with each other.
    """
    return normalise_licence_number(value) or None


def validate(values: LicenceValues, today: date | None = None) -> list[Issue]:
    today = today or date.today()
    issues: list[Issue] = []

    for name in REQUIRED_FIELDS:
        if not (getattr(values, name) or "").strip():
            issues.append(
                Issue(
                    severity="warning",
                    field=name,
                    code="MISSING_FIELD",
                    message=f"{_label(name)} was not found. Add it if it is on the licence.",
                )
            )
    if not any((c.code or "").strip() for c in values.vehicle_classes):
        issues.append(
            Issue(
                severity="warning",
                field="vehicle_classes",
                code="MISSING_FIELD",
                message="No vehicle class was found. Add it if it is on the licence.",
            )
        )

    parsed: dict[str, date | None] = {}
    for name in DATE_FIELDS:
        raw = getattr(values, name)
        parsed[name] = _iso(raw)
        if raw and parsed[name] is None:
            issues.append(_unparseable(name, raw))

    dob, issued, expiry = (parsed[n] for n in DATE_FIELDS)

    if dob and dob > today:
        issues.append(_err("date_of_birth", "DOB_IN_FUTURE", "Date of birth is in the future."))
    if issued and issued > today:
        issues.append(_err("date_of_issue", "ISSUE_IN_FUTURE", "Date of issue is in the future."))
    if issued and expiry and expiry < issued:
        issues.append(
            _err("date_of_expiry", "EXPIRY_BEFORE_ISSUE", "Expiry date is before the issue date.")
        )
    if expiry and expiry < today:
        issues.append(
            Issue(
                severity="warning",
                field="date_of_expiry",
                code="LICENCE_EXPIRED",
                message=f"This licence expired on {expiry.isoformat()}.",
            )
        )
    if dob and issued and _years_between(dob, issued) < MIN_DRIVING_AGE:
        issues.append(
            Issue(
                severity="warning",
                field="date_of_issue",
                code="ISSUED_UNDER_AGE",
                message=f"The holder would have been under {MIN_DRIVING_AGE} at the issue date.",
            )
        )

    number = values.licence_number
    if number and not _IN_LICENCE_NUMBER.match(normalise_licence_number(number)):
        issues.append(
            Issue(
                severity="warning",
                field="licence_number",
                code="LICENCE_NUMBER_FORMAT",
                message="This does not match the usual Indian format (e.g. MH12 2019 0001234). "
                "Check for typing or OCR mistakes.",
            )
        )

    for i, cls in enumerate(values.vehicle_classes):
        issues.extend(_validate_class(i, cls))

    return issues


def _validate_class(index: int, cls: ClassValues) -> list[Issue]:
    issues: list[Issue] = []
    start, end = _iso(cls.issue_date), _iso(cls.valid_till)
    for attr, raw, parsed in (
        ("issue_date", cls.issue_date, start),
        ("valid_till", cls.valid_till, end),
    ):
        if raw and parsed is None:
            issues.append(_unparseable(f"vehicle_classes[{index}].{attr}", raw))
    if start and end and end < start:
        issues.append(
            _err(
                f"vehicle_classes[{index}].valid_till",
                "CLASS_EXPIRY_BEFORE_ISSUE",
                "Class validity ends before it starts.",
            )
        )
    return issues


def _years_between(earlier: date, later: date) -> int:
    years = later.year - earlier.year
    if (later.month, later.day) < (earlier.month, earlier.day):
        years -= 1
    return years


def _err(field: str, code: str, message: str) -> Issue:
    return Issue(severity="error", field=field, code=code, message=message)


def _unparseable(field: str, raw: str) -> Issue:
    return _err(field, "DATE_UNPARSEABLE", f"'{raw}' is not a valid date. Use YYYY-MM-DD.")


def _label(name: str) -> str:
    return name.replace("_", " ").capitalize()
