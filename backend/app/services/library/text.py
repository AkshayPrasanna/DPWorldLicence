"""A saved licence as plain text: what gets indexed, and what the answering model reads.

One licence is one chunk. A card is a few hundred characters and every value on it only means
something next to its label and its holder, so splitting it further would separate a date from
the name it belongs to and make retrieval worse, not better.
"""

from app.schemas.licence import LicenceValues

_LABELS = (
    ("full_name", "Holder"),
    ("licence_number", "Licence number"),
    ("guardian_name", "Son/daughter/wife of"),
    ("date_of_birth", "Date of birth"),
    ("date_of_issue", "Date of issue"),
    ("date_of_expiry", "Date of expiry"),
    ("issuing_authority", "Issuing authority"),
    ("blood_group", "Blood group"),
    ("restrictions", "Restrictions"),
    ("address", "Address"),
)


def licence_text(values: LicenceValues) -> str:
    rows = [
        f"{label}: {value}" for name, label in _LABELS if (value := getattr(values, name, None))
    ]
    for c in values.vehicle_classes:
        parts = [c.code or "?"]
        if c.note:
            parts.append(f"({c.note})")
        if c.issue_date:
            parts.append(f"issued {c.issue_date}")
        if c.valid_till:
            parts.append(f"valid till {c.valid_till}")
        rows.append("Vehicle class: " + " ".join(parts))
    rows += [f"{o.label}: {o.value}" for o in values.other_fields if o.value]
    return "\n".join(rows)
