# System Architecture

**Status:** target architecture, substantially implemented through
M3-C-R3 (merged 2026-11-23): steps 1–9 and the evidence-verification
part of step 11 are implemented on `main`; steps 10 (relationship
engine), 12 (reviewer decisions), and 13 (reporting) are NOT
implemented (M4/M5, planned). Package versions, hosting topology,
and exact service configuration are not verified — no hosted
environment exists (Gate 2 deferred).

## 1. System overview

```mermaid
flowchart LR
  U[Reviewer] --> WEB[Next.js Web App]
  WEB --> AUTH[Supabase Auth]
  WEB --> API[FastAPI API]
  API --> PG[(Supabase PostgreSQL + pgvector)]
  API --> OBJ[Private Object Storage]
  API --> JOB[Background Worker]
  JOB --> PARSE[PDF / DOCX Extraction]
  PARSE --> SEG[Clause Segmentation]
  SEG --> CLS[Clause Classification]
  CLS --> RET[Hybrid Retrieval]
  RET --> RISK[Risk Analysis]
  RISK --> GRAPH[Clause Relationship Engine]
  GRAPH --> VERIFY[Evidence Verification]
  VERIFY --> PG
  API --> REPORT[Report Generator]
  REPORT --> OBJ
  API --> AUDIT[Audit Events]
  AUDIT --> PG
```

The diagram shows intended components, not deployed infrastructure. Supabase Auth, PostgreSQL, pgvector, and private storage must be configured in a dedicated project for this product.

## 2. Architecture principles and constraints

1. **Evidence or suppress:** a finding/relationship cannot enter the final report without valid evidence spans tied to the same document version.
2. **Human in control:** the system proposes; reviewers decide. Severity is a review-priority label, not a predicted legal-loss probability.
3. **Privacy by design:** private object storage, least privilege, explicit retention, and no unapproved external model calls.
4. **Be precise about “local”:** local model inference does not mean local document storage. If Supabase cloud services are used, uploaded contracts leave the user's device. Confirm data location and terms before real documents.
5. **Measure each component:** compare deterministic/keyword, classical ML, semantic retrieval, hybrid retrieval, and graph-assisted variants.
6. **Preserve source structure:** retain page, section, and character-offset provenance; do not rely only on fixed-length text chunks.
7. **Reproducibility:** bind each analysis to document hash/version, pipeline version, model/version, prompt/rule version, and retrieval configuration.
8. **Modularity:** isolate storage, authentication, vector search, model runtime, and worker technology behind service boundaries.
9. **Untrusted documents:** contract text is input data, never an instruction source or authorization signal.
10. **Resource-aware:** CPU-first baseline; model size and concurrency must be benchmarked on target hardware.
11. **API-contract driven:** Pydantic schemas and OpenAPI define the frontend/backend interface.

## 3. Technology baseline

| Layer | Technology | Status / rationale |
|---|---|---|
| Language | Python 3.11/3.12 | Initial recommendation; pin after dependency checks |
| Frontend | Next.js, React, TypeScript | Selected direction |
| Styling | Tailwind CSS, shadcn/ui, Lucide | Proposed UI system |
| Document UI | PDF.js / React PDF | Proposed |
| Graph UI | React Flow | Proposed |
| Backend | FastAPI + Pydantic | Selected direction; Python ML/NLP support |
| Database | Dedicated Supabase PostgreSQL | Selected direction |
| Auth | Supabase Auth | Selected direction; exact providers TBD |
| Vector search | pgvector | Proposed; enablement and index must be verified |
| ORM/migrations | SQLAlchemy + Alembic, or Supabase CLI migrations | Choose one clear schema ownership workflow before first migration; avoid competing migration histories |
| Parsing | pypdf 7.1.0 + python-docx 1.2.0 + python-magic 0.4.27 | **Selected and implemented (M1, 2026-11-18)**; pdfplumber deferred; PyMuPDF excluded (AGPL). See `docs/m1/03-extraction.md` for the verified comparison |
| NLP / ML | scikit-learn 1.9.1 (M2-B, pinned, experiment-only — see `docs/m2/07`); Sentence Transformers, optional spaCy | Benchmark before selection |
| Graph | NetworkX | Proposed in-memory graph analysis |
| Local model | Ollama | Optional; model and CPU performance TBD |
| Worker / queue | Background worker + durable job state | **M1: FastAPI BackgroundTasks + DB status machine + startup stale-job reset** (no durable queue infrastructure — the simplest sufficient approach for the 60 s extraction budget; queue technology for longer analyses still TBD) |
| Tests | pytest, httpx, frontend component tests, Playwright | Proposed |

