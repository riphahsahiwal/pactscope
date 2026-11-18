"""Isolated extraction worker (M1, docs/m1/01 §5).

Run as::

    python -m app.workers.extract <input_path> <output_path> [mime_type]

The worker reads one stored file, runs the pure ``parse_document``
function, and writes the result (page rows as JSON) to the output
path. It imports ONLY the extraction module — no database access, no
settings, no credentials. The parent passes a minimal environment
(PATH + PYTHONPATH only) and enforces the timeout.

Exit codes: 0 means the worker ran to completion — the result file
then carries either ``"pages"`` (success) or ``"error"`` (an
expected parse failure: PARSER_ERROR / EMPTY_EXTRACTION /
ENCRYPTED_DOCUMENT). A non-zero exit or a signal death means the
worker crashed, and the parent marks the version failed with
WORKER_CRASHED. The worker never prints document text.

Memory ceiling: the worker applies its own RLIMIT_AS from the
``EXTRACTION_WORKER_MAX_RSS_MB`` environment variable as its first
action (the parent passes it in the minimal env). RLIMIT_AS is an
approximate ceiling on Linux, not a hard guarantee — if the worker
exceeds it, allocation fails and the worker dies, which the parent
treats as a crash (``failed``, never successful). The limit is
applied in the worker (single-threaded at startup) rather than via
``preexec_fn``, which is unsafe in the API process's threaded
background-task pool.
"""

import json
import os
import resource
import sys
from pathlib import Path

# The worker must not import anything that reads configuration or
# credentials. Only the pure extraction module is allowed.
from app.services.extraction import (
    EmptyExtraction,
    EncryptedDocument,
    ParserError,
    parse_document,
)


def _apply_memory_ceiling() -> None:
    """Apply the parent's RLIMIT_AS ceiling (best effort, Linux only)."""
    raw = os.environ.get("EXTRACTION_WORKER_MAX_RSS_MB", "")
    try:
        limit_mb = int(raw)
    except ValueError:
        return
    if limit_mb <= 0:
        return
    try:
        resource.setrlimit(resource.RLIMIT_AS, (limit_mb * 1024 * 1024, -1))
    except (ValueError, OSError):
        pass


def main(argv: list[str]) -> int:
    _apply_memory_ceiling()
    if len(argv) not in (3, 4):
        print(
            "usage: python -m app.workers.extract <input> <output> [mime]",
            file=sys.stderr,
        )
        return 2
    input_path = Path(argv[1])
    output_path = Path(argv[2])
    mime_arg = argv[3] if len(argv) == 4 else None
    try:
        data = input_path.read_bytes()
    except OSError:
        output_path.write_text(
            json.dumps(
                {"error": {"code": "PARSER_ERROR", "message": "The file could not be read."}}
            ),
            encoding="utf-8",
        )
        return 0
    mime = mime_arg or (
        "application/pdf"
        if data.startswith(b"%PDF-")
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    try:
        parsed = parse_document(data, mime)
    except EncryptedDocument:
        output_path.write_text(
            json.dumps(
                {
                    "error": {
                        "code": "ENCRYPTED_DOCUMENT",
                        "message": "This PDF is password-protected.",
                    }
                }
            ),
            encoding="utf-8",
        )
        return 0
    except EmptyExtraction:
        output_path.write_text(
            json.dumps(
                {
                    "error": {
                        "code": "EMPTY_EXTRACTION",
                        "message": "No text could be extracted from this document.",
                    }
                }
            ),
            encoding="utf-8",
        )
        return 0
    except ParserError:
        output_path.write_text(
            json.dumps(
                {"error": {"code": "PARSER_ERROR", "message": "The file could not be read."}}
            ),
            encoding="utf-8",
        )
        return 0
    result = {
        "pages": [
            {
                "page_number": p.page_number,
                "text": p.text,
                "quality": p.quality,
                "char_count": p.char_count,
                "warnings": p.warnings,
                "metadata": p.metadata,
            }
            for p in parsed.pages
        ],
        "page_count": parsed.page_count,
        "warnings": parsed.warnings,
        "pipeline_version": parsed.pipeline_version,
    }
    output_path.write_text(json.dumps(result), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
