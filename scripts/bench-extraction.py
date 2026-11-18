#!/usr/bin/env python3
"""Benchmark M1/M2-A extraction (doc 07 §6; AC-37, AC-38).

Runs the real worker subprocess (``python -m app.workers.extract``)
over every extractable fixture, repeated ``--repetitions`` times per
fixture (default 5), and reports per-fixture and per-size-class
statistics: sample count, mean/p50/p95 worker wall time, mean CPU
time (user+sys), peak RSS, and failure rate. Size classes follow
AC-37 (page count, not file size): <=20 pages and 21-100 pages.

Per-run peak RSS and CPU are measured by a wrapper mode of this
same script (``--wrap-worker``): the wrapper spawns exactly one
worker and reads its own ``RUSAGE_CHILDREN`` afterwards, so each
repetition gets a true per-run peak instead of the cumulative
high-water mark a single process would report. The wrapper also
enforces the 60 s worker deadline (``--timeout``); a run that
exceeds it is killed as a group and counted as a failure.

No threshold is asserted — the numbers inform whether the 512 MB
RLIMIT_AS ceiling (doc 01 §5) needs tuning and whether the 21-100
page p95 target (<60 s) is met. Prints a table; exits 0 unless a
fixture fails to extract. ``--output-json`` writes the full results.

Usage: ``backend/.venv/bin/python scripts/bench-extraction.py
[--repetitions N] [--output-json PATH]`` from the repository root.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import resource
import signal
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND = REPO_ROOT / "backend"
M1_FIXTURES = BACKEND / "tests" / "fixtures" / "m1"
M2A_FIXTURES = BACKEND / "tests" / "fixtures" / "m2a-long"

sys.path.insert(0, str(BACKEND))

WORKER_TIMEOUT_S = 60
RSS_CEILING_MB = 512
PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _size_class(page_count: int) -> str:
    if page_count <= 20:
        return "<=20 pages"
    return "21-100 pages"


def _percentile(values: list[float], pct: float) -> float:
    """Nearest-rank percentile (deterministic for small n)."""
    ordered = sorted(values)
    rank = max(1, math.ceil(pct / 100 * len(ordered)))
    return ordered[rank - 1]


def _wrap_worker(input_path: Path, output_path: Path, mime: str, timeout_s: int) -> dict:
    """Run ONE worker and report its own wall time, CPU, peak RSS.

    This runs as a child of the benchmark (``--wrap-worker`` mode) so
    ``RUSAGE_CHILDREN`` here describes exactly this one worker.
    """
    env = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": str(BACKEND),
        "EXTRACTION_WORKER_MAX_RSS_MB": str(RSS_CEILING_MB),
    }
    started = time.monotonic()
    timed_out = False
    exit_code: int | None = None
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "app.workers.extract",
            str(input_path),
            str(output_path),
            mime,
        ],
        env=env,
        cwd=str(input_path.parent),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    try:
        exit_code = proc.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        exit_code = proc.wait()
    wall_s = time.monotonic() - started
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    result = json.loads(output_path.read_text(encoding="utf-8")) if output_path.exists() else {}
    return {
        "worker_wall_s": round(wall_s, 3),
        "worker_cpu_s": round(usage.ru_utime + usage.ru_stime, 3),
        "worker_peak_rss_mb": round(usage.ru_maxrss / 1024, 1),
        "worker_exit": exit_code,
        "timed_out": timed_out,
        "pages": len(result.get("pages", [])),
        "error": (result.get("error") or {}).get("code"),
    }


def _run_worker_repeated(
    name: str, mime: str, fixture_dir: Path, repetitions: int, timeout_s: int
) -> dict:
    """Run the worker ``repetitions`` times via the wrapper; summarize."""
    data = (fixture_dir / name).read_bytes()
    runs: list[dict] = []
    with tempfile.TemporaryDirectory(prefix="bench-extract-") as tmp:
        tmp_path = Path(tmp)
        input_path = tmp_path / f"input.{'pdf' if 'pdf' in mime else 'docx'}"
        output_path = tmp_path / "result.json"
        input_path.write_bytes(data)
        for _ in range(repetitions):
            if output_path.exists():
                output_path.unlink()
            proc = subprocess.run(
                [
                    sys.executable,
                    str(Path(__file__).resolve()),
                    "--wrap-worker",
                    str(input_path),
                    str(output_path),
                    mime,
                    "--timeout",
                    str(timeout_s),
                ],
                env={
                    "PATH": os.environ.get("PATH", ""),
                    "PYTHONPATH": str(BACKEND),
                },
                capture_output=True,
                text=True,
                timeout=timeout_s + 30,
                check=False,
            )
            if proc.returncode != 0 or not proc.stdout.strip():
                runs.append(
                    {
                        "worker_wall_s": timeout_s,
                        "worker_cpu_s": 0.0,
                        "worker_peak_rss_mb": 0.0,
                        "worker_exit": proc.returncode,
                        "timed_out": True,
                        "pages": 0,
                        "error": "WRAPPER_FAILED",
                    }
                )
            else:
                runs.append(json.loads(proc.stdout))
    walls = [r["worker_wall_s"] for r in runs]
    failures = sum(
        1 for r in runs if r["timed_out"] or r["worker_exit"] != 0 or r["error"] is not None
    )
    return {
        "fixture": name,
        "size_bytes": len(data),
        "worker_runs": runs,
        "n": len(runs),
        "mean_wall_s": round(statistics.fmean(walls), 3),
        "p50_wall_s": round(_percentile(walls, 50), 3),
        "p95_wall_s": round(_percentile(walls, 95), 3),
        "max_wall_s": round(max(walls), 3),
        "mean_cpu_s": round(statistics.fmean([r["worker_cpu_s"] for r in runs]), 3),
        "peak_rss_mb": round(max(r["worker_peak_rss_mb"] for r in runs), 1),
        "mean_rss_mb": round(statistics.fmean([r["worker_peak_rss_mb"] for r in runs]), 1),
        "failures": failures,
        "pages": runs[0]["pages"] if runs else 0,
    }


def _collect_fixtures() -> list[dict]:
    """Every extractable fixture (expected ready/partial) with its manifest."""
    collected = []
    for fixture_dir in (M1_FIXTURES, M2A_FIXTURES):
        manifest_path = fixture_dir / "manifest.json"
        if not manifest_path.exists():
            continue
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for name, entry in sorted(manifest.items()):
            if entry.get("expected") not in ("ready", "partial"):
                continue
            mime = DOCX if name.endswith(".docx") else PDF
            collected.append(
                {
                    "name": name,
                    "fixture_dir": fixture_dir,
                    "mime": mime,
                    "page_count": entry.get("page_count"),
                    "size_class": _size_class(entry.get("page_count", 0)),
                }
            )
    return collected


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repetitions", type=int, default=5)
    parser.add_argument("--timeout", type=int, default=WORKER_TIMEOUT_S)
    parser.add_argument("--output-json", type=Path, default=None)
    parser.add_argument("--wrap-worker", nargs=3, metavar=("INPUT", "OUTPUT", "MIME"))
    args = parser.parse_args(argv)

    if args.wrap_worker is not None:
        input_path, output_path, mime = args.wrap_worker
        stats = _wrap_worker(Path(input_path), Path(output_path), mime, args.timeout)
        print(json.dumps(stats))
        return 0

    if args.repetitions < 1:
        parser.error("--repetitions must be >= 1")
    if args.timeout < 1:
        parser.error("--timeout must be >= 1")

    from app.services.extraction import parse_document

    rows: list[dict] = []
    for fixture in _collect_fixtures():
        data = (fixture["fixture_dir"] / fixture["name"]).read_bytes()
        started = time.monotonic()
        parse_document(data, fixture["mime"])
        in_process_s = time.monotonic() - started
        row = _run_worker_repeated(
            fixture["name"],
            fixture["mime"],
            fixture["fixture_dir"],
            args.repetitions,
            args.timeout,
        )
        row["size_class"] = fixture["size_class"]
        row["page_count"] = fixture["page_count"]
        row["in_process_s"] = round(in_process_s, 3)
        rows.append(row)

    print(
        f"{'fixture':<18} {'pages':>5} {'n':>2} {'mean s':>7} {'p50 s':>6} "
        f"{'p95 s':>6} {'max s':>6} {'cpu s':>6} {'peak RSS MB':>11} {'fail':>4}  in-proc s"
    )
    for row in rows:
        print(
            f"{row['fixture']:<18} {row['page_count']:>5} {row['n']:>2} "
            f"{row['mean_wall_s']:>7.3f} {row['p50_wall_s']:>6.3f} "
            f"{row['p95_wall_s']:>6.3f} {row['max_wall_s']:>6.3f} "
            f"{row['mean_cpu_s']:>6.3f} {row['peak_rss_mb']:>11.1f} "
            f"{row['failures']:>4}  {row['in_process_s']:.3f}"
        )

    by_class: dict[str, list[dict]] = {}
    for row in rows:
        by_class.setdefault(row["size_class"], []).append(row)
    print("\nPer size class (worker subprocess, repeated runs):")
    class_summary: dict[str, dict] = {}
    for size_class, class_rows in sorted(by_class.items()):
        walls = [r["worker_wall_s"] for row in class_rows for r in row["worker_runs"]]
        failures = sum(row["failures"] for row in class_rows)
        summary = {
            "n": len(walls),
            "fixtures": len(class_rows),
            "mean_wall_s": round(statistics.fmean(walls), 3),
            "p50_wall_s": round(_percentile(walls, 50), 3),
            "p95_wall_s": round(_percentile(walls, 95), 3),
            "max_wall_s": round(max(walls), 3),
            "mean_cpu_s": round(
                statistics.fmean(
                    [r["worker_cpu_s"] for row in class_rows for r in row["worker_runs"]]
                ),
                3,
            ),
            "peak_rss_mb": round(
                max(r["worker_peak_rss_mb"] for row in class_rows for r in row["worker_runs"]),
                1,
            ),
            "failures": failures,
        }
        class_summary[size_class] = summary
        print(
            f"  {size_class}: n={summary['n']} over {summary['fixtures']} fixture(s), "
            f"mean {summary['mean_wall_s']:.3f}s, p50 {summary['p50_wall_s']:.3f}s, "
            f"p95 {summary['p95_wall_s']:.3f}s, max {summary['max_wall_s']:.3f}s, "
            f"mean CPU {summary['mean_cpu_s']:.3f}s, peak RSS {summary['peak_rss_mb']:.1f} MB "
            f"(ceiling {RSS_CEILING_MB} MB), failures {failures}"
        )

    total_failures = sum(row["failures"] for row in rows)
    largest = max(rows, key=lambda r: r["size_bytes"])
    print(
        f"\nLargest fixture: {largest['fixture']} "
        f"({largest['size_bytes']} bytes, {largest['page_count']} pages): "
        f"mean worker {largest['mean_wall_s']}s, p95 {largest['p95_wall_s']}s, "
        f"peak RSS {largest['peak_rss_mb']} MB (ceiling {RSS_CEILING_MB} MB)."
    )
    print(
        f"Deadline: {WORKER_TIMEOUT_S}s worker timeout; "
        f"{'no timeouts' if total_failures == 0 else f'{total_failures} failed run(s)'} "
        f"across {sum(row['n'] for row in rows)} runs."
    )

    if args.output_json is not None:
        payload = {
            "repetitions": args.repetitions,
            "timeout_s": args.timeout,
            "rss_ceiling_mb": RSS_CEILING_MB,
            "fixtures": rows,
            "by_size_class": class_summary,
        }
        args.output_json.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"\nFull results written to {args.output_json}")

    return 0 if total_failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
