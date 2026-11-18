"""Document-version endpoints (M1, API.md §5, §7; docs/m1/01 §4).

Upload, version list/detail, pages, download, retry. Every route
requires authentication and a membership check; a cross-tenant
lookup returns 404 (never 403), so existence is not disclosed. The
storage key and any filesystem path are never returned.
"""

from urllib.parse import quote
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.auth.dependencies import CurrentUser, get_current_user
from app.core.config import get_settings
from app.core.errors import ApiError
from app.database.session import get_db
from app.database.tenant import set_tenant_context
from app.repositories import audit as audit_repo
from app.repositories import contracts as contracts_repo
from app.repositories import documents as documents_repo
from app.schemas.documents import (
    DocumentPageListOut,
    DocumentPageOut,
    DocumentVersionListOut,
    DocumentVersionOut,
    UploadOut,
)
from app.services import ingestion
from app.services.storage import LocalFilesystemStorage, StorageBackend

router = APIRouter()


def get_storage() -> StorageBackend:
    """Local filesystem storage from settings (overridable in tests)."""
    return LocalFilesystemStorage(get_settings().storage_local_root)


def _version_out(version) -> DocumentVersionOut:  # type: ignore[no-untyped-def]
    return DocumentVersionOut(
        id=version.id,
        contract_id=version.contract_id,
        version_number=version.version_number,
        original_filename=version.original_filename,
        mime_type=version.mime_type,
        file_size_bytes=version.file_size_bytes,
        sha256=version.sha256,
        page_count=version.page_count,
        extraction_status=version.extraction_status,
        extraction_metadata=version.extraction_metadata or {},
        created_at=version.created_at,
    )


@router.post("/contracts/{contract_id}/documents", response_model=UploadOut)
async def upload_document(
    contract_id: UUID,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    version_note: str | None = Form(default=None),
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
) -> UploadOut:
    """Upload a new document version (202; 200 when idempotent).

    The Content-Length header is checked before the body is read
    (doc 02 §2, step 3): a missing header (chunked transfer) or a
    length over the cap is rejected 413 without buffering. The
    received bytes are checked again against the cap.
    """
    settings = get_settings()
    content_length = request.headers.get("content-length")
    if content_length is None:
        raise ApiError(413, "FILE_TOO_LARGE", "This file is larger than the 10 MB limit.")
    try:
        declared_length = int(content_length)
    except ValueError:
        raise ApiError(413, "FILE_TOO_LARGE", "This file is larger than the 10 MB limit.") from None
    if declared_length <= 0 or declared_length > settings.max_upload_bytes:
        raise ApiError(413, "FILE_TOO_LARGE", "This file is larger than the 10 MB limit.")
    data = await file.read()
    if len(data) > settings.max_upload_bytes:
        raise ApiError(413, "FILE_TOO_LARGE", "This file is larger than the 10 MB limit.")
    version, duplicate = ingestion.upload_document(
        db,
        user,
        contract_id,
        file.filename or "document",
        data,
        file.content_type,
        storage=storage,
        settings=settings,
        background_tasks=background_tasks,
    )
    response.status_code = 200 if duplicate else 202
    return UploadOut(
        document_version_id=version.id,
        status=version.extraction_status or "queued",
        sha256=version.sha256,
        duplicate=duplicate,
        message=(
            "This file was already uploaded." if duplicate else "Document accepted for processing."
        ),
    )


@router.get("/contracts/{contract_id}/documents", response_model=DocumentVersionListOut)
def list_document_versions(
    contract_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentVersionListOut:
    """List a contract's versions in version order (404 otherwise)."""
    set_tenant_context(db, user.user_id)
    contract = contracts_repo.get_contract(db, user.user_id, contract_id)
    if contract is None:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "The requested resource was not found.")
    versions = documents_repo.list_versions(db, user.user_id, contract_id)
    return DocumentVersionListOut(items=[_version_out(v) for v in versions], total=len(versions))


@router.get("/documents/{version_id}", response_model=DocumentVersionOut)
def get_document_version(
    version_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentVersionOut:
    """One version's metadata (never the storage key or a path)."""
    set_tenant_context(db, user.user_id)
    version = documents_repo.get_version(db, user.user_id, version_id)
    if version is None:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "The requested resource was not found.")
    return _version_out(version)


@router.get("/documents/{version_id}/pages", response_model=DocumentPageListOut)
def list_document_pages(
    version_id: UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentPageListOut:
    """Page rows in page order (paginated; a 100-page document must
    not return all its text in one response)."""
    set_tenant_context(db, user.user_id)
    version = documents_repo.get_version(db, user.user_id, version_id)
    if version is None:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "The requested resource was not found.")
    pages = documents_repo.list_pages(db, user.user_id, version_id, limit=limit, offset=offset)
    total = documents_repo.count_pages(db, user.user_id, version_id)
    return DocumentPageListOut(
        items=[
            DocumentPageOut(
                page_number=p.page_number,
                text_content=p.text_content,
                extraction_quality=p.extraction_quality,
                metadata=dict(p.metadata_ or {}),
            )
            for p in pages
        ],
        total=total,
    )


@router.get("/documents/{version_id}/download")
def download_document(
    version_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
) -> StreamingResponse:
    """Stream the original bytes (authorized only; audit event).

    No signed URLs and no direct storage URLs exist in M1 — the file
    only ever leaves through this endpoint, with a verified token and
    a membership check.
    """
    set_tenant_context(db, user.user_id)
    version = documents_repo.get_version(db, user.user_id, version_id)
    if version is None:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "The requested resource was not found.")
    try:
        data = storage.get(version.storage_object_key)
    except FileNotFoundError as exc:
        raise ApiError(500, "INTERNAL_ERROR", "An unexpected error occurred.") from exc
    contract = contracts_repo.get_contract(db, user.user_id, version.contract_id)
    if contract is not None:
        audit_repo.record_event(
            db,
            organization_id=contract.organization_id,
            event_type="document.downloaded",
            actor_user_id=user.user_id,
            resource_type="document_version",
            resource_id=version.id,
            metadata={"document_version_id": str(version.id)},
        )
        db.commit()
    filename = version.original_filename or "document"
    ascii_name = filename.encode("ascii", "replace").decode("ascii").replace('"', "_")
    headers = {
        "Content-Disposition": (
            f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"
        ),
        "Content-Length": str(len(data)),
    }
    return StreamingResponse(iter([data]), media_type=version.mime_type, headers=headers)


@router.post(
    "/documents/{version_id}/retry-extraction",
    response_model=DocumentVersionOut,
    status_code=202,
)
def retry_extraction(
    version_id: UUID,
    background_tasks: BackgroundTasks,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
) -> DocumentVersionOut:
    """Re-run extraction on the same stored bytes (202). Valid only
    from ``failed`` (409 otherwise); no re-upload, no new version."""
    settings = get_settings()
    version = ingestion.retry_extraction(
        db,
        user,
        version_id,
        storage=storage,
        settings=settings,
        background_tasks=background_tasks,
    )
    return _version_out(version)
