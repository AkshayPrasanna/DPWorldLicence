"""Live eval of "Ask your licences" (retrieval across saved licences). Calls the real Gemini API.

Run from backend/:
    python -m eval.run_library_eval                  # 40 synthetic licences, the default questions
    python -m eval.run_library_eval --licences 100   # a bigger library
    python -m eval.run_library_eval --min-score 0.9  # exit 1 if the overall score is below this

It builds a library of fictional licences in a throwaway database, asks questions whose correct
answers are computed in code from the same data (so there is no hand-labelling to get wrong), and
checks what the system cited and what it showed the model. The question types are the ones that
need retrieval: set questions ("who holds HMV?"), exact lookups (a licence number), a count, and
questions the saved data cannot answer (which must be refused, not guessed).

Writes eval/library_report.md, which is committed so reviewers can see the numbers.
"""

import argparse
import random
import sys
import tempfile
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from app.config import get_settings
from app.core.errors import AppError
from app.db.models import Document, Record
from app.db.session import init_db, make_engine, make_session_factory
from app.schemas.library import LibraryAnswer
from app.schemas.licence import ClassValues, LicenceValues
from app.services.library.answer import LIBRARY_QA_PROMPT_VERSION, ask_library
from app.services.library.embeddings import GeminiEmbedder
from app.services.library.planning import PLAN_PROMPT_VERSION
from app.services.llm import GeminiClient
from eval.run_eval import PacedLlm

HERE = Path(__file__).resolve().parent
REPORT = HERE / "library_report.md"
SESSION = "eval-session"

FIRST = [
    "Aarav",
    "Bhavna",
    "Chirag",
    "Devika",
    "Esha",
    "Farhan",
    "Gauri",
    "Hari",
    "Isha",
    "Jai",
    "Kavya",
    "Laksh",
    "Mira",
    "Nikhil",
    "Omkar",
]
LAST = [
    "Agarwal",
    "Banerjee",
    "Chopra",
    "Desai",
    "Eapen",
    "Fernandes",
    "Gill",
    "Hegde",
    "Iyer",
    "Joshi",
    "Kapoor",
    "Lal",
    "Menon",
    "Nair",
]
STATES = ["MH12", "DL04", "KA05", "TN09", "GJ01", "UP32", "RJ14", "WB06"]
CLASS_SETS = [
    ("LMV",),
    ("LMV", "MCWG"),
    ("HMV", "LMV"),
    ("MCWG",),
    ("LMV", "HMV", "MCWG"),
    ("TRANS", "LMV"),
]
BLOOD = ["O+", "O-", "A+", "A-", "B+", "AB+"]


@dataclass(frozen=True)
class Person:
    doc_id: str
    values: LicenceValues

    @property
    def name(self) -> str:
        return self.values.full_name or ""

    @property
    def number(self) -> str:
        return self.values.licence_number or ""

    @property
    def expiry(self) -> date:
        return date.fromisoformat(self.values.date_of_expiry or "")

    @property
    def classes(self) -> set[str]:
        return {c.code or "" for c in self.values.vehicle_classes}


def make_people(count: int, seed: int = 7) -> list[Person]:
    rng = random.Random(seed)
    names: set[str] = set()
    people: list[Person] = []
    while len(people) < count:
        name = f"{rng.choice(FIRST)} {rng.choice(LAST)}".upper()
        if name in names:
            continue
        names.add(name)
        expiry = date(2025, 1, 1) + timedelta(days=rng.randint(0, 365 * 12))
        issued = expiry - timedelta(days=365 * 20)
        people.append(
            Person(
                doc_id=uuid.uuid4().hex,
                values=LicenceValues(
                    full_name=name,
                    licence_number=f"{rng.choice(STATES)} {rng.randint(2012, 2024)}{rng.randint(0, 9_999_999):07d}",
                    date_of_birth=(issued - timedelta(days=365 * 25)).isoformat(),
                    date_of_issue=issued.isoformat(),
                    date_of_expiry=expiry.isoformat(),
                    blood_group=rng.choice(BLOOD),
                    vehicle_classes=[ClassValues(code=c) for c in rng.choice(CLASS_SETS)],
                ),
            )
        )
    return people


# ---- questions ---------------------------------------------------------------------------------


@dataclass
class Case:
    question: str
    kind: str  # "set" | "lookup" | "count" | "refuse"
    expected: set[str] = field(default_factory=set)  # document ids the answer should rest on
    must_contain: list[str] = field(default_factory=list)  # strings the answer must include


