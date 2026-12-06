"""Shared test data: the two sample licences and what an ideal model reading of each looks like."""

from pathlib import Path

from app.schemas.licence import ClassRead, FieldRead, LicenceRead, OtherRead
from app.schemas.ocr import Box, OcrLine, OcrWord

SAMPLES_DIR = Path(__file__).resolve().parents[2] / "samples"
SAMPLE1 = SAMPLES_DIR / "sample1_maharashtra.png"
SAMPLE2 = SAMPLES_DIR / "sample2_delhi.png"


def fr(raw: str | None, lines: list[str] | None = None) -> FieldRead:
    if raw is None:
        return FieldRead.absent()
    return FieldRead(raw=raw, lines=lines if lines is not None else [raw], box_2d=None)


def make_line(
    line_id: str, text: str, x0: float = 0.1, y0: float = 0.1, word_w: float = 0.1, conf: float = 95
) -> OcrLine:
    """Synthetic OCR line: words laid out left to right, `word_w` wide with small gaps."""
    words, x = [], x0
    for token in text.split():
        words.append(
            OcrWord(text=token, box=Box(x0=x, y0=y0, x1=x + word_w, y1=y0 + 0.03), conf=conf)
        )
        x += word_w + 0.01
    return OcrLine(
        id=line_id,
        text=text,
        box=Box.union([w.box for w in words]),
        conf=conf,
        words=words,
    )


def sample1_read() -> LicenceRead:
    """The Maharashtra card as a perfect reader would transcribe it."""
    return LicenceRead(
        full_name=fr("ROHAN ANIL DESHMUKH"),
        guardian_name=fr("ANIL VASANT DESHMUKH"),
        licence_number=fr("MH12 20190001234"),
        date_of_birth=fr("12-08-1990"),
        date_of_issue=fr("16-06-2019"),
        date_of_expiry=fr("15-06-2034"),
        address=fr(
            "Flat No. 302, Sai Residency, Plot No. 12, Karve Nagar, Pune - 411052, Maharashtra",
            lines=[
                "Flat No. 302, Sai Residency,",
                "Plot No. 12, Karve Nagar,",
                "Pune - 411052, Maharashtra",
            ],
        ),
        issuing_authority=fr("RTO, Pune"),
        blood_group=fr("O+"),
        restrictions=fr("None"),
        vehicle_classes=[
            ClassRead(
                code=fr("LMV"), issue_date=fr("16-06-2019"), valid_till=fr("15-06-2034"), note=None
            ),
            ClassRead(
                code=fr("MCWG"), issue_date=fr("16-06-2019"), valid_till=fr("15-06-2034"), note=None
            ),
        ],
        other_fields=[OtherRead(label="Validity type", value=fr("NT", lines=["(NT)"]))],
        date_order="DMY",
    )


def sample2_read() -> LicenceRead:
    """The Delhi card as a perfect reader would transcribe it."""
    return LicenceRead(
        full_name=fr("PRIYA SHARMA"),
        guardian_name=fr("RAJESH SHARMA"),
        licence_number=fr("DL-0420110005678"),
        date_of_birth=fr("25-03-1992"),
        date_of_issue=fr("10-04-2018"),
        date_of_expiry=fr("09-04-2038"),
        address=fr(
            "H No. 18, Pocket B-3, Mayur Vihar Phase 1, New Delhi - 110091",
            lines=["H No. 18, Pocket B-3,", "Mayur Vihar Phase 1,", "New Delhi - 110091"],
        ),
        issuing_authority=fr("Transport Department, Delhi"),
        blood_group=fr("A+"),
        restrictions=FieldRead.absent(),
        vehicle_classes=[
            ClassRead(code=fr("LMV"), issue_date=fr(None), valid_till=fr(None), note="NT"),
            ClassRead(code=fr("MCWG"), issue_date=fr(None), valid_till=fr(None), note="NT"),
        ],
        other_fields=[],
        date_order="DMY",
    )


def with_number(read: LicenceRead, number: str) -> LicenceRead:
    """The same card but with a different licence number (a different licence, for dedupe rules)."""
    copy = read.model_copy(deep=True)
    copy.licence_number = fr(number)
    return copy


def numbered_reads(count: int) -> list[LicenceRead]:
    """Distinct licences, for tests that upload several and are not about duplicates."""
    return [with_number(sample1_read(), f"MH12 2019{n:07d}") for n in range(1, count + 1)]
