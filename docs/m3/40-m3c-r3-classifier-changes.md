# M3-C-R3 workstream C — classifier `m2c-rules-6`: prohibition-duty conjunction credit

## 1. Summary

`m2c-rules-6` adds exactly one mechanism to the classifier (workstream A
design, `docs/m3/38` §3.2 mechanism M1): a **prohibition-duty conjunction
credit**. After the v6 gate, before winner selection, a clause that matches
BOTH a direct prohibition (`(must|shall|will|should) not
(use|disclose|reveal|share|publish|divulge|communicate)`) AND a bounded
enforcement duty (`(prohibit|prevent|forbid)` within 40 chars of
`unauthorised/unauthorized (use or disclosure|disclosure or use)`), with
an empty confidentiality matched list after the gate and no
data-protection keyword and no indemnity verb+object matched, gains
confidentiality +2 (phrase weight). A label resting solely on the credit
is capped at medium confidence with the runner-up recorded as rival.

The mechanism is implemented exactly as designed, verified red-green
(69 failed / 16 passed under v5 → 85/85 under v6), and it recovers the
designed defect on the corpus it was designed against: m3c-r2 DEV
`confidentiality_survival` recall 0.778 → **1.000**, end-to-end 183/0/19
→ **187/0/15**, with **zero** FP growth on every DEV corpus measured.

**Headline finding — read first (fresh-DEV validation, §7.4).** On the
fresh m3c-r3 DEV extract (6 contracts, 289 clauses, 202 annotations),
the credit fires **0 times**: the enforcement-duty half-B occurs **0
times** in the whole corpus, so no clause changes label under v6 and
every fresh-DEV number is byte-identical to the v5 baseline (end-to-end
P 0.983 / R 0.881 / F1 0.930, `confidentiality_survival` recall 0.111).
The designed defect persists unchanged on fresh DEV — not because the
mechanism is wrong, but because the fresh corpus does not contain the
pattern the mechanism targets: its 24 token-less confidentiality duties
are 11 paraphrase shapes (keep-to-itself, hand-over-to-no-outsider,
safeguard-against-being-seen, keep-secret, regard-as-confidential,
use-only-and-copy-nothing, circulate-nothing-beyond-staff,
give-back-and-keep-no-copies, private-business, protect-from-being-seen,
not-publish), none of which contains an enforcement duty. Of the 24, 10
match no keyword at all, and 6 more match only the `confidential` stem
— which the v5/v6 gate then zeroes, because the body carries no
secrecy-duty phrasing — so all 16 land on the zero-score default
(`definitions` at `_classify_v2` level, `other` through the pipeline);
2 match only `publish` → ip; 2 match only `pay` → payment. This is a **genuine
problem with M1 as designed, exposed by fresh DEV**: M1 fixes the R2
corpus's conjunction shape and nothing in the R3 corpus. No redesign was
attempted here — broadening the credit to the paraphrase shapes would be
a new mechanism (and the rejected broad fallback, §2.6, already shows
what that costs). Coordinator decision owed: whether the R3 defect is
the conjunction shape (in which case fresh TEST should contain it and
the gate will judge it) or the paraphrase shapes (in which case a new
design round is needed before the gate). See §9.1.

Workstream A's open risk R1 (same-clause vs same-sentence scoping) is
**not resolved by fresh DEV**: with zero conjunctions in the corpus,
neither scoping is attested — same-clause over-credits nothing (it fires
0 times) and same-sentence would also fire 0 times. Same-clause stands
as designed; the H13 cross-sentence hole stands as documented (§3.2).
Two design defects were found and are documented, not improvised around:
D-1 (§3.1, indemnity guard vs H6/H7 — the literal guard contradicts the
design's own expectations; implemented variant (b), subject-test
ordering) and D-2 (§3.2, heading double-count vs P1/P3 — design
expectations hold only at `_classify_v2` level; fixing needs mechanism
M6, out of scope).

## 2. The v6 changes as built

### 2.1 The conjunction credit — A mechanism M1 (cause #1)

New in `backend/app/services/segmentation.py`:

- `CLASSIFIER_VERSION_V5 = "m2c-rules-5"` (frozen); `ACTIVE_CLASSIFIER_VERSION
  = "m2c-rules-6"`; `KNOWN_CLASSIFIER_VERSIONS` is now the 7-tuple
  (`m2a-rules-2`, `m2c-rules-1` … `m2c-rules-6`).
