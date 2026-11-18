"""Document ingestion service (M1, docs/m1/01 §4.1–§4.2, 02 §2, §7–§8).

Owns the upload state machine: authorize → validate → store →
version row → schedule extraction → audit. Parsing itself happens in
an isolated child process (``app.workers.extract``), never in the API
process — the parent enforces the 60-second deadline, kills the
worker's process group on timeout, reaps the child, and cleans up
its temp files. An incomplete extraction is never marked successful.

Concurrency: at most ``max_concurrent_extractions`` worker processes
run at once (a semaphore in this module); further uploads wait in
``queued``. Version numbers are assigned under the contract-row lock
(``FOR UPDATE``), so two simultaneous uploads to one contract get
versions 1 and 2 in order.
"""

import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import BackgroundTasks
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.auth.dependencies import CurrentUser, require_organization_member
from app.core.config import Settings
from app.core.errors import ApiError
from app.database.session import get_session_factory
from app.database.tenant import set_tenant_context
from app.models.tables import Contract, DocumentPage, DocumentVersion
from app.repositories import audit as audit_repo
from app.repositories import contracts as contracts_repo
from app.repositories import documents as documents_repo
from app.services.extraction import (
    PIPELINE_VERSION,
    EncryptedDocument,
    ParserError,
    probe_document,
)
from app.services.storage import LocalFilesystemStorage, StorageBackend, StorageError
from app.services.validators import UploadValidationError, validate_upload

# Worker failure codes (doc 01 §4.2). Stored in extraction_metadata —
# never document text, never a stack trace.
TIMEOUT_CODE = "EXTRACTION_TIMEOUT"
CRASHED_CODE = "WORKER_CRASHED"
PARSER_ERROR_CODE = "PARSER_ERROR"
STORAGE_READ_FAILED_CODE = "STORAGE_READ_FAILED"
EMPTY_EXTRACTION_CODE = "EMPTY_EXTRACTION"
ENCRYPTED_CODE = "ENCRYPTED_DOCUMENT"
STALE_JOB_CODE = "STALE_JOB"

# Contract status follows the latest version (doc 01 §6).
_VERSION_TO_CONTRACT_STATUS = {
    "queued": "uploaded",
    "processing": "processing",
    "ready": "ready",
    "partial": "ready",
    "failed": "failed",
}

_SEMAPHORES: dict[int, threading.Semaphore] = {}
_SEMAPHORES_LOCK = threading.Lock()


def _extraction_semaphore(limit: int) -> threading.Semaphore:
    """One semaphore per limit, shared by every upload in this process."""
    with _SEMAPHORES_LOCK:
        semaphore = _SEMAPHORES.get(limit)
        if semaphore is None:
            semaphore = threading.Semaphore(limit)
            _SEMAPHORES[limit] = semaphore
        return semaphore


def _api_error_from_validation(exc: UploadValidationError) -> ApiError:
    return ApiError(exc.status_code, exc.code, exc.message)


def _storage_key(version_id: UUID, extension: str) -> str:
    """Opaque key: <version_uuid>.<ext> (doc 02 §5)."""
    return f"{version_id}.{extension}"


def sync_contract_status(db: Session, contract: Contract) -> None:
    """Derive the contract status from its latest version (doc 01 §6).

    No versions → draft. The status is a summary, never a second
    source of truth.
    """
    latest = documents_repo.latest_version_for_contract(db, contract.id)
    if latest is None or latest.extraction_status is None:
        contract.status = "draft"
        return
    contract.status = _VERSION_TO_CONTRACT_STATUS.get(latest.extraction_status, contract.status)


