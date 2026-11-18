"""Upload validators (M1, docs/m1/02 §2–§4, §6; 03 §7.3).

Pure functions, unit-tested. They implement the fixed validation
order from document 02 §2 — cheap checks first, parser last — and
raise ``UploadValidationError`` (status code + stable error code +
plain-language message) on the first failure. The ingestion service
maps that error onto the API error envelope; no document text, path,
or stack trace ever appears in a message.

The content-signature check is hand-rolled and authoritative:
python-magic is a second opinion only (A2 proved it alone cannot
tell a truncated DOCX from a valid one). If libmagic is unavailable
the hand-rolled check still gates the upload.
"""

import io
import zipfile

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

ALLOWED_EXTENSIONS = {".pdf", ".docx"}
ALLOWED_MIMES = {PDF_MIME, DOCX_MIME}
EXTENSION_TO_MIME = {".pdf": PDF_MIME, ".docx": DOCX_MIME}

# ZIP decompression bounds (founder-approved, 2026-11-18): the ratio
# is 100x (legitimate DOCX files measure ~24x; the A2 test bomb
# measured 1,015x). Bounds are enforced on the actual decompressed
# bytes, not on ZIP metadata, which can lie.
ZIP_MAX_RATIO = 100
ZIP_MAX_TOTAL_BYTES = 100 * 1024 * 1024
ZIP_MAX_ENTRY_BYTES = 50 * 1024 * 1024
ZIP_MAX_ENTRIES = 1_000

MAX_DISPLAY_FILENAME_CHARS = 120

# Magic MIME types that are consistent with a PDF/DOCX upload. Older
# libmagic databases report a DOCX as plain application/zip; current
# ones report the WordprocessingML MIME. Anything else (executable,
# script, image, plain text) means the bytes are not what the client
# claims.
_MAGIC_OK = {PDF_MIME, DOCX_MIME, "application/zip"}


class UploadValidationError(ValueError):
    """A rejected upload: HTTP status + stable code + safe message."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def _too_large(message: str) -> UploadValidationError:
    return UploadValidationError(413, "FILE_TOO_LARGE", message)


def _bad_type(message: str) -> UploadValidationError:
    return UploadValidationError(415, "FILE_TYPE_NOT_ALLOWED", message)


def _ingestion_failed(message: str) -> UploadValidationError:
    return UploadValidationError(422, "INGESTION_FAILED", message)


def validate_size(data: bytes, max_bytes: int) -> None:
    """0 bytes → 422 (empty); over the cap → 413 (too large)."""
    if len(data) == 0:
        raise _ingestion_failed("The file is empty.")
    if len(data) > max_bytes:
        raise _too_large(f"This file is larger than the {max_bytes // (1024 * 1024)} MB limit.")


def validate_extension(filename: str) -> str:
    """Return the verified extension ('pdf' or 'docx'), or raise 415."""
    name = (filename or "").rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    dot = name.rfind(".")
    ext = name[dot:].lower() if dot >= 0 else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise _bad_type("Only PDF and DOCX files are accepted.")
    return ext[1:]


def validate_declared_mime(declared_mime: str | None, extension: str) -> str:
    """The multipart part's MIME must match the extension, or raise 415."""
    expected = EXTENSION_TO_MIME["." + extension]
    if (declared_mime or "").strip().lower() != expected:
        raise _bad_type("Only PDF and DOCX files are accepted.")
    return expected


def detect_content_type(data: bytes) -> str | None:
    """Hand-rolled magic-byte detection: 'pdf', 'docx', or None.

    PDF: bytes start with ``%PDF-``. DOCX: a ZIP container (``PK\\x03\\x04``)
    that contains ``word/document.xml``. A ZIP that is not a DOCX
    (renamed .zip/.xlsx/.pptx) returns None.
    """
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                if "word/document.xml" in zf.namelist():
                    return "docx"
        except zipfile.BadZipFile:
            return None
        return None
    return None


def validate_signature(data: bytes, extension: str) -> str:
    """The content signature must match the extension, or raise 415.

    A mismatch (renamed executable, PDF bytes with a .docx name)
    is rejected even when extension and MIME each look valid alone.
    """
    detected = detect_content_type(data)
    if detected is None or detected != extension:
        raise _bad_type("Only PDF and DOCX files are accepted.")
    return detected