- `_KEYWORD_RULES_V6 is _KEYWORD_RULES_V5` (same object — no keyword
  change); `_KEYWORD_PATTERNS_V6` is a fresh compilation (a distinct
  object, so the v4/v5/v6 identity gates keep working).
- `_apply_v6_confidentiality_gate` — a separate function duplicating the
  v5 gate logic, reading the same frozen `_SECRECY_DUTY_RE_V5` (the R2
  §2.3 duplication rationale: the gate is version-pinned behaviour, not
  shared logic; v5 stays exactly as it was).
- `_PROHIBITION_DUTY_RE_V6` (half-A) — **verbatim v5 duty alternative 2**:
  `\b(must|shall|will|should)\s+not\s+(disclose|reveal|use|share|publish|divulge|communicate)\b`.
  A unit test asserts it is a substring of the v5 regex, so a future
  edit to either fails loudly instead of drifting silently.
- `_ENFORCEMENT_DUTY_RE_V6` (half-B) — new, bounded:
  `\b(prohibit|prevent|forbid)\b[\s\S]{0,40}\bunauthori[sz]ed\s+(use\s+or\s+disclosure|disclosure\s+or\s+use)\b`.
- `_apply_v6_prohibition_credit(scored, text) -> bool` — fires only when
  all of: (1) half-A matches, (2) half-B matches, (3) the confidentiality
  row's matched list is empty after the gate (stem-less only). The
  data-protection guard reads the already-computed scored rows (a
  data-protection keyword matched anywhere blocks the credit — this
  guard is load-bearing: without it a DP conjunction clause ties 2–2
  and confidentiality wins the tie wrongly; see H3, §3 of the test
  file, and the counterfactual test `test_dp_guard_is_what_decides_h3`).
  The indemnity condition is handled by subject-test ordering, not by a
  blanket verb+object guard — see D-1 (§3.1). No guard duplicates a
  keyword list; every guard reads already-computed rows or existing
  regexes.
- On firing: confidentiality gains +2 via `_BODY_PHRASE_WEIGHT`, and
  `_PROHIBITION_CREDIT_MARKER = "prohibition-duty-conjunction"` is
  appended to the confidentiality row's `matched` list (provenance: the
  credit is visible in the scored row, not a silent score bump).
- `_classify_v2` dispatches V6 first (gate, then credit, then winner
  selection); the subject-override dispatch runs the indemnity test for
  V4/V5/V6 with `duty_re=_SECRECY_DUTY_RE_V5` for V5/V6. When the credit
  fires and the label rests solely on it, `_classify_v2` returns
  `(label, winner_score, rival, True)` — rival is the best runner-up
  when it scored ≥1, else None — and the `True` (sole-credit flag, not
  a subject override) drives the medium cap in `segment_document`
  (`elif overridden or rival is not None: confidence = "medium"`).
  When the subject test overrides a combined clause to another label
  (H6), the existing early return gives `(override, winner_score,
  winner, True)` with the keyword winner as rival.
- `segment_document`: `new_rules_v6 = classifier_version ==
  ACTIVE_CLASSIFIER_VERSION`; patterns `V6 elif V5 elif V4 …`; the
  `new_rules` / `new_rules_v2` / `new_rules_v3` flag sets now include
  `CLASSIFIER_VERSION_V5` + ACTIVE; `new_rules_v5` is the V5-only flag.

Why +2, not +1: the `publish`→ip and `employees`→non_solicitation side
effects would otherwise tie 1–1 and win only by taxonomy order (P3, P1
in the test file). Why the DP guard: H3 (see the test file §4 and the
counterfactual test). Why the credit needs the matched-empty condition:
it is the stem-less-only gate — a clause that already carries a
confidentiality keyword must not gain a second, invisible point.

### 2.2 Registration (all three places together — §15.1a)

- `backend/app/services/risk_rules.py`: the KNOWN tuple gains
  `"m2c-rules-6"` (v5 comment moved to past tense).
- `backend/app/services/segmentation_quality.py`:
  `SAME_LABEL_GUARD_VERSIONS` and `FLAG_VERSIONS` gain `"m2c-rules-6"`.
  The guard tuple needed a re-wrap (103 chars > 100) — the only
  formatting change in this round.