def _check_rate_limits(db: Session, user: CurrentUser, settings: Settings) -> None:
    """Upload rate limits (doc 02 §1): 10 accepted uploads/hour/user
    and 2 versions in flight (queued/processing) per user. Only
    accepted uploads count — rejected uploads create no row."""
    one_hour_ago = datetime.now(UTC) - timedelta(hours=1)
    hourly = db.execute(
        select(func.count())
        .select_from(DocumentVersion)
        .where(DocumentVersion.created_by == user.user_id)
        .where(DocumentVersion.created_at >= one_hour_ago)
    ).scalar_one()
    if hourly >= settings.max_uploads_per_hour_per_user:
        raise ApiError(429, "RATE_LIMITED", "Too many uploads. Please try again later.")
    in_flight = db.execute(
        select(func.count())
        .select_from(DocumentVersion)
        .where(DocumentVersion.created_by == user.user_id)
        .where(DocumentVersion.extraction_status.in_(("queued", "processing")))
    ).scalar_one()
    if in_flight >= settings.max_concurrent_uploads:
        raise ApiError(429, "RATE_LIMITED", "Too many uploads in progress. Please wait.")


def upload_document(
    db: Session,
    user: CurrentUser,
    contract_id: UUID,
    filename: str,
    data: bytes,
    declared_mime: str | None,
    *,
    storage: StorageBackend,
    settings: Settings,
    background_tasks: BackgroundTasks,
) -> tuple[DocumentVersion, bool]:
    """Upload one document version. Returns (version, duplicate).

    The fixed validation order (doc 02 §2): tenant → rate limits →
    size → extension/MIME/signature → parser probe → page count.
    The first failure stops the flow; nothing is stored. The duplicate
    rule and the version-number assignment run inside the upload
    transaction under the contract-row lock (doc 01 §4.1, doc 04 §3).
    """
    set_tenant_context(db, user.user_id)
    contract = contracts_repo.get_contract(db, user.user_id, contract_id)
    if contract is None:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "The requested resource was not found.")
    require_organization_member(contract.organization_id, user)
    _check_rate_limits(db, user, settings)
    try:
        extension, mime, display_name = validate_upload(
            data, filename, declared_mime, max_bytes=settings.max_upload_bytes
        )
    except UploadValidationError as exc:
        raise _api_error_from_validation(exc) from exc
    try:
        probe = probe_document(data, mime, max_pages=settings.max_document_pages)
    except EncryptedDocument as exc:
        raise ApiError(422, "ENCRYPTED_DOCUMENT", str(exc)) from exc
    except ParserError as exc:
        raise ApiError(422, "INGESTION_FAILED", str(exc)) from exc
    if probe.page_count > settings.max_document_pages:
        raise ApiError(
            413,
            "FILE_TOO_LARGE",
            f"This document has more than the {settings.max_document_pages}-page limit.",
        )
    sha256 = hashlib.sha256(data).hexdigest()
    version_id = uuid4()
    key = _storage_key(version_id, extension)
    stored = False
    try:
        # Lock the contract row: the duplicate check and the version
        # number are computed under this lock, so a race waits
        # instead of colliding on the unique constraint.
        locked = (
            db.execute(select(Contract).where(Contract.id == contract_id).with_for_update())
            .scalars()
            .first()
        )
        if locked is None:  # pragma: no cover — deleted mid-upload
            raise ApiError(404, "RESOURCE_NOT_FOUND", "The requested resource was not found.")
        latest_same = (
            db.execute(
                select(DocumentVersion)
                .where(DocumentVersion.contract_id == contract_id)
                .where(DocumentVersion.sha256 == sha256)
                .order_by(DocumentVersion.version_number.desc())
                .limit(1)
            )
            .scalars()
            .first()
        )
        if latest_same is not None and latest_same.extraction_status in ("ready", "partial"):
            # Idempotent re-upload: return the existing version, store
            # nothing, create no new version (doc 01 §4.1). Commit
            # (not rollback) so the loaded row stays usable for the
            # response — expire_on_commit is off, so its attributes
            # remain loaded without a refresh (which would run without
            # tenant context and be blocked by RLS).
            db.commit()
            return latest_same, True
        if latest_same is not None and latest_same.extraction_status in (
            "queued",
            "processing",
        ):
            db.commit()
            raise ApiError(
                409,
                "CONFLICT",
                "A version of this file is already being processed.",
            )
        max_number = db.execute(
            select(func.coalesce(func.max(DocumentVersion.version_number), 0)).where(
                DocumentVersion.contract_id == contract_id
            )
        ).scalar_one()
        storage.put(key, data)
        stored = True
        version = DocumentVersion(
            id=version_id,
            contract_id=contract_id,
            version_number=int(max_number) + 1,
            original_filename=display_name,
            storage_bucket=settings.storage_bucket,
            storage_object_key=key,
            mime_type=mime,
            file_size_bytes=len(data),
            sha256=sha256,
            page_count=None,
            extraction_status="queued",
            extraction_metadata={},
            created_by=user.user_id,
        )
        db.add(version)
        contract.status = "uploaded"
        audit_repo.record_event(
            db,
            organization_id=contract.organization_id,
            event_type="document.uploaded",
            actor_user_id=user.user_id,
            resource_type="document_version",
            resource_id=version_id,
            metadata={
                "document_version_id": str(version_id),
                "contract_id": str(contract_id),
                "organization_id": str(contract.organization_id),
                "sha256": sha256,
                "file_size_bytes": len(data),
                "mime_type": mime,
            },
        )
        audit_repo.record_event(
            db,
            organization_id=contract.organization_id,
            event_type="document.version_created",
            actor_user_id=user.user_id,
            resource_type="document_version",
            resource_id=version_id,
            metadata={
                "document_version_id": str(version_id),
                "contract_id": str(contract_id),
                "version_number": version.version_number,
            },
        )
        db.commit()
    except ApiError:
        db.rollback()
        if stored:
            storage.delete(key)
        raise
    except Exception as exc:
        db.rollback()
        if stored:
            storage.delete(key)
        raise ApiError(500, "INTERNAL_ERROR", "An unexpected error occurred.") from exc
    background_tasks.add_task(
        run_extraction, version_id, user.user_id, storage=storage, settings=settings
    )
    return version, False


