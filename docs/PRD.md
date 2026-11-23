# Product Requirements Document (PRD)

**Product:** Commercial Contract Analysis & Risk Intelligence System  
**Version:** 0.2 — consolidated planning baseline  
**Date:** 17 November 2026  
**Status:** planning baseline for implemented work through M3-C-R3
(merged 2026-11-23). Implementation has run through M3-C-R3; the
requirements below remain the baseline, with the implementation
status noted here — **legal-domain validation has NOT occurred
(D-10 open): no qualified legal/domain expert reviewer has been
appointed, so the taxonomy (v0.2) and risk rubric (v0.1) remain
provisional and legally unvalidated. Never describe them, or any
finding, as legally validated.**

**Implementation status (2026-11-23, see `docs/PLAN.md` +
`docs/MEMORY.md`):** MVP items 2 (upload/validate/hash), 4
(extraction), 5 (segmentation), 6 (taxonomy v0.2 + classifier
baseline, now `m2c-rules-7`), 8 (risk findings with evidence
verification, rules `m3b-rules-4`), and the keyword half of 7 are
implemented. NOT implemented: item 1 as written — authentication
is a local-only JWT stub, not Supabase Auth (Gate 2 deferred);
item 3 as written — originals live in private local filesystem
storage, not Supabase Storage; the semantic/vector half of 7
(retrieval is keyword-only); item 9 (dependency graph — M4);
item 11 (reviewer decisions — no `review_decisions` table, M5);
item 12 (report export — M5).

## 1. Problem and context

Commercial agreements contain interconnected provisions covering payment, renewal, termination, confidentiality, indemnity, limitation of liability, intellectual property, governing law, and other obligations. A clause may appear reasonable in isolation but create an unexpected exposure when read with another clause.

Example: one provision caps liability at a defined amount; another creates an indemnity; a third excludes specified indemnities from the cap. A clause-by-clause review may identify all three provisions but fail to explain their combined effect. Generic contract summarizers and chat-with-PDF tools can also produce weakly grounded statements unless each claim is tied to verified source text.

The system aims to make first-pass review more structured, traceable, and measurable. Its research question is:

> Does modelling relationships between clauses improve the identification and explanation of potential contract risks compared with clause-by-clause analysis alone?

Commercial legal-tech products already offer clause extraction, playbooks, and risk flags. The project must not claim those capabilities alone as its novelty. Its intended differentiators are evidence verification, cross-clause dependency analysis, reviewer-controlled decisions, reproducible evaluation, and a privacy-conscious CPU-first design.

## 2. Product vision

A reviewer uploads an agreement, sees a navigable document with extracted clauses, receives potential risk findings linked to exact source excerpts, explores typed relationships between clauses, records a human decision, and exports a review report.

The product is a review assistant, not a legal decision-maker. It must never claim that a clause is illegal, void, unenforceable, compliant, or safe based solely on model output.

## 3. Users and personas

| Persona | Context / goals | Main needs |
|---|---|---|
| In-house legal reviewer | Reviews recurring supplier, service, and NDA agreements | Consistent review, evidence references, risk triage, auditability |
| Law-firm associate | Reviews batches under time pressure | Fast navigation, accurate page/section citations, exportable findings |
| Procurement / operations manager | Needs to understand commercial obligations before escalation | Plain-language explanation and specific questions for counsel |
| Business owner | Needs an initial review aid but may not have in-house counsel | Clear warnings, limitations, and referral to a qualified professional |
| Team lead / organization admin | Manages reviewers, playbooks, and access | Role-based access, consistent policy, review trail |
| Research/evaluation operator | Runs controlled experiments on approved data | Dataset provenance, reproducible metrics, access separation |

MVP may begin with a single-user workspace while preserving organization-level data boundaries in the schema. Multi-user collaboration and invitations remain a scope decision.

## 4. Goals and measurable outcomes

