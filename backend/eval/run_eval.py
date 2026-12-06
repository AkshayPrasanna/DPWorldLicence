"""Live extraction eval against the specimen licences (calls the real Gemini API).

Run from backend/:
    python -m eval.run_eval                      # uses EXTRACTION_MODEL from .env
    python -m eval.run_eval --model gemini-...   # try another model
    python -m eval.run_eval --min-accuracy 0.95  # exit 1 if any sample scores below this

For each sample it runs the real pipeline (Tesseract + Gemini + grounding + validation), scores
the form values against hand-labelled ground truth, reports how many values OCR could verify,
asks the sample's Q&A questions (including ones the card cannot answer, to catch invented
answers), and checks that the combined two-licence image is detected as two licences. Writes
eval/report.md, which is committed so reviewers can see the numbers. Exit status is 1 if any
question is answered when the card does not state it, or if a threshold below is missed.
"""

import argparse
import json
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import ClassVar

from app.config import get_settings
from app.core.errors import AppError, ErrorCode
from app.schemas.licence import Field_, Licence
from app.services.extraction import EXTRACTION_PROMPT_VERSION
from app.services.image_io import normalise_upload
from app.services.llm import GeminiClient
from app.services.pipeline import PipelineResult, process_image
from app.services.qa import QA_PROMPT_VERSION, ask
from eval.scoring import (
    FieldResult,
    QaResult,
    accuracy,
    count,
    score_answer,
    score_licence,
)

HERE = Path(__file__).resolve().parent
GT_DIR = HERE / "ground_truth"
SAMPLES_DIR = HERE.parents[1] / "samples"
REPORT = HERE / "report.md"
COMBINED = SAMPLES_DIR / "both_licences_combined.png"


class PacedLlm:
    """Spaces out model calls and waits out rate limits, so a long eval is not lost to a 429.

    The app's own client retries briefly (right for an interactive request). An eval makes dozens of
    calls in a row, so it needs to be patient instead.
    """

    RETRYABLE: ClassVar[frozenset[ErrorCode]] = frozenset(
        {ErrorCode.LLM_RATE_LIMITED, ErrorCode.LLM_TIMEOUT}
    )

    def __init__(
        self,
        inner,
        *,
        pause_s: float = 2.0,
        retries: int = 4,
        wait_s: float = 20.0,
        sleep=time.sleep,
    ):
        self._inner, self._pause, self._retries, self._wait, self._sleep = (
            inner,
            pause_s,
            retries,
            wait_s,
            sleep,
        )
        self._first = True

    def generate_structured(self, **kwargs):
        for attempt in range(self._retries + 1):
            if not self._first:
                self._sleep(self._pause)
            self._first = False
            try:
                return self._inner.generate_structured(**kwargs)
            except AppError as exc:
                if exc.code not in self.RETRYABLE or attempt == self._retries:
                    raise
                print(
                    f"   ({exc.code.value}; waiting {self._wait:.0f}s, retry {attempt + 1}/{self._retries})",
                    flush=True,
                )
                self._sleep(self._wait)
        raise AssertionError("unreachable")


def load_image(path: Path):
    settings = get_settings()
    return normalise_upload(
        path.read_bytes(),
        max_bytes=settings.max_upload_bytes,
        max_pixels=settings.max_image_pixels,
        max_long_side=settings.max_long_side,
    )


def all_fields(licence: Licence) -> list[Field_]:
    scalars = [
        getattr(licence, n)
        for n in (
            "full_name",
            "guardian_name",
            "licence_number",
            "date_of_birth",
            "date_of_issue",
            "date_of_expiry",
            "address",
            "issuing_authority",
            "blood_group",
            "restrictions",
        )
    ]
    classes = [f for c in licence.vehicle_classes for f in (c.code, c.issue_date, c.valid_till)]
    return [f for f in scalars + classes if f.status != "missing"]


def evaluate_qa(
    llm, *, model: str, image, result: PipelineResult, cases: list[dict]
) -> list[QaResult]:
    """Ask each question exactly as the app would (image + OCR lines + automatic reading)."""
    scored = []
    for case in cases:
        try:
            answer = ask(
                llm,
                model=model,
                image=image,
                ocr=result.ocr,
                licence=result.licence,
                question=case["question"],
            )
        except AppError as exc:  # keep going: report it, do not lose the rest of the run
            scored.append(
                QaResult(
                    case["question"],
                    bool(case["expect_found"]),
                    False,
                    f"[{exc.code.value}]",
                    "error",
                )
            )
            continue
        scored.append(score_answer(case, found=answer.found, answer=answer.answer))
    return scored


def check_multi(llm, model: str) -> tuple[bool, str]:
    """The combined image must be detected as two licences, one left and one right."""
    try:
        result = process_image(load_image(COMBINED), llm=llm, extraction_model=model)
    except AppError as exc:  # report it as a failed check instead of aborting the whole run
        return False, f"pipeline raised {exc.code.value}: {exc.message}"
    if result.outcome != "multiple_licences":
        return False, f"outcome was '{result.outcome}', expected 'multiple_licences'"
    centres = [(b.x0 + b.x1) / 2 for b in result.candidates]
    ok = len(centres) == 2 and centres[0] < 0.5 < centres[1]
    return ok, f"{len(centres)} candidates, x-centres {[round(c, 2) for c in centres]}"