- Harness defaults → `"m2c-rules-6"` in all four evaluation harnesses
  (`test_m3c_eval.py`, `test_m3c_r1_eval.py`, `test_m3b_r2_eval.py`,
  `test_m3c_r2_eval.py`), with docstring sentences updated.
  Generator-recorded version facts deliberately KEPT (`test_m3c_r2_eval.py`
  v4, `test_m3c_r1_eval.py` v2 — per coordinator commit `e897a99`).
- Version-constants tests (`test_segmentation_m3c.py`,
  `test_segmentation_m2c_r2.py`, `test_segmentation_m2c_r4.py`,
  `test_segmentation_m2c_r5.py`) now assert ACTIVE v6, frozen V5, and
  the 7-tuple KNOWN. `test_segmentation_m2c_r5.py::test_risk_rules_registers_v5`
  needed NO change (equality still holds).
- Integration pins: `test_m3c_regression.py` gains `V6 = "m2c-rules-6"`
  (V5 kept), the four ACTIVE assertions move V5→V6, and the
  resegmentation test renames v5→v6; `test_analysis_api.py` lines 72,
  287 move to v6 / M3-C-R3.
- Live-UI version strings: `web/e2e/risk-candidates.spec.ts` (4),
  `segment-action.spec.ts` (8), `segmentation-quality.spec.ts` (2) —
  v5→v6 only. NOT changed, per the R2 precedent: the gold-NDA count
  expectations (11/15 — the live pipeline shows 10/13 under v6, §7.5;
  coordinator/founder decision owed) and `test_x03_dev_tradeoff`.

### 2.3 What mechanism M1 does NOT change

No keyword, threshold, label, taxonomy, severity-rubric, risk-rule, or
evidence-verifier change. No migration. No hardcoding of any missed
clause text. v1–v5 behaviour is preserved UNCHANGED: v4 regex frozen
verbatim, v5 regex frozen verbatim, v6 a separate versioned path. The
v6 gate is a copy of the v5 gate, not a shared helper (§2.1).

### 2.4 Deliberately NOT shipped (measured, not assumed)

- **Broad fallback (R2 mechanism 2 / M3) — stays rejected.** Gated on the
  `confidential` stem so it cannot see stem-less clauses, and its
  measured regression stands: 5 genuine DEV CS-01 findings lost + 1
  mislabel (R2 nda-01-c21 notices→confidentiality). Not reintroduced.
- **M1a (half-A alone), M1b (half-B alone)** — rejected by the design
  (each half alone is not a confidentiality signal). Fresh DEV attests
  the caution, not the mechanism: 6 half-A-only clauses are all gold
  confidentiality, but 2 of them are the not-publish shape that
  `publish`→ip currently wins — half-A alone would have flipped them
  correctly here and wrongly elsewhere; the design's rejection stands
  on the H1/H2/H9 evidence, not on this corpus.
- **M5 (bare keyword phrase), M2 (duration demotion), M4 (1–0 floor),
  M6 (heading/cross-reference)** — not shipped; M6 is the fix D-2
  would need (§3.2) and is out of scope for this round.

## 3. Design defects found (documented, not improvised around)

### 3.1 D-1 — indemnity guard vs H6/H7 (confirmed by probe)

Design §3.2 condition 4 as literally worded (no `_INDEMNITY_VERB_RE`
match) contradicts design §4 H6/H7 expectations. Probe evidence
(`probe_c_v5_traces.py`, DEV text only): under v5, H6 and H7 both →
indemnity 1, rival None; both halves match; the indemnity verb+object
matches. Under a literal blanket guard, H6 → indemnity/high/no-rival
and H7 → indemnity/high/no-rival, both failing the design's stated
expectations (H6: indemnity, rival confidentiality, medium; H7:
confidentiality, rival indemnity, medium). Only variant (b) — credit on
conditions 1–3, subject-test ordering deciding combined clauses —
satisfies both. Implemented (b); the indemnity protection is the
subject test's ordering (the same R2 doc 37 §3(h) both-orders precedent:
a confidentiality-first clause whose duty is a secrecy duty blocks the
indemnity test; an indemnity-first clause lets it fire). Documented in
the `_apply_v6_prohibition_credit` docstring and in
`test_credit_fires_despite_indemnity_verb_present`. **Coordinator ruling
owed** on whether (b) is accepted as the reading of condition 4.

### 3.2 D-2 — heading double-count vs P1/P3 (confirmed by probe)