def magic_mime(data: bytes) -> str | None:
    """libmagic's MIME guess, or None when libmagic is unavailable."""
    try:
        import magic  # python-magic
    except ImportError:
        return None
    try:
        return str(magic.from_buffer(data, mime=True))
    except Exception:
        return None


def validate_magic_mime(data: bytes) -> None:
    """Second opinion: libmagic must agree the bytes are PDF/ZIP, or 415.

    Skipped when libmagic is unavailable — the hand-rolled signature
    check above is the authoritative gate.
    """
    mime = magic_mime(data)
    if mime is None:
        return
    if mime.lower() not in _MAGIC_OK:
        raise _bad_type("Only PDF and DOCX files are accepted.")


def check_zip_bounds(data: bytes) -> None:
    """Enforce DOCX decompression bounds on actual decompressed bytes.

    Total uncompressed size ≤ 100x the file size and ≤ 100 MiB,
    entry count ≤ 1,000, no entry larger than 50 MiB. The ZIP is
    streamed with a running total — it is never extracted to disk
    and never decompressed unbounded. Violations (and unreadable
    ZIPs) raise 422 INGESTION_FAILED.
    """
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise _ingestion_failed("The file could not be read.") from exc
    with zf:
        names = zf.namelist()
        if len(names) > ZIP_MAX_ENTRIES:
            raise _ingestion_failed("The file could not be read.")
        total_limit = min(len(data) * ZIP_MAX_RATIO, ZIP_MAX_TOTAL_BYTES)
        total = 0
        for info in zf.infolist():
            # Stream the entry in chunks and count real bytes: ZIP
            # metadata (file_size) can lie, so the loop reads to EOF
            # and counts what actually decompresses — never trusting
            # the declared size for either bound.
            entry_total = 0
            with zf.open(info, "r") as fh:
                while True:
                    chunk = fh.read(1024 * 1024)
                    if not chunk:
                        break
                    entry_total += len(chunk)
                    total += len(chunk)
                    if entry_total > ZIP_MAX_ENTRY_BYTES or total > total_limit:
                        raise _ingestion_failed("The file could not be read.")
        if total > total_limit:
            raise _ingestion_failed("The file could not be read.")


def sanitize_filename(filename: str) -> str:
    """Sanitize a client filename into a display name (never a path).

    Strips directory components, rejects NUL bytes outright, keeps
    only Unicode letters/digits/spaces/``.``/``-``/``_`` (anything
    else becomes ``_``), and truncates to 120 characters while
    preserving the extension where possible. An empty result becomes
    ``"document"`` (+ the extension, if any).
    """
    if "\x00" in filename:
        raise UploadValidationError(422, "VALIDATION_ERROR", "The file name is not valid.")
    name = filename.replace("\\", "/").rsplit("/", 1)[-1]
    cleaned = "".join(
        ch if (ch.isalnum() or ch in (" ", ".", "-", "_")) else "_" for ch in name
    ).strip(" .")
    if not cleaned:
        return "document"
    if len(cleaned) <= MAX_DISPLAY_FILENAME_CHARS:
        return cleaned
    # Truncate the stem, preserving the extension where possible.
    dot = cleaned.rfind(".")
    ext = cleaned[dot:] if 0 < dot < len(cleaned) - 1 else ""
    stem = cleaned[:dot] if ext else cleaned
    keep = MAX_DISPLAY_FILENAME_CHARS - len(ext)
    return (stem[:keep] + ext) if keep > 0 else cleaned[:MAX_DISPLAY_FILENAME_CHARS]


def validate_upload(
    data: bytes,
    filename: str,
    declared_mime: str | None,
    *,
    max_bytes: int,
) -> tuple[str, str, str]:
    """Run the fixed validation chain (doc 02 §2, steps 3–6 + ZIP bounds).

    Returns ``(extension, mime, sanitized_filename)``. Raises
    ``UploadValidationError`` on the first failure. The parser probe
    (step 7) and the page-count limit (step 8) run in the ingestion
    service, after this chain passes.
    """
    validate_size(data, max_bytes)
    extension = validate_extension(filename)
    mime = validate_declared_mime(declared_mime, extension)
    validate_signature(data, extension)
    validate_magic_mime(data)
    if extension == "docx":
        check_zip_bounds(data)
    return extension, mime, sanitize_filename(filename)
