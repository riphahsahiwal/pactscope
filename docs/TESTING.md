# Testing and Quality Strategy

**Status:** Planned testing strategy. Tool versions, CI provider, and numeric coverage thresholds are TBD until the scaffold exists.

## 1. Testing goals

- Prevent confidentiality and tenant-isolation failures.
- Ensure source evidence survives parsing, segmentation, and analysis.
- Measure NLP and retrieval quality rather than relying on anecdotal examples.
- Verify the reviewer workflow from upload to report.
- Validate CPU/RAM performance on declared target hardware.
- Keep fixtures synthetic or properly licensed.

## 2. Test pyramid

1. **Unit tests:** parsing helpers, segmentation, normalization, retrieval ranking, relationship logic, evidence mapping, validators.
2. **Integration tests:** PostgreSQL repositories, RLS, storage policies, token verification, workers/jobs.
3. **API contract tests:** routes, schemas, status codes, authorization, pagination, and error envelopes.
4. **Frontend component tests:** upload, document viewer, clause panel, badges, finding cards, reviewer controls.
5. **End-to-end tests:** sign in → upload → inspect extraction → analyze → inspect evidence → record decision → export report.
6. **Research evaluation:** held-out contract metrics, ablations, error analysis, CPU/resource benchmarks.
7. **Security tests:** cross-tenant access, file validation, prompt-injection resilience, secret/log leakage, storage access.

## 3. Proposed tools

| Area | Candidate tool |
|---|---|
| Backend unit/integration | pytest |
| API client tests | httpx |
| Frontend unit/component | Vitest + React Testing Library |
| Browser E2E | Playwright |
| Lint/type | Ruff and mypy or selected equivalents; ESLint and TypeScript |
| DB tests | Dedicated local/test Supabase/PostgreSQL environment |
| ML evaluation | scikit-learn metrics and reproducible scripts |
| Coverage | coverage.py / pytest-cov; frontend provider TBD |

Pin tools and versions once the scaffold is created. Do not claim tests run until command output is available.

## 4. Suggested test layout

```text
backend/tests/
├── unit/
│   ├── test_auth_local.py          # local HS256 stub (M0)
│   ├── test_health.py
│   ├── test_document_parser.py     # M1+
│   ├── test_clause_segmenter.py     # M1+
│   ├── test_retrieval.py            # M1+
│   ├── test_relationship_engine.py  # M1+
│   └── test_evidence_verifier.py    # M1+
├── integration/
│   ├── test_rls_tenant_isolation.py      # RLS as the app role (M0)
│   ├── test_security_hardening.py        # is_member grants, least privilege (M0)
│   ├── test_migration_compatibility.py   # C1/C2/C3 + guards + policy comparison (L1)
│   ├── test_membership_loading.py        # organization_ids fix, fail-before/pass-after (L2)
│   ├── test_supabase_jwt.py              # ES256 verifier matrix vs mock JWKS (L2)
│   ├── test_negative_identity.py         # forged/cross-tenant/leakage battery (L2)
│   ├── _jwks_mock.py                     # mock JWKS endpoint + ES256 key helpers (L2)
│   ├── test_corpus.py                    # synthetic corpus: manifest, idempotency, isolation (L3)
│   ├── test_retention.py                 # 30-day cleanup, baseline preserved, guards (L3)
│   ├── test_backup_restore.py            # Domains A/B/C + guards + pruning (L3)
│   ├── test_contract_repository.py       # M1+
│   └── test_storage_access.py            # Gate 2+
└── api/
    ├── test_contract_endpoints.py
    └── test_analysis_endpoints.py        # M1+

frontend/
├── components/**/__tests__/
└── e2e/
    ├── auth.spec.ts
    ├── upload.spec.ts
    └── review-workflow.spec.ts

research/
├── experiments/
└── evaluation/
```

Naming: `test_<behavior>.py`, `*.test.tsx`, `*.spec.ts`.

## 5. Test data and fixtures

- Generate synthetic NDA, service agreement, supplier agreement, and addendum documents.
- Include numbered clauses, unnumbered headings, nested numbering, tables, cross-references, defined terms, and malformed structures.
- Include valid text PDFs, DOCX, scanned PDFs, encrypted PDFs, oversized files, corrupt files, and files with extension/signature mismatch.
- Maintain expected page text and manually checked clause/evidence spans for a small gold fixture set.
- Keep fixtures free of real client names, signatures, addresses, and confidential terms.
- Store dataset source, license, access date, terms, and transformation provenance separately. Do not put restricted dataset contents in a public repository.

## 6. Core acceptance test matrix

