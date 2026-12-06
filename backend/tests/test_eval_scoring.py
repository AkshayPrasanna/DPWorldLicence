import json
from pathlib import Path

import pytest

from app.schemas.licence import ClassValues
from app.services.assemble import assemble
from eval.scoring import (
    accuracy,
    count,
    norm,
    score_answer,
    score_licence,
    score_value,
    squash,
)
from tests.fixtures import sample1_read, sample2_read

GT_DIR = Path(__file__).resolve().parents[1] / "eval" / "ground_truth"


def outcome(name, expected, got):
    return score_value(name, expected, got).outcome


def test_value_outcomes():
    assert outcome("full_name", "Rohan", "ROHAN") == "correct"  # case-insensitive
    assert outcome("licence_number", "MH12 20190001234", "MH1220190001234") == "correct"
    assert outcome("full_name", "Rohan", "Rohit") == "wrong"
    assert outcome("blood_group", "O+", None) == "missed"
    assert outcome("restrictions", None, "None") == "hallucinated"
    assert outcome("restrictions", None, None) == "correctly_absent"
    assert outcome("restrictions", None, "  ") == "correctly_absent"


def test_address_is_fuzzy_but_other_fields_are_exact():
    a = "Flat No. 302, Sai Residency, Plot No. 12, Karve Nagar, Pune - 411052, Maharashtra"
    assert outcome("address", a, a.replace(", Plot", " Plot")) == "correct"
    assert outcome("address", a, "Pune - 411052") == "wrong"
    assert outcome("guardian_name", "ANIL VASANT DESHMUKH", "ANIL VASANT DESHMUK") == "wrong"


def truth(path_name: str) -> dict:
    return json.loads((GT_DIR / path_name).read_text())


@pytest.mark.parametrize(
    ("gt_file", "read"),
    [("sample1_maharashtra.json", sample1_read), ("sample2_delhi.json", sample2_read)],
)
def test_ground_truth_agrees_with_the_ideal_reading_fixtures(gt_file, read):
    """Guards the ground truth itself: an ideal reader must score 100%."""
    values = assemble(read(), []).to_values()
    results = score_licence(truth(gt_file), values)
    bad = [r for r in results if not r.ok]
    assert bad == []
    assert accuracy(results) == 1.0


def test_hallucinated_field_and_extra_class_are_counted():
    values = assemble(sample2_read(), []).to_values()
    values.restrictions = "None"  # card prints no restrictions
    values.vehicle_classes.append(ClassValues(code="HMV"))  # card lists no HMV

    results = score_licence(truth("sample2_delhi.json"), values)

    assert count(results, "hallucinated") == 2
    assert accuracy(results) < 1.0


def test_missing_class_is_counted_as_missed():
    values = assemble(sample1_read(), []).to_values()
    values.vehicle_classes = values.vehicle_classes[:1]  # dropped MCWG

    results = score_licence(truth("sample1_maharashtra.json"), values)

    # MCWG's code, issue date and valid-till are missed. Its note is expected to be absent and is.
    assert count(results, "missed") == 3
    assert not all(r.ok for r in results)


CASE = {"question": "q", "expect_found": True, "expect": [["LMV"], ["MCWG"]]}


def test_answer_scoring():
    assert score_answer(CASE, found=True, answer="LMV and MCWG (motorcycle)").outcome == "correct"
    assert score_answer(CASE, found=True, answer="Only LMV").outcome == "wrong_answer"
    assert score_answer(CASE, found=False, answer="not in the document").outcome == "missed"
    refusal_case = {"question": "q", "expect_found": False}
    assert score_answer(refusal_case, found=False, answer="n/a").outcome == "correct"
    assert score_answer(refusal_case, found=True, answer="Indian").outcome == "hallucinated"


def test_answer_alternatives_allow_different_date_formats():
    case = {"question": "q", "expect_found": True, "expect": [["15-06-2034", "15 June 2034"]]}
    assert score_answer(case, found=True, answer="It expires on 15 June 2034.").ok
    assert score_answer(case, found=True, answer="Expiry: 15-06-2034").ok
    assert not score_answer(case, found=True, answer="Expiry: 16-06-2034").ok


def test_norm_and_squash():
    assert norm("A+ ") == "a"  # norm ignores punctuation...
    assert norm(None) == ""
    assert squash("A+ ") == "a+"  # ...squash keeps the sign
    assert squash("It expires on 15 June, 2034.") == "itexpireson15june2034"


def test_blood_group_sign_matters():
    assert outcome("blood_group", "A+", "A+") == "correct"
    assert outcome("blood_group", "A+", " a+ ") == "correct"
    assert outcome("blood_group", "A+", "A-") == "wrong"
    assert outcome("blood_group", "O+", "O") == "wrong"


