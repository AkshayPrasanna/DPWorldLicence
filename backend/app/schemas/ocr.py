"""OCR output types. All coordinates are normalised to 0-1 of the stored image."""

from pydantic import BaseModel


class Box(BaseModel):
    x0: float
    y0: float
    x1: float
    y1: float

    @staticmethod
    def union(boxes: list["Box"]) -> "Box":
        return Box(
            x0=min(b.x0 for b in boxes),
            y0=min(b.y0 for b in boxes),
            x1=max(b.x1 for b in boxes),
            y1=max(b.y1 for b in boxes),
        )

    @staticmethod
    def from_box_2d(box_2d: list[int] | None) -> "Box | None":
        """Gemini boxes are [ymin, xmin, ymax, xmax] on a 0-1000 scale. Returns None if unusable."""
        if not box_2d or len(box_2d) != 4:
            return None
        ymin, xmin, ymax, xmax = (min(max(v, 0), 1000) / 1000 for v in box_2d)
        if xmax <= xmin or ymax <= ymin:
            return None
        return Box(x0=xmin, y0=ymin, x1=xmax, y1=ymax)


class OcrWord(BaseModel):
    text: str
    box: Box
    conf: float  # 0-100


class OcrLine(BaseModel):
    id: str  # "L01", "L02", ... stable within one document; used for Q&A citations
    text: str
    box: Box
    conf: float  # mean word confidence, 0-100
    page: int = 1
    words: list[OcrWord]