def _parser_version(mime: str) -> tuple[str, str]:
    """(parser name, version) for the reproducibility record."""
    import importlib.metadata

    package = "pypdf" if mime == "application/pdf" else "python-docx"
    try:
        return package, importlib.metadata.version(package)
    except importlib.metadata.PackageNotFoundError:
        return package, "unknown"


def _run_worker(
    storage: StorageBackend,
    version: DocumentVersion,
    settings: Settings,
) -> tuple[dict | None, str | None, float]:
    """Spawn the extraction worker and supervise it (doc 01 §5).

    Returns (result_json, failure_code, duration_seconds). result_json
    is None when the worker died or timed out; failure_code is one of
    EXTRACTION_TIMEOUT / WORKER_CRASHED / STORAGE_READ_FAILED / None.
    """
    backend_dir = Path(__file__).resolve().parents[2]
    tmp_root = storage.tmp_dir() if isinstance(storage, LocalFilesystemStorage) else None
    work_dir = Path(tempfile.mkdtemp(prefix="extract-", dir=str(tmp_root) if tmp_root else None))
    started = time.monotonic()
    try:
        try:
            data = storage.get(version.storage_object_key)
        except (OSError, StorageError):
            # The stored original is gone, unreadable, or its key is
            # rejected by the storage layer. Fail the version cleanly
            # instead of leaving it `processing` until the startup
            # stale-job reset notices (M1 fix, 2026-11-18).
            return None, STORAGE_READ_FAILED_CODE, time.monotonic() - started
        ext = "pdf" if version.mime_type == "application/pdf" else "docx"
        input_path = work_dir / f"input.{ext}"
        output_path = work_dir / "result.json"
        input_path.write_bytes(data)
        env = {
            "PATH": os.environ.get("PATH", ""),
            "PYTHONPATH": str(backend_dir),
            "EXTRACTION_WORKER_MAX_RSS_MB": str(settings.extraction_worker_max_rss_mb),
        }
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "app.workers.extract",
                str(input_path),
                str(output_path),
                version.mime_type,
            ],
            start_new_session=True,
            env=env,
            cwd=str(work_dir),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            proc.communicate(timeout=settings.extraction_timeout_seconds)
        except subprocess.TimeoutExpired:
            # SIGTERM the whole process group, then SIGKILL after the
            # grace if anything survives; reap the child either way.
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=settings.extraction_worker_kill_grace_seconds)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
            return None, TIMEOUT_CODE, time.monotonic() - started
        if proc.returncode != 0:
            return None, CRASHED_CODE, time.monotonic() - started
        try:
            result = json.loads(output_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None, CRASHED_CODE, time.monotonic() - started
        if not isinstance(result, dict):
            return None, CRASHED_CODE, time.monotonic() - started
        return result, None, time.monotonic() - started
    finally:
        # The parent removes the worker's temp directory on completion,
        # timeout, and crash (doc 02 §7). The stored original is kept.
        shutil.rmtree(work_dir, ignore_errors=True)


def _fail_version(
    db: Session,
    version: DocumentVersion,
    contract: Contract,
    error_code: str,
    duration_ms: int,
    parser_name: str,
    parser_version: str,
) -> None:
    """Mark a version failed with a short error code (never text)."""
    version.extraction_status = "failed"
    version.extraction_metadata = {
        "pipeline_version": PIPELINE_VERSION,
        "parser": {"name": parser_name, "version": parser_version},
        "duration_ms": duration_ms,
        "error_code": error_code,
    }
    sync_contract_status(db, contract)
    audit_repo.record_event(
        db,
        organization_id=contract.organization_id,
        event_type="document.extraction_failed",
        actor_user_id=version.created_by,
        resource_type="document_version",
        resource_id=version.id,
        metadata={"document_version_id": str(version.id), "error_code": error_code},
    )


def run_extraction(
    version_id: UUID,
    owner_user_id: UUID,
    *,
    storage: StorageBackend,
    settings: Settings,
) -> None:
    """Background extraction for one version (doc 01 §4.2).

    Runs in the API process's background-task threadpool, but parsing
    happens in the isolated worker. The version row is the job record:
    if the API dies mid-extraction the row stays ``processing`` until
    the startup reset marks it failed (doc 02 §8). The owner id is
    carried in the task payload (it was authorized at upload time) so
    the task can set the tenant context before its first query —
    without it, RLS would return no rows.
    """
    semaphore = _extraction_semaphore(settings.max_concurrent_extractions)
    with semaphore:
        factory = get_session_factory()
        with factory() as db:
            set_tenant_context(db, owner_user_id)
            version = (
                db.execute(select(DocumentVersion).where(DocumentVersion.id == version_id))
                .scalars()
                .first()
            )
            if version is None:
                return
            if version.extraction_status != "queued":
                # Already handled (a retry re-queues first; a second
                # background task for the same version is a no-op).
                return
            contract = (
                db.execute(select(Contract).where(Contract.id == version.contract_id))
                .scalars()
                .first()
            )
            if contract is None:
                return
            version.extraction_status = "processing"
            sync_contract_status(db, contract)
            db.commit()
            # The tenant setting is TRANSACTION-local: the commit above
            # ends the transaction and clears it. Re-set it before any
            # further query, or RLS returns no rows and every later
            # write matches zero rows (found by the M1 state tests,
            # 2026-11-18 — the success path silently lost its context).
            set_tenant_context(db, owner_user_id)
            parser_name, parser_version = _parser_version(version.mime_type)
            result, failure_code, duration = _run_worker(storage, version, settings)
            duration_ms = int(duration * 1000)
            if failure_code is not None:
                _fail_version(
                    db, version, contract, failure_code, duration_ms, parser_name, parser_version
                )
                db.commit()
                return
            error = (result or {}).get("error")
            if error:
                code = str(error.get("code") or PARSER_ERROR_CODE)
                _fail_version(db, version, contract, code, duration_ms, parser_name, parser_version)
                db.commit()
                return
            pages = (result or {}).get("pages") or []
            # Page rows and the status update commit in one
            # transaction: a crash mid-write rolls back, and the
            # version stays `processing` until the startup reset.
            db.execute(delete(DocumentPage).where(DocumentPage.document_version_id == version.id))
            warning_counts: dict[str, int] = {}
            for page in pages:
                for warning in page.get("warnings") or []:
                    warning_counts[str(warning)] = warning_counts.get(str(warning), 0) + 1
                db.add(
                    DocumentPage(
                        document_version_id=version.id,
                        page_number=int(page["page_number"]),
                        text_content=str(page["text"]),
                        extraction_quality=str(page["quality"]),
                        metadata_=dict(page.get("metadata") or {}),
                    )
                )
            all_good = all(str(p.get("quality")) == "good" for p in pages) and len(pages) > 0
            version.page_count = int((result or {}).get("page_count") or len(pages))
            version.extraction_status = "ready" if all_good else "partial"
            version.extraction_metadata = {
                "pipeline_version": str(
                    (result or {}).get("pipeline_version") or "m1-extraction-1"
                ),
                "parser": {"name": parser_name, "version": parser_version},
                "duration_ms": duration_ms,
                "warnings": warning_counts,
            }
            sync_contract_status(db, contract)
            audit_repo.record_event(
                db,
                organization_id=contract.organization_id,
                event_type="document.extraction_completed",
                actor_user_id=version.created_by,
                resource_type="document_version",
                resource_id=version.id,
                metadata={
                    "document_version_id": str(version.id),
                    "page_count": version.page_count,
                    "pipeline_version": version.extraction_metadata["pipeline_version"],
                    "duration_ms": duration_ms,
                    "warnings": warning_counts,
                },
            )
            db.commit()


def retry_extraction(
    db: Session,
    user: CurrentUser,
    version_id: UUID,
    *,
    storage: StorageBackend,
    settings: Settings,
    background_tasks: BackgroundTasks,
) -> DocumentVersion:
    """Re-run extraction on the same stored bytes (doc 01 §4.3).

    Valid only from ``failed`` (409 otherwise). No re-upload, no new
    version — the same version goes back to ``queued``.
    """
    set_tenant_context(db, user.user_id)
    version = documents_repo.get_version(db, user.user_id, version_id)
    if version is None:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "The requested resource was not found.")
    if version.extraction_status != "failed":
        raise ApiError(409, "CONFLICT", "Only a failed extraction can be retried.")
    version.extraction_status = "queued"
    version.extraction_metadata = {}
    db.commit()
    background_tasks.add_task(
        run_extraction, version_id, user.user_id, storage=storage, settings=settings
    )
    return version


