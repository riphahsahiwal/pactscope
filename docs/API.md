# API Contract

**Base path:** `/api/v1`  
**Status:** Proposed interface; no endpoint is verified as implemented. The frontend and backend must agree on this contract before integration.

## 1. Conventions

- JSON request/response bodies unless an endpoint explicitly accepts multipart upload.
- UTF-8; UUID resource IDs; timestamps in ISO 8601 UTC.
- Supabase Auth bearer access token using the selected supported session flow.
- Backend authorization is mandatory on every resource operation.
- Never accept a client-provided role or organization ID as proof of access.
- Document/version IDs are immutable identifiers; re-analysis creates a new run.
- Pagination, file limits, and sorting are enforced server-side.

## 2. Base URLs

| Environment | URL |
|---|---|
| Local API | `http://localhost:8000/api/v1` (proposed) |
| Staging | TBD |
| Production | TBD |

Frontend URL, CORS allowlist, Supabase project URL, and storage endpoints are environment-specific and TBD.

## 3. Authentication headers

```http
Authorization: Bearer <SUPABASE_ACCESS_TOKEN>
Content-Type: application/json
```

For upload, use `multipart/form-data`; do not manually set the multipart boundary. Supabase service-role keys must never be sent by the browser.

## 4. Error envelope

```json
{
  "error": {
    "code": "RESOURCE_NOT_FOUND",
    "message": "The requested resource was not found.",
    "details": {},
    "request_id": "req_..."
  }
}
```

Suggested stable codes: `VALIDATION_ERROR`, `UNAUTHENTICATED`, `FORBIDDEN`, `RESOURCE_NOT_FOUND`, `CONFLICT`, `FILE_TYPE_NOT_ALLOWED`, `FILE_TOO_LARGE`, `INGESTION_FAILED`, `ANALYSIS_FAILED`, `NEEDS_OCR`, `RATE_LIMITED`, `INTERNAL_ERROR`, `MODEL_UNAVAILABLE`.

Do not include stack traces, SQL, secrets, internal file paths, tokens, or contract excerpts in generic errors. Cross-tenant resource lookups should avoid disclosing resource existence.

## 5. Endpoint inventory

