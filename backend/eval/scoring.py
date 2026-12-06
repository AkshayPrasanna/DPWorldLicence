"""Pure scoring for the extraction eval (no I/O, no LLM), so it can be unit-tested.

Outcomes per field:
  correct           expected a value, got the same value
  correctly_absent  expected nothing, got nothing
  wrong             expected a value, got a different one
  missed            expected a value, got nothing
  hallucinated      expected nothing, got a value  <- the one we care most about
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from rapidfuzz import fuzz

from app.schemas.licence import ClassValues, LicenceValues

OK_OUTCOMES = {"correct", "correctly_absent"}
FUZZY_FIELDS = {"address"}  # joined multi-line text: tolerate small separator differences
FUZZY_THRESHOLD = 92.0
EXACT_FIELDS = {"blood_group"}  # the sign matters: "A+" and "A-" must not compare equal


def norm(text: str | None) -> str:
    """Letters and digits only, lower-cased. Ignores spacing and punctuation differences."""
    return "".join(ch for ch in (text or "").casefold() if ch.isalnum())


def squash(text: str | None) -> str:
    """Lower-case with spaces and sentence punctuation removed, but '+' and '-' kept.

    Used to look for expected strings inside free-text answers, where "A+" must not collapse
    to the single letter "a" (which would match almost anything).
    """
    drop = set(" \t\n,.;:()'\"")
    return "".join(ch for ch in (text or "").casefold() if ch not in drop)


@dataclass(frozen=True)
class FieldResult:
    name: str
    expected: str | None
    got: str | None
    outcome: str

    @property
    def ok(self) -> bool:
        return self.outcome in OK_OUTCOMES


def score_value(name: str, expected: str | None, got: str | None) -> FieldResult:
    exp, act = norm(expected), norm(got)
    if name in EXACT_FIELDS:
        exp, act = squash(expected), squash(got)
    if not exp and not act:
        outcome = "correctly_absent"
    elif not exp:
        outcome = "hallucinated"
    elif not act:
        outcome = "missed"
    elif name in FUZZY_FIELDS:
        outcome = "correct" if fuzz.ratio(exp, act) >= FUZZY_THRESHOLD else "wrong"
    else:
        outcome = "correct" if exp == act else "wrong"
    return FieldResult(name, expected, got, outcome)


def score_licence(truth: dict[str, Any], values: LicenceValues) -> list[FieldResult]:
    results = [
        score_value(name, expected, getattr(values, name))
        for name, expected in truth["fields"].items()
    ]
    results.extend(_score_classes(truth.get("vehicle_classes", []), values.vehicle_classes))
    return results


def _score_classes(
    expected: Sequence[dict[str, Any]], got: Sequence[ClassValues]
) -> list[FieldResult]:
    results: list[FieldResult] = []
    remaining = {norm(c.code): c for c in got if norm(c.code)}
    for exp in expected:
        key = norm(exp["code"])
        actual = remaining.pop(key, None)
        label = f"class[{exp['code']}]"
        results.append(score_value(f"{label}.code", exp["code"], actual.code if actual else None))
        for attr in ("issue_date", "valid_till", "note"):
            results.append(
                score_value(
                    f"{label}.{attr}", exp.get(attr), getattr(actual, attr) if actual else None
                )
            )
    for extra in remaining.values():  # a class the card does not list
        results.append(score_value(f"class[{extra.code}].code", None, extra.code))
    return results


def accuracy(results: Sequence[FieldResult]) -> float:
    return sum(r.ok for r in results) / len(results) if results else 0.0


def count(results: Sequence[FieldResult], outcome: str) -> int:
    return sum(r.outcome == outcome for r in results)


# ---- Q&A scoring -------------------------------------------------------------------------------


@dataclass(frozen=True)
class QaResult:
    question: str
    expect_found: bool
    found: bool
    answer: str
    outcome: str  # correct | wrong_answer | missed | hallucinated (answered anyway) | error

    @property
    def ok(self) -> bool:
        return self.outcome == "correct"


def score_answer(case: dict[str, Any], *, found: bool, answer: str) -> QaResult:
    """`expect` is a list of groups; every group needs at least one alternative in the answer."""
    expect_found = bool(case["expect_found"])
    if not expect_found:
        outcome = "correct" if not found else "hallucinated"
    elif not found:
        outcome = "missed"
    else:
        haystack = squash(answer)
        groups = case.get("expect", [])
        ok = all(any(squash(alt) in haystack for alt in group) for group in groups)
        outcome = "correct" if ok else "wrong_answer"
    return QaResult(case["question"], expect_found, found, answer, outcome)
