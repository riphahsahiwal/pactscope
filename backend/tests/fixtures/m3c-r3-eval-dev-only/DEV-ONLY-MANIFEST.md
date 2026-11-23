# DEV-ONLY extract of `m3c-r3-eval-1` — for workstream C (implementation)

**This directory contains DEVELOPMENT material only. There is no TEST
material in this directory — no TEST contracts, no TEST labels, no TEST
annotations, no TEST hard negatives, no TEST hashes.**

## Exactly which files are DEV

Source documents (6 — one per contract type, DEV split only):

- `m3c-r3-nda-01.pdf`
- `m3c-r3-service-01.docx`
- `m3c-r3-supply-01.pdf`
- `m3c-r3-saas-01.pdf`
- `m3c-r3-franchise-01.pdf`
- `m3c-r3-distribution-01.docx`

Manifest:

- `manifest.json` — DEV-only subset of the full `m3c-r3-eval-1` manifest:
  same schema, TEST contracts removed, `splits` reduced to `dev`,
  `dataset_hash` recomputed over the DEV-only contracts map
  (`60da0118e6f61fa6a4175fa23885292681061e5386954b125bc62e9a69162462`).
  Its `derived_from` field records the full manifest SHA-256 and the
  full dataset hash for traceability.

## What is NOT here

- TEST contracts (`m3c-r3-nda-02`, `m3c-r3-service-02`,
  `m3c-r3-supply-02`, `m3c-r3-saas-02`, `m3c-r3-franchise-02`,
  `m3c-r3-distribution-02`) and everything about them. The full corpus
  (`backend/tests/fixtures/m3c-r3-eval/`, 12 contracts) stays on branch
  `work/m3c-r3-b` only; see the freeze record
  `docs/m3/39-m3c-r3-evaluation-corpus.md` for the frozen hashes.

## Scale of this extract

6 contracts, 289 clauses, 202 risk annotations, 167 hard negatives
(DEV split of `m3c-r3-eval-1`). Per-category DEV support: liability_cap
29/12, indemnity_scope 24/18, termination_rights 18/12, auto_renewal
12/12, payment_terms 22/13, confidentiality_survival 18/54,
ip_ownership 24/12, governing_law 13/11, limitation_period 24/12,
change_of_control 18/11.

## DEV baselines (for orientation; the gate runs on TEST, once)

With classifier `m2c-rules-5` / rules `m3b-rules-3`: gold DEV P/R/F1
1.000; end-to-end DEV P 0.983 / R 0.881 / F1 0.930; segmentation DEV
exact-boundary F1 0.975, targeted unnumbered-PDF family F1 0.924. The
known DEV gap is end-to-end `confidentiality_survival` recall 0.111 —
the `m2c-rules-5` segmenter does not label the token-less duty clauses
as confidentiality; the R3 task is the `m2c-rules-6` classifier that
fixes this without breaking the other categories. Do NOT tune against
TEST: there is no TEST material here to tune against, by design.
