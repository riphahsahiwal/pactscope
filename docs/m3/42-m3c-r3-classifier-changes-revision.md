# M3-C-R3 workstream C2 — classifier `m2c-rules-7`: paraphrase-duty credit

## 1. Summary

Workstream C's `m2c-rules-6` (M1, prohibition-duty conjunction credit)
recovered the R2 DEV gap (CS recall 0.778 → 1.000) but left the fresh
m3c-r3 DEV gap untouched: under v6, only 4 of 24 gold confidentiality
clauses label `confidentiality` on R3 DEV, e2e CS recall 0.111 (2/18),
because the fresh corpus states its secrecy duties as paraphrases
("keep … to itself", "hand over … to no outsider", "safeguard …
against being seen") that contain no confidentiality keyword, no duty
phrasing the v5 regex recognises, and no prohibition-duty conjunction
(doc 40 §7.4, §9.1). Workstream A2 diagnosed the gap
(`docs/m3/41`) and recommended exactly one mechanism, M7 — bounded
paraphrase-duty credit — as a NEW version `m2c-rules-7`, preserving
v6 unchanged as the M1-only implementation (coordinator decision
2026-11-22 ~21:45 PKT, recorded in
`~/workspace/pactscope-verify/logs/r3-coordinator-decision-v7.md`:
the founder's R3 order named v6 when R3 was understood as a single
mechanism; silently amending v6 would make one version string mean two
different behaviours; the gate judges v7).

M7 as shipped recovers the classifier-level defect completely on R3
DEV (24/24 gold confidentiality clauses; CS recall 18/18 at
`_classify_v2` level) and leaves every older corpus byte-identical.
At the end-to-end level it recovers 12 of the 16 missing CS findings
(CS recall 0.111 → 0.778) and moves overall e2e from 178/3/24
(P 0.983 R 0.881 F1 0.930) to 190/4/12 (P 0.979 R 0.941 F1 0.960).
That is **short of A2's §3.3 prediction** (194/0/8, CS 1.000) — the
harness wins and the prediction is refuted at e2e level, for a traced
reason outside M7 (§7.3, §9.1): a pre-existing score-0 inheritance
mislabel (clause 13.2 `entire_agreement` inherits `survival` from its
section sibling 13.1, present identically under v5/v6/v7) meets
CS-01's last-survival-wins partner selection, so the four r02
annotations on the numbered contracts pair with the wrong survival
clause. M7 exposes the latent defect; it does not cause it, and fixing
it is out of this workstream's scope (it needs a segmentation or
rule change, not a classifier credit — see §9.1).

Two deviations from doc 41 §3.2 as specified, both measured on DEV
and both recorded here, never silently resolved (§3): **R1** — all M7
arms are scoped to the same SENTENCE, not the same clause (zero DEV
cost: no cross-sentence arm match on any of 1,128 DEV clauses);
**R2** — the arm-8 secondary arm (`not publish … anywhere`) is
DROPPED: it fires on the H5 IP hard negative while the primary arm
recovers both DEV not-publish clauses alone.

No keyword, threshold, label, taxonomy, risk-rule, migration, schema,
or RLS change. No TEST material was read or touched at any point
(DEV-only extract, DEV manifests filtered to `split == 'dev'`, A2
synthetic examples, and the freeze doc's published shape/support
counts only). The frozen TEST gate has not run.

## 2. The v7 changes as built

### 2.1 The paraphrase credit — mechanism M7 (cause #1 of the R3 gap)

One v7-only, deterministic mechanism (gated on
`patterns is _KEYWORD_PATTERNS_V7`; v1–v6 paths untouched and frozen):
after the v7 gate, M1's credit runs first, then M7's; the two are
disjoint by condition 2 (a clause M1 credited has a non-empty
confidentiality matched list, so M7 does not fire on it). A clause
stating its secrecy duty in one of the attested paraphrase idioms,
with no confidentiality keyword credit surviving the gate, gains
confidentiality +2 (body-phrase weight). The v7 gate is a copy of the
v6 gate with the **same** frozen `_SECRECY_DUTY_RE_V5` (not widened).
No object vocabulary in any pattern: the arms are anchored on verbs,
restrictions, and frames — never on the corpus's object nouns (price
lists, customer lists, sales plans, methods, pricing, supplier price
books, client order histories, new product drawings), which are the
corpus generator's voice, not a secrecy signal.

Single arms (evaluated per sentence — §3.1; windows from the doc 41
§1.3 attested gaps, max gap + ~10 chars margin):

- **Arm 1 — keep-to-itself** (window 80):
  `\bkeep\b[\s\S]{0,80}\bto\s+itself\b` (attested gaps 60, 68).
- **Arm 2 — hand-over-to-no-outsider** (window 60):
  `\bnot\s+hand\s+over\b[\s\S]{0,60}\bto\s+any\s+outsider\b`
  (attested gaps 43, 50).
- **Arm 3 — safeguard/protect-from-being-seen** (window 80):
  `\b(safeguard|protect)\b[\s\S]{0,80}\b(from|against)\s+being\s+seen\b`
  (attested gaps 55–69). Both prepositions are required: the protect
  shape uses "from", the safeguard shape uses "against".
- **Arm 5 — circulate-nothing-beyond-staff** (window 60):
  `\bnot\s+circulate\b[\s\S]{0,60}\bbeyond\s+its\s+own\s+staff\b`
  (attested gaps 47, 49).
- **Arm 7 — private-business** (window 80):
  `\btreat\b[\s\S]{0,80}\bas\s+the\s+private\s+business\b`
  (attested gaps 67, 71).
- **Arm 8 — not-publish, PRIMARY ONLY** (adjacent, no window):
  `\bnot\s+publish\s+or\s+post\b`. The secondary arm is dropped (§3.2).