def test_short_expected_strings_do_not_match_by_accident():
    case = {"question": "q", "expect_found": True, "expect": [["A+", "A positive"]]}
    assert score_answer(case, found=True, answer="The blood group is A+.").ok
    assert score_answer(case, found=True, answer="Blood group: A positive").ok
    assert not score_answer(case, found=True, answer="Available on request").ok
    assert not score_answer(case, found=True, answer="The blood group is A-").ok


def test_evaluate_qa_asks_like_the_app_and_scores_each_case():
    from app.services.pipeline import PipelineResult
    from app.services.qa import QaModelAnswer
    from eval.run_eval import evaluate_qa, render_report
    from tests.fake_llm import FakeLlm
    from tests.fixtures import make_line

    result = PipelineResult(
        outcome="extracted",
        ocr=[make_line("L01", "Valid Till: 15-06-2034")],
        ocr_available=True,
        model="m",
        prompt_version="v",
        latency_ms=1,
        licence=assemble(sample1_read(), []),
    )
    cases = [
        {"question": "Expiry?", "expect_found": True, "expect": [["15-06-2034"]]},
        {"question": "Nationality?", "expect_found": False},
        {"question": "Height?", "expect_found": False},
    ]
    llm = FakeLlm(
        QaModelAnswer(found=True, answer="15-06-2034", citations=["L01"]),
        QaModelAnswer(found=False, answer="Not stated.", citations=[]),
        QaModelAnswer(found=True, answer="180 cm", citations=[]),  # an invented answer
    )
    image = type("I", (), {"data": b"x", "mime": "image/png"})()

    scored = evaluate_qa(llm, model="qa", image=image, result=result, cases=cases)

    assert [s.outcome for s in scored] == ["correct", "correct", "hallucinated"]
    assert len(llm.calls) == 3 and llm.calls[0].model == "qa"

    section = {
        "name": "s.png",
        "results": score_licence(truth("sample1_maharashtra.json"), result.licence.to_values()),
        "verified": "0/0",
        "latency_ms": 1000,
        "issues": set(),
        "qa": scored,
    }
    report = render_report([section], (True, "2 candidates"), "ext-model", "qa-model")
    assert "`qa-model`" in report and "Answered anyway" in report
    assert "| s.png | 3 | 2 | 0 | 0 | 1 |" in report
    assert "**hallucinated**" in report


def test_paced_llm_waits_out_rate_limits_and_gives_up_on_permanent_errors():
    from app.core.errors import AppError, ErrorCode
    from eval.run_eval import PacedLlm
    from tests.fake_llm import FakeLlm

    sleeps: list[float] = []
    limited = AppError(ErrorCode.LLM_RATE_LIMITED, "busy")
    inner = FakeLlm(limited, limited, "answer")
    llm = PacedLlm(inner, pause_s=1.0, retries=3, wait_s=20.0, sleep=sleeps.append)

    # FakeLlm asserts isinstance(schema), so use a plain str schema.
    assert llm.generate_structured(model="m", system="", prompt="", schema=str) == "answer"
    assert sleeps.count(20.0) == 2  # waited out both rate limits
    assert len(inner.calls) == 3

    broken = FakeLlm(AppError(ErrorCode.LLM_UNAVAILABLE, "bad model"))
    with pytest.raises(AppError):
        PacedLlm(broken, sleep=lambda _: None).generate_structured(
            model="m", system="", prompt="", schema=str
        )
    assert len(broken.calls) == 1  # a permanent error is not retried


def test_paced_llm_stops_after_its_retries():
    from app.core.errors import AppError, ErrorCode
    from eval.run_eval import PacedLlm
    from tests.fake_llm import FakeLlm

    limited = AppError(ErrorCode.LLM_RATE_LIMITED, "busy")
    inner = FakeLlm(limited, limited, limited)
    with pytest.raises(AppError):
        PacedLlm(inner, retries=2, sleep=lambda _: None).generate_structured(
            model="m", system="", prompt="", schema=str
        )
    assert len(inner.calls) == 3


def test_a_question_that_errors_is_recorded_not_fatal():
    from app.core.errors import AppError, ErrorCode
    from app.services.pipeline import PipelineResult
    from app.services.qa import QaModelAnswer
    from eval.run_eval import evaluate_qa
    from tests.fake_llm import FakeLlm

    result = PipelineResult(
        outcome="extracted", ocr=[], ocr_available=True, model="m", prompt_version="v", latency_ms=1
    )
    llm = FakeLlm(
        AppError(ErrorCode.LLM_RATE_LIMITED, "busy"),
        QaModelAnswer(found=False, answer="Not stated.", citations=[]),
    )
    cases = [
        {"question": "one", "expect_found": True, "expect": [["x"]]},
        {"question": "two", "expect_found": False},
    ]
    image = type("I", (), {"data": b"x", "mime": "image/png"})()

    scored = evaluate_qa(llm, model="qa", image=image, result=result, cases=cases)

    assert [s.outcome for s in scored] == ["error", "correct"]
    assert not scored[0].ok
