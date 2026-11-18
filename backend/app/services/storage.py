"""Private file storage (M1, docs/m1/01 §3.1, 02 §5).

The ingestion service stores original uploads behind the
``StorageBackend`` protocol so the Supabase backend can replace the
local one without touching ingestion. Keys are opaque
(``<version_uuid>.<ext>``) and never contain an organisation id, a
contract id, or the original filename. Files are only ever served
through the authorized download endpoint — there is no public URL.

Permissions: files 0600, directories 0700. Writes are atomic: bytes
go to a temp file in ``storage/tmp/`` and are renamed into place, so
a crash mid-write leaves either the old state or the complete file,
never a half-written object.
"""

import os
import re
import tempfile
from pathlib import Path
from typing import Protocol

# A storage key is a bare filename: a UUID plus a short extension.
# Anything with a separator, a parent reference, or an unexpected
# character is rejected outright — a key can never escape the root.
_KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]*$")


class StorageError(Exception):
    """The storage backend could not complete the operation."""


class StorageBackend(Protocol):
    """Put/get/delete/exists by opaque key; never exposes a path."""

    def put(self, key: str, data: bytes) -> None: ...
    def get(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...
    def exists(self, key: str) -> bool: ...


def validate_key(key: str) -> str:
    """Return the key unchanged, or raise StorageError.

    Rejects path traversal (``/``, ``\\``, ``..``), empty keys, and
    anything that is not a bare filename. The key is never used as a
    path without this check.
    """
    if not key or key in (".", "..") or "/" in key or "\\" in key:
        raise StorageError(f"Invalid storage key: {key!r}")
    if not _KEY_RE.match(key):
        raise StorageError(f"Invalid storage key: {key!r}")
    return key


class LocalFilesystemStorage:
    """Filesystem storage under one root directory.

    Layout (flat, opaque)::

        <root>/<key>            # one file per version
        <root>/tmp/             # atomic-write temp files only

    The root is created on first use (mode 0700). It is never inside
    ``web/`` or ``backend/`` and is gitignored.
    """

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)
        self._tmp_dir = self.root / "tmp"

    def _path(self, key: str) -> Path:
        """Resolve a validated key inside the root (never escapes)."""
        validate_key(key)
        path = self.root / key
        # Defence in depth: the resolved path must stay under the root
        # even if the key check above is ever weakened.
        if path.parent != self.root:
            raise StorageError(f"Invalid storage key: {key!r}")
        return path

    def _ensure_dirs(self) -> None:
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(self.root, 0o700)
        self._tmp_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(self._tmp_dir, 0o700)

    def put(self, key: str, data: bytes) -> None:
        """Write bytes atomically (temp file + rename), mode 0600."""
        path = self._path(key)
        self._ensure_dirs()
        fd, tmp_name = tempfile.mkstemp(prefix=".put-", dir=self._tmp_dir)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            os.chmod(tmp_name, 0o600)
            os.replace(tmp_name, path)
            os.chmod(path, 0o600)
        except BaseException:
            try:
                os.unlink(tmp_name)
            except FileNotFoundError:
                pass
            raise

    def get(self, key: str) -> bytes:
        """Read the stored bytes, or raise FileNotFoundError."""
        path = self._path(key)
        try:
            return path.read_bytes()
        except FileNotFoundError as exc:
            raise FileNotFoundError(f"No stored object for key: {key!r}") from exc

    def delete(self, key: str) -> None:
        """Remove the stored object; deleting a missing key is a no-op."""
        path = self._path(key)
        try:
            path.unlink()
        except FileNotFoundError:
            pass

    def exists(self, key: str) -> bool:
        """True when a file exists for the key."""
        return self._path(key).exists()

    def list_keys(self) -> list[str]:
        """All stored object keys (bare filenames in the root)."""
        self._ensure_dirs()
        return sorted(p.name for p in self.root.iterdir() if p.is_file())

    def tmp_dir(self) -> Path:
        """The temp directory (created, mode 0700) — the only place
        the extraction worker writes. Under the storage root, never
        under /tmp (512 MB tmpfs on this VM)."""
        self._ensure_dirs()
        return self._tmp_dir

    def list_stale_tmp(self, older_than_seconds: float) -> list[str]:
        """Temp files older than the given age (for the sweep report)."""
        import time

        self._ensure_dirs()
        now = time.time()
        stale: list[str] = []
        for p in self._tmp_dir.iterdir():
            if p.is_file() and now - p.stat().st_mtime > older_than_seconds:
                stale.append(p.name)
        return sorted(stale)
