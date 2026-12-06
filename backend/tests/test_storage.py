import re

import pytest

from app.storage.image_store import InvalidKeyError, LocalDiskStore


def test_save_read_delete_roundtrip(store: LocalDiskStore):
    key = store.save(b"abc", "png")
    assert re.fullmatch(r"[0-9a-f]{32}\.png", key)
    assert store.read(key) == b"abc"
    store.delete(key)
    with pytest.raises(FileNotFoundError):
        store.read(key)


def test_keys_are_random(store: LocalDiskStore):
    assert store.save(b"x", "jpg") != store.save(b"x", "jpg")


def test_delete_missing_is_a_noop(store: LocalDiskStore):
    store.delete("0" * 32 + ".png")


@pytest.mark.parametrize(
    "key",
    [
        "../../etc/passwd",
        "../" + "a" * 32 + ".png",
        "/etc/passwd",
        "a" * 32 + ".exe",
        "a" * 31 + ".png",
        "A" * 32 + ".png",
        "a" * 32 + ".png/../x.png",
        "",
    ],
)
def test_hostile_keys_are_rejected(store: LocalDiskStore, key: str):
    with pytest.raises(InvalidKeyError):
        store.read(key)
    with pytest.raises(InvalidKeyError):
        store.delete(key)


def test_unsupported_extension_is_rejected(store: LocalDiskStore):
    with pytest.raises(InvalidKeyError):
        store.save(b"x", "svg")


def test_no_temp_files_left_behind(store: LocalDiskStore, settings):
    store.save(b"x", "png")
    leftovers = [p for p in settings.uploads_dir.iterdir() if p.suffix == ".tmp"]
    assert leftovers == []
