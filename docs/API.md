# API Contract

**Base path:** `/api/v1`  
**Status:** implemented contract, verified against the running API
through M3-C-R3 (merged 2026-11-23). §5 is the inventory: the
endpoints marked "implemented" are live; the graph, report,
review-decision, and playbook endpoints are NOT implemented
(M4/M5, planned). Examples show the versions active on `main`
(classifier `m2c-rules-7`, risk rules `m3b-rules-4`) unless a
section says otherwise.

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
| Local API | `http://localhost:8001/api/v1` (verified live; 8000 is PayableFix's API on this machine) |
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

Suggested stable codes: `VALIDATION_ERROR`, `UNAUTHENTICATED`, `FORBIDDEN`, `RESOURCE_NOT_FOUND`, `CONFLICT`, `FILE_TYPE_NOT_ALLOWED`, `FILE_TOO_LARGE`, `INGESTION_FAILED`, `ANALYSIS_FAILED`, `NEEDS_OCR`, `RATE_LIMITED`, `INTERNAL_ERROR`, `MODEL_UNAVAILABLE`, `NOT_SEGMENTED`, `CLASSIFIER_VERSION_UNKNOWN`, `VERSION_CHANGED`, `REVIEW_NOT_COMPLETE` (the last four are M3-B analysis preconditions, §8).

Do not include stack traces, SQL, secrets, internal file paths, tokens, or contract excerpts in generic errors. Cross-tenant resource lookups should avoid disclosing resource existence.

## 5. Endpoint inventory

All routes are relative to `/api/v1`.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/contracts` | Create contract metadata — **implemented (M1)** |
| GET | `/contracts` | List authorized contracts — **implemented (M1)** |
| GET | `/contracts/{contract_id}` | Contract details — **implemented (M1)** |
| GET | `/contracts/{contract_id}/audit-events` | Contract audit events, newest first — **implemented (M1)** |
| PATCH | `/contracts/{contract_id}` | Update allowed metadata — not implemented (M2+) |
| POST | `/contracts/{contract_id}/documents` | Upload a new document version — **implemented (M1)** |
| GET | `/contracts/{contract_id}/documents` | List document versions — **implemented (M1)** |
| GET | `/documents/{document_version_id}` | Document-version metadata — **implemented (M1)** |
| GET | `/documents/{document_version_id}/pages` | Page text and extraction metadata — **implemented (M1)** |
| GET | `/documents/{document_version_id}/download` | Authorized download of the stored original — **implemented (M1)** |
| POST | `/documents/{document_version_id}/retry-extraction` | Re-run extraction on the same stored bytes — **implemented (M1)** |
| POST | `/contracts/{contract_id}/analyze` | Start an analysis run — **implemented (M3-B)**; runs synchronously, returns 200 with the completed (or failed) run (see §8) |
| GET | `/analysis-runs/{run_id}` | Run status/configuration metadata — **implemented (M3-B)** |
| GET | `/analysis-runs/{run_id}/outcomes` | Run diagnostics (per-rule outcome counts + per-category abstention rates) — **implemented (M3-B)** |
| POST | `/documents/{document_version_id}/segment` | Segment a version into clauses — **implemented (M2-A)**; 409 unless the version is `ready`/`partial`; writes audit event `clauses.segmented` (content-free metadata) |
| GET | `/documents/{document_version_id}/clauses` | List clauses for a version, paginated, `clause_type` filter — **implemented (M2-A)** |
| GET | `/contracts/{contract_id}/clauses` | List extracted clauses — not implemented (contract-level clause listing is not part of M2-A; use the version endpoint) |
| GET | `/clauses/{clause_id}` | Clause details and source location — **implemented (M2-A)** |
| GET | `/documents/{document_version_id}/clauses/search` | Search clauses of a version by keyword/exact text, ranked deterministically (exact phrase > all terms > any term, ordinal tie-break); version-scoped only — **implemented (M3-A)** |
| GET | `/documents/{document_version_id}/segmentation-quality` | Deterministic segmentation-quality diagnostic for a version — **implemented (M3-C)**; computed on read, no rows persisted (see §12c) |
| GET | `/contracts/{contract_id}/findings` | List risk findings — **implemented (M3-B)**; server-side filtering, current findings by default (see §9) |
| GET | `/findings/{finding_id}` | Finding and evidence details — **implemented (M3-B)** |
| POST | `/findings/{finding_id}/decisions` | Record human review decision — not implemented (no decisions in M3-B, founder §8) |
| GET | `/contracts/{contract_id}/graph` | Clause dependency graph — not implemented (M2+) |
| POST | `/contracts/{contract_id}/reports` | Generate a report — not implemented (M2+) |
| GET | `/contracts/{contract_id}/reports` | List reports — not implemented (M2+) |
| GET | `/reports/{report_id}/download` | Authorized report download — not implemented (M2+) |
| GET | `/playbooks` | List playbooks, when implemented — not implemented (M2+) |
| GET | `/health` | Liveness check — **implemented** |
| GET | `/ready` | Dependency readiness — **implemented** |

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
  "contract_type": "service_agreement",
  "counterparty_name": "Meridian Fabricators Ltd",
  "governing_law": "Pakistan"
}
```

The client never supplies an organization id (M1): the contract is
created in the caller's first organization (sorted by id) — the
single-user MVP rule. A user with no organization gets 403. The
response includes `counterparty_name` and `governing_law` (added in
M1 — the columns existed on the model, the M0 response omitted them).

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
  "purpose": "evaluation"
}
```

**Implemented (M3-B) — DEVIATION from the design's 202 + background
task, recorded in `docs/m3/12` §6:** analysis runs synchronously
and returns `200` with the completed run. Analysis is fast and
CPU-trivial; synchronous execution is deterministically testable
with no polling flakes, and the run lifecycle is still fully
recorded as rows. If the founder wants async later, that is a
separate decision. A failed run is returned with status `failed`
and a content-free `error_code` (`DATA_INTEGRITY` for a halt,
`INTERNAL_ERROR` otherwise); the caller retries with a fresh
POST, which creates a new run. `purpose` is `evaluation`
(default) or `review`; a `review`-purpose run without a recorded
D-10 review is refused with 422 `REVIEW_NOT_COMPLETE` (D-10 is
deferred with no record in M3-B, so all review-purpose runs
refuse). No `playbook_id`, `review_perspective`, or
`analysis_profile` in M3-B (no playbook exists; the category is
dormant by design).

Response `200`:

```json
{
  "id": "00000000-0000-0000-0000-000000000003",
  "document_version_id": "00000000-0000-0000-0000-000000000002",
  "contract_id": "00000000-0000-0000-0000-000000000001",
  "status": "completed",
  "error_code": null,
  "rule_version": "m3b-rules-4",
  "classifier_version": "m2c-rules-7",
  "taxonomy_version": "0.2",
  "rubric_version": "0.1",
  "verifier_version": "evidence-verifier-1",
  "run_purpose": "evaluation",
  "summary": {
    "candidates_persisted": 6,
    "rejected_verification": 0,
    "abstentions": 5,
    "per_category": {
      "liability_cap": {"candidates": 2, "rejected_verification": 0, "abstentions": 2}
    }
  },
  "created_at": "2026-11-20T00:00:00Z",
  "completed_at": "2026-11-20T00:00:01Z"
}
```

Error codes: 404 cross-tenant contract/version; 409
`NOT_SEGMENTED` (version not segmented); 422
`CLASSIFIER_VERSION_UNKNOWN` / `REVIEW_NOT_COMPLETE` /
`VERSION_CHANGED`. Re-running the same inputs returns the same
completed run (same run id, same candidate ids); a failed run
never satisfies idempotency, and a re-segmentation always
produces a new run (`docs/m3/12` §4).

## 9. Finding response example

**Implemented (M3-B).** Severity is shown as `review_priority`:
"Review priority: \<label\>" — never as a bare risk score. Every
findings view carries the disclaimer: `disclaimer` is the first
line, always; `disclaimer_full` is the provisional design §10.4
draft (both paragraphs), flagged `disclaimer_provisional: true`
— it must never be presented as settled text.

```json
{
  "id": "00000000-0000-0000-0000-000000000004",
  "analysis_run_id": "00000000-0000-0000-0000-000000000003",
  "contract_id": "00000000-0000-0000-0000-000000000001",
  "document_version_id": "00000000-0000-0000-0000-000000000002",
  "primary_clause_id": "00000000-0000-0000-0000-000000000005",
  "risk_category": "liability_cap",
  "severity": "medium",
  "review_priority": "Review priority: medium",
  "title": "Potential issue: liability cap wording appears unclear",
  "explanation": "This clause appears to state no cap amount and no exclusion for the cap. Review priority: medium. ...",
  "severity_rationale": "cap amount and scope are both unstated in the clause text",
  "confidence": "high",
  "source_method": "rule",
  "rule_id": "m3b-liability_cap-01",
  "rule_version": "m3b-rules-4",
  "taxonomy_version": "0.2",
  "rubric_version": "0.1",
  "classifier_version": "m2c-rules-7",
  "review_status": "unreviewed",
  "candidate_status": "proposed",
  "invalidation_reason": null,
  "evidence_verification_status": "verified",
  "evidence": [
    {
      "id": "00000000-0000-0000-0000-000000000006",
      "clause_id": "00000000-0000-0000-0000-000000000005",
      "document_version_id": "00000000-0000-0000-0000-000000000002",
      "start_char": 0,
      "end_char": 73,
      "page_number": 1,
      "end_page": 1,
      "quoted_text": "<source excerpt returned from the authorized document>",
      "verification_status": "verified",
      "verifier_version": "evidence-verifier-1",
      "evidence_role": "supporting_span"
    }
  ],
  "disclaimer": "Automated review suggestion; not legal advice.",
  "disclaimer_full": "<provisional design §10.4 draft — see docs/m3/12 §9>",
  "disclaimer_provisional": true
}
```

The example is illustrative. Placeholder text must never be returned as though it were extracted evidence. If evidence verification fails, the candidate is never persisted at all (design §6) — it appears only in the run-diagnostics view as a count + reason code, never in a findings list.

### Findings list

`GET /contracts/{contract_id}/findings` — server-side filtering:
`severity`, `review_status`, `candidate_status` (default excludes
`stale`/`invalidated` — current findings only; pass an explicit
`candidate_status=stale` for the historical view), `risk_category`,
`rule_id`, `limit` (default 20), `offset`. Unknown filter values
are 422 `VALIDATION_ERROR`. Response: `{items, total, disclaimer,
disclaimer_full, disclaimer_provisional}`.

### Run diagnostics

`GET /analysis-runs/{run_id}/outcomes` — per-rule outcome counts
(candidates / abstentions / rejected-verification) + per-category
abstention rates (abstentions / all outcomes in the category).
Content-free (counts + reason codes only).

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

> Not implemented in M3-B (founder §8: no approval/rejection
> decisions). The endpoint below is a proposal for M5, when the
> `review_decisions` table arrives with it. `POST
> /findings/{finding_id}/decisions` is not routed in M3-B.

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

M1 gap (recorded, not hidden): the implemented list endpoints
(`GET /contracts`, versions, pages) take no server-side `q` /
`status` / `type` / `limit` parameters yet — the frontend filters
client-side over the returned list (single-user MVP, small lists).
Server-side filtering is M2 work. Exception: the M2-A clause list
(`GET /documents/{id}/clauses`) takes server-side `clause_type`,
`limit` (default 20), and `offset` (default 0).

## 12a. Clause object (M2-A)

`POST /documents/{id}/segment` returns 200 with the version and its
persisted clauses; 409 unless the version is `ready`/`partial`.
`GET /clauses/{id}` returns one clause. Both return 404 for another
tenant's version/clause, 401 without a token. Clause fields: `id`,
`document_version_id`, `parent_clause_id`, `clause_number`,
`heading`, `clause_type`, `text_content`, `start_page`, `end_page`,
`start_char`, `end_char`, `ordinal`, `classification_confidence`
(`high`/`medium`/`low` — a deterministic uncertainty label, not a
probability), `classifier_version` (the active rules version —
`m2c-rules-7` as of M3-C-R3, merged 2026-11-23; rows segmented earlier carry
the version that was active at the time: `m2a-rules-2`, `m2c-rules-1`,
`m2c-rules-2`, `m2c-rules-3`, `m2c-rules-4`, or `m2c-rules-5`), `secondary_candidate`
(read-only, M3-C-R1 migration 010, X-03 Option A): the classifier's
runner-up taxonomy label for this clause, or NULL — bound to
`classifier_version` (a rival recorded under one version means
nothing under another version's rules). NULL means the classifier
produced no rival, or (on a pre-R1 row) that no rival was recorded;
it does NOT mean the classification was proven unambiguous. Never
client-supplied — no API input accepts it — and a model artefact,
not a finding. `created_at`.
`text_content` always equals the version's concatenated page text
at `[start_char:end_char]` (see `docs/m2/01`). Clause display: a
read-only clause panel in the document viewer (M2-C, `docs/m2/09`).

## 12b. Clause search (M3-A)

`GET /documents/{id}/clauses/search?q=...&limit=20&offset=0` returns 200 with `document_version_id`, the echoed `query`, ranked `items`, `total`, and `message` (set only on zero matches: "No clauses in this document version match the query."). Each hit is a clause plus `score` (integer ranking signal, not a probability), `match_kind` (`exact_phrase` / `all_terms` / `any_term`), `matched_terms`, absolute `match_start_char` / `match_end_char` (same coordinate system as `start_char` / `end_char`), and `snippet` (always an exact substring of `text_content`). 404 for another tenant's version, 401 without a token, 422 for a blank query. Version-scoped only; no contract-scoped search. Full definition: `docs/m3/05`.

## 12c. Segmentation quality (M3-C)

`GET /documents/{id}/segmentation-quality` returns 200 with
`document_version_id`, `classifier_version` (null when the version was
never segmented), `clause_count`, `quality_band` (`ok` /
`uncertain` / `incomplete-signals`), `limitation_statement` (plain
language, never a legal conclusion), `signals` (the U1–U10 uncertainty
signals that fired, each with `signal`, `title`, `detail`, `count`, and
`evidence` — clause ordinals, page numbers, offsets, short verbatim
heading lines — capped at 25 evidence items per signal), and
`heading_line_count`. Clause text is never returned. The diagnostic is
computed on read from stored clauses + pages; no rows are persisted and
no completeness percentage exists anywhere in the response (no
defensible denominator exists). An unsegmented version returns 200 with
band `incomplete-signals` and zero clauses. 404 for another tenant's
version, 401 without a token. The viewer shows the limitation warning
whenever the band is not `ok`, including alongside an empty risk
result — a version with zero candidates and a non-`ok` diagnostic must
never look like evidence that the contract is safe. Full definition:
`docs/m3/29`.

## 13. Rate limits and file limits

M1 limits (founder-approved via D-01–D-03, enforced server-side):
maximum file size 10 MiB; maximum PDF pages 100; extraction budget
60 s per document (parent-enforced, SIGTERM then SIGKILL after a
5 s grace); maximum 2 concurrent uploads and 2 concurrent
extractions per process; 10 uploads per hour per user (429
`RATE_LIMITED` past it). DOCX ZIP bounds: 100× ratio, 100 MiB total
uncompressed, 50 MiB per entry, 1,000 entries, enforced on actual
decompressed bytes. Analysis/report limits remain TBD (M2+).

## 14. Realtime and asynchronous status

Polling `GET /analysis-runs/{run_id}` is sufficient for the first UI. SSE or a tenant-authorized event channel may be considered later. WebSockets and webhooks are not MVP requirements. Any realtime payload must minimize sensitive content and enforce organization authorization.

## 15. OpenAPI and client collection

FastAPI should expose OpenAPI in local development. Production exposure policy is TBD; restrict or disable interactive API docs where appropriate. Generate/maintain a Postman collection from the API contract rather than letting examples drift.
