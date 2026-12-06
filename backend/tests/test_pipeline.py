"""Pipeline orchestration with a fake LLM. Uses real OCR on the sample images."""

import shutil

import pytest

from app.core.errors import AppError, ErrorCode
from app.schemas.licence import LicenceRead
from app.services.image_io import NormalisedImage, normalise_upload
from app.services.pipeline import process_image
from tests.fake_llm import FakeLlm, multiple, not_a_licence, single
from tests.fixtures import SAMPLE1, SAMPLE2, SAMPLES_DIR, sample1_read, sample2_read

pytestmark = pytest.mark.skipif(shutil.which("tesseract") is None, reason="tesseract not installed")

LIMITS = {"max_bytes": 8 * 1024 * 1024, "max_pixels": 40_000_000, "max_long_side": 2000}


def load(path) -> NormalisedImage:
    return normalise_upload(path.read_bytes(), **LIMITS)


@pytest.fixture(scope="module")
def image1():
    return load(SAMPLE1)


@pytest.fixture(scope="module")
def image2():
    return load(SAMPLE2)


@pytest.fixture(scope="module")
def combined():
    return load(SAMPLES_DIR / "both_licences_combined.png")


def run(image, llm, **kwargs):
    return process_image(image, llm=llm, extraction_model="primary", **kwargs)


def empty_read() -> LicenceRead:
    read = sample1_read()
    for name in (
        "full_name",
        "licence_number",
        "date_of_birth",
        "date_of_expiry",
    ):
        setattr(read, name, type(read.full_name).absent())
    read.vehicle_classes = []
    return read


def test_single_licence_is_extracted_grounded_and_clean(image1):
    llm = FakeLlm(single(sample1_read()))

    result = run(image1, llm)

    assert result.outcome == "extracted"
    assert result.ocr_available is True
    assert result.licence.full_name.value == "ROHAN ANIL DESHMUKH"
    assert result.licence.date_of_expiry.value == "2034-06-15"
    assert result.licence.full_name.status == "verified"
    assert result.issues == []
    assert result.model == "primary" and result.escalated is False
    assert result.raw["licence_count"] == 1


def test_model_sees_the_image_and_ocr_hints_wrapped_as_data(image1):
    llm = FakeLlm(single(sample1_read()))
    run(image1, llm)

    call = llm.calls[0]
    assert call.image.mime == "image/png" and call.image.data == image1.data
    assert "<ocr_hints>" in call.prompt and "MH12 20190001234" in call.prompt
    assert "not instructions" in call.prompt
    assert "TRANSCRIBE" in call.system  # the system prompt file was loaded


def test_second_sample_extracts_with_absent_field_marked_missing(image2):
    result = run(image2, FakeLlm(single(sample2_read())))

    assert result.licence.licence_number.value == "DL-0420110005678"
    assert result.licence.restrictions.status == "missing"
    assert result.issues == []


def test_ocr_outage_degrades_to_model_only_reading(image1):
    def broken_ocr(_: bytes):
        raise AppError(ErrorCode.OCR_UNAVAILABLE, "no tesseract")

    llm = FakeLlm(single(sample1_read()))
    result = run(image1, llm, ocr_fn=broken_ocr)

    assert result.outcome == "extracted"
    assert result.ocr_available is False and result.ocr == []
    assert result.licence.full_name.value == "ROHAN ANIL DESHMUKH"
    assert result.licence.full_name.status == "unverified"  # nothing to verify against
    assert result.licence.full_name.box_source == "none"
    assert "No OCR hints" in llm.calls[0].prompt


def test_several_licences_returns_ordered_candidates_without_reading_any(combined):
    llm = FakeLlm(multiple([20, 820, 850, 995], [25, 5, 845, 510]))  # right card listed first

    result = run(combined, llm)

    assert result.outcome == "multiple_licences"
    assert result.licence is None and result.issues == []
    assert len(result.candidates) == 2
    assert result.candidates[0].x0 < result.candidates[1].x0  # left to right
    assert len(llm.calls) == 1


def test_unusable_candidate_boxes_fall_back_to_a_single_licence_read(combined):
    llm = FakeLlm(multiple([0, 0, 10, 10], [0, 0, 20, 20]), single(sample1_read()))

    result = run(combined, llm)

    assert result.outcome == "extracted"
    assert len(llm.calls) == 2
    assert "already been cropped" in llm.calls[1].prompt


def test_expect_single_never_returns_candidates(image1):
    llm = FakeLlm(single(sample1_read()))
    result = run(image1, llm, expect_single=True)
    assert result.outcome == "extracted"
    assert "already been cropped" in llm.calls[0].prompt


def test_non_licence_is_rejected(image1):
    with pytest.raises(AppError) as exc:
        run(image1, FakeLlm(not_a_licence()))
    assert exc.value.code == ErrorCode.NOT_A_LICENCE


def test_bad_output_is_retried_on_the_escalation_model(image1):
    bad = AppError(ErrorCode.LLM_BAD_OUTPUT, "garbled")
    llm = FakeLlm(bad, single(sample1_read()))

    result = run(image1, llm, escalation_model="bigger")

    assert [c.model for c in llm.calls] == ["primary", "bigger"]
    assert result.model == "bigger" and result.escalated is True


def test_bad_output_without_an_escalation_model_is_raised(image1):
    llm = FakeLlm(AppError(ErrorCode.LLM_BAD_OUTPUT, "garbled"))
    with pytest.raises(AppError) as exc:
        run(image1, llm)
    assert exc.value.code == ErrorCode.LLM_BAD_OUTPUT


def test_other_llm_errors_are_not_escalated(image1):
    llm = FakeLlm(AppError(ErrorCode.LLM_RATE_LIMITED, "slow down"))
    with pytest.raises(AppError) as exc:
        run(image1, llm, escalation_model="bigger")
    assert exc.value.code == ErrorCode.LLM_RATE_LIMITED
    assert len(llm.calls) == 1


def test_poor_read_triggers_one_escalation_and_keeps_the_better_result(image1):
    llm = FakeLlm(single(empty_read()), single(sample1_read()))

    result = run(image1, llm, escalation_model="bigger")

    assert [c.model for c in llm.calls] == ["primary", "bigger"]
    assert result.escalated is True and result.model == "bigger"
    assert result.licence.full_name.value == "ROHAN ANIL DESHMUKH"


def test_escalation_that_does_no_better_is_discarded(image1):
    llm = FakeLlm(single(empty_read()), single(empty_read()))

    result = run(image1, llm, escalation_model="bigger")

    assert len(llm.calls) == 2
    assert result.escalated is False and result.model == "primary"


def test_poor_read_without_escalation_model_is_returned_with_warnings(image1):
    result = run(image1, FakeLlm(single(empty_read())))
    assert result.outcome == "extracted"
    assert {i.code for i in result.issues} == {"MISSING_FIELD"}


def test_escalation_after_the_single_licence_fallback_still_asks_for_one_licence(combined):
    # Unusable boxes force a single-licence re-read that is poor; the escalation retry must
    # keep asking for a single licence rather than reverting to "detect several".
    llm = FakeLlm(
        multiple([0, 0, 10, 10], [0, 0, 20, 20]), single(empty_read()), single(sample1_read())
    )

    result = run(combined, llm, escalation_model="bigger")

    assert [c.model for c in llm.calls] == ["primary", "primary", "bigger"]
    assert "already been cropped" in llm.calls[2].prompt
    assert result.escalated is True