- **Arm 9 — regard-as-confidential** (window 80):
  `\bregard\b[\s\S]{0,80}\bas\s+confidential\b` (attested gap 27).
  A credit pattern, not a duty-list widening: it fires only under the
  credit conditions below, so the frozen v5 duty regex stays untouched.

Conjunction arms (both halves must match in the same sentence — §3.1):

- **Arm 4 — use-only-and-copy-nothing** (window 120):
  `\buse\b[\s\S]{0,120}\bonly\s+for\b` AND `\bnot\s+copy\b`.
  Neither half alone is a confidentiality signal (M1a/M1b logic);
  the pair — a use restriction *plus* a copying prohibition on the
  same information — is.
- **Arm 6 — give-back-and-keep-no-copies** (no inter-half window):
  `\bgive\s+back\b` AND `\bnot\s+keep\s+any\s+copy\b`. The attested
  inter-half gaps are 102–114 chars, beyond any bounded window.

**Credit conditions (all must hold).**

1. Any M7 arm matches the clause text (same sentence — §3.1).
2. The confidentiality row's `matched` list is **empty after the
   gate** — the clause is token-less for confidentiality purposes.
   This bounds M7 to clauses the existing machinery scored nothing
   on, and prevents double-counting on stem-bearing clauses and
   stacking on M1-credited clauses.
3. **Data-protection guard:** the data_protection row's `matched`
   list is empty. Reads the already-computed scored row — no
   duplicated keyword list. Honest status, as in doc 41: on DEV this
   guard blocks **0** clauses (no M7 arm matches any DP clause); it
   is defence-in-depth, not load-bearing on current evidence. It is
   load-bearing against the hypothetical in doc 41 §5 R3 (a DP clause
   phrased with an M7 idiom *and* a DP keyword) — and it is blind to
   the hypothetical without one (the H3 measured FP, §9.2). The
   counterfactual probe (§7.2) confirms: with the guard disabled, no
   DEV clause flips.
4. **Indemnity: NO blanket indemnity-verb block on the credit
   (coordinator ruling D-1, variant (b), accepted and standing).**
   Credit on conditions 1–3; combined clauses are decided by the
   indemnity subject test's ordering (test 4 in
   `_subject_override`, which runs after this step), exactly as for
   M1 (doc 40 §3.1). M7 patterns are not in `_SECRECY_DUTY_RE_V5`,
   so a paraphrase-first combined clause does *not* block the
   indemnity test — the clause goes indemnity, the safe direction.
   A duty-first combined clause (a v5 duty match preceding the
   indemnify verb) is still blocked and stays confidentiality, as in
   v5. The H15/H16 tests pin the paraphrase-first behaviour
   (indemnity, rival confidentiality, medium).

**Scoring.** Award **+2** to the confidentiality row (body-phrase
weight). +2, not +1: the side-effect points (`publish` → ip 1,
`pay` → payment 1) mean +1 would tie 1–1 and win only by taxonomy
order — the v3 pathology (doc 38 §2.1). Record the credit in
`matched` as `paraphrase-duty-credit:<arm>` so the decision stays
explainable in the scored rows and firings can be counted per arm.

**Confidence treatment.** When the label rests **solely** on
paraphrase credit (condition 2 held — no keyword evidence), cap
confidence at **medium** and record the runner-up as the rival.
Reuses the v6 return path: `(label, winner_score, rival, True)` —
the `True` (sole-credit flag) drives the medium cap in
`segment_document`. The cap costs nothing downstream on DEV: the
recovered rivals are `None`, `ip`, `payment` — none is in
`_X03_CONTESTED_RIVALS` — so CS-01/02/03 see the clauses normally,
and X-03 trips on recovered clauses are 0 (§7.3).

**Plumbing.** A second credit function
`_apply_v7_paraphrase_credit(scored, text) -> str | None`
(returning the firing arm name, for the marker), called after
`_apply_v6_prohibition_credit` inside the v7 branch of
`_classify_v2`, with the sole-credit branch extended to fire when
*either* credit fired and the label is confidentiality. Sentence
splitting uses `_SENTENCE_SPLIT_RE_V7 = re.compile(r"(?<=[.!?])\s+")`.

### 2.2 Registration (all three places together — §15.1a)

1. `backend/app/services/segmentation.py`:
   `ACTIVE_CLASSIFIER_VERSION = "m2c-rules-7"`,
   `CLASSIFIER_VERSION_V6 = "m2c-rules-6"` (now frozen),
   `KNOWN_CLASSIFIER_VERSIONS = ("m2a-rules-2", "m2c-rules-1",
   "m2c-rules-2", "m2c-rules-3", "m2c-rules-4", "m2c-rules-5",
   "m2c-rules-6", "m2c-rules-7")`.
   `_KEYWORD_RULES_V7` IS the `_KEYWORD_RULES_V6` object, and
   `_KEYWORD_PATTERNS_V7` is a fresh compilation of the same rules
   (a DISTINCT patterns object so the identity gates select v7);
   keyword arithmetic is identical under v6 and v7. New
   `_apply_v7_confidentiality_gate` — a separate function
   duplicating the v6 gate logic with the same frozen
   `_SECRECY_DUTY_RE_V5` (the v6 gate is frozen; a shared helper
   would have changed the v6 call site). New
   `_apply_v7_paraphrase_credit(scored, text)` — fires only on
   conditions 1–3 (+ DP guard); appends the marker
   `paraphrase-duty-credit:<arm>` to the confidentiality row's
   `matched` list. `_classify_v2` dispatches `if V7 → v7 gate, then
   M1 credit, then M7 credit elif V6 → v6 gate, then M1 credit elif
   V5 → v5 gate elif V4 → v4 gate`; the subject-override dispatch
   runs the indemnity test for V4/V5/V6/V7 with
   `duty_re=_SECRECY_DUTY_RE_V5` for V5/V6/V7. The segmenter's flags
   gain `new_rules_v7` (v7 only); `new_rules` now covers
   v1+v2+v3+v4+v5+v6+v7, `new_rules_v2` v2+v3+v4+v5+v6+v7,
   `new_rules_v3` v3+v4+v5+v6+v7; `new_rules_v5` is v5 only,
   `new_rules_v6` is v6 only.