def build_cases(people: list[Person], today: date) -> list[Case]:
    ids: Callable[[Callable[[Person], bool]], set[str]] = lambda pred: {
        p.doc_id for p in people if pred(p)
    }
    a, b, c = people[3], people[11], people[17]
    mcwg = ids(lambda p: "MCWG" in p.classes)
    before = ids(lambda p: p.expiry >= date(2033, 1, 1))
    return [
        Case(
            "Which licences expire before 2030?", "set", ids(lambda p: p.expiry < date(2030, 1, 1))
        ),
        Case("Which licences have already expired?", "set", ids(lambda p: p.expiry < today)),
        Case("Which licences expire in 2031?", "set", ids(lambda p: p.expiry.year == 2031)),
        Case("Who holds an HMV class?", "set", ids(lambda p: "HMV" in p.classes)),
        Case(
            "Which licences have blood group O+?",
            "set",
            ids(lambda p: p.values.blood_group == "O+"),
        ),
        Case(
            "Which licences have both HMV and MCWG?",
            "set",
            ids(lambda p: {"HMV", "MCWG"} <= p.classes),
        ),
        Case(f"Whose licence number is {a.number}?", "lookup", {a.doc_id}, [a.name]),
        Case(f"When does {b.name}'s licence expire?", "lookup", {b.doc_id}, [b.expiry.isoformat()]),
        Case(
            f"What is {c.name}'s blood group?", "lookup", {c.doc_id}, [c.values.blood_group or ""]
        ),
        Case("How many licences have class MCWG?", "count", mcwg, [str(len(mcwg))]),
        Case(
            "How many licences expire after 2032?",
            "count",
            before,
            [str(len(before))],
        ),
        Case(f"What is {a.name}'s nationality?", "refuse"),
        Case(f"What is the phone number of {b.name}?", "refuse"),
    ]


@dataclass
class Outcome:
    case: Case
    answer: LibraryAnswer | None
    error: str | None
    score: float
    notes: list[str]


def score(case: Case, answer: LibraryAnswer, k: int) -> tuple[float, list[str]]:
    notes: list[str] = []
    shown = {r.document_id for r in answer.retrieval.retrieved}
    cited = {c.document_id for c in answer.citations}
    text = answer.answer.lower()

    if case.kind == "refuse":
        ok = not answer.found and not cited
        return (1.0 if ok else 0.0), ([] if ok else ["answered a question the data cannot answer"])

    if case.kind == "lookup":
        ok = all(s.lower() in text for s in case.must_contain) and case.expected <= cited
        if not ok:
            notes.append(f"expected {case.must_contain} citing the right licence")
        return (1.0 if ok else 0.0), notes

    if case.kind == "count":
        ok = all(s.lower() in text.split() or s.lower() in text for s in case.must_contain)
        if not ok:
            notes.append(f"expected the count {case.must_contain}")
        return (1.0 if ok else 0.0), notes

    # Set question. Retrieval has to put the right licences in front of the model (as many as it
    # can show), and the model has to cite those and nothing else.
    reachable = min(len(case.expected), k)
    covered = len(shown & case.expected)
    retrieval_recall = 1.0 if reachable == 0 else covered / reachable
    visible = shown & case.expected
    precision = 1.0 if not cited else len(cited & case.expected) / len(cited)
    recall = 1.0 if not visible else len(cited & visible) / len(visible)
    notes.append(
        f"retrieval {covered}/{reachable}, cited precision {precision:.2f}, recall {recall:.2f}"
    )
    return min(retrieval_recall, precision, recall), notes


# ---- run ---------------------------------------------------------------------------------------