Design §2.1 simulated `_classify_v2` only (heading=None). Through
`segment_document`, the first sentence becomes a body-like heading and
`operative_text` returns full content unchanged, so a side-effect keyword
in sentence 1 scores twice (heading 1 + body 1) = 2, tying the +2 credit
and winning on heading_hit. Probe evidence (`probe_c_d2_rows.py`): P1
with heading=sentence 1 → `('non_solicitation', 2, 'confidentiality',
False)` vs heading=None → `('confidentiality', 2, 'term', True)`; P3
likewise → `('ip', 2, 'confidentiality', False)` vs `('confidentiality',
2, 'ip', True)`. Real DEV c03 clauses are unaffected ("staff" is not a
keyword). Fixing needs heading double-count removal (mechanism M6, out
of scope — it would flip 7 correct DEV winners). The design's P1/P3
expectations therefore hold only at `_classify_v2` level; the pipeline
expectations are asserted as measured in the test file §6. A D-2
pipeline clause also carries a medium + confidentiality rival, which is
an X-03 triangle rival (downstream interaction, noted here).

## 4. Boundary no-change proof

v6 is classification-only: no boundary rule, splitter, or extractor
change. Measured on every DEV corpus (exact-boundary P/R/F1, TP /
predicted / expected):

| corpus | v5 | v6 |
|---|---|---|
| m3c-r3 DEV (fresh) | 0.989 / 0.962 / 0.975 (278/281/289) | identical |
| m3c-r2 DEV | 0.978 / 0.924 / 0.950 (267/273/289) | identical |
| m3c-r1 DEV | (not re-measured under v5 this round) | 0.986 / 0.961 / 0.973 (272/276/283) |
| m3c DEV | (not re-measured under v5 this round) | 0.980 / 0.936 / 0.958 (250/255/267) |