def reset_stale_processing(db: Session, *, stale_minutes: int) -> int:
    """Startup stale-job reset (doc 02 §8; checklist C4).

    Versions stuck in ``processing`` whose ``created_at`` is older
    than the threshold are moved to ``failed`` with error code
    ``STALE_JOB`` and an audit event. Runs once per boot. Returns
    the number of versions reset.
    """
    cutoff = datetime.now(UTC) - timedelta(minutes=stale_minutes)
    stale = (
        db.execute(
            select(DocumentVersion)
            .where(DocumentVersion.extraction_status == "processing")
            .where(DocumentVersion.created_at < cutoff)
        )
        .scalars()
        .all()
    )
    for version in stale:
        contract = (
            db.execute(select(Contract).where(Contract.id == version.contract_id)).scalars().first()
        )
        if contract is None:
            continue
        version.extraction_status = "failed"
        version.extraction_metadata = {
            "pipeline_version": "m1-extraction-1",
            "error_code": STALE_JOB_CODE,
        }
        sync_contract_status(db, contract)
        audit_repo.record_event(
            db,
            organization_id=contract.organization_id,
            event_type="document.extraction_failed",
            actor_user_id=version.created_by,
            resource_type="document_version",
            resource_id=version.id,
            metadata={"document_version_id": str(version.id), "error_code": STALE_JOB_CODE},
        )
    db.commit()
    return len(stale)
