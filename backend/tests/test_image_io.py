import io

import pytest
from PIL import Image, PngImagePlugin

from app.core.errors import AppError, ErrorCode
from app.schemas.ocr import Box
from app.services.image_io import crop_to_box, normalise_upload
from tests.conftest import make_image_bytes

LIMITS = {"max_bytes": 8 * 1024 * 1024, "max_pixels": 40_000_000, "max_long_side": 2000}


def normalise(raw: bytes, **overrides):
    return normalise_upload(raw, **{**LIMITS, **overrides})


def code_of(raw: bytes, **overrides) -> ErrorCode:
    with pytest.raises(AppError) as exc:
        normalise(raw, **overrides)
    return exc.value.code


def test_jpeg_roundtrip():
    result = normalise(make_image_bytes("JPEG"))
    assert (result.ext, result.mime) == ("jpg", "image/jpeg")
    assert (result.width, result.height) == (320, 200)
    assert len(result.sha256) == 64
    with Image.open(io.BytesIO(result.data)) as img:
        assert img.format == "JPEG"


def test_png_roundtrip():
    result = normalise(make_image_bytes("PNG"))
    assert (result.ext, result.mime) == ("png", "image/png")


def test_exif_is_stripped_and_rotation_is_baked_in():
    exif = Image.Exif()
    exif[0x0112] = 6  # orientation: rotate 270 to display upright
    exif[0x010F] = "SecretCameraMaker"
    raw = make_image_bytes("JPEG", size=(300, 100), exif=exif.tobytes())

    result = normalise(raw)

    assert (result.width, result.height) == (100, 300)  # rotated
    with Image.open(io.BytesIO(result.data)) as img:
        assert len(img.getexif()) == 0
    assert b"SecretCameraMaker" not in result.data


def test_png_text_chunks_are_dropped():
    img = Image.new("RGB", (50, 50), "white")
    meta = PngImagePlugin.PngInfo()
    meta.add_text("Comment", "leak-me")
    out = io.BytesIO()
    img.save(out, format="PNG", pnginfo=meta)

    result = normalise(out.getvalue())

    assert b"leak-me" not in result.data


def test_large_image_is_downscaled_keeping_aspect_ratio():
    result = normalise(make_image_bytes("PNG", size=(1200, 600)), max_long_side=400)
    assert (result.width, result.height) == (400, 200)


def test_transparent_png_is_flattened_onto_white():
    img = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    out = io.BytesIO()
    img.save(out, format="PNG")
    result = normalise(out.getvalue())
    with Image.open(io.BytesIO(result.data)) as decoded:
        assert decoded.convert("RGB").getpixel((5, 5)) == (255, 255, 255)


def test_text_file_renamed_to_png_is_rejected_as_unsupported():
    assert code_of(b"this is definitely not an image") == ErrorCode.UNSUPPORTED_TYPE


def test_real_but_unsupported_format_is_rejected():
    assert code_of(make_image_bytes("GIF", mode="RGB")) == ErrorCode.UNSUPPORTED_TYPE


def test_empty_file_is_unreadable():
    assert code_of(b"") == ErrorCode.IMAGE_UNREADABLE


def test_truncated_image_is_unreadable():
    raw = make_image_bytes("JPEG", size=(400, 400))
    assert code_of(raw[: len(raw) // 2]) == ErrorCode.IMAGE_UNREADABLE


def test_oversized_file_is_rejected():
    assert code_of(make_image_bytes("JPEG"), max_bytes=100) == ErrorCode.FILE_TOO_LARGE


def test_pixel_bomb_is_rejected_before_decoding():
    # A solid-colour PNG compresses to a few KB but would decode to millions of pixels.
    out = io.BytesIO()
    Image.new("RGB", (4000, 4000), "white").save(out, format="PNG")
    raw = out.getvalue()
    assert len(raw) < 1_000_000
    assert code_of(raw, max_pixels=1_000_000) == ErrorCode.FILE_TOO_LARGE


def test_crop_padding_does_not_reach_into_a_neighbouring_licence():
    raw = make_image_bytes("PNG", size=(1000, 200))
    left = Box(x0=0.0, y0=0.1, x1=0.49, y1=0.9)
    right = Box(x0=0.51, y0=0.1, x1=1.0, y1=0.9)

    unguarded = crop_to_box(raw, left, pad=0.05)
    guarded = crop_to_box(raw, left, pad=0.05, avoid=[right])

    assert unguarded.width > 520  # padding spills 40px into the neighbour...
    assert 490 <= guarded.width <= 502  # ...but stops halfway across the gap when told about it


def test_crop_padding_also_respects_licences_above_and_below():
    raw = make_image_bytes("PNG", size=(200, 1000))
    top = Box(x0=0.1, y0=0.0, x1=0.9, y1=0.49)
    bottom = Box(x0=0.1, y0=0.51, x1=0.9, y1=1.0)

    guarded = crop_to_box(raw, bottom, pad=0.05, avoid=[top])

    assert 490 <= guarded.height <= 502


def test_crop_ignores_far_away_and_overlapping_boxes():
    raw = make_image_bytes("PNG", size=(1000, 200))
    box = Box(x0=0.2, y0=0.1, x1=0.4, y1=0.9)
    plain = crop_to_box(raw, box, pad=0.05)

    far = Box(x0=0.9, y0=0.1, x1=1.0, y1=0.9)
    overlapping = Box(x0=0.35, y0=0.1, x1=0.6, y1=0.9)

    assert crop_to_box(raw, box, pad=0.05, avoid=[far]).width == plain.width
    # An overlapping box is already inside the licence's own area: never shrink below the box itself.
    assert crop_to_box(raw, box, pad=0.05, avoid=[overlapping]).width >= 200