All routes are relative to `/api/v1`.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/contracts` | Create contract metadata |
| GET | `/contracts` | List authorized contracts |
| GET | `/contracts/{contract_id}` | Contract details |
| PATCH | `/contracts/{contract_id}` | Update allowed metadata |
| POST | `/contracts/{contract_id}/documents` | Upload a new document version |
| GET | `/contracts/{contract_id}/documents` | List document versions |
| GET | `/documents/{document_version_id}` | Document-version metadata |
| GET | `/documents/{document_version_id}/pages` | Page text and extraction metadata |
| POST | `/contracts/{contract_id}/analyze` | Start an analysis run |
| GET | `/analysis-runs/{run_id}` | Run status/configuration metadata |
| GET | `/contracts/{contract_id}/clauses` | List extracted clauses |
| GET | `/clauses/{clause_id}` | Clause details and source location |
| GET | `/contracts/{contract_id}/findings` | List risk findings |
| GET | `/findings/{finding_id}` | Finding and evidence details |
| POST | `/findings/{finding_id}/decisions` | Record human review decision |
| GET | `/contracts/{contract_id}/graph` | Clause dependency graph |
| POST | `/contracts/{contract_id}/reports` | Generate a report |
| GET | `/contracts/{contract_id}/reports` | List reports |
| GET | `/reports/{report_id}/download` | Authorized report download |
| GET | `/playbooks` | List playbooks, when implemented |
| GET | `/health` | Liveness check |
| GET | `/ready` | Dependency readiness |

Exact route shapes may be adjusted before frontend integration. Once agreed and used by the frontend, changes require versioning or a documented compatibility plan.

## 6. Create contract example

```http
POST /api/v1/contracts
Authorization: Bearer <token>
Content-Type: application/json
```

```json
{
  "title": "Supplier Services Agreement",
  "contract_type": "service_agreement"
}
```

Illustrative response `201`:

```json
{
  "id": "00000000-0000-0000-0000-000000000001",
  "title": "Supplier Services Agreement",
  "contract_type": "service_agreement",
  "status": "draft",
  "created_at": "2026-11-17T00:00:00Z"
}
```

## 7. Upload document example

```http
POST /api/v1/contracts/{contract_id}/documents
Authorization: Bearer <token>
Content-Type: multipart/form-data
```

Multipart fields:

- `file`: PDF or DOCX.
- `version_note` (optional): reviewer-supplied description.

Illustrative response `202`:

```json
{
  "document_version_id": "00000000-0000-0000-0000-000000000002",
  "status": "queued",
  "sha256": "<64-character-hex-digest>",
  "message": "Document accepted for processing."
}
```

Validate the file signature, size, and parser behavior server-side. Do not trust the client-provided filename or MIME type.

## 8. Start analysis example

```http
POST /api/v1/contracts/{contract_id}/analyze
Authorization: Bearer <token>
Content-Type: application/json
```

```json
{
  "document_version_id": "00000000-0000-0000-0000-000000000002",
  "playbook_id": null,
  "review_perspective": "neutral",
  "analysis_profile": "baseline"
}
```

Illustrative response `202`:

```json
{
  "analysis_run_id": "00000000-0000-0000-0000-000000000003",
  "status": "queued",
  "pipeline_version": "TBD"
}
```

`review_perspective` values may include `party_a`, `party_b`, and `neutral`; exact party identification and defaulting behavior must be agreed before implementation. A playbook is optional until that feature exists.

## 9. Finding response example

```json
{
  "id": "00000000-0000-0000-0000-000000000004",
  "risk_category": "liability_cap",
  "severity": "medium",
  "title": "Review interaction between indemnity and liability cap",
  "explanation": "Potential cross-clause interaction requiring reviewer assessment.",
  "confidence": null,
  "review_status": "unreviewed",
  "evidence": [
    {
      "document_version_id": "00000000-0000-0000-0000-000000000002",
      "page_number": 7,
      "quoted_text": "<source excerpt returned from the authorized document>",
      "start_char": null,
      "end_char": null,
      "verification_status": "verified"
    }
  ],
  "disclaimer": "Automated review suggestion; not legal advice."
}
```

The example is illustrative. Placeholder text must never be returned as though it were extracted evidence. If evidence verification fails, suppress the finding from normal report output or mark it explicitly unsupported in an internal/debug view.

## 10. Graph response example

```json
{
  "nodes": [
    {"id": "clause_5_2", "label": "5.2 Limitation of Liability", "type": "limitation_of_liability", "page": 8}
  ],
  "edges": [
    {
      "source_clause_id": "clause_5_2",
      "target_clause_id": "clause_8_1",
      "relationship_type": "potentially_limits",
      "evidence_span_ids": ["<evidence-span-id>"],
      "rationale": "These provisions may interact and require reviewer assessment.",
      "confidence": null,
      "status": "proposed"
    }
  ]
}
```

## 11. Review decision example

```http
POST /api/v1/findings/{finding_id}/decisions
```

```json
{
  "decision": "accept",
  "reviewer_note": "Raise this interaction with the counterparty."
}
```

Allowed decision values are proposed as `accept`, `reject`, `edit`, and `uncertain`. Preserve reviewer identity and timestamp server-side; do not trust client-supplied actor IDs.

## 12. Pagination, filtering, and sorting

Proposed query parameters:

- `limit` (default 20; maximum TBD)
- `cursor` preferred for stable pagination, or `offset` if justified
- `status`, `contract_type`, `severity`, `review_status`, `clause_type`, `q`
- `sort` allowlist such as `created_at` or `updated_at`
- `order=asc|desc`

Validate filters against allowlists. Never interpolate user-controlled sort fields into SQL.

## 13. Rate limits and file limits

Authentication, upload, analysis, and report endpoints require rate/resource limits. Exact values are TBD after provider, hosting, document size, and workload selection. Define maximum bytes, page count, processing time, concurrent jobs, and per-organization quotas before pilot.

## 14. Realtime and asynchronous status

Polling `GET /analysis-runs/{run_id}` is sufficient for the first UI. SSE or a tenant-authorized event channel may be considered later. WebSockets and webhooks are not MVP requirements. Any realtime payload must minimize sensitive content and enforce organization authorization.

## 15. OpenAPI and client collection

FastAPI should expose OpenAPI in local development. Production exposure policy is TBD; restrict or disable interactive API docs where appropriate. Generate/maintain a Postman collection from the API contract rather than letting examples drift.
