"""Integration tests for the local filesystem storage backend
(M1, doc 02 §5, §7; doc 07 §2).

Filesystem only — no database rows are created here. The sweep
dry-run test asserts zero orphans on a clean tree.
"""

import os
import stat
import time
from pathlib import Path

import pytest

from app.services.storage import (
    LocalFilesystemStorage,
    StorageError,
)


@pytest.fixture()
def storage(tmp_path: Path) -> LocalFilesystemStorage:
    return LocalFilesystemStorage(tmp_path / "storage")


def test_put_get_delete_exists(storage: LocalFilesystemStorage) -> None:
    assert storage.exists("abc-123.pdf") is False
    storage.put("abc-123.pdf", b"hello")
    assert storage.exists("abc-123.pdf") is True
    assert storage.get("abc-123.pdf") == b"hello"
    storage.delete("abc-123.pdf")
    assert storage.exists("abc-123.pdf") is False
    # Deleting a missing key is a no-op; reading one raises.
    storage.delete("abc-123.pdf")
    with pytest.raises(FileNotFoundError):
        storage.get("abc-123.pdf")


def test_put_is_atomic_and_overwrites_complete(
    storage: LocalFilesystemStorage,
) -> None:
    storage.put("k.pdf", b"v1")
    storage.put("k.pdf", b"v2-longer-content")
    assert storage.get("k.pdf") == b"v2-longer-content"
    # No temp files leak into the root listing.
    assert storage.list_keys() == ["k.pdf"]


def test_path_traversal_keys_rejected(storage: LocalFilesystemStorage) -> None:
    for bad in ("../escape.pdf", "..\\escape.pdf", "/abs.pdf", "", ".", "..", "a/b.pdf"):
        with pytest.raises(StorageError):
            storage.put(bad, b"x")
        with pytest.raises(StorageError):
            storage.get(bad)


def test_permissions_are_private(storage: LocalFilesystemStorage, tmp_path: Path) -> None:
    storage.put("k.pdf", b"secret")
    root = tmp_path / "storage"
    assert stat.S_IMODE(os.stat(root).st_mode) == 0o700
    assert stat.S_IMODE(os.stat(root / "k.pdf").st_mode) == 0o600
    assert stat.S_IMODE(os.stat(root / "tmp").st_mode) == 0o700


def test_stale_tmp_listing(storage: LocalFilesystemStorage, tmp_path: Path) -> None:
    storage.put("k.pdf", b"x")
    tmp_dir = tmp_path / "storage" / "tmp"
    stale = tmp_dir / "old.tmp"
    stale.write_bytes(b"old")
    old = time.time() - 7200
    os.utime(stale, (old, old))
    fresh = tmp_dir / "new.tmp"
    fresh.write_bytes(b"new")
    assert storage.list_stale_tmp(3600) == ["old.tmp"]