All values below are hypotheses or proposed research measures, not achieved results. Establish baselines and revise them with the supervisor and qualified domain reviewers.

| Area | Metric | Initial measurement / proposed target |
|---|---|---|
| Extraction | Clause boundary exact match / span precision, recall, F1 | Establish baseline on manually annotated contracts; target set after pilot |
| Classification | Per-class precision/recall/F1, macro-F1, confusion matrix | Compare against keyword and TF-IDF baselines; report imbalance |
| Retrieval | Recall@5, Recall@10, MRR, nDCG@10 | Hybrid should be compared with keyword-only and semantic-only retrieval |
| Cross-clause analysis | Edge precision/recall/F1 by relationship type | Compare graph-assisted system with clause-only baseline |
| Risk detection | Precision, recall, false-negative rate, reviewer agreement | Evaluate per risk category; no single accuracy number alone |
| Evidence | Verbatim citation existence and human-judged support rate | Hard gate: no unsupported finding enters final report; target 100% citation existence and an initial ≥90% support rate for human audit, subject to validation |
| Usability | Task completion and median review time | Compare upload-to-report workflow with manual baseline |
| Efficiency | p50/p95 analysis latency, peak RAM, timeout/failure rate | Measure on declared CPU/RAM hardware and document size; do not promise a fixed SLA before testing |

## 5. Non-goals and safety boundaries

- Autonomous legal advice, legal representation, enforceability decisions, or guaranteed compliance.
- Automated contract signing, negotiation, notice-sending, or binding decisions.
- Jurisdiction-specific legal conclusions without validated primary sources and qualified expert review.
- Full OCR support for all handwriting, low-quality scans, or complex tables in the initial prototype.
- Training a foundation model from scratch or large-scale local fine-tuning.
- Replacing counsel, contract lifecycle management, or matter-management systems.
- Public release of client documents or proprietary annotations.
- Sharing data, credentials, databases, or deployments with PayableFix.

## 6. Scope and release priorities

### MVP — research prototype, delivered in vertical slices

1. Authenticate through Supabase Auth and enforce organization/resource authorization server-side.
2. Upload PDF/DOCX; validate file signature, type, size, and parser behavior; compute SHA-256.
3. Store originals in private, isolated object storage after provider/privacy approval.
4. Extract page-aware text and warnings; preserve source page numbers and offsets.
5. Segment clauses and retain hierarchy where detectable.
6. Create an initial, documented clause taxonomy and baseline classifier.
7. Search using keyword retrieval and evaluate semantic/vector retrieval; implement hybrid retrieval only after baselines are available.
8. Produce potential risk findings with rationale, severity, and evidence spans.
9. Build an initial typed clause dependency graph with evidence-backed edges; this is the central research feature, but it follows reliable ingestion and source mapping.
10. Verify evidence before findings/edges can enter the final review/report workflow.
11. Support reviewer decisions: accept, reject, edit/annotate, or mark uncertain; retain human decisions separately from model outputs.
12. Generate a report that clearly distinguishes machine-generated suggestions from reviewer decisions and includes the legal-review disclaimer.
13. Record audit events for upload, analysis, review decisions, and deletion-related actions.

### V2 / deferred

- Organization invitations and richer role administration, if not required for the pilot.
- Visual playbook editor and reusable policy templates.
- Contract comparison and version-to-version change summaries.
- Improved table extraction, OCR for scanned PDFs, and batch analysis.
- Reviewer feedback loops and calibrated thresholds.
- Optional local LLM integration after CPU/resource benchmarking.

### Later / research-dependent

- Pakistan-focused legal playbooks and jurisdiction-aware analysis after primary legal-source validation and qualified review.
- More contract categories and languages.
- Negotiation suggestions or alternative clause language, always flagged for professional review.
- Document-management, e-signature, or enterprise integrations.
- Advanced collaboration, SSO, and enterprise controls.

## 7. User stories and acceptance criteria