2. `backend/app/services/risk_rules.py`:
   `KNOWN_CLASSIFIER_VERSIONS` gains `"m2c-rules-7"` (only line
   changed — registration, not a rule change; workstream E owns all
   other `risk_rules.py` changes). `segmentation_quality.py`:
   `SAME_LABEL_GUARD_VERSIONS` and `FLAG_VERSIONS` gain
   `"m2c-rules-7"`.
3. This document: §5 + `docs/m3/42` (this file); `docs/m2/01` §20.

### 2.3 What mechanism M7 does NOT change

- `_score_types` keyword lists, the subject tests, the score-0
  inheritance branch, the heading logic, or any risk rule. M7 does
  not touch `_SECRECY_DUTY_RE_V5`, the taxonomy, the severity
  rubric, the evidence verifier, or `m3b-rules-3`.
- M1 is intact alongside M7: `_apply_v6_prohibition_credit` is
  unchanged and runs first in the v7 branch. On R3 DEV it fires 0
  times (the fresh corpus contains no prohibition-duty conjunction);
  on R2 DEV its behaviour is unchanged (CS 1.000, §7.4).
- No migration. No corpus clause text hardcoded anywhere. No new
  keyword of any kind.

### 2.4 Deliberately NOT shipped (measured, not assumed)

- **The broad fallback** (R2 mechanism 2 / M3, doc 41 §2.7) — stays
  rejected (gated on the `confidential` stem, measured regression:
  5 genuine DEV CS-01 findings lost + 1 mislabel, R2
  nda-01-c21 notices→confidentiality).
- **M7a** (generic restriction-duty family), **M7b** (duty-list
  widening), **M7c** (per-idiom phrase keywords, M5-style),
  **M1a / M1b** (either conjunction half alone), **M5** (bare
  keyword phrase), **M2** (duration demotion), **M4** (1–0 floor),
  **M6** (heading/cross-reference) — none shipped; see doc 41 §2
  for the per-mechanism evidence.
- **The arm-8 secondary arm** — dropped after measurement (§3.2).
- **No heading rule** — the D-2 pipeline flips (§9.5) are measured
  and documented, not fixed; fixing needs M6, out of scope.

## 3. Deviations from doc 41 §3.2 as specified — R1 and R2 (measured)

Doc 41 §3.2 specified same-clause scoping for the arms and two
arm-8 arms with a flag to drop the secondary if it fired on the IP
hard negative. Both open risks were resolved by measurement on DEV,
not by rewording (§7.2).

### 3.1 R1 — same-SENTENCE scoping (deviation 1)

**As specified:** each arm evaluated within one clause's text.
**As shipped:** each arm evaluated within one SENTENCE of the clause
(the sentence split `(?<=[.!?])\s+`); the conjunction arms require
both halves in the same sentence.

**Evidence.** Probe over all four DEV splits (R3 289 + R2 289 + R1
283 + m3c 267 = 1,128 clauses): R3 DEV gold-confidentiality clauses
with ≥1 arm = **22/24 at BOTH clause-level and sentence-level**
(the other 2 are keep-secret, already correct via the `secret`
keyword). Arm counts are identical clause vs sentence on every
split. **Zero clause-level-only (cross-sentence) arm matches on all
1,128 DEV clauses** — so sentence scoping costs zero DEV recall.
Sentence counts per DEV clause: 1 sentence 530, 2 sentences 402,
3 sentences 152, 4 sentences 44.

**Why the narrower scoping is correct.** The H13/H14 synthetic
splits (doc 41 §4.2) are the discriminating cases: clause-level
scoping fires on them (`arm6-give-back` on H13, `arm4-use-only-copy`
on H14 — a delivery clause whose second sentence happens to carry
the other half), sentence-level does NOT fire. H13/H14 are
hard negatives by design: a secrecy idiom in one sentence must not
rescue an unrelated obligation in the next sentence of the same
clause. Same-clause scoping carries the same cross-sentence hole
doc 40 §3.1 recorded for M1 (R1); sentence scoping closes it for
M7 at zero measured DEV cost. The unit tests pin it directly
(sentence-scoping test; H13/H14 assert `definitions`/`delivery`
with no credit).

### 3.2 R2 — arm-8 secondary arm dropped (deviation 2)

**As specified:** primary `not publish or post` (adjacent) plus
secondary `not publish … anywhere` (window 60), with the flag to
drop the secondary if it fires on the IP hard negative.
**As shipped:** primary arm only. **No `anywhere` pattern exists
anywhere in the implementation** (pinned by a unit test that asserts
the secondary pattern string is absent from the arm tuples).

