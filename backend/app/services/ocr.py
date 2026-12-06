"""Tesseract OCR -> reading-ordered lines with word-level boxes (normalised to 0-1)."""

import io
from collections import defaultdict

import pytesseract
from PIL import Image
from pytesseract import Output

from app.core.errors import AppError, ErrorCode
from app.schemas.ocr import Box, OcrLine, OcrWord

# psm 11 = "sparse text": finds text anywhere, which suits cards with scattered label/value pairs.
_TESSERACT_CONFIG = "--psm 11"
_TIMEOUT_SECONDS = 30
_MIN_LINE_CONF = 40.0  # drops the junk lines Tesseract invents from holograms and guilloche
# A line needs at least one letter/digit. A lone character ("A+" is a blood group) is only
# believable when the engine is fairly sure about it.
_MIN_CONF_SINGLE_CHAR = 60.0


def run_ocr(image_bytes: bytes, *, lang: str = "eng") -> list[OcrLine]:
    with Image.open(io.BytesIO(image_bytes)) as opened:
        img = opened.convert("RGB")
    width, height = img.size

    try:
        data = pytesseract.image_to_data(
            img,
            lang=lang,
            config=_TESSERACT_CONFIG,
            output_type=Output.DICT,
            timeout=_TIMEOUT_SECONDS,
        )
    except (pytesseract.TesseractNotFoundError, pytesseract.TesseractError, RuntimeError):
        raise AppError(
            ErrorCode.OCR_UNAVAILABLE, "Text recognition is unavailable right now."
        ) from None

    grouped: dict[tuple[int, int, int], list[OcrWord]] = defaultdict(list)
    for i, text in enumerate(data["text"]):
        text = text.strip()
        conf = float(data["conf"][i])
        if not text or conf < 0:
            continue
        left, top = data["left"][i], data["top"][i]
        box = Box(
            x0=left / width,
            y0=top / height,
            x1=(left + data["width"][i]) / width,
            y1=(top + data["height"][i]) / height,
        )
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        grouped[key].append(OcrWord(text=text, box=box, conf=conf))

    candidates: list[tuple[str, Box, float, list[OcrWord]]] = []
    for words in grouped.values():
        words.sort(key=lambda w: w.box.x0)
        text = " ".join(w.text for w in words)
        conf = sum(w.conf for w in words) / len(words)
        alnum = sum(ch.isalnum() for ch in text)
        if conf < _MIN_LINE_CONF or alnum == 0:
            continue
        if alnum == 1 and conf < _MIN_CONF_SINGLE_CHAR:
            continue
        candidates.append((text, Box.union([w.box for w in words]), conf, words))

    # Reading order: top to bottom (1%-of-height rows), then left to right.
    candidates.sort(key=lambda c: (round(c[1].y0 * 100), c[1].x0))

    return [
        OcrLine(id=f"L{n:02d}", text=text, box=box, conf=round(conf, 1), words=words)
        for n, (text, box, conf, words) in enumerate(candidates, start=1)
    ]
