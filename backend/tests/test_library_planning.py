from datetime import date

from app.services.library.index import LibraryItem
from app.services.library.planning import QueryPlan, apply_plan, plan_question
from app.services.library.text import licence_text
from tests.fake_llm import FakeLlm
from tests.library_helpers import values


def item(doc_id, **kwargs) -> LibraryItem:
    v = values(**kwargs)
    return LibraryItem(doc_id, v, licence_text(v))


def plan(**kwargs) -> QueryPlan:
    base = {
        "expiry_before": None,
        "expiry_after": None,
        "vehicle_classes": [],
        "blood_group": None,
    }
    return QueryPlan(**{**base, **kwargs})


ITEMS = [
    item("a", name="ASHA", number="N1", expiry="2028-03-01", classes=("LMV",), blood="O+"),
    item("b", name="BILAL", number="N2", expiry="2031-07-09", classes=("HMV", "LMV"), blood="A-"),
    item("c", name="CHEN", number="N3", expiry="2034-01-01", classes=("MCWG",), blood="A+"),
    item("d", name="DEV", number="N4", expiry=None, classes=("LMV",), blood=None),
]


def ids(items):
    return [i.document_id for i in items]


def test_no_filters_keeps_everything():
    kept, described = apply_plan(ITEMS, plan())
    assert ids(kept) == ["a", "b", "c", "d"] and described == []


def test_expiry_before_is_strict_and_skips_licences_without_an_expiry():
    kept, described = apply_plan(ITEMS, plan(expiry_before="2031-07-09"))
    assert ids(kept) == ["a"]
    assert described == ["expires before 2031-07-09"]


def test_expiry_window():
    kept, described = apply_plan(ITEMS, plan(expiry_after="2030-12-31", expiry_before="2034-01-01"))
    assert ids(kept) == ["b"]
    assert described == ["expires after 2030-12-31", "expires before 2034-01-01"]


def test_class_match_ignores_case_and_spacing():
    assert ids(apply_plan(ITEMS, plan(vehicle_classes=[" hmv "]))[0]) == ["b"]


def test_several_classes_must_all_be_present():
    kept, described = apply_plan(ITEMS, plan(vehicle_classes=["LMV", "hmv"]))
    assert ids(kept) == ["b"]
    assert described == ["has class HMV and LMV"]


def test_blood_group_is_sign_exact():
    assert ids(apply_plan(ITEMS, plan(blood_group="A+"))[0]) == ["c"]
    assert ids(apply_plan(ITEMS, plan(blood_group="a-"))[0]) == ["b"]


def test_filters_combine():
    kept, _ = apply_plan(ITEMS, plan(vehicle_classes=["LMV"], expiry_before="2032-01-01"))
    assert ids(kept) == ["a", "b"]


def test_a_malformed_date_from_the_model_is_ignored_not_guessed():
    kept, described = apply_plan(ITEMS, plan(expiry_before="next spring"))
    assert ids(kept) == ["a", "b", "c", "d"] and described == []


def test_plan_prompt_carries_todays_date_and_the_question():
    llm = FakeLlm(plan(expiry_before="2030-01-01"))

    result = plan_question(
        llm, model="m", question="expiring before 2030?", today=date(2026, 12, 6)
    )

    assert result.expiry_before == "2030-01-01"
    assert "Today's date: 2026-12-06" in llm.calls[0].prompt
    assert "expiring before 2030?" in llm.calls[0].prompt
