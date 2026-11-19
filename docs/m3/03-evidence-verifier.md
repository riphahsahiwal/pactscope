# M3-A · 03 — Deterministic Evidence Verification

- **Status:** implemented (workstream C), tests passing (see §8)
- **Owner workstream:** C (evidence verifier + re-segmentation lifecycle)
- **Code:** `backend/app/services/evidence.py`
- **Tests:** `backend/tests/unit/test_evidence_verifier.py`,
  `backend/tests/integration/test_evidence_verifier.py`
- **References:** `docs/m2/01-segmentation-design.md` §1 (offset coordinate
  system), §13 (parent invariant); `docs/m2/03-evaluation.md` §5 (metric /
  abstention definitions — classification metrics, NOT verification);
  `docs/DATABASE.md` §4 (`clauses`, `document_pages`); `docs/API.md` §5
  (clause endpoints); `docs/SECURITY.md` (audit events stay content-free;
  app-role-only testing); `docs/RULES.md` §7, §10; `docs/AGENTS.md`
  rules 7–10.

## 0. Summary in plain English

When PactScope later makes a finding about a contract ("this clause caps
liability"), the finding must point at exact words in the contract and
prove those words are really there. This workstream builds the prover:
given a claimed quotation plus where it supposedly lives (which contract,
which document version, which clause, which page, which character
offsets), it checks the claim against the stored document pages and
answers with a structured verdict — verified, or rejected with the
reason why.

Two things the design is careful about:

1. **Verification is not classification.** The verifier checks SOURCE
   TEXT only. It never says a label is correct: a correctly labelled
   clause with a corrupted span FAILS, and a mislabelled clause with an
   intact span verifies as text while its label is never endorsed.
2. **Fail closed.** Any check the verifier cannot perform is a
   rejection, never a pass. A reference whose clause no longer exists
   is `STALE`, never silently transferred to a different clause.

No new runtime dependency was added (stdlib `hashlib` only, plus the
existing SQLAlchemy session for the thin wrapper). No migration, no API
route change, no TF-IDF, no risk detection, no LLM.

## 1. Evidence reference shape

`EvidenceReference` in `backend/app/services/evidence.py` (frozen
dataclass; construct from a stored clause row with `build_reference`):

| Field | Meaning |
|---|---|
| `contract_id` | Contract the evidence is offered for |
| `document_version_id` | Immutable document version the evidence is bound to |
| `clause_id` | Clause row the evidence is bound to |
| `source_page` | Page holding the FIRST character of the span (= the clause's `start_page`) |
| `start_char`, `end_char` | Exact character offsets into the version-level concatenated text |
| `quoted_text` | Exact original source text claimed for the span |
| `classifier_version` | Pipeline version that produced the clause (e.g. `m2c-rules-1`) |
| `verifier_version` | Verifier version string, `evidence-verifier-1` |
| `claimed_clause_type` | Label the evidence is offered FOR (optional; never endorsed) |

The reference is bound to (clause_id, document_version_id,
classifier_version, offsets, text). After re-segmentation the old clause
ids are gone, so an old reference fails as `STALE` rather than silently
transferring (see `docs/m3/04` §2).

`source_page` names the page holding the first character. A span may
cross a page break — the offsets, not a page range, verify the whole
span (the `"\n"` separator between pages is part of the concatenated
text and inside the span when the clause crosses it, docs/m2/01 §1).
DOCX: one page row, offsets in the single flowing text; no pagination
is invented.

## 2. Architecture

| Piece | File |
|---|---|
| Pure text verification + pure binding checks (no I/O, DB, or network) | `backend/app/services/evidence.py` (`verify_text`, `verify_binding`) |
| Thin service wrapper (repository reads only) | `backend/app/services/evidence.py` (`verify_evidence`) |
| Reference construction from a stored clause row | `backend/app/services/evidence.py` (`build_reference`) |
| Joining (single source of truth — used, never reimplemented) | `backend/app/services/segmentation.py` (`join_pages`) |
| Tenant-scoped row resolution | `backend/app/repositories/clauses.py`, `documents.py`, `contracts.py` |

The pipeline is: caller → `verify_evidence(db, user_id, reference)` →
resolve clause / contract / version through the tenant-scoped
repositories (membership join + RLS, as in `clause_service`) →
`verify_binding` (pure) → load the version's pages, `join_pages` →
`verify_text` (pure). The wrapper performs repository READS only: it
never writes, never commits, never modifies page text or clause rows
(pinned by test — byte-compare before/after, §8).

## 3. Rejection taxonomy

`VerificationResult` is a frozen dataclass, never a bare boolean:
`status` (`VerificationStatus`), `text_verified` (True only for `OK`),
`label_endorsed` (always False), `detail` (content-free — names the
failed check only, never contract text or excerpts),
`reconstructed_sha256` / `claimed_sha256` (hex digests of the compared
spans, recorded so a caller can compare without seeing the text),
`verifier_version`.

| Status | Meaning |
|---|---|
| `OK` | Span reconstructs exactly from the stored pages. Source text verified; label NOT endorsed. |
| `INVALID_OFFSET` | start < 0, end beyond the text, empty/reversed span, or the claimed source page does not hold the span's first character. |
| `WRONG_DOCUMENT` | The reference names a contract (visible to the caller) that is not the clause's contract. |
| `WRONG_VERSION` | The reference names a document version (visible to the caller) that is not the clause's version. |
| `CROSS_TENANT` | The reference names a contract or version outside the caller's tenant boundary. A foreign contract/version and a nonexistent one are indistinguishable by design — the service never reveals whether another tenant's data exists (cf. the parent invariant's generic 422, docs/m2/01 §13). |
| `MISSING_PAGE` | The version stores no pages at all, or the claimed source page is not among the stored page numbers. |
| `TEXT_MISMATCH` | The text reconstructed at the claimed offsets differs from the claimed quotation (altered or fabricated text). |
| `STALE` | The referenced clause no longer exists in this version, or its span or classifier version changed since the reference was issued. |

Check order in the wrapper: binding first (`verify_binding`), then text
(`verify_text`); within `verify_text`: missing page → invalid offset →
text mismatch → OK. First failure wins. A reference that disagrees with
the stored clause row's span is `STALE` (binding), not `MISSING_PAGE`:
the row is the authority for what this clause's span is.

## 4. Integrity hash decision — computed, NOT stored (decision, recorded)

**Decision: NO hash column. Verification computes SHA-256 over the
reconstructed span at verification time and compares it with SHA-256 of
the claimed quotation (equivalently: direct string equality — the
hashes are recorded in the result for diagnostics).**

Reasoning:

- The authoritative source is the stored `document_pages` text, and
  document versions are immutable (AGENTS.md rule 9). The pages cannot
  change under a reference, so a hash computed at verification time is
  computed over exactly the bytes that matter.
- A stored hash column would itself need verification against the
  pages (a hash is only as trustworthy as the write that stored it)
  and would create a second source of truth that must be kept in sync
  with the pages — plus a migration, which this workstream does not
  own. It adds a column to protect against a failure mode (stored
  pages silently changing) that the immutability rule already excludes
  and that page-text byte-compare tests already guard.
- The computed hash is therefore EQUIVALENT verification, not weaker:
  the comparison input is the same bytes either way, and the result
  records both digests so a caller can audit the comparison without
  seeing the text.

**Proposal (NOT implemented):** if a future milestone ever needs to
verify evidence WITHOUT reading the pages (e.g. an offline audit
export), a `span_sha256` column on the clause row — populated by the
segmenter at persist time from the same reconstructed span — would be
the way to add it, with a migration owned by whichever workstream
needs it. Until such a need exists, the computed hash stands and no
migration is proposed.

## 5. Verification is independent of classification

The verifier and the classifier answer different questions, and the
metrics in `docs/m2/03` §5 (exact F1, classification accuracy,
abstention) measure the CLASSIFIER, never the verifier. Do not conflate
them:

- A correctly labelled clause with a corrupted span FAILS
  (`TEXT_MISMATCH`). The label cannot rescue the text.
- A mislabelled clause with an intact span verifies as TEXT
  (`OK`, `text_verified=True`) — and that says NOTHING about the
  label (`label_endorsed=False`, always). The `claimed_clause_type`
  field plays no part in any check.
- A finding that cites verified evidence is therefore evidence-backed
  in the narrow sense only: the words are really there, at that place,
  in that version. Whether the label (or any risk judgement built on
  it) is right is a separate question for M3-B, not something this
  component can ever answer.

Proven by test (`test_wrong_label_still_verifies_as_text_but_is_not_endorsed`,
`test_correct_label_with_corrupted_span_fails`,
`test_label_plays_no_part_in_any_check`).

## 6. Security

- Tenant isolation is enforced at the database level: the wrapper
  resolves rows through the tenant-scoped repositories, and RLS hides
  foreign rows. A cross-tenant reference fails closed as
  `CROSS_TENANT`; the caller cannot learn whether the foreign clause
  exists (the integration test proves the row itself is invisible to
  the other tenant through the repository).
- Verification never modifies source documents: it reads page and
  clause rows only. No write, no commit (pinned by the byte-compare
  test, §8).
- No contract text appears in results, rejection details, or logs:
  details name the failed check only; the result carries hashes, not
  text (pinned by `test_rejection_detail_is_content_free`).
- Contract text is untrusted data, never instructions (AGENTS.md rule
  7): nothing in the text can trigger a tool call, a database action,
  or a privileged operation — this module only reads it.
- All DB checks run as `pactscope_app`, never superuser (L3 regression
  pattern); fixture setup via `_super_conn` only, as in the
  parent-invariant tests.

## 7. What this component does NOT do

- It does not classify, score risk, or detect anything (M3-B scope).
- It does not create verified evidence from a classifier label: a
  label with no span check behind it is unverified, full stop.
- It does not expose an API route (no route was added or changed).
  M3-B decides whether verification needs an endpoint; if it does, the
  wrapper is the service to call.
- It does not handle evidence for findings (no persistent findings
  exist yet — see `docs/m3/04` §5 for the design rule M3-B inherits).

## 8. Tests

`backend/tests/unit/test_evidence_verifier.py` (32 tests, pure
functions, no DB, no network):

- `OK`: exact span, page-break-spanning span, DOCX single flowing page.
- Every rejection class with a concrete fixture: `INVALID_OFFSET`
  (negative start, end beyond text, empty span, reversed span, claimed
  page not holding the span start), `MISSING_PAGE` (no pages stored,
  unknown page number), `TEXT_MISMATCH` (altered word, fabricated
  quotation), `WRONG_DOCUMENT` / `WRONG_VERSION` / `CROSS_TENANT` /
  `STALE` (binding checks: clause gone, foreign contract/version,
  classifier version changed, span moved).
- Label independence: same span + wrong label → text verifies, label
  not endorsed; correct label + corrupted span → fails; label inert
  across checks.
- `build_reference` round-trip (reference from a stored row verifies
  OK); SHA-256 helper matches `hashlib`; result is structured, never a
  bare boolean; rejection classes are distinct statuses.
- No-network check: AST inspection of `evidence.py` asserts imports
  are stdlib + app modules + SQLAlchemy only (no socket/requests/
  httpx/urllib, no file I/O) — and every pure test in the file runs
  with no database at all, which is itself proof the core needs no
  network.

`backend/tests/integration/test_evidence_verifier.py` (12 tests, as
`pactscope_app`):

- OK after segmentation; wrong label not endorsed through the service;
  `TEXT_MISMATCH` and `MISSING_PAGE` (pages deleted after segmentation)
  through the service.
- Cross-tenant rejection at the DB level: user B verifying org A's
  clause reference → `CROSS_TENANT`, with the proof that B cannot see
  the clause row at all through the repository; a reference to another
  tenant's version → `CROSS_TENANT`.
- `WRONG_VERSION` (caller's own second version) and `WRONG_DOCUMENT`
  (caller's own second contract).
- Lifecycle: segment → verify OK → re-segment (same shape and new
  shape) → the SAME old references fail as `STALE`, fresh references
  verify OK; audit events on re-segmentation carry the classifier
  version (see `docs/m3/04` §4).
- Verifier modifies nothing: page SHA-256, every clause row (all
  columns), and the audit-event count are byte-identical before/after
  verification, for passing, rejecting, and cross-tenant attempts.
- Verification works with the database only (no network): the wrapper
  performs repository reads only and the audit-event count is unchanged
  by verification.

Run: `cd backend && TMPDIR=~/workspace/pactscope/.tmp
.venv/bin/python -m pytest tests/unit/test_evidence_verifier.py
tests/integration/test_evidence_verifier.py -q` — 44 passed, 0 failed.
`ruff check` + `ruff format --check` clean; `mypy app/services/evidence.py`
clean (CI runs `mypy app/`; test files follow the repo's existing
unannotated-test convention, as in `test_clauses.py`).

## 9. Known limitations

- `CROSS_TENANT` vs nonexistent is deliberately indistinguishable (see
  §3): a typo'd contract id and a foreign contract id produce the same
  status. That is the non-leak property, not a bug.
- A reference naming a page that exists but is not the clause's start
  page is `STALE` (binding rejects it first), not `MISSING_PAGE` — see
  §3 check order.
- Verification trusts the stored pages. If the pages themselves were
  corrupted at write time, the verifier would verify against corrupted
  text. Page integrity at ingestion is M1 scope, not this component's.
- The verifier has no persistence of its own: results are computed on
  demand and not stored. Whether M3-B needs stored verification
  outcomes (and their own lifecycle) is an M3-B decision.
