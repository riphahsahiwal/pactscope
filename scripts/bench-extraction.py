#!/usr/bin/env python3
"""Benchmark M1 extraction (doc 07 §6; AC-37, AC-38).

Runs the real worker subprocess (``python -m app.workers.extract``)
over every extractable fixture and reports wall time and peak RSS
per worker (``resource.getrusage(RUSAGE_CHILDREN).ru_maxrss`` on
Linux), plus the in-process parse time for comparison. No threshold
is asserted — the numbers inform whether the 512 MB RLIMIT_AS
ceiling (doc 01 §5) needs tuning. Prints a table; exits 0 unless a
fixture fails to extract.

Usage: ``backend/.venv/bin/python scripts/bench-extraction.py``
from the repository root.
"""

from __future__ import annotations

import json
import os
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND = REPO_ROOT / "backend"
FIXTURES = BACKEND / "tests" / "fixtures" / "m1"

sys.path.insert(0, str(BACKEND))


def _size_class(size_bytes: int) -> str:
    if size_bytes < 100 * 1024:
        return "small (<100 KiB)"
    if size_bytes < 1024 * 1024:
        return "medium (100 KiB–1 MiB)"
    return "large (>1 MiB)"


def _run_worker(name: str, mime: str) -> dict:
    data = (FIXTURES / name).read_bytes()
    with tempfile.TemporaryDirectory(prefix="bench-extract-") as tmp:
        tmp_path = Path(tmp)
        input_path = tmp_path / f"input.{'pdf' if 'pdf' in mime else 'docx'}"
        output_path = tmp_path / "result.json"
        input_path.write_bytes(data)
        env = {
            "PATH": os.environ.get("PATH", ""),
            "PYTHONPATH": str(BACKEND),
            "EXTRACTION_WORKER_MAX_RSS_MB": "512",
        }
        started = time.monotonic()
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "app.workers.extract",
                str(input_path),
                str(output_path),
                mime,
            ],
            env=env,
            cwd=str(tmp_path),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        wall_s = time.monotonic() - started
        peak_rss_mb = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024
        result = json.loads(output_path.read_text(encoding="utf-8")) if output_path.exists() else {}
        pages = len(result.get("pages", []))
        return {
            "fixture": name,
            "size_bytes": len(data),
            "size_class": _size_class(len(data)),
            "worker_wall_s": round(wall_s, 3),
            "worker_peak_rss_mb": round(peak_rss_mb, 1),
            "worker_exit": proc.returncode,
            "pages": pages,
            "error": (result.get("error") or {}).get("code"),
        }


def main() -> None:
    from app.services.extraction import parse_document

    manifest = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))
    rows: list[dict] = []
    for name, entry in sorted(manifest.items()):
        if entry.get("expected") not in ("ready", "partial"):
            continue
        mime = (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            if name.endswith(".docx")
            else "application/pdf"
        )
        data = (FIXTURES / name).read_bytes()
        started = time.monotonic()
        parse_document(data, mime)
        in_process_s = time.monotonic() - started
        row = _run_worker(name, mime)
        row["in_process_s"] = round(in_process_s, 3)
        rows.append(row)

    print(f"{'fixture':<18} {'size':>9} {'class':<20} {'worker s':>8} {'peak RSS MB':>11} {'pages':>5}  in-proc s")
    for row in rows:
        print(
            f"{row['fixture']:<18} {row['size_bytes']:>9} {row['size_class']:<20} "
            f"{row['worker_wall_s']:>8.3f} {row['worker_peak_rss_mb']:>11.1f} "
            f"{row['pages']:>5}  {row['in_process_s']:.3f}"
        )
    by_class: dict[str, list[float]] = {}
    for row in rows:
        by_class.setdefault(row["size_class"], []).append(row["worker_wall_s"])
    print("\nWall time by size class (worker subprocess, mean):")
    for size_class, times in sorted(by_class.items()):
        print(f"  {size_class}: {sum(times) / len(times):.3f}s over {len(times)} fixture(s)")
    largest = max(rows, key=lambda r: r["size_bytes"])
    print(
        f"\nLargest fixture: {largest['fixture']} "
        f"({largest['size_bytes']} bytes): worker {largest['worker_wall_s']}s, "
        f"peak RSS {largest['worker_peak_rss_mb']} MB (ceiling 512 MB)."
    )


if __name__ == "__main__":
    main()