The m3c-r1 and m3c end-to-end counts are byte-identical v5→v6
(196/1/6 and 182/1/12), which entails no label change on those corpora
either. The `segmentation_quality.py` comment ("boundaries proven
identical v5 vs v6") is attested by this section; U10 is identical v5
vs v6 on the same evidence.

## 5. Rival-generation change

Rivals are recorded in two v6 situations: (a) the sole-credit win —
rival is the best runner-up (score ≥1), confidence capped at medium
(P1–P8, H7 in the test file); (b) the subject-test override on a
combined clause — rival is the keyword winner (H6: indemnity, rival
confidentiality). No other rival rule changed. Measured on DEV
(segmentation level, matched pairs): rival available 44/278 (R3),
50/267 (R2), 46/272 (R1); rival correct 0 in all three — the rival is
the runner-up that lost, and on these corpora it is never the gold
label (the X-03 signal stays quiet: indemnity→confidentiality 0 and
confidentiality→indemnity 0 in every corpus).

## 6. Version registry record

| location | v6 entry |
|---|---|
| `segmentation.py` `ACTIVE_CLASSIFIER_VERSION` | `"m2c-rules-6"` |
| `segmentation.py` `CLASSIFIER_VERSION_V5` (new, frozen) | `"m2c-rules-5"` |
| `segmentation.py` `KNOWN_CLASSIFIER_VERSIONS` | 7-tuple incl. v6 |
| `risk_rules.py` KNOWN tuple | `"m2c-rules-6"` |
| `segmentation_quality.py` `SAME_LABEL_GUARD_VERSIONS`, `FLAG_VERSIONS` | `"m2c-rules-6"` |
| harness defaults (4 files) | `"m2c-rules-6"` |
| `docs/m2/01` §5 + §19 | v5 frozen, v6 active |

## 7. Verification (DEV only)

### 7.1 Red-green evidence (new unit tests)

File: `backend/tests/unit/test_segmentation_m2c_r6.py` (85 tests; fresh
invented parties Caldwell Engineering Ltd / Fernleigh Retail Ltd /
Dunmore Supplies Ltd — never corpus text).

- **Red phase** (same file copied into scratch worktree `wt-red` at base
  `8352bec`, v5 code): **69 failed / 16 passed**, pytest exit 1. The 16
  passes are all v5-behaviour or frozen-version assertions
  (`test_unknown_version_still_rejected`; `test_p1..p8_is_term/ip/other_under_v5`
  (8); `test_h2/h6/h7/h13_is_other/indemnity_under_v5` (4);
  `test_treat_55_under_v4_patterns_is_term`,
  `test_treat_55_under_v2_patterns_is_confidentiality_by_tie_break`,
  `test_hold_short_under_v2_patterns_is_confidentiality` (3)). Logs:
  `~/workspace/pactscope-r3-scratch/red-phase.log`,
  `red-phase-verbose.log`.
- **Green phase** (wt-c, v6 code): **85/85 pass**.
- Structure: §1 version registration (incl.
  `test_half_a_is_v5_duty_alternative_2_verbatim` — half-A is a
  substring of the v5 regex; `test_segmentation_quality_registers_v6`;
  `test_v6_gate_is_v5_gate_on_stem_bearing_clauses`); §2 positives
  P1–P8 with v5 red-phase counterparts; §3 phrase families
  (parametrized modal/verb variants, window-40 fires with `_gap == 40`,
  window-41 does not fire with `_gap == 41`, lone "unauthorised use" /
  "unauthorised disclosure" do not fire); §4 hard negatives H1–H20 plus
  the remedies-sentence pin; §5 direct `_apply_v6_prohibition_credit`
  guard tests (incl. `test_dp_guard_is_what_decides_h3` counterfactual
  with the DP matched emptied, `test_credit_fires_despite_indemnity_verb_present`
  for D-1); §6 D-2 pipeline tests; §7 boundary identity v5 vs v6; §8
  frozen-version reproduction (v6 agrees with v5 exactly on stem-bearing
  clauses; v4/v2 patterns reproduce labels; c19 indemnity shape;
  hold-short parent/child inheritance).
- Measured outcomes asserted as measured, not hidden (R2 H20 precedent):
  H2 (IP licence, full conjunction → confidentiality — a measured FP vs
  the taxonomy §4.1 ip reading; open risk R2, §9.2); H13 (cross-sentence
  different-object split → confidentiality — known hole R1; if
  same-sentence scoping is ever adopted this test must flip to `other`);
  P1/P3 as designed through `segment_document` (D-2, §3.2).

### 7.2 m3c-r2 DEV harness under v6 — 3/3 pass (the designed recovery)

| level | v5 baseline (R2 report §4) | v6 measured |
|---|---|---|
| gold | 202/0/0, P/R/F1 1.000 | 202/0/0, 1.000 |
| end-to-end | 183/0/19, P 1.000 R 0.906 F1 0.951, CS 0.778, indemnity 1.000 | **187/0/15, P 1.000 R 0.926 F1 0.961, CS 1.000 (18/18), indemnity 1.000** |
| segmentation | exact P 0.978 R 0.924 F1 0.950 (267/273/289) | identical boundaries; matched-only accuracy 0.970 (259/267), completeness 0.896, targeted 0.841, confusion 0/0 |

The +4 TP (not +2) is the design's prediction working as intended: each
recovered clause feeds two CS annotations (CS-01 + CS-03, and the
survival-pair annotation) — supply-01-c03 and distribution-01-c03, each
verified directly through `segment_document` (v5 term/high/no-rival →
v6 confidentiality/medium/rival term). FP 0 → 0: no FP growth (risk
R8). The remaining 15 FNs are pre-existing and unchanged in kind:
payment 2, ip_ownership 8, governing_law 5 — boundary/segmentation
issues in the unnumbered-PDF family, not classifier issues.

### 7.3 Older corpora under v6 — no change (R8)

- **m3c-r1 DEV**: gold 202/0/0, 1.000; end-to-end **196/1/6, P 0.995 R
  0.970 F1 0.982** — byte-identical to the v5 baseline (CS 1.000,
  indemnity 1.000); segmentation exact F1 0.973 (272/276/283), accuracy
  0.971, completeness 0.933, targeted 0.917, confusion 0/0.
- **m3c DEV**: gold 194/0/0, 1.000; end-to-end **182/1/12, P 0.995 R
  0.938 F1 0.966** — byte-identical to the v5 baseline; segmentation
  exact F1 0.958 (250/255/267), accuracy 0.968, completeness 0.906,
  targeted 0.867.

### 7.4 Fresh m3c-r3 DEV under v6 — the coverage gap (HEADLINE)

Extract: workstream B's DEV-only extract (`m3c-r3-eval-1` DEV split, 6
contracts `*-01`, 289 clauses, 202 risk annotations, 167 hard
negatives; DEV-only manifest dataset hash
`60da0118e6f61fa6a4175fa23885292681061e5386954b125bc62e9a69162462`
recomputed and matched; `derived_from` full-dataset hash
`af6aafd2d40bf56d194ab8a1c8eabf4185cfb9b4557b2d181c65cbc8ee695508`
and full-manifest SHA-256
`f8a1a4adce406f46675c0f68c42b418fb11432e0117b11deb0d2ff53e9b85101`
match the coordinator-verified facts). Diagnostics run with a temporary
probe reusing the m3c-r2 harness machinery (`_evaluate_gold_split`,
`_evaluate_segmentation_split`, `_evaluate_e2e_split` with the manifest
path, fixture dir, targeted family {franchise-01, saas-01}, and eval
namespace re-pointed; the probe file itself was deleted before commit —
it is not a deliverable). Calibration: the probe reproduces B's
published v5 baselines exactly (gold 1.000; segmentation exact F1
0.975, targeted 0.924; e2e P 0.983 / R 0.881 / F1 0.930, FDP 0.017).