def render_report(
    sections: list[dict], multi: tuple[bool, str] | None, model: str, qa_model: str
) -> str:
    out = [
        "# Extraction and Q&A eval report",
        "",
        f"- Run: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"- Extraction model: `{model}`; prompt version: `{EXTRACTION_PROMPT_VERSION}`",
        f"- Q&A model: `{qa_model}`; prompt version: `{QA_PROMPT_VERSION}`",
        "- Pipeline under test: Tesseract OCR + Gemini vision + grounding + validation",
        "- Ground truth: hand-labelled in `eval/ground_truth/`. `hallucinated` means the model",
        "  filled a field the card does not print.",
        "",
        "## Summary",
        "",
        "| Sample | Fields scored | Accuracy | Wrong | Missed | Hallucinated | OCR-verified | Latency |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for s in sections:
        r: list[FieldResult] = s["results"]
        out.append(
            f"| {s['name']} | {len(r)} | {accuracy(r):.0%} | {count(r, 'wrong')} | "
            f"{count(r, 'missed')} | {count(r, 'hallucinated')} | {s['verified']} | "
            f"{s['latency_ms'] / 1000:.1f}s |"
        )
    out += [
        "",
        "### Q&A",
        "",
        "`answered anyway` = the model gave an answer to a question the card cannot answer.",
        "",
        "| Sample | Questions | Correct | Wrong answer | Wrongly said not stated | Answered anyway | Errors |",
        "|---|---|---|---|---|---|---|",
    ]
    for s in sections:
        q: list[QaResult] = s["qa"]
        n = lambda outcome, q=q: sum(x.outcome == outcome for x in q)
        out.append(
            f"| {s['name']} | {len(q)} | {n('correct')} | {n('wrong_answer')} | "
            f"{n('missed')} | {n('hallucinated')} | {n('error')} |"
        )
    if multi is not None:
        out += [
            "",
            "## Multiple licences in one image",
            "",
            f"{'PASS' if multi[0] else 'FAIL'}: {multi[1]}",
        ]
    for s in sections:
        out += [
            "",
            f"## {s['name']}",
            "",
            "| Field | Expected | Got | Result |",
            "|---|---|---|---|",
        ]
        for r in s["results"]:
            mark = "ok" if r.ok else f"**{r.outcome}**"
            out.append(f"| {r.name} | {r.expected or '-'} | {r.got or '-'} | {mark} |")
        if s["issues"]:
            out += ["", "Validation issues raised: " + ", ".join(sorted(s["issues"]))]
        out += [
            "",
            f"### Q&A: {s['name']}",
            "",
            "| Question | Expected | Answer | Result |",
            "|---|---|---|---|",
        ]
        for x in s["qa"]:
            expected = "answer" if x.expect_found else "not stated"
            shown = f"{x.answer} ({'found' if x.found else 'not found'})".replace("|", "/")
            mark = "ok" if x.ok else f"**{x.outcome}**"
            out.append(f"| {x.question} | {expected} | {shown} | {mark} |")
    return "\n".join(out) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--model", help="override EXTRACTION_MODEL")
    parser.add_argument("--min-accuracy", type=float, default=0.0)
    parser.add_argument("--skip-multi", action="store_true", help="skip the combined-image check")
    parser.add_argument("--pause", type=float, default=2.0, help="seconds between model calls")
    args = parser.parse_args()

    settings = get_settings()
    if not settings.gemini_api_key:
        print(
            "GEMINI_API_KEY is not set (put it in backend/.env). Nothing was run.", file=sys.stderr
        )
        return 2
    model = args.model or settings.extraction_model
    qa_model = settings.qa_model
    llm = PacedLlm(GeminiClient(settings.gemini_api_key.get_secret_value()), pause_s=args.pause)

    sections, worst = [], 1.0
    for gt_path in sorted(GT_DIR.glob("*.json")):
        truth = json.loads(gt_path.read_text())
        image = load_image(SAMPLES_DIR / truth["file"])
        result = process_image(
            image,
            llm=llm,
            extraction_model=model,
            escalation_model=settings.escalation_model,
            expect_single=True,
        )
        results = score_licence(truth, result.licence.to_values())
        statuses = Counter(f.status for f in all_fields(result.licence))
        worst = min(worst, accuracy(results))
        sections.append(
            {
                "name": truth["file"],
                "results": results,
                "verified": f"{statuses['verified']}/{sum(statuses.values())}",
                "latency_ms": result.latency_ms,
                "issues": {i.code for i in result.issues},
            }
        )
        qa = evaluate_qa(llm, model=qa_model, image=image, result=result, cases=truth["qa"])
        sections[-1]["qa"] = qa
        bad = [r for r in results if not r.ok]
        print(f"{truth['file']}: {accuracy(results):.0%} ({len(bad)} not ok)")
        for r in bad:
            print(f"   {r.outcome:12} {r.name}: expected {r.expected!r}, got {r.got!r}")
        print(f"   Q&A: {sum(x.ok for x in qa)}/{len(qa)} correct")
        for x in qa:
            if not x.ok:
                print(f"   {x.outcome:12} {x.question!r} -> {x.answer!r}")

    multi = None if args.skip_multi else check_multi(llm, model)
    if multi:
        print(f"multi-licence image: {'PASS' if multi[0] else 'FAIL'} ({multi[1]})")

    REPORT.write_text(render_report(sections, multi, model, qa_model))
    print(f"report written to {REPORT}")

    invented = any(x.outcome == "hallucinated" for sec in sections for x in sec["qa"])
    errored = any(x.outcome == "error" for sec in sections for x in sec["qa"])
    failed = (
        worst < args.min_accuracy or invented or errored or (multi is not None and not multi[0])
    )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