def seed(factory, people: list[Person]) -> None:
    with factory() as db:
        for p in people:
            db.add(
                Document(
                    id=p.doc_id,
                    session_id=SESSION,
                    image_key=f"{uuid.uuid4().hex}.jpg",
                    sha256=uuid.uuid4().hex,
                    mime="image/jpeg",
                    width=1,
                    height=1,
                )
            )
        db.flush()
        for p in people:
            db.add(
                Record(
                    document_id=p.doc_id,
                    extracted_json={},
                    corrected_json=p.values.model_dump(),
                    diff_json={},
                    saved_at=datetime.now(UTC),
                )
            )
        db.commit()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--licences", type=int, default=40)
    parser.add_argument("--seed", type=int, default=7, help="changes the synthetic licences")
    parser.add_argument("--model", help="override QA_MODEL")
    parser.add_argument("--min-score", type=float, default=0.0)
    parser.add_argument("--limit", type=int, help="only run the first N questions")
    args = parser.parse_args()

    settings = get_settings()
    if not settings.gemini_api_key:
        print("GEMINI_API_KEY is not set (backend/.env).")
        return 2
    key = settings.gemini_api_key.get_secret_value()
    model = args.model or settings.qa_model
    k = settings.library_top_k

    llm = PacedLlm(GeminiClient(key))
    embedder = GeminiEmbedder(
        key, model=settings.embedding_model, dimensions=settings.embedding_dimensions
    )
    people = make_people(args.licences, args.seed)
    today = datetime.now(UTC).date()
    cases = build_cases(people, today)[: args.limit]

    with tempfile.TemporaryDirectory() as tmp:
        engine = make_engine(f"sqlite:///{tmp}/eval.db")
        init_db(engine)
        factory = make_session_factory(engine)
        seed(factory, people)

        print(f"{len(people)} licences, top-k {k}, model {model}, embeddings {embedder.model_id}\n")
        outcomes: list[Outcome] = []
        for case in cases:
            try:
                with factory() as db:
                    answer = ask_library(
                        db,
                        llm=llm,
                        embedder=embedder,
                        session_id=SESSION,
                        question=case.question,
                        model=model,
                        top_k=k,
                        today=today,
                    )
            except AppError as exc:
                outcomes.append(Outcome(case, None, exc.code.value, 0.0, [exc.message]))
                print(f"ERR   {case.question}  ({exc.code.value})")
                continue
            points, notes = score(case, answer, k)
            outcomes.append(Outcome(case, answer, None, points, notes))
            mark = "PASS" if points >= 0.999 else "PART" if points > 0 else "FAIL"
            info = answer.retrieval
            print(
                f"{mark}  {case.question}\n      -> {answer.answer[:110]}\n"
                f"      filters={info.filters} matching={info.matching} shown={info.shown} "
                f"semantic={info.semantic}  {'; '.join(notes)}"
            )
        engine.dispose()

    overall = sum(o.score for o in outcomes) / len(outcomes) if outcomes else 0.0
    write_report(outcomes, len(people), args.seed, k, model, embedder.model_id, overall)
    print(f"\noverall {overall:.0%} over {len(outcomes)} questions -> {REPORT.name}")
    return 0 if overall >= args.min_score else 1


def write_report(
    outcomes: list[Outcome],
    total: int,
    seed: int,
    k: int,
    model: str,
    embed_model: str,
    overall: float,
) -> None:
    lines = [
        "# Ask your licences: eval report",
        "",
        f"Generated {datetime.now(UTC):%Y-%m-%d %H:%M} UTC. Live run against the real models.",
        "",
        f"- Library: **{total} synthetic licences** (seed {seed}), the model is shown at most **{k}** per question",
        f"- Answer model `{model}`, embeddings `{embed_model}`",
        f"- Prompts: `{LIBRARY_QA_PROMPT_VERSION}`, `{PLAN_PROMPT_VERSION}`",
        f"- **Overall: {overall:.0%}** (mean of per-question scores; partial credit for set questions)",
        "",
        "The prompts were tuned against the default library (40 licences, seed 7) after a first run,",
        "so that library is no longer an unseen test. Use `--seed` / `--licences` for a fresh one.",
        "",
        "Correct answers are computed from the same data in code. For set questions the score is the",
        "minimum of: retrieval recall (did the right licences reach the model, up to the most it can",
        "see), citation precision (everything cited is a correct match) and citation recall (every",
        "correct match it was shown was cited).",
        "",
        "| Question | Type | Filters applied | Matching / shown | Score | Detail |",
        "|---|---|---|---|---|---|",
    ]
    for o in outcomes:
        info = o.answer.retrieval if o.answer else None
        lines.append(
            f"| {o.case.question} | {o.case.kind} "
            f"| {', '.join(info.filters) if info and info.filters else '-'} "
            f"| {f'{info.matching} / {info.shown}' if info else '-'} "
            f"| {o.score:.2f} | {o.error or '; '.join(o.notes) or '-'} |"
        )
    REPORT.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    sys.exit(main())