| level | v5 baseline (B, coordinator-verified) | v6 measured |
|---|---|---|
| gold | P/R/F1 1.000 | 202/0/0, 1.000 |
| end-to-end | P 0.983 R 0.881 F1 0.930, FDP 0.017, CS recall 0.111 | **178/3/24, P 0.983 R 0.881 F1 0.930, FDP 0.017, CS 0.111 (2/18), indemnity 1.000 — identical** |
| segmentation | exact F1 0.975, targeted 0.924 | exact F1 0.975 (278/281/289), accuracy 0.878 (244/278), completeness 0.844, targeted 0.924 (85/96) — identical |

Attribution (e2e): all 3 FPs upstream-error, all 24 FNs
upstream-error, **0 rule-error**. The 3 FPs are `payment_terms` on the
use-only-and-copy-nothing clauses (service-01-c03, service-01-c04,
franchise-01-c03) labelled `payment` — the "shall pay for the harm that
follows" sentence. Per-contract e2e recall: nda 0.912, service 0.941,
supply 0.912, saas 0.882, franchise 0.719 (41/48 segmented — boundary
misses in the unnumbered-caps PDF), distribution 0.912.

**Census** (all 289 gold clauses through `_score_types` +
`_apply_v6_prohibition_credit` + `_classify_v2`, gold heading): half-A
matches **6** (all gold confidentiality); half-B matches **0**; both
halves **0**; credit fires **0**; label changes v5→v6 **0**. Raw-text
check: `prohibit|prevent|forbid|unauthori` occur **0 times** in all 289
clauses. The 6 half-A clauses: 2 regard-as-confidential (already
confidentiality), 2 not-publish (`publish`→ip), 2 hand-over-to-no-outsider
(zero-score default).

**Gold confidentiality clauses at `_classify_v2` level (24):** 4 label
confidentiality (regard-as-confidential ×2 — stem plus a duty the v5
regex recognises — keep-secret ×2 via `secret`); **16 label
`definitions` with post-gate score 0** — the zero-score default (the
first type in the patterns tuple wins when every score is 0), reached
two ways: 10 match no keyword at all (give-back-and-keep-no-copies ×2,
private-business ×2, hand-over-to-no-outsider ×2,
safeguard-against-being-seen ×2, circulate-nothing-beyond-staff ×2),
and 6 match only the `confidential` stem (protect-from-being-seen ×2,
keep-to-itself ×2, regard-as-confidential ×2 under a "Cover for Loss"
heading), which the v5/v6 gate zeroes because the body carries no
secrecy-duty phrasing; 2 label ip (`publish`); 2 label payment (`pay=`
on "shall pay for the harm that follows"). Through the pipeline the
zero-score clauses surface as `other` (score-0 → abstain → `other`),
which is what the e2e FN list shows.

**Consequence.** M1 as designed does not fix the designed defect on
fresh DEV, because the fresh corpus does not contain M1's pattern. The
defect's fresh-DEV cause is the paraphrase shapes, not the conjunction
shape. This is reported as a finding for the coordinator (§9.1); no
redesign was attempted in this branch.

### 7.5 Gold-NDA — in-memory e2e (probe-style runner)

