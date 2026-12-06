"""Where normalised licence images live.

`ImageStore` is the seam: today there is one implementation (local disk); moving to S3/GCS
means writing one more class with the same three methods.

Keys are always server-generated (`<uuid hex>.<jpg|png>`) and validated on every access,
so no user-supplied string can ever reach the filesystem.
"""

import os
import re
import uuid
from pathlib import Path
from typing import Protocol

ALLOWED_EXTENSIONS = frozenset({"jpg", "png"})
_KEY_RE = re.compile(r"^[0-9a-f]{32}\.(jpg|png)$")


class InvalidKeyError(ValueError):
    pass


class ImageStore(Protocol):
    def save(self, data: bytes, ext: str) -> str: ...

    def read(self, key: str) -> bytes: ...

    def delete(self, key: str) -> None: ...


class LocalDiskStore:
    def __init__(self, root: Path) -> None:
        root.mkdir(parents=True, exist_ok=True)
        self._root = root.resolve()

    def save(self, data: bytes, ext: str) -> str:
        if ext not in ALLOWED_EXTENSIONS:
            raise InvalidKeyError(f"unsupported extension: {ext!r}")
        key = f"{uuid.uuid4().hex}.{ext}"
        path = self._path(key)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, path)  # atomic: readers never see a half-written file
        return key

    def read(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def _path(self, key: str) -> Path:
        if not _KEY_RE.fullmatch(key):
            raise InvalidKeyError("invalid image key")
        path = (self._root / key).resolve()
        if path.parent != self._root:  # belt and braces on top of the regex
            raise InvalidKeyError("invalid image key")
        return path