**Evidence.** Both DEV not-publish clauses
(`m3c-r3-distribution-01-c49`, `m3c-r3-supply-01-c48`) match
primary=True AND secondary=True — the secondary buys zero DEV
recall. The H5 IP hard negative ("shall not publish the licensed
software anywhere" shape) matches secondary=True, primary=False —
the secondary fires on exactly the IP licence drafting doc 41 §3.2
flagged. Dropping it costs zero DEV recall and removes a known FP
channel. Recorded here with the test result, as doc 41 required,
not silently resolved.

### 3.3 D-1 and D-2 carried from doc 40 (unchanged rulings)

- **D-1** (doc 40 §3.1): variant (b) stands — credit on conditions
  1–3, subject-test ordering decides combined clauses. No change.
- **D-2** (doc 40 §3.2): the design simulated `_classify_v2` only,
  so its P-case expectations hold only there; through
  `segment_document` a side-effect keyword in sentence 1 scores
  twice (heading + body) and wins the tie. Measured pipeline flips
  under v7: P6 → delivery/medium/rival confidentiality, P10 →
  ip/medium/rival confidentiality, P13 → delivery/medium/rival
  confidentiality (§9.5). Fixing needs M6, out of scope.

## 4. Boundary no-change proof

v1–v6 behaviour is unchanged: v4/v5/v6 regexes and credit logic are
frozen verbatim; v7 is a separate versioned path selected only by the
`patterns is _KEYWORD_PATTERNS_V7` identity gate.

- The v6 gate, the v6 credit function, and `_KEYWORD_RULES_V6` are
  untouched (verified by diff: `segmentation.py` changes are
  additive — new v7 constants, new v7 gate, new v7 credit function,
  extended dispatch; no v6 line altered except the shared
  sole-credit-branch comment and the subject-test header lines,
  which now name v7 alongside v4/v5/v6).
- Frozen-version reproduction tests in the new file (§7.1): v7
  agrees with v6 exactly on stem-bearing clauses (M1-P1 identical
  v7==v6: confidentiality 2 / rival `term` / overridden True); v4/v2
  patterns reproduce their labels
  (`treat_55` term under v4, confidentiality-by-tie-break under v2;
  `hold_short` confidentiality under v2).
- Older corpora: every DEV harness test passes under v7 with its
  v6-recorded expectations (§7.4) — byte-identical numbers, which is
  the strongest available proof that v1–v6 behaviour is unchanged
  (the harness asserts the recorded numbers, not just "no crash").

## 5. Rival-generation change

None. The sole-credit path is reused from v6: the rival is the best
runner-up when it scored ≥1, else None; the medium cap applies when
the label rests solely on credit. Measured rival distribution on the
20 recovered R3 DEV clauses: None ×16, `ip` ×2 (the two not-publish
clauses), `payment` ×2 (the two use-only clauses). No recovered rival
is in `_X03_CONTESTED_RIVALS`, so X-03 trips on recovered clauses
are 0 and CS-01/02/03 see the clauses normally.

## 6. Version registry record

- `segmentation.py`: `ACTIVE_CLASSIFIER_VERSION = "m2c-rules-7"`;
  `CLASSIFIER_VERSION_V6 = "m2c-rules-6"` (frozen);
  `KNOWN_CLASSIFIER_VERSIONS` is now the 8-tuple
  (m2a-rules-2, m2c-rules-1, m2c-rules-2, m2c-rules-3,
  m2c-rules-4, m2c-rules-5, m2c-rules-6, m2c-rules-7).
- `risk_rules.py`: `KNOWN_CLASSIFIER_VERSIONS` gains
  `"m2c-rules-7"`.
- `segmentation_quality.py`: `SAME_LABEL_GUARD_VERSIONS` and
  `FLAG_VERSIONS` gain `"m2c-rules-7"` (U10 proven identical v6 vs
  v7 per §7.3 — exact spans unchanged, so the diagnostic's
  boundary reasoning is unaffected; the only label changes v6→v7 on
  any DEV corpus are the 20 recovered R3 clauses).
- `docs/m2/01` §5 (v6 → past tense, v7 line added) + new §20.
- `docs/m3/39` gate command + "Versions frozen" line amended
  v6→v7 with a dated amendment note (thresholds, labels, corpus
  untouched; gate has not run).
- Gate test `backend/tests/evaluation/test_m3c_r3_eval.py` (copied
  from `origin/work/m3c-r3-b` via `git show`, branch never checked
  out): default classifier version `m2c-rules-5` → `m2c-rules-7`
  plus docstring/comment mentions naming v7 as the judged version;
  thresholds, labels, and all other logic untouched.

## 7. Verification (DEV only)

All DEV diagnostics use the DEV-only extract
(`m3c-r3-eval-1` DEV split, 6 contracts `*-01`, 289 clauses, 202 risk
annotations, 167 hard negatives; DEV-only manifest dataset hash
`60da0118e6f61fa6a4175fa23885292681061e5386954b125bc62e9a69162462`
recomputed and matched). Diagnostics run with a temporary probe
reusing the m3c-r2 harness machinery (`_evaluate_gold_split`,
`_evaluate_segmentation_split`, `_evaluate_e2e_split` with the
manifest path, fixture dir, targeted family {franchise-01, saas-01},
and eval namespace re-pointed; the probe file itself was deleted
before commit — it is not a deliverable). No TEST evaluation of any
kind was run (the frozen gate is workstream E's job, once, after
implementation freeze).

### 7.1 Red-green evidence (new unit tests)

New file `backend/tests/unit/test_segmentation_m2c_r7.py` — **127
tests**, invented parties (Aldermore Trading Ltd / Briarfield Stores
Ltd / Calder & Wren Ltd; H19 keeps the Caldwell Engineering Ltd
text from the v6 file). Structure mirrors the v6 file: §1 version
registration; §2 positives P1–P13 with v6 red-phase counterparts;
§3 arm families + window bounds (arm1 window 80 fires / 81 does
not; arm4 window 120 fires / 121 does not; filler arithmetic: gap =
`" the Buyer's "` (13) + filler + `" "` (1), so arm1 filler 66/67,
arm4 filler 106/107); §4 hard negatives H1–H20 + mechanism-2
regression pins + 2 mixed-obligation positives; §5 direct
credit-guard tests (incl. DP-guard counterfactuals for H2/H1/H3,
M1-no-stacking, no-secondary-arm pin, sentence-scoping direct,
D-1 indemnity-verb-present, subject-override v5-regex under v7);
§6 D-2 pipeline tests (P6b control + P6/P10/P13 measured flips +
P1 clean); §7 boundary identity v6 vs v7; §8 frozen-version
reproduction.

- **Green phase: 127 passed** under v7 (run multiple times, last:
  `127 passed in 2.76s`, then `127 passed in 2.07s`).
- **Red phase: 104 failed / 23 passed** under v6 code, in a scratch
  worktree at base `55372ac` (test file copied in; worktree removed
  after). The 23 passes are exactly the expected v6-behaviour /
  frozen assertions: `test_unknown_version_still_rejected`, the 13
  `*_under_v6` P-case counterparts, the H3/H6/H13/H15/H16/H18
  `*_under_v6` counterparts, and 3 frozen-pattern tests
  (`test_treat_55_under_v4_patterns_is_term`,
  `test_treat_55_under_v2_patterns_is_confidentiality_by_tie_break`,
  `test_hold_short_under_v2_patterns_is_confidentiality`). Full list
  in scratch `c2-red-passes.txt` (not committed).

Test fixes made during the green phase (all already applied):
parametrize `test_paraphrase_family_positives` with the expected
rival (the arm-8 case has rival `ip`); H1/H2 pipeline confidence
medium with rivals `non_solicitation`/`notices` (D-2 heading
double-count, measured); H14 `_overridden` NameError fix;
mixed-termination test rival None ("bring … to an end" matches no
termination keyword);
`test_treat_as_confidential_is_keyword_not_credit` split out of the
negatives parametrize list.

### 7.2 R1/R2 probe evidence (DEV)

- **R1** (§3.1): 1,128 DEV clauses, zero cross-sentence arm matches;
  H13/H14 fire at clause level, do not fire at sentence level.
- **R2** (§3.2): both DEV not-publish clauses match primary AND
  secondary; H5 IP text matches secondary only. Secondary dropped.
- **Expectations probe** (all A2 §4 P/H texts through
  `_classify_v2` and `segment_document`): gaps P1 70, P2 90 (beyond
  the 80 window — P2 does NOT credit; labels `delivery` 1 via
  "delivery schedules"), P3 55, P4 37, P6 72, P7 32, P9 54, P11 27.
  `_classify_v2` under v7 (all score 2, overridden True unless
  noted): P1/P3/P4/P5/P7/P8/P9 confidentiality rival None;
  P6 confidentiality rival `payment`; P10 confidentiality rival
  `ip`; P11/P12 confidentiality rival None; P13 confidentiality
  rival `delivery`. Hard negatives under v7: H1/H2
  `data_protection` 2; **H3 confidentiality 2 (measured FP, §9.2)**;
  H4/H5/H7 `ip` 1; **H6 confidentiality 2 (measured FP, §9.2)**;
  H8 `assignment` 3; H9 `delivery` 1; H10 `definitions` 0;
  **H11 `termination` 1** (not `ip` — "on termination" matches the
  `terminat` keyword; M7 pin of no credit holds); H12 `definitions`
  3; H13 `definitions` 0; H14 `delivery` 1; H15/H16 `indemnity` 2
  rival `confidentiality` True (exactly as designed); H17
  `indemnity` 3; **H18 confidentiality 2 (measured FP, §9.2)**;
  H19 `liability_cap` 1 rival `confidentiality` overridden False;
  **H20 `renewal` 1** (not `other` — "does not extend" matches the
  `extend` keyword; M7 pin of no credit holds).
- **DP-guard counterfactual** (DEV census): with the DP row emptied
  on every R3 DEV clause, the credit outcome changes on **0**
  clauses — the guard is defence-in-depth on current evidence, as
  designed.

### 7.3 Fresh m3c-r3 DEV under v7 — HEADLINE (A2's e2e prediction refuted)

| level | v6 measured (doc 40 §7.4) | A2 predicted (doc 41 §3.3) | **v7 measured** |
|---|---|---|---|
| R3 DEV segmentation conf-gold | 4/24 correct | **24/24** | **24/24 ✓** |
| R3 DEV e2e CS recall | 0.111 (2/18) | **1.000 (18/18)** | **0.778 (14/18) ✗** |
| R3 DEV e2e overall | 178/3/24, P 0.983 R 0.881 F1 0.930, FDP 0.017 | **194/0/8, P 1.000 R 0.960 F1 0.980** | **190/4/12, P 0.979 R 0.941 F1 0.960, FDP 0.021 ✗** |
| R3 DEV e2e indemnity | 1.000 (24/0/0) | 1.000 | **1.000 (24/0/0) ✓** |
| Gold | 202/0/0, 1.000 | 202/0/0 | **202/0/0 ✓** |
| Segmentation exact F1 | 0.975 (278/281/289) | unchanged | **0.975 (278/281/289) ✓** |
| Segmentation targeted F1 | 0.924 (85/88/96) | unchanged | **0.924 (85/88/96) ✓** |
| Segmentation classification accuracy | 0.878 (244/278) | — | **0.950 (264/278)** |
| Segmentation macro F1 | 0.844 | — | **0.890** |
| Segmentation abstentions / completeness | 23 / 0.844 | — | **8 / 0.913** |
| X-03 trips on recovered clauses | — | 0 | **0 ✓** |
| Gold NDA | 10/13 | 10/13 unchanged | **10/13 ✓** (§7.5) |
| M1 behaviour (R2 DEV CS) | 1.000 (18/18) | unchanged | **unchanged ✓** (§7.4) |

**Census** (all 289 gold clauses through `_classify_v2`, v6 vs v7):
conf-gold 4 → 24/24; **20 label changes, all gold-confidentiality
→ confidentiality** (16 from `definitions`, 2 from `ip`, 2 from
`payment`); M1 fires **0**; per-arm firings: arm3
safeguard/protect-from-being-seen 4, arm6 give-back-and-keep-no-copies
2, arm7 private-business 2, arm8-primary not-publish 2, arm4
use-only-and-copy-nothing 2, arm5 circulate-nothing-beyond-staff 2,
arm9 regard-as-confidential 2, arm1 keep-to-itself 2, arm2
hand-over-to-no-outsider 2 (= 20). X-03 trips on recovered clauses
**0**. DP-guard-disabled flips **0**.

**Segmentation confusion under v7** (matched 278): confidentiality
24/24 (v6: 4 correct, 15 `other`, 3 `payment`, 2 `ip`); every other
class 1.000 except `entire_agreement` 0/6 (4→survival, 2→other —
**identical under v6 and v7**), `survival` P 0.6 (6 correct + the 4
entire_agreement mislabels), `payment` R 0.871 (27/31, 4→other),
`other` P 0.25 R 0.333, `non_solicitation` P 0.556 (5 correct + 4
`other`→non_solicitation). Exact spans are unchanged (278/281/289
under both versions) — M7 changes labels only, never boundaries.

**Why the e2e prediction is wrong — traced, not asserted.** A2's
§3.3 e2e row carried an explicit assumption: "rules fire as on
gold; the survival partners label survival; no inheritance
knock-on". The assumption fails on the four numbered contracts
(nda-01, service-01, supply-01, distribution-01):

1. Clause 13.2 (`entire_agreement`: "This Agreement is the whole
   agreement between the parties…") scores **0 on every type**
   ("whole agreement" matches no `entire_agreement` keyword) and
   inherits `survival` from its section sibling 13.1 (same
   top-level 13) via the score-0 inheritance branch. It labels
   `survival` medium under **v5, v6, and v7 identically** — a
   pre-existing mislabel, not an M7 effect. (In the unnumbered
   saas-01/franchise-01 layout the same clause labels `other` low —
   no clause numbers, so no sibling inheritance — and exactly one
   survival-labelled clause exists.)
2. `_rule_confidentiality_survival_01` (CS-01, `risk_rules.py`)
   iterates all survival-labelled clauses and keeps the **last**
   non-excluded one as its evidence partner (`checked`); it
   abstains only if one cross-refers to the confidentiality clause.
   With 13.1 AND 13.2 both survival-labelled, it pairs c03 with
   **13.2** instead of the gold partner 13.1.
3. Result per numbered contract: one FP (CS-01 on (c03, c42),
   attribution upstream-error — c42's label is wrong) and one FN
   (gold r02 (c03, c41) missed, attribution rule-error — the
   segmented labels for (c03, c41) match gold, so the miss is the
   rule's partner choice). Under v6 this was latent: c03 was not
   confidentiality, so CS-01 never fired on it at all.

**E2E accounting, v6 → v7.** CS TPs 2 → 14 (+12: r01 +4 (2→6),
r02 +2 (0→2, saas + franchise only), r03 +6 (0→6)); CS FPs 0 → 4
(the four wrong-pair emissions); the 3 v6 payment FPs vanish as
predicted. FNs 24 → 12: the 12 recovered are CS (r01 4, r02 2,
r03 6); the 12 remaining are 4 r02 rule-error FNs (above) + 8
pre-existing upstream FNs (saas-01-c15 payment, franchise-01-c15
payment, franchise-01-c22/c23/c24 ip, franchise-01 r23 ip,
franchise-01-c26/c27/c28 governing_law — the franchise boundary
misses). Attribution: fp_upstream 4, fp_rule 0, fn_upstream 8,
fn_rule 4. Severity agreements 190/190. Raw candidates 224,
distinct emitted keys 194, abstentions 410, rejected at gate 0/224.
Per-contract e2e recall v6 → v7: nda 0.912 → **0.971**, service
0.941 → **0.971**, supply 0.912 → **0.971**, saas 0.882 → **0.971**,
franchise 0.719 → **0.781**, distribution 0.912 → **0.971**.

**Consequence.** A2's classifier-level predictions all confirm
(24/24, 18/18 at `_classify_v2`, 0 X-03 trips, gold NDA unchanged,
older corpora identical). The e2e-level CS prediction does not:
e2e CS recall is 0.778, not 1.000, and overall e2e is 190/4/12,
not 194/0/8. The shortfall is **not** an M7 defect — M7 recovers
every clause it was designed to recover — it is the interaction of
a pre-existing upstream mislabel with CS-01's partner selection.
Whether that interaction is acceptable for the gate, and which
follow-up (if any) it needs, is a coordinator decision (§9.1).
Nothing in this branch adjusts code to match the prediction: the
harness wins, and this section records the measured numbers.

### 7.4 Older corpora under v7 — no change

Existing harness level tests run with the classifier env override
to v7 (`PACTSCOPE_M3C_R2_CLASSIFIER_VERSION`,
`PACTSCOPE_M3C_R1_CLASSIFIER_VERSION`,
`PACTSCOPE_M3C_CLASSIFIER_VERSION`,
`PACTSCOPE_M3B_R2_CLASSIFIER_VERSION` = `m2c-rules-7`), gold /
segmentation / e2e DEV each — **all pass with their v6-recorded
expectations**, i.e. byte-identical numbers:

- m3c-r2 DEV: gold 202/0/0, segmentation, e2e **187/0/15**
  (CS 1.000 — M1 behaviour unchanged).
- m3c-r1 DEV: gold, segmentation, e2e **196/1/6**.
- m3c DEV: gold, segmentation, e2e **182/1/12**.
- m3b-r2 DEV (extra check, also covers the X-03 corpus): gold,
  e2e **141/10/9**.

Zero M7 firings on any older DEV clause (the census arm counts on
R2/R1/m3c DEV are all zero, §7.2 probe). `test_x03_uncertainty.py`
numbers are unchanged (verified in the targeted run, §7.6).

### 7.5 Gold-NDA — in-memory e2e (probe-style runner)

Reproduces the v6 numbers under v6 (10 candidates / 13
abstentions), then under v7: **10 candidates / 13 abstentions —
identical**, with identical clause labels (2.1–2.3, 3.2, 4.1, 4.2
confidentiality; 3.1 delivery/high; 7.1 other/low). Candidates:
CS-01 ×6 + CS-03 ×4. Abstentions: CS-02 ×6, CS-03 ×2, GL-02/03
×1 each, IP ×3. A2's regex-only probe found no M7 arm fires on
the raw NDA text, and the in-memory run confirms it: no clause
changes label under v7. The live pipeline count expectation (11/15)
is NOT changed — the live page shows 10/13 under v7, coordinator /
founder decision owed (same as R2 §7.6, doc 40 §7.5). No
live-browser run was done in this branch (no live browser in this
subagent); the version string now reads `m2c-rules-7` in the e2e
specs (commit 2).

### 7.6 Unit + lint

- Targeted unit set (`test_segmentation.py`,
  `test_segmentation_m2c.py`, `test_segmentation_m2c_r2.py`,
  `test_segmentation_m2c_r4.py`, `test_segmentation_m2c_r5.py`,
  `test_segmentation_m2c_r6.py`, `test_segmentation_m2c_r7.py`,
  `test_segmentation_m3c.py`, `test_segmentation_quality.py`,
  `test_x03_uncertainty.py`): **494 passed in 9.20s** (v6 precedent
  367 on 9 files; 367 + 127 new r7 tests = 494 exactly).
  `test_x03_dev_tradeoff` separately: **3 passed** (m3c-eval,
  m3b-r2-eval, m3b-r1-eval — counts identical under v7, no change).
- Integration pins (`test_m3c_regression.py`,
  `test_analysis_api.py`): **25 passed in 53.30s** (matches the v6
  precedent).
- `ruff check` on all 15 changed Python files: **all checks
  passed** (one E501 long comment in `segmentation.py` fixed by
  rewrapping; `ruff format` reformatted `segmentation.py` only —
  docstring rewrap, no semantic change). `ruff format --check`:
  **15 files already formatted**. The copied gate test
  `test_m3c_r3_eval.py` is excluded from that clean bill: `ruff
  check` flags 2 pre-existing findings in it (F841 unused `by_id`,
  B007 unused loop variable `contract_id`), both verified present
  in the origin copy from `origin/work/m3c-r3-b` — not introduced
  by C2 and not fixed, per the version-strings-only scope of the
  gate-test amendment.
- `mypy` on the three changed service files
  (`segmentation.py`, `risk_rules.py`, `segmentation_quality.py`):
  **Success: no issues found in 3 source files**.

## 8. Deliberately NOT changed

- `m3b-rules-3`, the taxonomy, the severity rubric, the evidence
  verifier, the X-03 mechanism, the score-0 inheritance branch, the
  heading logic, the subject tests. No migration. No corpus clause
  text hardcoded. No keyword added, removed, or re-weighted
  (`_KEYWORD_RULES_V7` IS `_KEYWORD_RULES_V6`).
- The rejected broad fallback (R2 mechanism 2 / M3) is NOT
  reintroduced in any form.
- The gate test's thresholds, labels, and logic are untouched
  (version strings only, §6); `docs/m3/39`'s thresholds (§1),
  labels, and corpus are untouched (version references only, §6).
- The live gold-NDA count expectation (11/15) is NOT changed.
- `test_m3c_r2_eval.py`'s v4 generator-recorded version fact and
  `test_m3c_r1_eval.py`'s v2 fact are NOT changed (historical pins,
  commit 2).

## 9. Open risks and follow-ups (coordinator-owned unless noted)

### 9.1 HEADLINE: e2e CS recall 0.778 — r02 wrong-pairing (pre-existing 13.2 inheritance + CS-01 last-survival-wins)

M7 recovers the classifier-level defect fully, but end-to-end CS
recall on R3 DEV is 14/18, not 18/18, and overall e2e is 190/4/12,
not the predicted 194/0/8 (§7.3). The cause is traced: clause 13.2
(`entire_agreement`, "the whole agreement…") scores 0 and inherits
`survival` from section sibling 13.1 under the numbered layout
(present identically under v5/v6/v7), and CS-01 takes the last
survival-labelled clause as its evidence partner. Two candidate
follow-ups, both OUT of this workstream's scope and NOT attempted
here:

- (a) Score-0 inheritance resemantics: a zero-score clause in a
  section whose sibling labels it `survival` arguably should not
  inherit a label it does not evidence — but any change to the
  inheritance branch affects every version and every corpus, and
  the "whole agreement" text arguably should match an
  `entire_agreement` keyword instead (a keyword change, also out
  of scope for a classifier-only round).
- (b) CS-01 partner selection: take the FIRST survival clause, or
  the survival clause whose text cross-refers to / is nearest the
  confidentiality clause, instead of the last — but that is a
  `m3b-rules-3` change, and the rule set is frozen for this round.

Either fix would need its own design, its own DEV evidence, and
founder/coordinator authorisation. **Coordinator decision owed:**
whether e2e CS 0.778 on DEV (with classifier-level CS 1.000) is
acceptable for the gate, and which follow-up (if any) is authorised.
Do NOT silently adjust M7 to chase the e2e number — the credit is
correct on every clause it touches.

### 9.2 Measured FPs in the unit tests — H3, H6, H18 (residuals, documented as measured)

- **H3 (R3 residual):** a data-protection clause phrased with an M7
  idiom and NO data-protection keyword evades the DP guard (the
  guard reads the DP row's matched list; nothing matched) and labels
  `confidentiality` 2. This is the doc 41 §5 R3 hypothetical made
  concrete: the guard is blind to a DP clause without a DP keyword.
  A fix would need DP-keyword coverage or a DP-arm, both out of
  scope; the H3 test pins the behaviour as measured, not as desired.
- **H6 (R2):** an IP clause with use-only + copy-nothing ("shall
  use that toolkit only as directed … shall not copy") matches
  arm 4 and labels `confidentiality` 2. The conjunction's second
  half (`not copy`) is an IP-licence sentence on its own; the pair
  is the signal, and this IP clause happens to carry both halves.
  Pinned as measured.
- **H18:** "The Tenant shall not use the premises for any trade or
  business, and shall keep the premises to itself." Arm 1's
  "keep … to itself" fires on premises, not information, and labels
  `confidentiality` 2 — a measured FP against the expected `other`.
  The arm carries no information-object anchor, per the design rule
  against object vocabulary (doc 41 §3.2); adding one would be a
  design change for the coordinator, not a quiet edit. Pinned as
  measured.

### 9.3 P2 window bound — genuine paraphrases beyond 80 chars are missed

P2 (keep→to itself, gap 90) does NOT credit — the attested gaps
were 60 and 68, the window is 80, and 90 is beyond it. The window
is a deliberate bound (doc 41 §1.3: max gap + ~10 margin), not a
bug, but it means a genuine paraphrase with a long object noun
phrase evades the arm. Widening the window would need its own
attestation (longer gaps measured on fresh DEV, plus the FP cost
on the H-cases). Left as designed.

### 9.4 H11 / H20 — design label-expectation corrections (code correct, doc 41 §4 wrong)

- **H11** labels `termination` 1, not `ip`: "on termination"
  matches the `terminat` keyword. M7 correctly adds no credit;
  the design doc's expected label was wrong.
- **H20** labels `renewal` 1, not `other`: "does not extend"
  matches the `extend` keyword. M7 correctly adds no credit; the
  design doc's expected label was wrong.
Both are recorded as measured, with the M7 pin (no credit) holding.

### 9.5 D-2 pipeline flips — P6 / P10 / P13 (measured, not fixed)

Through `segment_document` (not `_classify_v2`), P6 flips to
delivery/medium/rival confidentiality, P10 to ip/medium/rival
confidentiality, P13 to delivery/medium/rival confidentiality: a
side-effect keyword in sentence 1 scores twice (heading + body)
and wins the tie (doc 40 §3.2). The P6b control (same shape with
"wholesale tariffs" instead of "delivery schedules") labels
confidentiality/medium/rival payment — proving the flip is
heading-driven, not M7-driven. P1 is clean through the pipeline.
Fixing needs M6 (heading/cross-reference), out of scope.

### 9.6 Version pins — commit 2 in this branch (test-only)

The version bump is registered in the three §15.1a places, but
other files assert the literal string `"m2c-rules-6"`. All are
updated in commit 2 of branch `work/m3c-r3-c2` (test-only, listed
explicitly in §10); each fails only on the version stamp, never on
spans/labels. Historical pins are preserved where tests deliberately
exercise older versions (§8).

### 9.7 Environment notes (this round)

- Worktree `~/workspace/pactscope-r3-worktrees/wt-c2`, branch
  `work/m3c-r3-c2`, base exactly `55372ac`. Symlinks `.env` →
  main checkout's `.env`, `backend/.venv` → main checkout's venv
  (untracked, never committed).
- Scratch only under `~/workspace/pactscope-r3-scratch/` (never
  /tmp). All pytest runs serial; no concurrent runs with other
  workstreams. The frozen TEST gate was never run.
- DB cluster on port 5433 (test DB `pactscope_test`); the e2e
  harness tests TRUNCATE and re-seed it via the `eval_seed`
  fixture, as in workstream C.

## 10. Files changed

Commit 1 (implementation + tests + docs):

- `backend/app/services/segmentation.py` — v7 registration
  (ACTIVE, frozen V6 constant, 8-tuple), `_KEYWORD_PATTERNS_V7`,
  `_apply_v7_confidentiality_gate`, M7 arm tuples
  (`_PARAPHRASE_SINGLE_ARMS_V7`, `_PARAPHRASE_CONJUNCTION_ARMS_V7`),
  `_SENTENCE_SPLIT_RE_V7`, `_apply_v7_paraphrase_credit`,
  `_classify_v2` v7 branch (M1 then M7, sole-credit branch
  extended), `segment_document` v7 flags/dispatch.
- `backend/app/services/risk_rules.py` — KNOWN tuple gains
  `"m2c-rules-7"`.
- `backend/app/services/segmentation_quality.py` —
  `SAME_LABEL_GUARD_VERSIONS` + `FLAG_VERSIONS` gain
  `"m2c-rules-7"`.
- `backend/tests/unit/test_segmentation_m2c_r7.py` — new, 127 tests.
- `docs/m3/42-m3c-r3-classifier-changes-revision.md` — this file.
- `docs/m2/01-segmentation-design.md` — §5 (v6 → past tense, v7
  line) + new §20.
- `docs/m3/39-m3c-r3-evaluation-corpus.md` — amended copy (version
  references v6→v7 only + dated amendment note).
- `backend/tests/evaluation/test_m3c_r3_eval.py` — copied from
  `origin/work/m3c-r3-b` via `git show` (branch never checked out);
  version strings only + dated amendment note.

Commit 2 (test-only pin updates, v6→v7 — preserve historical pins
where tests deliberately exercise older versions):

- Harness defaults in `test_m3c_eval.py`, `test_m3c_r1_eval.py`,
  `test_m3b_r2_eval.py`, `test_m3c_r2_eval.py` (+ docstrings).
- `test_segmentation_m2c_r2.py`, `test_segmentation_m3c.py`,
  `test_segmentation_m2c_r4.py`, `test_segmentation_m2c_r5.py`
  version-constants tests.
- `test_segmentation_m2c_r6.py::test_version_constants_v6`
  (ACTIVE v7 + `CLASSIFIER_VERSION_V6` + 8-tuple; keep the test
  name, note in comment).
- `test_m3c_regression.py` (add `V7 = "m2c-rules-7"`, ACTIVE
  assertions V6→V7, resegmentation test rename v6→v7).
- `test_analysis_api.py` lines 72, 287.
- Web e2e version strings (`risk-candidates.spec.ts` 4,
  `segment-action.spec.ts` 8, `segmentation-quality.spec.ts` 2).

NOT changed (v6 precedent): gold-NDA live count expectations
(11/15), `test_x03_dev_tradeoff` (counts confirmed identical,
§7.4/§7.6), `test_m3c_r2_eval.py` v4 generator-recorded version
fact, `test_m3c_r1_eval.py` v2 fact.
