"""Server-observed mid-upload disconnect tests (M2-A, AC-29).

The M1 Playwright test (``web/e2e/upload-viewer.spec.ts``) aborts the
upload route *before the request reaches the server* — it proves the
client-side behaviour, not the server's. These tests prove the
server-side behaviour: a real socket talks to a live uvicorn server,
sends a partial multipart body, and closes the connection mid-body.

What the server observes (verified against the pinned stack, not
assumed): ``uvicorn`` delivers ``{"type": "http.disconnect"}`` to the
app once the socket closes, and the app answers 400. The chain is:

* Starlette raises ``starlette.requests.ClientDisconnect`` while
  ``request.form()`` reads the body during dependency resolution —
  the multipart parser is waiting for the rest of the declared
  body when the disconnect arrives, so the route body (and
  therefore ``ingestion.upload_document``) never runs. The version
  row is only created after the full body validates (docs/m1/01
  §4.1).
* FastAPI converts *any* body-parsing exception — including
  ``ClientDisconnect`` — into ``HTTPException(400, "There was an
  error parsing the body")`` (``fastapi/routing.py``,
  ``get_request_handler``: ``except Exception`` around
  ``await request.form()``). So a mid-body disconnect surfaces as
  a 400, not a 500 and not a ``ClientDisconnect`` escaping the app.
* The 400 response is attempted on the dead connection and
  silently dropped: ``uvicorn``'s ``send`` returns early when
  disconnected (``if self.disconnected: return``) and ``run_asgi``
  skips its "returned without starting response" error when
  disconnected — so this stack emits *no log line* for the event.

Because the stack emits no log line, the test records the
observation with a test-only ASGI middleware that wraps the app and
records, per request, the declared Content-Length, the body bytes
actually received, whether ``http.disconnect`` arrived before the
body completed, and the response status the app attempted to send.
The middleware only observes; it never changes a message. The
recorded events are real server-side events on a real socket.

The live server binds 127.0.0.1 on an ephemeral port and talks to
the same local test database as the rest of the suite (no port is
hard-coded; CI runs its test DB on 5432, local runs on 5433 — the
conftest fixtures resolve the URL). No external host is contacted.
"""

import socket
import threading
import time
from pathlib import Path

import httpx
import pytest
import uvicorn

from app.api.v1.documents import get_storage
from app.main import create_app
from app.services.storage import LocalFilesystemStorage
from tests.api.test_document_endpoints import make_pdf
from tests.conftest import (
    CONTRACT_A_ID,
    ORG_A_ID,
    _super_conn,
)

BOUNDARY = "----pactscope-disconnect-test-boundary"


def _multipart_body(pdf_bytes: bytes) -> bytes:
    """A complete multipart body for one small PDF file part."""
    head = (
        f"--{BOUNDARY}\r\n"
        'Content-Disposition: form-data; name="file"; filename="gold-nda.pdf"\r\n'
        "Content-Type: application/pdf\r\n\r\n"
    ).encode("ascii")
    tail = f"\r\n--{BOUNDARY}--\r\n".encode("ascii")
    return head + pdf_bytes + tail


def _counts() -> tuple[int, int]:
    """(version rows for contract A, upload audit events for org A)."""
    conn = _super_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT count(*) FROM document_versions WHERE contract_id = %s",
                (str(CONTRACT_A_ID),),
            )
            versions = cur.fetchone()[0]
            cur.execute(
                "SELECT count(*) FROM audit_events WHERE organization_id = %s "
                "AND event_type IN ('document.uploaded', 'document.version_created')",
                (str(ORG_A_ID),),
            )
            events = cur.fetchone()[0]
    finally:
        conn.close()
    return versions, events


def _stored_files(storage_root: Path) -> set[str]:
    """Relative paths of every file under the storage root (empty if absent)."""
    if not storage_root.exists():
        return set()
    return {str(p.relative_to(storage_root)) for p in storage_root.rglob("*") if p.is_file()}


class _DisconnectRecorder:
    """Test-only ASGI middleware recording what the server saw.

    Per HTTP request it records the declared Content-Length, the
    body bytes actually received, whether ``http.disconnect`` arrived
    before the body completed, and the response status the app
    attempted to send. It passes every message through unchanged.
    """

    def __init__(self, app):  # type: ignore[no-untyped-def]
        self.app = app
        self.records: list[dict] = []

    async def __call__(self, scope, receive, send):  # type: ignore[no-untyped-def]
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        declared = 0
        for name, value in scope.get("headers", []):
            if name.lower() == b"content-length":
                declared = int(value.decode("ascii"))
        record = {
            "method": scope["method"],
            "path": scope["path"],
            "declared_length": declared,
            "body_bytes": 0,
            "disconnected": False,
            "status": None,
        }
        self.records.append(record)

        async def _receive():  # type: ignore[no-untyped-def]
            message = await receive()
            if message["type"] == "http.request":
                record["body_bytes"] += len(message.get("body", b""))
            elif message["type"] == "http.disconnect":
                record["disconnected"] = True
            return message

        async def _send(message):  # type: ignore[no-untyped-def]
            if message["type"] == "http.response.start":
                record["status"] = message["status"]
            await send(message)

        await self.app(scope, _receive, _send)


