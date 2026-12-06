"""Locate a value the model read inside the OCR output.

The model reports the printed line(s) it read each value from. We find the best-matching run of
consecutive OCR words for each line, which gives (a) a tight bounding box for the highlight and
(b) an independent check that the OCR engine saw the same text. A value that OCR cannot find is
`unverified`, not wrong: Tesseract is weaker than the vision model on photos and holograms.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from rapidfuzz import fuzz

from app.schemas.ocr import Box, OcrLine, OcrWord

VERIFIED_AT = 90.0
PARTIAL_AT = 75.0
_SHORT_TARGET = 3  # normalised targets shorter than this need an exact token match


@dataclass(frozen=True)
class Grounding:
    boxes: list[Box]  # one per evidence line that matched
    score: float  # 0-100, the weakest evidence line (a field is only as verified as its worst line)

    @property
    def status(self) -> str:
        if self.score >= VERIFIED_AT:
            return "verified"
        if self.score >= PARTIAL_AT:
            return "partial"
        return "unverified"


def normalise(text: str) -> str:
    """Case-fold and keep only letters and digits, so 'MH12 2019-0001234' == 'mh1220190001234'."""
    return "".join(ch for ch in text.casefold() if ch.isalnum())


def ground_lines(evidence_lines: Sequence[str], ocr_lines: Sequence[OcrLine]) -> Grounding | None:
    """Match each printed line to the OCR output. None if there is nothing to match against."""
    targets = [t for t in (line.strip() for line in evidence_lines) if normalise(t)]
    if not targets or not ocr_lines:
        return None

    boxes: list[Box] = []
    weakest = 100.0
    for target in targets:
        score, box = _best_match(target, ocr_lines)
        weakest = min(weakest, score)
        if box is not None and score >= PARTIAL_AT:
            boxes.append(box)
    return Grounding(boxes=boxes, score=weakest)


def _best_match(target: str, ocr_lines: Sequence[OcrLine]) -> tuple[float, Box | None]:
    target_norm = normalise(target)
    max_len = int(len(target_norm) * 1.5) + 2
    best_score, best_words = 0.0, None

    for line in ocr_lines:
        words = line.words
        norms = [normalise(w.text) for w in words]
        for start in range(len(words)):
            if not norms[start]:
                continue  # a window must not begin on bare punctuation (":" would widen the box)
            joined = ""
            for end in range(start, len(words)):
                joined += norms[end]
                if len(joined) > max_len:
                    break
                if not norms[end]:
                    continue  # ...nor end on it; the previous window already covers this text
                score = _score(target, target_norm, joined, words[start : end + 1])
                if score > best_score:
                    best_score, best_words = score, words[start : end + 1]

    box = Box.union([w.box for w in best_words]) if best_words else None
    return best_score, box


def _score(target: str, target_norm: str, joined: str, words: Sequence[OcrWord]) -> float:
    if len(target_norm) < _SHORT_TARGET:
        # Tiny values like "O+" or "A+" would fuzzy-match stray letters, so demand an exact token.
        exact = len(words) == 1 and words[0].text.casefold() == target.casefold()
        return 100.0 if exact else 0.0
    return fuzz.ratio(target_norm, joined)
