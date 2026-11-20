# X-03 — Classifier alternatives: persistence vs analysis-time uncertainty checks

**Status: design proposal only (M3-C, 2026-11-21). No migration, no schema change,
no implementation. A founder decision is required before either option is built.**

## The unresolved item

When the classifier's winning label is contested — a tie, a close contest, or a
subject test overriding the keyword winner — the runner-up label is recorded in
`SegmentedClause.secondary_candidate` (`backend/app/services/segmentation.py`,
set under `m2c-rules-2` and `m2c-rules-3`, where `new_rules_v2` is true for both).
A contested clause is never high-confidence (taxonomy v0.2 §5.3); the rival is
recorded instead of being silently resolved by taxonomy order.

The record exists only in memory. The `clauses` table has no
`secondary_candidate` column, so persisted rows always carry `None` there, and
the risk engine's X-03 check — which would treat a contested label as
uncertainty at analysis time — still cannot fire on persisted rows. This is the
state the M3-B-R2 audit found ("X-03 dead in production") and M3-C did not
change: the M3-C classifier (`m2c-rules-3`) still populates the in-memory field
only.

## Why it matters

The M3-C TEST gate shows the failure mode X-03 was meant to catch. All 37
end-to-end false negatives and 12 of 17 false positives are upstream
classification errors, and the single largest error cluster is one contested
distinction: indemnity clauses labelled `confidentiality`. One clause
(`m3c-nda-02-c19`, gold `indemnity`, segmented `confidentiality`) simultaneously
creates indemnity-scope false negatives and confidentiality-survival false
positives — 12 FPs that push `confidentiality_survival` FDP to 0.400, over the
0.30 bar. If the contested label had been visible at analysis time, the engine
could have abstained or flagged the finding instead of firing a confident rule
on a wrongly labelled clause. Today it cannot see the contest at all once the
row is persisted.

## Option A — Persist the alternatives

Add a `secondary_candidate` column (nullable text, taxonomy label or null) to
`clauses`, populated at persist time from the in-memory field, with the
classifier version that produced it. The risk engine's X-03 check then reads
the persisted rival: when a clause carries a rival, the engine treats the
label as uncertain — abstain from rules that depend on the contested
distinction, or emit the finding with an explicit uncertainty flag, never as a
confident finding.

- **Cost:** one migration (new nullable column, no backfill — old rows stay
  null, which correctly means "no rival recorded"), a persist-path change, an
  engine rule change, and tests for both. Small, but it is a schema change and
  therefore needs the M3-B §4 six-check treatment and a founder decision.
- **Benefit:** the uncertainty survives re-segmentation, re-analysis, and any
  later read. The check fires on exactly the clauses the classifier contested,
  with no re-computation and no new inference at analysis time.
- **Risk:** a persisted rival is only as good as the classifier version that
  recorded it. A rival recorded under `m2c-rules-2` may not be the rival under
  `m2c-rules-3`; the column must always be read together with
  `classifier_version`, and re-segmentation must overwrite (never merge) it.
  The column also widens the persisted surface: it is a model artefact, not
  evidence, and must never be shown as a finding on its own.

## Option B — Conservative analysis-time uncertainty checks (no schema change)

Leave the table alone. At analysis time, re-derive uncertainty from what is
already persisted: `classification_confidence` (`medium`/`low` on every
contested clause today — the confidence cap is the in-memory rival's persisted
shadow), plus the deterministic signals the M3-C quality diagnostic already
computes (U-signals, `uncertainty_flags` on v3 rows). The engine then applies
a conservative rule: a clause whose confidence is not `high` is treated as
uncertain for rules that depend on a contested distinction — abstain, or flag
explicitly.

- **Cost:** engine-only change, no migration. Smaller and reversible.
- **Benefit:** no schema change, no migration risk, no version-skew question
  about a persisted rival.
- **Risk:** it is coarser. Confidence is a three-word label, not the rival
  itself: it cannot distinguish "contested between indemnity and
  confidentiality" (the exact distinction that failed on TEST) from "contested
  between two labels no rule distinguishes", nor from a merely unnumbered
  heading. The conservative rule therefore abstains more broadly than Option A
  would — it would suppress some findings Option A could have kept with a
  flag — and it cannot name the rival in any user-facing explanation. It also
  depends on the confidence cap staying coupled to the contest; if a future
  classifier version changes when confidence is capped, the check silently
  changes meaning.

## Comparison

| | Option A: persist | Option B: analysis-time checks |
|---|---|---|
| Schema change | Yes (one nullable column + migration) | No |
| Sees the actual rival | Yes | No — sees only the confidence cap |
| Precision of the check | Per-distinction | Blanket (any non-`high` clause) |
| Survives re-analysis | Yes, with `classifier_version` | Yes, via persisted confidence |
| Reversible | Migration + backout | Engine change only |
| What it cannot do | Nothing the rival itself cannot say | Name the rival; distinguish contested pairs |

## Recommendation (design only — not an authorization)

Option A is the correct long-term shape: the rival is a first-class output of
the classifier, and persisting it with its version is the only way the engine
can act on the contested distinction rather than on a coarse confidence proxy.
Option B is a defensible interim if a migration is not wanted now — but it
should be understood as a broader abstention rule, not as X-03 implemented,
and its broader abstention would need its own evaluation (it trades recall
for precision on every non-`high` clause, and the TEST gate's indemnity
recall, already 0.250, would fall further if the abstention is applied
naively).

Either way, two invariants hold: a contested clause must never produce a
confident finding, and the rival (or its proxy) must be recorded with the
classifier version that produced it. Neither option changes the taxonomy, the
risk rules, or any severity mapping, and neither is implemented here.
