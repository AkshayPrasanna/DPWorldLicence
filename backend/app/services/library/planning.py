"""Hard filters taken from the question ("expiring before 2030", "class HMV", "blood group O+").

Embeddings are good at meaning and cannot compare dates or count, so a question such as "which
licences expire before 2030?" cannot be answered by similarity alone once the library is bigger
than what we show the model. The model first turns any such constraint into explicit filters, we
apply them exactly in code, and retrieval then ranks what is left. This is only needed (and only
paid for) when the library is bigger than one screenful: a small library is shown in full and the
model can read the dates itself.

The filters are returned to the user as plain text, so a misread constraint is visible.
"""

import re
from datetime import date
from pathlib import Path

from pydantic import BaseModel, Field

from app.services.library.index import LibraryItem
from app.services.llm import LlmClient

PLAN_PROMPT_VERSION = "library-plan-v1"
_SYSTEM_PROMPT = (
    Path(__file__).resolve().parent.parent.parent / "prompts" / "library_plan.md"
).read_text()


class QueryPlan(BaseModel):
    expiry_before: str | None = Field(
        description="ISO date; keep licences whose expiry is strictly before it. Null if not asked."
    )
    expiry_after: str | None = Field(
        description="ISO date; keep licences whose expiry is strictly after it. Null if not asked."
    )
    vehicle_classes: list[str] = Field(
        description="Class codes as printed (e.g. ['HMV', 'MCWG']) that the licence must ALL "
        "include. Empty if the question names no class."
    )
    blood_group: str | None = Field(
        description="A blood group (e.g. O+) the question asks for. Null if not asked."
    )


def plan_question(llm: LlmClient, *, model: str, question: str, today: date) -> QueryPlan:
    return llm.generate_structured(
        model=model,
        system=_SYSTEM_PROMPT,
        prompt=f"Today's date: {today.isoformat()}\n\n<question>\n{question}\n</question>",
        schema=QueryPlan,
    )


def _iso(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value.strip()) if value else None
    except ValueError:
        return None  # a malformed date from the model is ignored, never guessed at


def _norm(value: str | None) -> str:
    return re.sub(r"[^A-Za-z0-9+\-]", "", value or "").upper()


def apply_plan(items: list[LibraryItem], plan: QueryPlan) -> tuple[list[LibraryItem], list[str]]:
    """The licences that satisfy every filter, and a readable description of the filters used."""
    before, after = _iso(plan.expiry_before), _iso(plan.expiry_after)
    wanted_classes = {c for c in (_norm(x) for x in plan.vehicle_classes) if c}
    wanted_blood = _norm(plan.blood_group)

    described: list[str] = []
    if after:
        described.append(f"expires after {after.isoformat()}")
    if before:
        described.append(f"expires before {before.isoformat()}")
    if wanted_classes:
        described.append("has class " + " and ".join(sorted(wanted_classes)))
    if wanted_blood:
        described.append(f"blood group {wanted_blood}")

    def keep(item: LibraryItem) -> bool:
        if before or after:
            expiry = _iso(item.values.date_of_expiry)
            if expiry is None:  # no known expiry date can satisfy a date condition
                return False
            if before and not expiry < before:
                return False
            if after and not expiry > after:
                return False
        if wanted_classes and not wanted_classes <= {
            _norm(c.code) for c in item.values.vehicle_classes
        }:
            return False
        return not wanted_blood or _norm(item.values.blood_group) == wanted_blood

    return [item for item in items if keep(item)], described
