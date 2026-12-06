import io
import itertools
from collections.abc import Iterator
from pathlib import Path

import pytest
from PIL import Image
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.session import init_db, make_engine, make_session_factory
from app.storage.image_store import LocalDiskStore


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,  # never read a developer's real .env in tests
        data_dir=tmp_path / "data",
        frontend_dir=tmp_path / "no-ui",  # tests must not depend on a local frontend build
        gemini_api_key=None,
        cors_origins="http://localhost:5173",
    )


@pytest.fixture
def store(settings: Settings) -> LocalDiskStore:
    return LocalDiskStore(settings.uploads_dir)


@pytest.fixture
def db(settings: Settings) -> Iterator[Session]:
    engine = make_engine(settings.database_url)
    settings.resolved_data_dir.mkdir(parents=True, exist_ok=True)
    init_db(engine)
    factory = make_session_factory(engine)
    with factory() as session:
        yield session
    engine.dispose()


def make_image_bytes(
    fmt: str = "JPEG", size: tuple[int, int] = (320, 200), mode: str = "RGB", **save_kwargs
) -> bytes:
    """Build a small in-memory image. Pixels vary so it is not trivially compressible."""
    img = Image.new(mode, size)
    px = img.load()
    for x in range(size[0]):
        for y in range(size[1]):
            v = (x * 7 + y * 13) % 256
            px[x, y] = (v, 255 - v, (x + y) % 256) if mode == "RGB" else (v, 255 - v, 90, 128)
    out = io.BytesIO()
    img.save(out, format=fmt, **save_kwargs)
    return out.getvalue()


_image_numbers = itertools.count(1)


def unique_image(fmt: str = "JPEG", **kwargs) -> bytes:
    """A different image on every call. Uploading identical bytes twice is (rightly) refused."""
    n = next(_image_numbers)
    return make_image_bytes(fmt, size=(320 + n, 200), **kwargs)