@pytest.fixture()
def live_server(seeded_db, tmp_path):  # type: ignore[no-untyped-def]
    """Live uvicorn server (ephemeral localhost port) + ASGI recorder.

    Yields (port, storage_root, recorder). The upload storage is
    overridden to a tmp dir, exactly like ``upload_client`` in
    test_document_endpoints.py, so a stray write could never land in
    the repo's storage/ tree.
    """
    storage_root = tmp_path / "storage"
    app = create_app()
    app.dependency_overrides[get_storage] = lambda: LocalFilesystemStorage(storage_root)
    recorder = _DisconnectRecorder(app)
    config = uvicorn.Config(recorder, host="127.0.0.1", port=0, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True, name="uvicorn-disconnect-test")
    thread.start()
    deadline = time.monotonic() + 15.0
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    assert server.started, "live uvicorn server did not start within 15s"
    port = server.servers[0].sockets[0].getsockname()[1]
    yield port, storage_root, recorder
    server.should_exit = True
    thread.join(timeout=15)
    app.dependency_overrides.clear()


def _send_partial_body_and_close(port: int, token: str, body: bytes, keep: int) -> None:
    """Send headers + the first ``keep`` bytes of ``body``, then close.

    ``Content-Length`` declares the FULL body length, so the server
    is left waiting for the rest of the body when the socket closes:
    the disconnect happens mid-body, while the server is reading.
    """
    request_line = (
        f"POST /api/v1/contracts/{CONTRACT_A_ID}/documents HTTP/1.1\r\n"
        "Host: 127.0.0.1\r\n"
        f"Authorization: Bearer {token}\r\n"
        f"Content-Type: multipart/form-data; boundary={BOUNDARY}\r\n"
        f"Content-Length: {len(body)}\r\n"
        "Connection: close\r\n"
        "\r\n"
    ).encode("ascii")
    sock = socket.create_connection(("127.0.0.1", port), timeout=10)
    try:
        sock.sendall(request_line + body[:keep])
        # Give the server time to consume the partial body and block
        # waiting for the rest before the socket goes away.
        time.sleep(0.5)
    finally:
        sock.close()


def _wait_for_upload_record(recorder, path, timeout_s=5.0):  # type: ignore[no-untyped-def]
    """Wait until the recorder has a completed record for ``path``."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        for record in recorder.records:
            if record["path"] == path and record["status"] is not None:
                return record
        time.sleep(0.1)
    raise AssertionError(f"no completed server-side record for {path}; records: {recorder.records}")


def test_mid_upload_disconnect_creates_nothing(live_server, token_a):
    """AC-29 (server-observed): abort mid-body → clean state.

    The server must observe the disconnect while reading the body
    (``http.disconnect`` after a fraction of the declared bytes, and
    a 400 attempted on the dead connection), and the aborted upload
    must leave no version row, no stored file, and no
    ``document.uploaded`` / ``document.version_created`` audit
    events.
    """
    port, storage_root, recorder = live_server
    pdf = make_pdf(["Synthetic disconnect-test page one."])
    body = _multipart_body(pdf)
    versions_before, events_before = _counts()
    files_before = _stored_files(storage_root)

    # Send only the first 64 bytes of the multipart body (part of the
    # preamble — the PDF bytes never even start), then close: the
    # server has received a fraction of the declared Content-Length
    # when the connection drops.
    _send_partial_body_and_close(port, token_a, body, keep=64)
    record = _wait_for_upload_record(recorder, f"/api/v1/contracts/{CONTRACT_A_ID}/documents")
    assert record["declared_length"] == len(body), record
    assert record["body_bytes"] == 64, record
    assert record["disconnected"] is True, record
    # FastAPI turns the body-parsing failure (ClientDisconnect
    # inside request.form()) into a 400; see the module docstring.
    assert record["status"] == 400, record

    versions_after, events_after = _counts()
    assert versions_after == versions_before, (
        f"aborted upload created a version row: {versions_before} -> {versions_after}"
    )
    assert events_after == events_before, (
        f"aborted upload wrote audit events: {events_before} -> {events_after}"
    )
    assert _stored_files(storage_root) == files_before, "aborted upload stored a file"


def test_complete_upload_through_live_server_succeeds(live_server, token_a):
    """Control: the same live server accepts a complete upload (202).

    Without this, a disconnect test that creates nothing could be
    passing because the server is broken rather than because the
    abort is handled cleanly. The upload runs the real route (and
    its background extraction) over real HTTP, and the test waits
    for extraction to finish so no background work leaks into the
    next test.
    """
    port, storage_root, _recorder = live_server
    pdf = make_pdf(["Synthetic live-server control page."])
    versions_before, events_before = _counts()
    # trust_env=False: the VM sets proxy env vars that httpx would
    # otherwise apply to this localhost request (and one of them
    # fails httpx's URL parsing). This request never leaves localhost.
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=30, trust_env=False) as client:
        r = client.post(
            f"/api/v1/contracts/{CONTRACT_A_ID}/documents",
            files={"file": ("gold-nda.pdf", pdf, "application/pdf")},
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert r.status_code == 202, r.text
        version_id = r.json()["document_version_id"]
        versions_after, events_after = _counts()
        assert versions_after == versions_before + 1
        assert events_after == events_before + 2  # uploaded + version_created
        deadline = time.monotonic() + 30.0
        while time.monotonic() < deadline:
            v = client.get(
                f"/api/v1/documents/{version_id}",
                headers={"Authorization": f"Bearer {token_a}"},
            )
            assert v.status_code == 200, v.text
            if v.json()["extraction_status"] in ("ready", "partial", "failed"):
                break
            time.sleep(0.25)
        else:
            raise AssertionError(f"version {version_id} never reached a terminal state")
    # Extraction finished: the worker's temp dir is removed, so the
    # stored original must be the only file under the storage root.
    assert _stored_files(storage_root) == {
        f"{version_id}.pdf",
    }, _stored_files(storage_root)
