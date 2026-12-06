from datetime import date

import pytest

from app.schemas.licence import ClassValues, LicenceValues
from app.services.validation import normalise_licence_number, parse_date, validate

TODAY = date(2026, 12, 5)


@pytest.mark.parametrize(
    ("raw", "order", "expected"),
    [
        ("16-06-2019", "DMY", date(2019, 6, 16)),
        ("16/06/2019", "DMY", date(2019, 6, 16)),
        ("16.06.2019", "DMY", date(2019, 6, 16)),
        ("16 06 2019", "DMY", date(2019, 6, 16)),
        ("2019-06-16", "DMY", date(2019, 6, 16)),  # year-first is unambiguous
        ("06/16/2019", "MDY", date(2019, 6, 16)),
        ("01-02-2020", "DMY", date(2020, 2, 1)),
        ("01-02-2020", "MDY", date(2020, 1, 2)),
        ("12 Aug 1990", "DMY", date(1990, 8, 12)),
        ("12-AUG-1990", "DMY", date(1990, 8, 12)),
        ("12 August 1990", "DMY", date(1990, 8, 12)),
        ("  25-03-1992 ", "DMY", date(1992, 3, 25)),
        # Qualifiers printed next to a date must not stop it parsing (a model once returned this).
        ("15-06-2034 (NT)", "DMY", date(2034, 6, 15)),
        ("Valid Till: 15/06/2034", "DMY", date(2034, 6, 15)),
        ("(NT) 15.06.2034", "DMY", date(2034, 6, 15)),
    ],
)
def test_parse_date_valid(raw, order, expected):
    assert parse_date(raw, order) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        None,
        "garbage",
        "31-02-2020",
        "16-06-19",
        "16-13-2019",
        "12 Foo 1990",
        "2019",
        "16-06-2019 15-06-2034",  # two dates: ambiguous, so refused rather than guessed
        "1234-06-2019-12",  # digits on both sides: not a clean date
    ],
)
def test_parse_date_invalid(raw):
    assert parse_date(raw) is None


def good_values(**overrides) -> LicenceValues:
    base = {
        "full_name": "ROHAN ANIL DESHMUKH",
        "licence_number": "MH12 20190001234",
        "date_of_birth": "1990-08-12",
        "date_of_issue": "2019-06-16",
        "date_of_expiry": "2034-06-15",
        "vehicle_classes": [
            ClassValues(code="LMV", issue_date="2019-06-16", valid_till="2034-06-15")
        ],
    }
    return LicenceValues(**{**base, **overrides})


def codes(issues, severity=None):
    return {i.code for i in issues if severity is None or i.severity == severity}


def test_clean_licence_has_no_issues():
    assert validate(good_values(), TODAY) == []


def test_missing_required_fields_are_warnings_not_errors():
    issues = validate(LicenceValues(), TODAY)
    assert codes(issues) == {"MISSING_FIELD"}
    assert {i.field for i in issues} == {
        "full_name",
        "licence_number",
        "date_of_birth",
        "date_of_expiry",
        "vehicle_classes",
    }
    assert all(i.severity == "warning" for i in issues)


def test_unparseable_date_is_a_blocking_error():
    issues = validate(good_values(date_of_birth="12-08-1990"), TODAY)  # not ISO
    assert codes(issues, "error") == {"DATE_UNPARSEABLE"}


def test_dob_in_future_is_an_error():
    assert "DOB_IN_FUTURE" in codes(
        validate(good_values(date_of_birth="2030-01-01"), TODAY), "error"
    )


def test_issue_in_future_is_an_error():
    issues = validate(good_values(date_of_issue="2027-01-01", date_of_expiry="2040-01-01"), TODAY)
    assert "ISSUE_IN_FUTURE" in codes(issues, "error")


def test_expiry_before_issue_is_an_error():
    issues = validate(good_values(date_of_expiry="2019-01-01"), TODAY)
    assert "EXPIRY_BEFORE_ISSUE" in codes(issues, "error")


def test_expired_licence_is_a_warning_that_does_not_block():
    issues = validate(good_values(date_of_expiry="2025-01-01"), TODAY)
    assert "LICENCE_EXPIRED" in codes(issues, "warning")
    assert codes(issues, "error") == set()


def test_issued_before_minimum_age_is_a_warning():
    issues = validate(good_values(date_of_birth="2010-01-01", date_of_issue="2019-06-16"), TODAY)
    assert "ISSUED_UNDER_AGE" in codes(issues, "warning")


def test_age_boundary_exactly_16_is_fine():
    issues = validate(good_values(date_of_birth="2003-06-16", date_of_issue="2019-06-16"), TODAY)
    assert "ISSUED_UNDER_AGE" not in codes(issues)


@pytest.mark.parametrize("number", ["MH12 20190001234", "DL-0420110005678", "mh12-2019-0001234"])
def test_plausible_indian_numbers_pass(number):
    assert "LICENCE_NUMBER_FORMAT" not in codes(validate(good_values(licence_number=number), TODAY))


@pytest.mark.parametrize(
    "number", ["MH12 2019000123", "12345", "ABCDEFGHIJKLMNO", "MH12 2019OOO1234"]
)
def test_implausible_numbers_warn(number):
    issues = validate(good_values(licence_number=number), TODAY)
    assert "LICENCE_NUMBER_FORMAT" in codes(issues, "warning")


def test_class_validity_ending_before_it_starts_is_an_error():
    cls = ClassValues(code="LMV", issue_date="2030-01-01", valid_till="2020-01-01")
    issues = validate(good_values(vehicle_classes=[cls]), TODAY)
    assert "CLASS_EXPIRY_BEFORE_ISSUE" in codes(issues, "error")
    assert any(i.field == "vehicle_classes[0].valid_till" for i in issues)


def test_class_with_unparseable_date_points_at_the_right_row():
    classes = [ClassValues(code="LMV"), ClassValues(code="MCWG", valid_till="soon")]
    issues = validate(good_values(vehicle_classes=classes), TODAY)
    assert [i.field for i in issues if i.code == "DATE_UNPARSEABLE"] == [
        "vehicle_classes[1].valid_till"
    ]


def test_normalise_licence_number():
    assert normalise_licence_number(" mh12-2019 0001234 ") == "MH1220190001234"
    assert normalise_licence_number(None) == ""