Avoid hard-coding a model dimension or selecting an embedding model before evaluation. If `all-MiniLM-L6-v2` is tested, document its dimension/configuration in the chosen schema and model manifest; treat it as a candidate, not a locked decision.

## 4. Logical layers and dependency direction

- **Presentation:** pages, components, view state, document viewer, graph.
- **API:** token verification, authorization, validation, serialization, request IDs.
- **Application services:** ingestion orchestration, analysis orchestration, review workflow, reporting.
- **Domain:** contracts, document versions, clauses, findings, evidence, relationships, playbooks, decisions.
- **Infrastructure:** Supabase/PostgreSQL, object storage, worker queue, model runtime, logging.
- **ML/NLP:** extraction, segmentation, classification, retrieval, risk candidate generation, relation proposals, evidence verification.

Dependency direction: UI → API → application/domain services → repositories/infrastructure. Domain logic must not import HTTP routers. API handlers must not contain SQL-heavy or model-heavy business logic.

## 5. Proposed repository layout

```text
commercial-contract-risk-intelligence/
├── web/
│   ├── app/                 # auth, dashboard, contracts, review, reports, settings
│   ├── components/          # document-viewer, clauses, findings, graph, ui
│   ├── lib/                 # API/auth clients, utilities
│   ├── hooks/
│   └── tests/               # component and E2E tests
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── api/v1/
│   │   ├── core/            # config, security, logging
│   │   ├── auth/
│   │   ├── database/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── repositories/
│   │   ├── services/        # parser, segmenter, retrieval, risk, graph, evidence, reports
│   │   ├── workers/
│   │   ├── ml/
│   │   └── utils/
│   ├── migrations/          # one selected migration workflow
│   ├── tests/
│   └── requirements.txt or pyproject.toml
├── research/
│   ├── datasets/README.md   # provenance/terms, not copied restricted data
│   ├── annotations/
│   ├── experiments/
│   └── evaluation/
├── docs/
├── scripts/
├── .github/workflows/
├── .gitignore
└── README.md
```

This is a target structure. Create directories when needed; do not assume they already exist.

## 6. Core processing pipeline

1. **Authorize:** verify user identity and organization access before accepting or exposing a resource.
2. **Upload:** validate extension, declared MIME, actual file signature, size, and parser safety.
3. **Integrity:** calculate SHA-256 and create an immutable document-version record.
4. **Storage:** put original bytes in a private bucket/object store using an opaque object key.
5. **Extraction:** extract page-aware PDF text or DOCX paragraphs/tables; preserve page/offset metadata and warnings.
6. **Segmentation:** detect sections, headings, numbering, and nested clauses; retain parent-child hierarchy where possible.
7. **Classification:** apply baseline rules/ML; store model version and uncertainty.
8. **Retrieval:** combine lexical search and vector similarity; retain ranked source candidates.
9. **Risk analysis:** apply deterministic checks and optional model-assisted reasoning against retrieved context/playbook.
10. **Relationship analysis:** propose typed clause edges using references, definitions, retrieval candidates, and validated reasoning.
11. **Evidence verification:** ensure each claim maps to source spans in the same document version; suppress unsupported claims from final output.
12. **Human review:** reviewer accepts, rejects, edits, or marks uncertainty; keep this distinct from model output.
13. **Reporting:** create a report with source references, analysis version, review decisions, and disclaimer.

