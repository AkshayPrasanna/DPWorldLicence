"""OCR -> assemble -> validate against the two real sample images (needs the tesseract binary)."""

import shutil
from datetime import date

import pytest

from app.core.errors import AppError
from app.schemas.licence import Licence
from app.schemas.ocr import Box
from app.services.assemble import assemble
from app.services.image_io import crop_to_box, normalise_upload
from app.services.ocr import run_ocr
from app.services.validation import validate
from tests.fixtures import SAMPLE1, SAMPLE2, sample1_read, sample2_read

pytestmark = pytest.mark.skipif(shutil.which("tesseract") is None, reason="tesseract not installed")

TODAY = date(2026, 12, 5)


@pytest.fixture(scope="module")
def ocr1():
    return run_ocr(SAMPLE1.read_bytes())


@pytest.fixture(scope="module")
def ocr2():
    return run_ocr(SAMPLE2.read_bytes())


def all_text(lines) -> str:
    return "\n".join(line.text for line in lines)


def test_ocr_reads_both_cards(ocr1, ocr2):
    assert "MH12 20190001234" in all_text(ocr1)
    assert "ROHAN ANIL DESHMUKH" in all_text(ocr1)
    assert "DL-0420110005678" in all_text(ocr2)
    assert "PRIYA SHARMA" in all_text(ocr2)


def test_ocr_lines_are_well_formed(ocr1, ocr2):
    for lines in (ocr1, ocr2):
        assert [ln.id for ln in lines] == [f"L{n:02d}" for n in range(1, len(lines) + 1)]
        for ln in lines:
            assert 0 <= ln.box.x0 < ln.box.x1 <= 1
            assert 0 <= ln.box.y0 < ln.box.y1 <= 1
            assert any(ch.isalnum() for ch in ln.text)  # pure-punctuation junk filtered
        ys = [round(ln.box.y0 * 100) for ln in lines]
        assert ys == sorted(ys)  # reading order is top to bottom


def scalar_statuses(licence: Licence) -> dict[str, str]:
    return {
        name: getattr(licence, name).status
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
        )
    }


def test_sample1_is_normalised_grounded_and_valid(ocr1):
    licence = assemble(sample1_read(), ocr1)

    assert licence.date_of_birth.value == "1990-08-12"
    assert licence.date_of_issue.value == "2019-06-16"
    assert licence.date_of_expiry.value == "2034-06-15"
    assert licence.date_of_birth.raw == "12-08-1990"  # as printed is preserved
    assert {s for s in scalar_statuses(licence).values()} == {"verified"}
    assert all(f.box_source == "ocr" and f.boxes for f in (licence.full_name, licence.address))
    assert len(licence.address.boxes) == 3
    assert [c.code.value for c in licence.vehicle_classes] == ["LMV", "MCWG"]
    assert validate(licence.to_values(), TODAY) == []


def test_sample2_is_normalised_grounded_and_valid(ocr2):
    licence = assemble(sample2_read(), ocr2)

    assert licence.date_of_birth.value == "1992-03-25"
    assert licence.date_of_issue.value == "2018-04-10"
    assert licence.date_of_expiry.value == "2038-04-09"
    assert {s for s in scalar_statuses(licence).values()} == {"verified"}
    assert licence.restrictions.status == "missing"  # not printed on this card
    assert [(c.code.value, c.note) for c in licence.vehicle_classes] == [
        ("LMV", "NT"),
        ("MCWG", "NT"),
    ]
    assert validate(licence.to_values(), TODAY) == []


def test_picking_a_licence_from_the_combined_image_crops_and_reads_it():
    """The multi-licence flow: Gemini-style (slightly loose) boxes -> crop -> OCR the crop."""
    limits = {"max_bytes": 8 * 1024 * 1024, "max_pixels": 40_000_000, "max_long_side": 2000}
    combined = normalise_upload(
        (SAMPLE1.parent / "both_licences_combined.png").read_bytes(), **limits
    )

    left = crop_to_box(combined.data, Box.from_box_2d([20, 5, 845, 515]))
    right = crop_to_box(combined.data, Box.from_box_2d([20, 515, 850, 995]))

    assert left.width < combined.width and right.width < combined.width
    assert "MH12 20190001234" in all_text(run_ocr(left.data))
    assert "DL-0420110005678" in all_text(run_ocr(right.data))


def test_crop_rejects_tiny_areas():
    img = normalise_upload(
        SAMPLE1.read_bytes(), max_bytes=8_000_000, max_pixels=40_000_000, max_long_side=2000
    )
    with pytest.raises(AppError):
        crop_to_box(img.data, Box(x0=0.5, y0=0.5, x1=0.501, y1=0.501), pad=0)


def test_a_misread_value_is_flagged_not_trusted(ocr1):
    read = sample1_read()
    read.licence_number.raw = "MH12 20190009999"  # model "hallucinated" different digits
    read.licence_number.lines = ["MH12 20190009999"]

    licence = assemble(read, ocr1)

    assert licence.licence_number.status in {"partial", "unverified"}
    assert licence.licence_number.status != "verified"