| Area | Scenario | Expected result |
|---|---|---|
| Upload | Valid PDF | Accepted, hash stored, private object created |
| Upload | Valid DOCX | Accepted and parseable |
| Upload | Unsupported extension/signature mismatch | Rejected safely |
| Upload | Oversized file | Rejected before expensive parsing |
| Extraction | Multi-page PDF | Page references preserved |
| Extraction | Scanned PDF | Marked partial/needs OCR; not falsely complete |
| Extraction | Malformed/encrypted file | Explicit failure and safe message |
| Clauses | Nested numbering | Hierarchy retained where detected |
| Evidence | Citation to a finding | Exact source version/page/span resolves |
| Evidence | Fabricated/altered excerpt | Rejected by verification gate |
| Analysis | New model or rule version | New immutable run |
| Graph | Cross-clause relation | Typed edge with evidence and provenance |
| Review | Accept/reject/uncertain | Actor, time, and decision history recorded |
| Tenant | User A requests User B's contract | Denied without leaking content or existence |
| Storage | Unauthorized object access | Denied |
| Report | Authorized reviewer downloads report | Correct version, disclaimer, source references |
| Logging | Error contains sensitive input | Contract text/token absent from logs |
| Prompt injection | Contract contains hostile instructions | Treated as data; no tool/action execution |

## 7. ML and research evaluation

### Dataset governance

Before use, record dataset title/version, source URL, license, access date, terms, permitted use, annotation schema, transformations, and redistribution restrictions. CUAD, ContractNLI, ACORD, and other sources are candidates only until verified individually. Public download availability does not itself grant training or redistribution rights.

### Split strategy

- Split by contract/document, not random clause rows.
- Keep near-duplicate templates and related versions in the same split where possible.
- Freeze the test set before model or prompt tuning.
- Record preprocessing, taxonomy, and annotation versions.
- Use qualified domain reviewers for gold labels where possible.
- Report limitations if the test set is small or jurisdictionally narrow.

### Metrics

| Component | Metrics |
|---|---|
| Clause extraction | Exact match; span precision/recall/F1; page-boundary accuracy |
| Clause classification | Per-class precision/recall/F1; macro-F1; confusion matrix |
| Retrieval | Recall@5/10, MRR, nDCG@10 |
| Graph | Edge precision/recall/F1 by relationship type; reviewer usefulness |
| Risk findings | Precision, recall, false-negative rate, per-category error analysis |
| Evidence | Verbatim existence rate, human support rate, unsupported-claim rate |
| Review UX | Task completion, median review time, reviewer agreement |
| Performance | p50/p95 latency, peak RAM, CPU utilization, timeout/failure rate |

### Required comparisons / ablations

1. Rule/keyword baseline (E1).
2. TF-IDF + Logistic Regression or Linear SVM where suitable (E2).
3. Semantic embedding retrieval (E3).
4. Hybrid retrieval + risk reasoning (E4).
5. Hybrid analysis + dependency graph + evidence verification (E5).

Run ablations that remove the graph and evidence verification to measure their independent contribution. Do not assume E5 is better until measured. Report per-class metrics and error examples, not a single headline accuracy.

### Evidence gate

The system must measure both citation existence and whether cited text actually supports the claim. The hard product rule is that unsupported evidence cannot appear as verified support in the final report. A proposed initial target is 100% verbatim citation existence and at least 90% human-judged support on the reviewed sample; revisit this target with the evaluator and do not describe it as achieved in advance.

## 8. Performance and resource tests

Run tests on documented target hardware. Record OS, CPU, RAM, model size/quantization, document page count, and concurrency. Measure:

- small, medium, and large document sizes;
- cold vs warm model runs;
- extraction time separately from analysis time;
- peak memory and CPU utilization;
- behavior when model runtime or vector search is unavailable;
- fallback to deterministic/rule-based results;
- queue delay, processing time, and retry behavior.

Set service-level targets only after measurements.

## 9. Browser/device matrix

Web-first validation:

- Windows desktop: current Chrome and Edge.
- macOS: current Safari and Chrome where available.
- Linux: current Chrome/Firefox where available.
- Responsive viewport checks for tablet and mobile layouts.

Exact supported browser versions are TBD. Native iOS/Android apps are out of MVP.

## 10. CI pipeline

Proposed pull-request checks:

1. Install dependencies from lockfiles.
2. Backend format/lint/type checks.
3. Backend unit tests.
4. Frontend lint/type checks.
5. Frontend component tests.
6. Frontend/backend build checks.
7. Migration validation against an ephemeral test database.
8. API/integration tests with synthetic data.
9. Playwright smoke tests where practical.
10. Dependency/security scan.

CI must never connect to production Supabase or use production secrets. Store test artifacts only if they contain no sensitive content.

## 11. QA checklist

- [ ] Upload validates size, type, signature, and parser behavior.
- [ ] Original document remains unchanged and private.
- [ ] Page references, offsets, and clause boundaries are audited.
- [ ] Partial extraction and unsupported scans are visible.
- [ ] Every report finding has verified evidence.
- [ ] Graph edges have provenance and reviewer feedback state.
- [ ] Human decision is separate from model output.
- [ ] Cross-tenant reads/writes/downloads are denied.
- [ ] RLS and storage policies are tested.
- [ ] Logs contain no secrets or contract body.
- [ ] Report includes disclaimer and review status.
- [ ] Keyboard navigation, focus, and graph alternative are usable.
- [ ] Empty/loading/error/partial states work.
- [ ] Tests pass from a clean environment.
- [ ] Documentation reflects actual implementation.

## 12. Debugging protocol

Capture request ID, analysis-run ID, environment, package versions, a minimal synthetic reproduction, and relevant redacted logs. Never attach real contracts, access tokens, service-role keys, unredacted signed URLs, or raw model prompts containing contract text to bug reports.
