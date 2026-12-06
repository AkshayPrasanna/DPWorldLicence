"""Validate and normalise an uploaded image.

This is the security boundary for uploads. We never trust the filename or Content-Type:
the bytes are opened with Pillow, the format must be JPEG or PNG, dimensions are checked
before decoding, and the stored copy is *re-encoded from pixels* so EXIF/GPS and any
appended or embedded payload are dropped. The returned image is also the one the OCR and
the bounding boxes refer to, so everything shares a single pixel space.
"""

import hashlib
import io
from collections.abc import Sequence
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.errors import AppError, ErrorCode
from app.schemas.ocr import Box

# Pillow format name -> (extension, mime)
_ALLOWED = {"JPEG": ("jpg", "image/jpeg"), "PNG": ("png", "image/png")}


@dataclass(frozen=True)
class NormalisedImage:
    data: bytes
    ext: str
    mime: str
    width: int
    height: int
    sha256: str


def normalise_upload(
    raw: bytes, *, max_bytes: int, max_pixels: int, max_long_side: int
) -> NormalisedImage:
    if not raw:
        raise AppError(ErrorCode.IMAGE_UNREADABLE, "The uploaded file is empty.")
    if len(raw) > max_bytes:
        raise AppError(
            ErrorCode.FILE_TOO_LARGE, f"The file is larger than {max_bytes // (1024 * 1024)} MB."
        )

    try:
        ext, mime = _ALLOWED[_sniff_format(raw, max_pixels)]
        with Image.open(io.BytesIO(raw)) as img:
            img.load()  # decode fully now so truncated/corrupt files fail here
            img = ImageOps.exif_transpose(img)  # bake in the camera rotation
            clean = _to_clean_rgb(img)
    except AppError:
        raise
    except UnidentifiedImageError:
        raise AppError(
            ErrorCode.UNSUPPORTED_TYPE, "Only JPEG and PNG images are supported."
        ) from None
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise AppError(ErrorCode.FILE_TOO_LARGE, "The image dimensions are too large.") from None
    except (OSError, SyntaxError, ValueError):
        raise AppError(
            ErrorCode.IMAGE_UNREADABLE, "The image could not be read. It may be corrupt."
        ) from None

    if max(clean.size) > max_long_side:
        clean.thumbnail((max_long_side, max_long_side), Image.Resampling.LANCZOS)

    return _encode(clean, ext, mime)


def crop_to_box(
    data: bytes, box: Box, *, pad: float = 0.02, avoid: Sequence[Box] = ()
) -> NormalisedImage:
    """Crop a stored (already normalised) image to a normalised box, with a little padding.

    Used when one upload contains several licences and the user picks one. The padding never
    reaches into any box in `avoid` (the other licences): where one sits beside, above or below,
    padding stops halfway across the gap, so no sliver of the neighbouring card ends up in the crop.
    The crop is re-encoded like any other image, so it gets its own pixel space for OCR and highlights.
    """
    x0, y0, x1, y1 = box.x0 - pad, box.y0 - pad, box.x1 + pad, box.y1 + pad
    for other in avoid:
        beside = other.y1 > box.y0 and other.y0 < box.y1  # shares rows with this licence
        stacked = other.x1 > box.x0 and other.x0 < box.x1  # shares columns with it
        if beside and other.x0 >= box.x1:
            x1 = min(x1, max(box.x1, (box.x1 + other.x0) / 2))
        if beside and other.x1 <= box.x0:
            x0 = max(x0, min(box.x0, (box.x0 + other.x1) / 2))
        if stacked and other.y0 >= box.y1:
            y1 = min(y1, max(box.y1, (box.y1 + other.y0) / 2))
        if stacked and other.y1 <= box.y0:
            y0 = max(y0, min(box.y0, (box.y0 + other.y1) / 2))

    try:
        with Image.open(io.BytesIO(data)) as img:
            img.load()
            fmt = img.format
            width, height = img.size
            left, top = max(int(x0 * width), 0), max(int(y0 * height), 0)
            right, bottom = min(int(x1 * width) + 1, width), min(int(y1 * height) + 1, height)
            if right - left < 16 or bottom - top < 16:
                raise AppError(ErrorCode.IMAGE_UNREADABLE, "The selected area is too small.")
            clean = _to_clean_rgb(img.crop((left, top, right, bottom)))
    except (OSError, SyntaxError, ValueError):
        raise AppError(ErrorCode.IMAGE_UNREADABLE, "The image could not be read.") from None
    ext, mime = _ALLOWED[fmt]
    return _encode(clean, ext, mime)


def _encode(clean: Image.Image, ext: str, mime: str) -> NormalisedImage:
    out = io.BytesIO()
    if ext == "jpg":
        clean.save(out, format="JPEG", quality=92, optimize=True)
    else:
        clean.save(out, format="PNG", optimize=True)
    data = out.getvalue()
    return NormalisedImage(
        data=data,
        ext=ext,
        mime=mime,
        width=clean.width,
        height=clean.height,
        sha256=hashlib.sha256(data).hexdigest(),
    )


def _sniff_format(raw: bytes, max_pixels: int) -> str:
    """Read only the header: confirm the real format and reject huge dimensions before decoding."""
    with Image.open(io.BytesIO(raw)) as img:
        fmt = img.format
        if fmt not in _ALLOWED:
            raise AppError(ErrorCode.UNSUPPORTED_TYPE, "Only JPEG and PNG images are supported.")
        width, height = img.size
        if width * height > max_pixels:
            raise AppError(ErrorCode.FILE_TOO_LARGE, "The image dimensions are too large.")
        return fmt


def _to_clean_rgb(img: Image.Image) -> Image.Image:
    """Flatten transparency onto white and copy pixels into a fresh image with no metadata."""
    rgba = img.convert("RGBA")
    background = Image.new("RGB", rgba.size, (255, 255, 255))
    background.paste(rgba, mask=rgba.getchannel("A"))
    return background