### US-01 — Upload and ingest

As a reviewer, I can upload a PDF or DOCX so the system can prepare it for review.

- Accept only supported file types; validate signature/content, not extension or client MIME alone.
- Enforce configurable file-size and resource limits.
- Compute and retain SHA-256; store the original under an opaque generated object key in private storage.
- Create a document-version record and explicit ingestion status.
- Surface extraction warnings; empty extraction must not be presented as a successful complete parse.
- Failed ingestion is visible and retryable without silently duplicating the version.

### US-02 — Page-accurate extraction and clause navigation

As a reviewer, I can open a clause and navigate to its source.

- Store document version, page start/end, character offsets, extracted clause text, and section number where detected.
- Viewer links to the best available source page/span.
- Uncertain boundaries or extraction quality are surfaced rather than hidden.
- Evidence is always traceable to the exact uploaded version.

### US-03 — Risk findings with evidence

As a reviewer, I can inspect potential issues and understand what source text triggered them.

- Each finding has category, severity/priority, title, explanation, status, and evidence references.
- Evidence references include page and source span where available.
- A finding with missing or invalid evidence is blocked from the final report; it may be retained internally as a failed/unsupported candidate for debugging.
- Confidence scores are not described as probabilities unless calibrated.
- Re-analysis creates a new immutable analysis run.

### US-04 — Explore clause dependencies

As a reviewer, I can understand why clauses are connected.

- Each edge has relationship type, direction where applicable, rationale, evidence, confidence/uncertainty, and analysis provenance.
- The graph navigates back to source clauses and excerpts.
- A graph edge is not expressed as a legal conclusion.
- Reviewer can mark an edge useful, incorrect, or uncertain.
- Provide a non-visual list/table alternative to the graph.

### US-05 — Record a human decision

As a reviewer, I can record my assessment of a finding.

- Store reviewer, timestamp, previous state, new state, and optional rationale.
- Keep review decisions separate from model-generated findings.
- Preserve prior decisions in an audit trail.
- Enforce organization authorization on every review action.

### US-06 — Export report

As a reviewer, I can export a review report.

- Report contains document metadata, analysis version, potential findings, source references, graph relationships where relevant, reviewer decisions, and disclaimer.
- Unverified evidence is not presented as validated support.
- Report download is authorized and uses private storage or a short-lived access mechanism.

## 8. Functional requirements

- **FR-01:** Authenticate users through Supabase Auth.
- **FR-02:** Enforce organization and resource authorization in the backend.
- **FR-03:** Upload and privately store supported PDF/DOCX documents.
- **FR-04:** Compute and retain content hash and file metadata.
- **FR-05:** Extract page-aware text, source offsets, and extraction warnings.
- **FR-06:** Segment clauses and assign documented taxonomy labels.
- **FR-07:** Retrieve relevant clauses using keyword and semantic signals.
- **FR-08:** Generate evidence-linked potential risk findings.
- **FR-09:** Generate typed clause relationships and an explorable graph.
- **FR-10:** Support human review decisions and audit events.
- **FR-11:** Generate downloadable review reports.
- **FR-12:** Implement retention/deletion only after policy approval.
- **FR-13:** Provide health/readiness endpoints without exposing secrets.
- **FR-14:** Keep evaluation datasets and customer documents logically and operationally separated.
- **FR-15:** Record model, prompt, rule, retrieval, and pipeline versions for reproducibility.

## 9. Non-functional requirements

- **Security:** private storage, least privilege, server-side authorization, RLS and API checks, secrets outside source control.
- **Privacy:** data minimization, explicit retention/deletion, no unapproved external model calls.
- **Reliability:** idempotent ingestion, retryable processing, explicit failure states, immutable analysis runs.
- **Explainability:** findings and graph edges trace to source spans and analysis versions.
- **Performance:** CPU-first; benchmark on documented hardware before setting SLAs.
- **Accessibility:** keyboard navigation, visible focus, semantic controls, sufficient contrast, reduced-motion support.
- **Maintainability:** typed schemas, migrations, clear service boundaries, reproducible tests.
- **Portability:** separate local/test/staging/production configuration; no shared PayableFix infrastructure.

