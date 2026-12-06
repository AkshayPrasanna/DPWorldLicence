from app.schemas.licence import LicenceRead
from app.services.assemble import assemble
from app.services.validation import validate
from tests.fixtures import fr, make_line, sample1_read


def read_with_expiry(raw: str) -> LicenceRead:
    read = sample1_read()
    read.date_of_expiry = fr(raw)
    return read


def test_a_date_with_a_qualifier_still_normalises_and_keeps_what_was_printed():
    ocr = [make_line("L01", "Valid Till: 15-06-2034 (NT)", y0=0.2)]

    licence = assemble(read_with_expiry("15-06-2034 (NT)"), ocr)

    assert licence.date_of_expiry.value == "2034-06-15"
    assert licence.date_of_expiry.raw == "15-06-2034 (NT)"
    assert licence.date_of_expiry.status in {"verified", "partial"}
    assert not [i for i in validate(licence.to_values()) if i.field == "date_of_expiry"]


def test_a_truly_unparseable_date_is_kept_as_printed_and_flagged():
    licence = assemble(read_with_expiry("sometime in 2034"), [])

    assert licence.date_of_expiry.value == "sometime in 2034"
    issues = validate(licence.to_values())
    assert [i.code for i in issues if i.field == "date_of_expiry"] == ["DATE_UNPARSEABLE"]