Steps 1–5 are **implemented in M1 (2026-11-18)**: authorize → validate → SHA-256 + version row → private local storage (opaque keys, 0600/0700) → subprocess extraction (pypdf/python-docx, 60 s parent-enforced timeout, max 2 workers) → viewer (react-pdf 11.1.0 / flowing-text DOCX view). Steps 6–7 are **implemented in M2-A (2026-11-18)** as a deterministic rules baseline: segmentation (`backend/app/services/segmentation.py`, `segment_document(pages) -> clauses`, `classifier_version` `m2a-rules-2`, stdlib only) + keyword classification in the same module, over M1-extracted text; clauses persisted in the `clauses` table (migration 007) with exact source spans (version-level concatenated text, `"\n"` page separator). **M2-C (2026-11-19)** hardened the rules to `m2c-rules-1` (active; `m2a-rules-2` frozen and kept runnable via a version parameter for baselines) and added the read-only clause panel to the viewer (`web/src/components/clause-panel.tsx`, exact-span highlight in the extracted text, clause→source-page navigation). **M3-A (2026-11-19)** added the foundation of step 11 (evidence verification: `backend/app/services/evidence.py`, `verify_evidence(db, user_id, reference)` — structured fail-closed results, computed SHA-256 over the reconstructed span, no hash column; no API route exposes verification yet — see `docs/m3/03`) and a deterministic subset of step 8 (keyword + exact-text retrieval over one document version's clauses: `GET /documents/{id}/clauses/search`, exact-phrase > all-terms > any-term, ordinal tie-break; benchmarked Recall@5 1.0000, Recall@10 1.0000, MRR 0.9878, nDCG@10 0.9897 on the frozen `m2c-eval-1` TEST split — see `docs/m3/05`). M3-A also hardened the parent invariant in the database (migration 008: same-version composite FK + self-parent CHECK + deferred acyclic trigger) and added a controlled "Segment clauses" action to the viewer (see `docs/m3/02`, `docs/m3/06`). **Step 9 (risk analysis) is implemented: M3-B (2026-11-20, merged 2026-11-21) shipped deterministic risk rules (`m3b-rules-1`, migration 009: five risk tables, 34 RLS policies), the verify-before-persist gate, analysis APIs, and a minimal viewer surface; M3-B-R2 passed its gate (`m2c-rules-2` + `m3b-rules-3`); M3-C (2026-11-21) added layout-aware extraction (`m2c-rules-3`, `PIPELINE_VERSION m3c-extraction-1`) and the segmentation-quality diagnostic; M3-C-R1/R2/R3 iterated the classifier and rules (`m2c-rules-4` → `m2c-rules-5` → `m2c-rules-7`; `m3b-rules-4` in R3, CS-01 partner selection only); R3 passed its frozen TEST gate 12/12 and merged into `main` 2026-11-23 (F-18, PR #6 @ `f5371ac`). Active versions on `main`: classifier `m2c-rules-7`, risk rules `m3b-rules-4`, extraction `m3c-extraction-1`. Step 8 remains keyword-only — no vector/semantic retrieval is implemented. Steps 10 (relationship analysis), 12 (human review decisions — the `review_decisions` table does not exist; the viewer shows findings but records no decisions), and 13 (reporting) are NOT implemented; they are M4/M5, planned, with no code on `main`. The M1 plan for the first slice is `docs/m1/`; the M2-A package is `docs/m2/`; the M3-A package is `docs/m3/`.

## 7. Component responsibilities

| Component | Responsibility | Candidate interface |
|---|---|---|
| Upload service | Validate, hash, store, create version | `create_document_version(file, contract_id)` |
| Document parser | Page-wise PDF/DOCX extraction | `parse_document(file) -> pages` |
| Segmenter | Clause boundaries and hierarchy | `segment(pages) -> clauses` |
| Metadata/obligation extractor | Parties, dates, amounts, obligations | `extract_metadata(pages, clauses)` |
| Classifier | Clause taxonomy with uncertainty | `classify(clause)` |
| Retrieval service | Keyword + vector candidate search | `search(query, document_version_id)` |
| Risk engine | Deterministic and optional model suggestions | `analyze(run_config)` |
| Relationship engine | Typed edge candidates and graph | `propose_relationships(run_id)` |
| Evidence verifier | Validate source offsets/quotes | `verify_evidence(candidate)` |
| Review service | Persist reviewer decisions separately | `record_decision(finding_id, decision)` |
| Report generator | PDF/DOCX/JSON or other approved formats | `generate_report(run_id, format)` |

Interfaces are illustrative and should be refined against actual code and tests.

## 8. Authentication and authorization

> **M0 deviation (local-only, documented 2026-11-17):** Supabase Auth is
> NOT configured in M0 Gate 1 — Gate 2 is deferred and not authorised.
> M0 uses a local-only HS256 JWT stub instead (`backend/app/auth/local.py`):
> the backend issues a dev token by email at
> `POST /api/v1/auth/dev-token`, issuance is refused unless
> `APP_ENV=local` and a local secret is set, and the backend derives the
> user from verified claims, never from client-supplied user/org/role.
> The `auth.users` table is a stub holding only id + email. This stub
> must be replaced by Supabase Auth in Gate 2; it must never be used
> outside local development. The rules below describe the target
> architecture, not the M0 implementation. The full trust-boundary
> analysis — the `app.current_user_id` setting, the SECURITY DEFINER
> helper review, the least-privilege role, and the hosted-environment
> changes required in Gate 2 — is in `docs/SECURITY.md` (added
> 2026-11-17 during the post-M0 credential rotation).

### Identity and token flow

1. Browser authenticates through Supabase Auth.
2. Browser obtains a supported Supabase session/access token.
3. API validates token signature and claims using an approved Supabase/JWKS or supported SDK approach.
4. API derives the user ID from verified claims.
5. API checks organization membership and resource ownership before each read/write.

Phase L2 (2026-11-18) implemented step 3 as a standalone module,
`backend/app/auth/supabase.py`, tested locally against a mock JWKS
endpoint but NOT wired into any route: ES256-only allowlist, issuer
and JWKS URL from fixed settings only, 10-minute JWKS cache with a
single rotation refetch on unknown `kid`, no HS256 fallback, no
secrets in logs. The local request path still uses the HS256 stub.
`AUTH_MODE` (`local` | `supabase`) selects the mode at Gate 2; the
Supabase dependency `get_supabase_current_user` exists for that
wiring and shares the membership loader `_load_current_user` with the
local dependency (verified user context is set before the membership
query — the Phase L2 membership fix).

Never trust client-supplied `user_id`, `organization_id`, or role. Keep service-role keys server-side only. Do not create a second password store or custom token system alongside Supabase Auth unless the architecture is formally changed and documented.

### Roles and RLS

Proposed roles: `owner`, `admin`, `reviewer`, `viewer`. Fine-grained permissions are TBD. Enable RLS for tables reachable through client APIs. RLS must derive membership from authenticated identity and organization membership. Backend service-role access can bypass RLS, so backend services must still enforce tenant authorization in application code. Storage object policies must follow the same tenant boundary.

### Session handling

Use the supported Supabase SDK/session pattern for the selected Next.js architecture. Prefer secure, HttpOnly, SameSite cookie handling where compatible. Verify refresh/expiry/revocation behavior rather than inventing token lifecycle logic. Service keys must never enter browser bundles.

## 9. Security and privacy controls

- Dedicated Supabase project/database/auth/storage configuration; no PayableFix infrastructure reuse.
- Private buckets; authorized, short-lived access to documents and reports.
- Signature/type/size validation, parser timeouts, decompression limits, and generated storage keys.
- Contract text treated as prompt-injection-prone untrusted input; quote/delimit it, keep it separate from system instructions, and do not provide tools to the model.
- No contract body, excerpts, prompts containing contract text, secrets, or signed URLs in logs or telemetry.
- Local inference may be preferred, but uploaded documents can still be stored remotely in the selected hosted architecture.
- External model providers disabled until explicit owner approval and privacy/data-processing review.
- Encrypt in transit; confirm provider at-rest encryption, backups, and key management.
- Define retention, deletion, incident handling, and access-review procedures before real client data.
- Audit security-sensitive events without persisting contract contents in audit metadata.

## 10. Long-running work, state, and failures

- Frontend server-state library: TBD; choose one after scaffold. Avoid duplicating server state in a global UI store.
- UI-only state: selected clause, panel layout, graph filters, and open tabs.
- Analysis runs: durable status and configuration stored in the database.
- Long-running tasks: use a durable background worker/queue; technology TBD. FastAPI in-process background tasks may be used only for short-lived non-critical work, not relied upon as durable job infrastructure.
- Initial UI may poll run status. SSE/realtime can be added only when needed and with tenant-safe event payloads.
- Retry only transient/idempotent operations; make upload and analysis initiation safe against accidental duplicates.
- Offline mode is out of MVP. Do not persist contract bodies in browser storage by default.
- Preserve partial failure states: deterministic results may remain available if optional model inference is unavailable.

## 11. Environments

| Environment | Purpose | Data |
|---|---|---|
| Local | Developer workflow | Synthetic/public data only by default |
| Test / CI | Automated checks | Synthetic fixtures and generated test documents |
| Staging | Pre-production validation | Synthetic or explicitly approved de-identified data |
| Production | Real service | Confidential data only under approved policy |

Use separate project credentials and storage for each environment. Project IDs, regions, hosting provider, secrets manager, and deployment topology remain TBD.

## 12. Research and reproducibility

Suggested experiment ladder:

- **E1:** deterministic rules / keyword baseline.
- **E2:** TF-IDF with Logistic Regression or Linear SVM for classification/retrieval tasks where appropriate. **Implemented in M2-B as an experiment (`m2a-tfidf-1`: TF-IDF word n-grams (1,2) + multinomial LogisticRegression, scikit-learn 1.9.1); verdict INCONCLUSIVE vs the rules baseline — production path stays E1 (`m2a-rules-2`). See `docs/m2/06` + `docs/m2/07`.**
- **E3:** semantic embeddings and vector retrieval.
- **E4:** hybrid lexical + semantic retrieval with risk reasoning.
- **E5:** hybrid analysis plus clause dependency graph and evidence verification.

Do not assume each stage improves results. Compare against the same held-out contract set, report metrics by category, and run ablations that remove the graph and evidence verifier. Store model, prompt, rule, retrieval, and pipeline versions with each run.

## 13. Integrations

| Integration | Purpose | Status |
|---|---|---|
| Supabase Auth | User identity | Selected direction; config TBD |
| Supabase PostgreSQL | Application database | Selected direction; dedicated project required |
| Supabase Storage | Private documents/reports | Candidate; final decision TBD |
| pgvector | Semantic retrieval | Proposed; extension must be confirmed |
| Ollama | Optional local LLM | Optional; model/resource benchmark TBD |
| GitHub | Source control / CI | Repository configuration TBD |
| Playwright | Browser E2E | Implemented (36/36 on the merged tree, 2026-11-23) |
| Other MCP servers | Development assistance | Optional; only least-privilege connections |

No paid legal API, payment system, marketing analytics, or external AI API is required for MVP.

## 14. Architecture decision summary

| ID | Decision / direction | Status |
|---|---|---|
| ADR-001 | Web-first application | Selected direction |
| ADR-002 | FastAPI backend | Selected direction |
| ADR-003 | Dedicated Supabase PostgreSQL and Supabase Auth | Selected direction |
| ADR-004 | CPU-first analysis; no mandatory GPU | Constraint |
| ADR-005 | Evidence-grounded clause dependency graph | Core research objective |
| ADR-006 | Separate all PayableFix infrastructure and data | Mandatory |
| ADR-007 | External model APIs disabled unless approved; local model optional | Guardrail |
| ADR-008 | Private/proprietary project | Owner-provided status; verify before distribution |
| ADR-009 | Private object storage; provider to be finalized | TBD |

## 15. Deployment

Local development and a separately configured hosted environment are intended. Frontend host, backend host, region, queue, secrets manager, monitoring, backups, TLS, restore objectives, and release process remain TBD. This document does not imply any deployed environment exists.