Reproduces R2's v5 numbers byte-for-byte under v5 (10 candidates /
13 abstentions), then under v6: **10 candidates / 13 abstentions —
identical**. Candidates: CS-01 ×6 (2.1, 2.2, 2.3, 3.2, 4.1, 4.2) +
CS-03 ×4 (2.1, 2.2, 2.3, 4.2). Abstentions: CS-02 ×6, CS-03 ×2,
GL-02/03 ×1 each, IP ×3. Clause labels identical under v5 and v6
(2.1–2.3, 3.2, 4.1, 4.2 confidentiality; 3.1 delivery/high; 7.1
other/low). The live pipeline count expectation (11/15) is NOT changed
— the live page shows 10/13 under v6, coordinator/founder decision
owed (same as R2 §7.6). No live-browser run was done in this branch
(no live browser in this subagent); the version string now reads
`m2c-rules-6` in the e2e specs (§2.2).

### 7.6 Unit + lint

- Targeted unit set (`test_segmentation.py`, `test_segmentation_m2c.py`,
  `test_segmentation_m2c_r2.py`, `test_segmentation_m2c_r4.py`,
  `test_segmentation_m2c_r5.py`, `test_segmentation_m2c_r6.py`,
  `test_segmentation_m3c.py`, `test_segmentation_quality.py`,
  `test_x03_uncertainty.py`): **367 passed**.
- Integration pins (`test_m3c_regression.py`, `test_analysis_api.py`):
  **25 passed** (1 pre-existing Starlette deprecation warning about
  `httpx` + `starlette.testclient` — unrelated to this change).
- `ruff check` on all changed files: **all checks passed**. `ruff
  format --check`: clean (one file needed a reformat during the round —
  two over-split string literals joined). `mypy` on the three changed
  service files: **no issues**.
- The full backend suite and the frozen TEST gate are workstream E's
  job — not run here.

## 8. Deliberately NOT changed

See §2.4 (mechanisms 2–6 with measured evidence). In addition:

- **Generic taxonomy-order tie-break** — kept (doc 35 §8 reasoning
  stands). It is what produces the `definitions` score-0 default on
  the fresh-DEV paraphrase clauses (§7.4) — changing it is a new
  design decision, not part of this round.
- **"cover" as a keyword / "cover … against/for … loss" / "reimburse" /
  "defend" as indemnity verbs** — not added (doc 35 §8; no new
  attestation).
- **First-operative-sentence requirement for the subject test** — not
  added (position guards do the same job).
- **Boundary/splitting logic** — untouched; none occurred (§4).
- **X-03 alone as the fix** — not used (doc 35 §8).
- **The fresh-DEV paraphrase shapes** — no keyword, phrase, or credit
  was added for keep-to-itself / hand-over-to-no-outsider /
  safeguard-against-being-seen / give-back-and-keep-no-copies /
  private-business / protect-from-being-seen / circulate-nothing-beyond-staff
  / use-only-and-copy-nothing / not-publish. That would be a new
  mechanism; see §9.1.

## 9. Open risks and follow-ups (coordinator-owned unless noted)

### 9.1 M1 coverage gap on fresh DEV — COORDINATOR DECISION OWED (headline)

M1 recovers the R2 conjunction shape and nothing in the R3 DEV corpus.
The R3 designed defect (`confidentiality_survival` recall 0.111 on DEV)
is caused on fresh DEV by paraphrase shapes with no enforcement duty —
10 of the 24 clauses matching no keyword at all, and 6 more matching
only the `confidential` stem the gate then zeroes. Questions for the
coordinator (not decided here): (a) does fresh TEST contain the
conjunction shape — if so, v6 is the right fix and the gate judges it;
(b) if TEST is paraphrase-shaped like DEV, v6 will not move CS recall
and a new design round (paraphrase credit or a different mechanism) is
needed before the gate; (c) whether the zero-score `definitions`
default (§7.4) needs a design decision of its own (a clause matching
nothing currently labels `definitions` at `_classify_v2` level and
`other` through the pipeline — the label differs by layer, which is
worth one line in the next design doc either way).

### 9.2 R1 scoping — UNRESOLVED by fresh DEV (stands as designed)

Same-clause vs same-sentence conjunction scoping cannot be decided from
fresh DEV: zero conjunctions means neither scoping is attested.
Same-clause stands (no evidence against it — it over-credits nothing on
fresh DEV). The H13 cross-sentence different-object hole stands as a
measured, documented hole (test file §4: if same-sentence scoping is
ever adopted, `test_h13_cross_sentence_split_stays_other` must flip —
currently it asserts confidentiality under same-clause).

### 9.3 R2 — H2 measured FP stands

