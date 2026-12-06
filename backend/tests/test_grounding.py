import pytest

from app.services.grounding import ground_lines, normalise
from tests.fixtures import make_line


def test_normalise_ignores_case_spacing_and_punctuation():
    assert normalise("MH12 2019-0001234") == normalise("mh1220190001234")


def test_exact_match_is_verified_and_boxed():
    lines = [make_line("L01", "Name"), make_line("L02", "ROHAN ANIL DESHMUKH", y0=0.3)]
    g = ground_lines(["ROHAN ANIL DESHMUKH"], lines)
    assert g is not None
    assert g.status == "verified"
    assert len(g.boxes) == 1
    assert g.boxes[0].y0 == pytest.approx(0.3)


def test_value_inside_a_merged_line_gets_a_tight_box():
    # Tesseract often merges neighbouring text: ": 12-08-1990 BG: O+".
    line = make_line("L01", ": 12-08-1990 BG: O+", x0=0.2, word_w=0.1)
    g = ground_lines(["12-08-1990"], [line])
    assert g is not None and g.status == "verified"
    assert g.boxes[0].x0 == pytest.approx(0.31)  # second word only
    assert g.boxes[0].x1 == pytest.approx(0.41)  # does not extend over "BG: O+"


def test_multi_line_value_gets_one_box_per_line_and_is_scored_by_weakest_line():
    lines = [
        make_line("L01", "Flat No. 302, Sai Residency,", y0=0.40),
        make_line("L02", "Plot No. 12, Karve Nagar,", y0=0.45),
        make_line("L03", "Pune - 411052, Maharashtra", y0=0.50),
    ]
    g = ground_lines([ln.text for ln in lines], lines)
    assert g is not None and g.status == "verified"
    assert [round(b.y0, 2) for b in g.boxes] == [0.40, 0.45, 0.50]


def test_one_bad_line_drags_the_whole_field_down():
    lines = [
        make_line("L01", "Flat No. 302, Sai Residency,", y0=0.40),
        make_line("L02", "Plot No. 99, Xyzzy Nagar,", y0=0.45),
    ]
    g = ground_lines(["Flat No. 302, Sai Residency,", "Plot No. 12, Karve Nagar,"], lines)
    assert g is not None
    assert g.status != "verified"
    assert len(g.boxes) == 1  # only the line that matched is highlighted


def test_single_character_ocr_error_is_tolerated():
    # "0420110005678" read as "0420110OO5678" is still a strong match.
    g = ground_lines(["DL-0420110005678"], [make_line("L01", "DL-04201100O5678")])
    assert g is not None
    assert g.status in {"verified", "partial"}
    assert g.boxes


def test_text_absent_from_ocr_is_unverified_with_no_box():
    g = ground_lines(["ROHAN ANIL DESHMUKH"], [make_line("L01", "completely different text")])
    assert g is not None
    assert g.status == "unverified"
    assert g.boxes == []


def test_short_values_require_an_exact_token():
    lines = [make_line("L01", "BG : O+", x0=0.2), make_line("L02", "Form 7 Rule 16 (2)", y0=0.5)]
    g = ground_lines(["O+"], lines)
    assert g is not None and g.status == "verified"
    assert g.boxes[0].x0 == pytest.approx(0.2 + 2 * 0.11)  # the "O+" token, not the stray "O"

    assert ground_lines(["A+"], lines).status == "unverified"  # no fuzzy hit on 'A' / 'O+'


def test_nothing_to_match_returns_none():
    assert ground_lines([], [make_line("L01", "x y")]) is None
    assert ground_lines(["   ", "..."], [make_line("L01", "abc")]) is None
    assert ground_lines(["abc"], []) is None


def test_best_of_several_candidates_wins():
    lines = [
        make_line("L01", "Valid Till", y0=0.2),
        make_line("L02", "15-06-2034", y0=0.3),
        make_line("L03", "15-06-2039", y0=0.6),
    ]
    g = ground_lines(["15-06-2034"], lines)
    assert g is not None
    assert g.boxes[0].y0 == pytest.approx(0.3)