## 10. Primary user flow

1. Sign in.
2. Select or create a workspace/contract record.
3. Upload a PDF/DOCX and confirm metadata.
4. View ingestion status and extraction warnings.
5. Start analysis using a selected review perspective or default analysis profile, if enabled.
6. Inspect the document, clause list, findings, and dependency graph.
7. Open a finding to inspect its source excerpt(s) and related clauses.
8. Record a reviewer decision and rationale.
9. Export the report.
10. Retain or delete the matter according to an approved policy.

## 11. Assumptions and dependencies

- Initial language: English.
- Initial documents: text-based PDF and DOCX; scanned PDF handling is deferred.
- Initial contract types: NDA, commercial service, and vendor/supply agreements.
- Supabase PostgreSQL and Auth are the selected infrastructure direction; exact project, plan, region, and Auth settings are TBD.
- Supabase Storage is a candidate for private objects; confirm provider limits and privacy terms before real data.
- pgvector extension availability must be confirmed in the chosen project.
- Local inference is preferred where feasible, but the hosted database/storage architecture means files may leave the developer's local device. No external model provider receives content without explicit approval.
- CUAD, ContractNLI, ACORD, and other datasets are candidates only. Verify license, access conditions, permitted use, redistribution rights, source provenance, and annotation compatibility individually.
- Pakistan-specific legal analysis requires verified primary sources and qualified legal review before enablement.

## 12. Constraints

- Zero-budget development target; no paid API is mandatory for the MVP.
- CPU-first development; avoid mandatory GPU inference.
- Solo-developer workflow with AI coding agents; agent output must be reviewed and tested by a human.
- Private/proprietary project.
- Contract data must never share PayableFix infrastructure.

## 13. Open questions

| ID | Question | Resolve before |
|---|---|---|
| OQ-01 | Supabase project region/plan and approved production data location? | Real contract uploads |
| OQ-02 | Supabase Storage or separate private object storage? | Upload implementation |
| OQ-03 | Maximum file size, page count, concurrency, and retention period? | Ingestion/pilot |
| OQ-04 | Single-user MVP or multi-user organization collaboration? | Auth/schema freeze |
| OQ-05 | Initial clause taxonomy, risk categories, and severity rubric approved by whom? | Annotation/evaluation |
| OQ-06 | Which datasets/models are permitted and under what terms? | Dataset ingestion |
| OQ-07 | Which embedding model and optional local LLM fit target CPU/RAM? | Model selection |
| OQ-08 | Which legal sources/jurisdictions are approved for a Pakistan-focused phase? | Jurisdiction-aware features |
| OQ-09 | Required report format and approved disclaimer wording? | Report implementation |
| OQ-10 | Hosting provider, region, queue, backup, and recovery objectives? | Staging/production |
| OQ-11 | Exact Figma/PayableFix UI references and tokens? | UI implementation |
| OQ-12 | Named security/privacy reviewer and incident contact? | Real client data |

## 14. Glossary

- **Clause:** a segmented contractual provision or sub-provision.
- **Evidence span:** exact source text and location supporting a finding or relationship.
- **Finding:** a potential issue or review prompt generated by the analysis pipeline.
- **Playbook:** configurable review rules and preferred positions for a contract type or organization.
- **Clause dependency:** a meaningful relationship between provisions that may alter how they operate together.
- **Hybrid retrieval:** a combination of lexical/keyword retrieval and semantic vector retrieval.
- **Analysis run:** immutable record of a pipeline execution, configuration, and outputs.
- **Human decision:** a reviewer's recorded judgment, kept distinct from model output.
- **Tenant:** an organization boundary used to isolate records and access.