H2 (IP licence, full conjunction → confidentiality) is a measured
false positive against the taxonomy §4.1 ip reading, asserted as
measured. It does not occur in any DEV corpus measured (0 FPs on R2
DEV; the 3 R3 DEV FPs are `payment_terms`, not confidentiality).

### 9.4 D-1 ruling owed

Variant (b) for design condition 4 (§3.1) needs a coordinator ruling:
credit on conditions 1–3 with subject-test ordering, rather than a
blanket indemnity verb+object guard.

### 9.5 Version pins — SEPARATE commit 2 in this branch (test-only)

The version bump moves ACTIVE to v6; files pinning the literal
`"m2c-rules-5"` now fail (all are assertions on the version stamp, not
on behaviour). Commit 2 (test-only) updates: harness defaults (4
files), regression assertions (ACTIVE + resegmentation-under-v6),
version-constants tests (m2c_r2, m3c, m2c_r4, m2c_r5 — active-version
assertions only; frozen v1–v5 exercises untouched), analysis API pins,
live-UI version strings (risk-candidates, segment-action,
segmentation-quality). NOT changed: the '11 potential issues' /
'Candidates: 11' count expectations (gold-NDA live pipeline is 10/13
under v6 — coordinator/founder decision owed); `test_x03_dev_tradeoff`
(counts identical under v6 — the R3 DEV FP/FN counts are unchanged);
the diagnostic U10 gate in `segmentation_quality.py`
(coordinator-owned); `test_m3c_r3_eval.py` (workstream B's branch).

### 9.6 Diagnostic extension — coordinator-owned, do NOT edit in this branch

The U10 gate in `segmentation_quality.py` was extended to v6 in the
registration step (§2.2) exactly as the coordinator's `8352bec` did for
v5; the gate itself is coordinator-owned.

### 9.7 Environment notes (this round)

- Workstream B ran `tests/evaluation/test_m3c_r3_eval.py` on the shared
  test DB while this round's first targeted-unit run was executing (both
  started ~16:09 PKT); that run completed with only this round's own
  `NameError` (a missed `v5`→`v6` rename, fixed) as failure, and the
  targeted set was re-run serially afterwards for a clean result (367
  passed). Serial pytest only, per the shared-DB rule.
- The `backend/.venv` and root `.env` symlinks into the worktree (from
  the main checkout) are untracked and must never be added.
- The temporary R3 DEV probe file
  (`backend/tests/evaluation/test_m3c_r3_dev_probe.py`) was deleted
  before commit; its outputs live in
  `~/workspace/pactscope-r3-scratch/` (`r3-dev-gold.log`,
  `r3-dev-segmentation.log`, `r3-dev-e2e-v6.log`, `r3-dev-census.log`,
  `r3-dev-census.json`, `r3-gold-nda.log`, `r3-dev-results.json`).

## 10. Files changed

Commit 1 (implementation + tests + docs):

- `backend/app/services/segmentation.py` — v6 registration, v6 gate,
  conjunction credit, `_classify_v2`/`segment_document` dispatch,
  sole-credit rival + medium cap.
- `backend/app/services/risk_rules.py` — KNOWN tuple gains v6.
- `backend/app/services/segmentation_quality.py` — guard/flag tuples
  gain v6 (tuple re-wrapped for line length).
- `backend/tests/unit/test_segmentation_m2c_r6.py` — new, 85 tests.
- `docs/m3/40-m3c-r3-classifier-changes.md` — this file.
- `docs/m2/01-segmentation-design.md` — §5 (v5 frozen, v6 active) +
  new §19.

Commit 2 (test-only pins):

- `backend/tests/evaluation/test_m3c_eval.py`,
  `test_m3c_r1_eval.py`, `test_m3b_r2_eval.py`, `test_m3c_r2_eval.py` —
  harness defaults + docstrings.
- `backend/tests/integration/test_m3c_regression.py` — `V6` const,
  ACTIVE assertions, resegmentation test rename.
- `backend/tests/unit/test_segmentation_m3c.py`,
  `test_segmentation_m2c_r2.py`, `test_segmentation_m2c_r4.py`,
  `test_segmentation_m2c_r5.py` — version-constants pins.
- `backend/tests/integration/test_analysis_api.py` — classifier version
  pins (2).
- `web/e2e/risk-candidates.spec.ts`, `segment-action.spec.ts`,
  `segmentation-quality.spec.ts` — version strings (14).
