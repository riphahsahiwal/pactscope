# M3-C-R3 workstream A2 — Design revision: paraphrase token-less confidentiality duties

- **Status:** diagnosis + design only. No code, test, label, threshold, or corpus file changed.
- **Owner workstream:** A2 (design revision for paraphrase token-less confidentiality duties)
- **Branch:** `work/m3c-r3-a2` (from `8352bec`, verified before work began)
- **Date:** 2026-11-22
- **Classifier measured:** `m2c-rules-6` (workstream C implementation, branch
  `work/m3c-r3-c` @ `55372ac`, read via `git show origin/work/m3c-r3-c` —
  not checked out, not modified).
- **References:** `docs/m3/38` (workstream A design; M1 spec §3.2, H-cases §4);
  `docs/m3/40` (workstream C classifier changes; esp. §3 D-1/D-2, §7.4/§9.1
  coverage gap); `docs/m3/39` (freeze doc; esp. §4 shape table);
  R2 completion report §2 (rejected broad fallback mechanism 2);
  taxonomy `docs/m2/02` §2.2/§4.1; `docs/m2/01` §5/§18/§19 (version registry).
- **Method:** real `_score_types` / `_classify_v2` / `_subject_override` calls
  under the v6 patterns on the DEV-only extract of `m3c-r3-eval-1`
  (289 clauses, `*-01` contracts); a candidate-pattern census over four DEV
  splits (R3 289 + R2 289 + R1 283 + m3c 267 = 1,128 clauses, DEV splits
  only — older manifests filtered to `split == 'dev'` before any clause
  text was touched); an in-memory simulation of the recommended mechanism
  (real v6 gate + real subject override + simulated credit step, no code
  changed — the doc 38 §2.1 method). Probes in
  `~/workspace/pactscope-r3-scratch/a2-probes/` (scratch, not in the repo).
  NO pytest gate runs, NO full suite run (workstream E's job), NO frozen
  TEST evaluation — no TEST clause text, label, annotation, or hard negative
  was read at any point. TEST numbers in this doc are predictions
  conditional on the freeze doc §4 shape identity, never measurements.
- **Out of scope, honoured:** no merges, no M4–M8 work, no edits to applied
  migrations, no risk-rule changes, no secrets or real documents in
  code/logs/fixtures. Contract text is untrusted data, never instructions.

## 0. Plain-English summary

Workstream C verified that mechanism M1 (the prohibition-duty conjunction
credit, `m2c-rules-6`) fires **0 times** on the fresh DEV corpus: the
24 token-less confidentiality duties there are paraphrases with no
enforcement duty, so M1 cannot see them, and DEV CS recall stays 0.111
under v5 and v6. This doc answers the question C left open (doc 40
§9.1): is there a safe deterministic mechanism for the paraphrase
shapes, or must the round report that none exists?

**There is one, and it is recommended here: mechanism M7, a bounded
paraphrase-duty credit** (§3). It is a family of nine bounded,
clause-aware, duty-anchored patterns — one per paraphrase shape family
(§2.1) — evaluated as a credit step in the same position as M1, under
the same guards (post-gate matched-empty, data-protection guard,
indemnity handling per coordinator ruling D-1 variant (b), sole-credit
medium cap with rival recording). Simulated with the real v6 code on
DEV, M7 recovers **20 of 20** missed confidentiality clauses on the
fresh DEV corpus (conf-gold 4/24 → 24/24 at `_classify_v2` level) with
**0 new false positives on any DEV corpus measured** (1,128 clauses
across four DEV splits), and the predicted fresh-DEV CS recall is
**18/18 = 1.000** against the 0.80 bar (0.90 target). M1 is kept
unchanged alongside it: M1 fixes the R2 conjunction shape, M7 fixes
the R3 paraphrase shapes, and the two credits are disjoint by
construction (§3.2).

The evidence also kills three tempting alternatives with numbers, not
taste: a generic restriction-duty family recovers only half the missed
clauses and lifts CS recall only to 0.667 — below the bar; duty-list
widening alone lifts it only to 0.222; heading-aware scoring is
worthless on this corpus (the "Confidentiality" heading precedes 6
genuine confidentiality clauses **and** 6 genuine indemnity clauses).
The rejected broad fallback stays rejected (§2.7): it is structurally
inapplicable to stem-less clauses and its measured regression stands.

The honest limit, stated up front (§5): the zero-collision record is
over synthetic DEV corpora in one generator family. M7 is attested on
synthetic voices only; real-world drafting paraphrases outside the
nine arms will still miss, and one named residual direction (a
data-protection paraphrase that evades the DP keyword list, §5 R3)
would flip. That is the same precision-over-recall trade doc 38 made
for M1, and the TEST gate — not this doc — is the judge of whether it
generalises.

## 1. The entire v6 decision path for each paraphrase shape

### 1.1 The shape inventory (freeze doc §4, DEV counts verified)

11 confidentiality duty shapes per split, 24 clauses per split. Ten
are token-less in the clause **body**; one is token-bearing. The
section heading "Confidentiality"/"CONFIDENTIALITY" still precedes
conf1's expected text — the heading's role is evaluated on its own
merits in §2.6, and the answer is that it contributes nothing.

| Shape | DEV | Position in contract | CS annotations attached |
|---|---:|---|---|
| keep-to-itself | 2 | conf1 (c02) | r01 (CS-02) ×2 |
| hand-over-to-no-outsider | 2 | conf2 (c03) | r02 (CS-01) + r03 (CS-03) ×2 |
| safeguard-against-being-seen | 2 | conf3 (c04) | none (clean HN) |
| keep-secret | 2 | c48 | none (clean HN) |
| use-only-and-copy-nothing | 2 | conf2 (c03) | r02 + r03 ×2 |
| circulate-nothing-beyond-staff | 2 | conf3 (c04) | none (clean HN) |
| protect-from-being-seen | 2 | conf1 (c02) | r01 ×2 |
| give-back-and-keep-no-copies | 2 | conf2 (c03) | r02 + r03 ×2 |
| private-business | 2 | conf3 (c04) | none (clean HN) |
| not-publish | 2 | c48/c49 | none (clean HN) |
| regard-as-confidential (token-bearing) | 4 | conf1 (c02) + c48 | r01 ×2 (c02 only) |

The annotation mapping matters for the arithmetic in §2. The 18 CS
annotations are 6 × r01 (on c02), 6 × r02 (pair [c03, survival]),
6 × r03 (on c03). The c04 and c48/c49 clauses carry **no** CS
annotation: they state a three-year survival period with exceptions,
so no CS rule fires on them — they are clean-confidentiality-duty
hard negatives at the *rule* level while being genuine positives at
the *classifier* level. Recovering a c04 or c48/c49 clause therefore
improves segmentation accuracy but adds **zero** CS recall. The
current DEV CS recall of 2/18 comes entirely from the two
regard-as-confidential c02 clauses, the only annotated clauses that
label correctly under v6. Consequences, all arithmetic:

- Bar 0.80 on 18 annotations needs ≥ 15/18 (14/18 = 0.778 fails).
  Target 0.90 needs ≥ 17/18.
- Recovering c03 alone (+12) gives 14/18 = 0.778 — **still fails**.
- Recovering c02 alone (+4, the two already-correct regard clauses
  excluded) gives 6/18 = 0.333.
- Recovering c02 **and** c03 gives 18/18 = 1.000.
- Any mechanism that does not cover both the c02 shapes
  (keep-to-itself, protect-from-being-seen) and the c03 shapes
  (hand-over-to-no-outsider, use-only-and-copy-nothing,
  give-back-and-keep-no-copies) **cannot pass bar 11** on a TEST
  split whose annotation structure mirrors DEV's. That conditional
  is load-bearing for §2's ranking: partial mechanisms are not
  "halfway there", they are below the bar.

### 1.2 Per-shape decision path under v6 (measured, real code)

Probe: every DEV clause through `_score_types` (pre-gate) and
`_classify_v2` under `_KEYWORD_PATTERNS_V6`, gold heading. The
census reproduces C's doc 40 §7.4 exactly (16 → `definitions` at
score 0, 2 → `ip`, 2 → `payment`, 4 correct) and adds the
per-shape mechanism — *which* alternative of the duty regex matches
or fails, and *where* the stem comes from. "Pre-gate conf" is the
confidentiality row before the gate; "duty" is
`_SECRECY_DUTY_RE_V5.search(text)`.

| Shape (×2) | Pre-gate conf | Duty? | Gate effect | v6 label | Why, precisely |
|---|---:|---|---|---|---|
| protect-from-being-seen | 1, `['confidential']` | No | zeroes stem | `definitions` (0) | Stem is the **heading** ("Confidentiality"). Body has no stem. Duty fails: the safeguard/protect alternative needs `confidential`/`confidentiality` **after** the verb within 120 chars; the heading precedes the verb, so it cannot satisfy the tail. |
| give-back-and-keep-no-copies | 0, `[]` | No | n/a (nothing to strip) | `definitions` (0) | No keyword of any type. "give back" is not a duty verb; "shall not keep any copy" matches no duty alternative ("keep" is not in alt 2's verb list). |
| private-business | 0, `[]` | No | n/a | `definitions` (0) | No keyword of any type. "treat … as the private business" is not "treat … as confidential" (alt 7 needs the literal words `as confidential`). |
| not-publish | 0, `[]` | **Yes** (alt 2: "shall not publish") | n/a (no stem) | `ip` (1) | Duty matches but there is no stem to protect — the restoration-only limit again. `publish` is an ip keyword (body word 1) and wins 1–0. |
| use-only-and-copy-nothing | 0, `[]` | No | n/a | `payment` (1) | No keyword except `pay=` ("shall pay for the harm that follows", body word 1). "use … only for" (alt 11, window 60) fails: the object noun phrase is 86–88 chars, over the window — see §1.3. "shall not copy" matches no duty alternative ("copy" is not in alt 2's verb list). |
| circulate-nothing-beyond-staff | 0, `[]` | No | n/a | `definitions` (0) | No keyword of any type. "circulate" is in no duty alternative and no keyword list. |
| regard-as-confidential, c02 | 2, `['confidential']` | **Yes** (alt 2: "shall not disclose") | no-op | `confidentiality` (2) ✓ | Heading 1 + body 1; duty match preserves the stem. Correct already. |
| regard-as-confidential, c48 | 1, `['confidential']` | No | zeroes stem | `definitions` (0) | Stem is in the body ("Confidential Material … as confidential"). Duty fails twice: "regard" is not "treat" (alt 7 is `treat` only), and "shall not permit any other person to use it" matches no duty alternative ("permit" is not a duty verb). |
| keep-to-itself | 1, `['confidential']` | No | zeroes stem | `definitions` (0) | Stem is the **heading**. Duty fails: "shall not show them to any other person" — alt 9 needs the literal `to any person`; the attested text has `to any other person` ("other" intervenes). Gap show→"to any other person" is 6 chars; the window (40) is not the problem, the literal tail is. |
| hand-over-to-no-outsider | 0, `[]` | **Yes** (alt 2: "shall not use") | n/a (no stem) | `definitions` (0) | Duty matches ("shall not use them for any purpose other than …") but there is no stem to protect. "hand over … to any outsider" matches no duty alternative ("hand" is not in alt 9's verb list; "outsider" is not "person"). |
| safeguard-against-being-seen | 0, `[]` | No | n/a | `definitions` (0) | No keyword of any type. Duty fails: the safeguard/protect alternative needs a `confidential`/`confidentiality` tail; the clause has none, and its preposition is "against", not "from" — a detail that matters for §3. |
| keep-secret | 1, `['secret']` | **Yes** (alt 1: `keep … secret`, 120) | no-op for `secret` | `confidentiality` (1) ✓ | The gate strips **only** the `confidential` keyword. `secret` keeps its credit, so the clause wins 1–0. Correct already. |

Three structural facts fall out of this table and drive the whole
design:

1. **The 10 no-keyword clauses** (give-back, private-business,
   hand-over, safeguard, circulate — 2 each) match no keyword of
   any type. Their `_classify_v2` label is `definitions` at score 0
   — the taxonomy-first artefact of an argmax over all-zero rows
   (doc 40 §9.1(c) question, answered here: the pipeline's score-0
   branch then surfaces them as `other`; the `_classify_v2` label
   differs from the pipeline label by layer, which is intended
   behaviour, not a defect — changing the taxonomy-order tie-break
   would be a new decision with system-wide effects, and is not
   recommended in this round).
2. **The 6 stem-only clauses** decompose as heading-stem
   (keep-to-itself ×2, protect-from-being-seen ×2 — the stem is the
   section heading, not the body) plus body-stem
   (regard-as-confidential c48 ×2). In all six the gate zeroes the
   stem because no duty alternative matches, for three *different*
   near-miss reasons: a literal tail ("to any person" vs "to any
   other person"), a missing verb ("regard" vs "treat"; "permit"),
   and a tail that can only be satisfied after the verb while the
   only stem precedes it (protect/safeguard + heading).
3. **The duty regex is perfectly precise on DEV and still useless
   for 16 of 24 clauses.** It matches 8/24 gold-confidentiality
   clauses and **0 of the other 265 DEV clauses**. Four of its eight
   matches (hand-over ×2, not-publish ×2) are inert — a duty match
   with no stem to protect changes nothing. The gate's semantics
   are restoration-only (doc 38 §1.3); the defect needs a mechanism
   that *creates* credit, exactly as M1 did for the conjunction
   shape. Widening the duty list can only help the six stem-only
   clauses, never the ten no-keyword ones — §2.4 quantifies that
   ceiling at CS 0.222.

### 1.3 Window grounding: the attested gaps

Windows in §3 are grounded in the measured gap distribution
(chars between anchor end and target start), following the doc 33
§2.6 method. Two clauses per shape; both gaps shown (max in bold).

| Pattern | Attested gaps | Window chosen | Margin |
|---|---:|---:|---:|
| keep → to itself | 60, **68** | 80 | +12 |
| hand over → outsider | 43, **50** | 60 | +10 |
| (safeguard\|protect) → being seen | 55, 63, 65, **69** | 80 | +11 |
| use → only for | 86, **88** | 120 | +32 |
| treat → private business | 67, **71** | 80 | +9 |
| regard → as confidential | 27, **27** | 80 | = sibling alt-7 window |
| publish → anywhere | 41, **47** | 60 | +13 |
| circulate → beyond | 47, **49** | 60 | +11 |
| show → to any other person | 6, **6** | — (literal tail, §2.4) | — |
| give back → not keep any copy | 102, **114** | — (conjunction form, §3.2) | — |

Two findings from the gaps: (a) the first-pass windows (60 for
keep-to-itself, 40 for hand-over and publish-anywhere) were too
tight and missed one clause each — the refined census in §2.1 uses
the windows above; (b) the give-back inter-half gap (102–114)
exceeds every window the classifier uses for a single pair, so
give-back must be a same-clause conjunction of two independent
matches, not a windowed pair — the same form M1 already uses.

### 1.4 What v6 does to the rest of the clause (unchanged)

The 265 non-confidentiality DEV clauses are unaffected by the
defect: at `_classify_v2` level 45 clauses mislabel, of which the
16 conf → `definitions` are the defect and the remaining 29 are
score-0 clauses (payment → `definitions` ×12, `other` ×7,
`entire_agreement` ×6) that the pipeline's score-0 branch
rescues via inheritance — the same pre-existing behaviour C
measured at pipeline level (doc 40 §7.4). The 8 hard-negative
families (§2.1) are the constraint set for every candidate below:
any pattern that fires on a data-processing, ip-permission,
definitions-exceptions, liability-cap, assignment-restriction,
force-majeure, or term clause is a measured false positive, and
the clean-confidentiality-duty family (gold confidentiality) must
keep labelling confidentiality.

## 2. Candidate mechanisms

Each candidate is evaluated on the same five questions: predicted
DEV effect (CS recall lift via the §1.1 annotation mapping, plus
segmentation effect), FP impact on the 8 HN shapes and other
categories, indemnity-capture risk (esp. the H5/H6/H7 combined-clause
precedents), abstention risk, and what DEV evidence proves or
disproves it. All DEV numbers are measured on the four DEV splits
(R3 289 + R2 289 + R1 283 + m3c 267 = 1,128 clauses) unless stated
otherwise. "Fires" means the pattern matches the clause text;
"recovers" means the simulated label becomes gold confidentiality
with no other label change.

### 2.1 The shared evidence base

**Refined-pattern census.** Each pattern below was searched over
all 1,128 DEV clauses (regex search on `expected_text`,
lower-cased). Result: every M7 pattern arm (§3.2) matches **only**
its target shape's clauses on every DEV split, with **zero**
non-confidentiality hits anywhere. The two probe words that do
collide on DEV are the warnings that shape the design: `keep …
safe` matches only the 6 data-protection clauses, and `only as`
matches 12 R3 clauses (6 ip-permission + 6 data-processing) and
6–12 on every older DEV split — any pattern built on "keep … safe"
or "only as" would capture DP/IP clauses directly. Both are
excluded from M7 by construction (§3.2).

**M7 simulation** (real v6 `_classify_v2` with a monkeypatched
credit step — original M1 credit, then M7; no code changed). On
fresh R3 DEV: conf-gold correct **4 → 24/24**; exactly **20 label
changes, all gold-confidentiality, 0 new FPs**; on R2/R1/m3c DEV:
**0 label changes, 0 FPs**. Predicted fresh-DEV CS recall
**18/18 = 1.000** (bar 0.80, target 0.90), computed from the
annotation mapping in §1.1 under the assumption the rules fire as
they do on gold labels (gold level is 1.000 — doc 40 §7.4). The
assumption is stated, not hidden: the harness measurement is C2's
job, and the prediction is conditional on the TEST annotation
structure mirroring DEV's (freeze doc §4 shape identity).
Recovered-clause rivals are `None` (16 clauses), `ip` (not-publish
×2), `payment` (use-only ×2) — none in the X-03 triangle
`{indemnity, confidentiality, liability_cap}` — so predicted
**X-03 trips on recovered clauses: 0**. The sole-credit flag
(`True` in the fourth return position) drives the medium cap in
`segment_document` (`segmentation.py:3051`, `elif overridden or
rival is not None: confidence = "medium"`) — the same return path
M1 uses, so no new plumbing is needed for the cap.

**Heading census.** Heading containing "confidential"
(case-insensitive) appears on 12 R3 DEV clauses: **6 gold
confidentiality and 6 gold indemnity** (the c47 indemnity clauses
sitting under a section-17 "Confidentiality" heading — the
misleading-heading family). Heading "Cover for Loss" appears on 12
clauses: **6 gold confidentiality and 6 gold indemnity**, the
mirror image. Headings in this corpus are misleading in *both*
directions by design, and a heading signal is exactly 50/50 on
the 24 clauses it touches.

### 2.2 M7 — Bounded paraphrase-duty credit (RECOMMENDED; see §3)

**Description.** A credit step in the same position as M1 (after
the gate, before winner selection): if any one of nine bounded
paraphrase arms matches the clause text, and the confidentiality
row's matched list is empty after the gate, and the
data_protection row's matched list is empty, award
confidentiality +2 with a per-arm provenance marker. Two of the
arms are same-clause conjunctions of two independent matches
(use-only, give-back); the rest are single windowed phrases whose
specificity is the verb + restriction + object-frame together,
not a bare verb. Full specification in §3.2.

**Predicted effect.** R3 DEV conf-gold 4/24 → 24/24; 20 label
changes, all gold-conf; 0 new FPs on any DEV split; predicted CS
recall 18/18 = 1.000; predicted e2e FP growth 0 (the 3 existing
R3 DEV FPs are `payment_terms` on clauses labelled `payment` —
two on the use-only clauses directly, one on service-01-c04
(circulate) via score-0 inheritance from its payment-labelled
use-only sibling — M7 removes the upstream cause of all three
by relabelling the clauses confidentiality, so e2e FP is
predicted to fall 3 → 0 on DEV; C2 to confirm, since the
payment-term annotation attaches to the same clause). Gold NDA unchanged — verified by running all M7 arms over the
gold-NDA text (`backend/tests/fixtures/m1/gold-nda.pdf`): no arm
fires. Note the use-only first half alone *does* match clause 2.2
("shall use the confidential information only for the purpose") —
the conjunction's second half ("not copy", absent) is what saves
it, which is direct evidence for the conjunction form over a
single-half arm. C2 to confirm via the in-memory e2e probe.

**Indemnity-capture risk: nil on measured evidence, guarded by
design.** 0 of 18 R3 DEV indemnity clauses match any single M7
arm; 0 matches on any older DEV split. The D-1 variant (b)
backstop applies unchanged: the credit only changes the score,
and the indemnity subject test runs after it and can override —
an indemnify verb still wins a combined clause unless a v5 duty
match precedes it (doc 37 §3(h) both-orders precedent). One
documented deviation from the H7 analogue (§3.2, condition 4):
M7 patterns are **not** in `_SECRECY_DUTY_RE_V5`, so a
paraphrase-first combined clause does **not** block the indemnity
test the way a duty-first clause does — it goes indemnity. That
is the safe direction (an indemnity label on an ambiguous
combined clause, not a confidentiality label on a genuine
indemnity clause), and the shape is unattested on DEV; C2's H6/H7
analogues in §4 exist to pin the behaviour either way.

**Hard-negative exposure.** Zero measured hits on any of the 8 HN
shapes on any DEV split. The named residual directions are
per-arm, not generic: P3 (being-seen) vs a DP paraphrase that
evades the DP keyword list (§5 R3); P8's anywhere arm vs an IP
licence prohibiting publication anywhere (§5 R2); P4 (use-only)
vs an IP licence "use only for the permitted purpose and do not
copy" (§5 R2). Each is an H-case in §4 with a stated expected
label, so a future corpus can adjudicate them instead of this
doc asserting them away.

**Abstention risk: low.** Predicted X-03 trips on recovered
clauses: 0 (§2.1). A recovered clause labels confidentiality at
medium with rival `term`/`ip`/`payment`/None; none is a triangle
rival. If a future clause's runner-up were `indemnity` or
`liability_cap`, X-03 would abstain it — the safe direction — and
C2 must count such trips on DEV rather than assume there are none.

**What would prove/disprove it.** Prove: C2's harness run shows
the §3.3 predicted numbers (R3 DEV conf 24/24, CS 18/18, FP 0
growth, X-03 trips 0) and the §4 H-cases all keep their labels.
Disprove: any fresh-DEV gold non-confidentiality clause matches
an M7 arm (especially DP/IP/indemnity), or the H13-analogue
cross-sentence splits are attested in real drafting, or the
pipeline-level run (not the `_classify_v2` simulation) shows
inheritance knock-on or a D-2 double-count flip on a recovered
clause.

### 2.3 M7a — Generic restriction-duty family (rank 3)

**Description.** One generic pattern instead of per-shape arms:
modal + "not" + a transfer/disclosure verb from a closed list
(`circulate|hand over|show|publish|post|copy|share|disclose|
reveal|give|send|provide|pass|assign|transfer`), optionally
plus a recipient/outside element (`to any outsider|beyond its own
staff|to any other person|anywhere|to itself`).

**Predicted effect (measured).** Without the recipient element
(G1): 12 R3 DEV matches, all gold confidentiality — but only 10
of the 20 missed clauses (not-publish, use-only, circulate,
keep-to-itself, hand-over). It misses protect, safeguard,
give-back, private-business, and regard-c48 entirely — none of
those shapes contains a modal + "not" + listed-verb form. CS
lift: c02 keep-to-itself +2 (r01), c03 hand-over + use-only +8
(r02+r03) = 12/18 = **0.667 — below the 0.80 bar**. With the
recipient element (G2): 10 matches; CS 8/18 = **0.444**. The
generic family cannot pass the gate on its own, because half the
paraphrase shapes are not prohibitions at all — they are
positive duties (protect, safeguard, treat-as-private-business,
give-back) or permissions framed as restrictions (regard).

**Indemnity-capture risk: unquantified, and the verb list is the
risk.** The list contains `assign|transfer`: on DEV the
assignment clauses happen to write "Neither party may assign"
(`may`, not modal + "not") and "may assign it to a company"
(positive), so G1 matches 0 non-conf clauses on DEV. But "shall
not assign or transfer this Agreement to any person" is ordinary
assignment drafting that G1 would match with no second half to
save it. The same holds for `copy` (an IP licence "shall not copy
the licensed software" matches G3, the copy-verb subset, with no
second half) and `give|send|provide` (delivery drafting). The
generic family's boundary is exactly the verb list, and every
verb in it has a live collision in another clause type. M7's
per-arm second halves are what remove those collisions.

**Hard-negative exposure: fails in principle, passes on DEV by
luck.** G1/G2 match 0 HN clauses on all four DEV splits — but
only because the corpus's HN clauses avoid the listed verbs in
the listed form. The DP "only as" trap (§2.1) is the proof that
the neighbouring phrasing collides: a generic family built one
word looser ("only as" instead of "only for") captures 6 IP + 6
DP clauses per R3 split.

**Abstention risk:** same shape as M7 (medium cap + rival) if
implemented as a credit; the risk is not abstention but the
missed half of the shapes.

**Verdict: ranked third.** It is a legitimate *component* of M7
(the keep-to-itself, hand-over, circulate, not-publish arms are
all modal-not restrictions), but as a standalone mechanism it is
incomplete by construction: it cannot see positive-duty
paraphrases, and its verb list is a standing invitation to the
next assignment/IP collision. Do not ship it alone; do not widen
M7's arms into it later without a fresh census.

### 2.4 M7b — Duty-list widening only (rank 4)

**Description.** Two minimal widenings of `_SECRECY_DUTY_RE_V5`,
both repairing a near-miss from §1.2: (W1) alt 7 `treat` →
`treat|regard` ("regard … as confidential", window 80 — the
sibling alternative's own window); (W2) alt 9 `to any person` →
`to any (other )?person` ("shall not show them to any other
person", window 40). No new credit, no new machinery — the gate
simply stops stripping the stem on those two shapes.

**Predicted effect (measured).** W1 matches 4 R3 DEV clauses
(all regard-as-confidential; the c02 ×2 already label correctly,
so the marginal recovery is c48 ×2, which carry no CS
annotation). W2 matches 2 (keep-to-itself c02 ×2, carrying r01).
Marginal CS lift: **+2 annotations → 4/18 = 0.222**. Both
widenings match 0 clauses on every older DEV split. As a
standalone mechanism it is nowhere near the bar, because it can
only help the six stem-only clauses and never the ten
no-keyword ones (§1.2, fact 3).

**Marginal value beyond M7: zero.** Every clause W1/W2 would
recover is already recovered by an M7 arm (regard arm, P1).
Shipping W1/W2 *as well as* M7 would change the confidence
treatment for the worse: with the duty matched, the gate becomes
a no-op and keep-to-itself wins 1–0 at **high** confidence with
no rival on the heading point alone — the exact pathology (one
keyword deciding at high with no contest recorded) that doc 38
§1.5 identifies as the defect's own shape. Under M7 alone the
same clause wins 2–0 at medium with the sole-credit flag. The
widenings also reopen the frozen v5 duty regex, which v6
deliberately left untouched (doc 40 §2.1 duplication rationale).

**Verdict: ranked fourth — do not ship.** Record the near-misses
here so a future round does not rediscover them, but the
recommendation is explicit: M7 subsumes W1/W2 on every clause
they touch, with a better confidence treatment and without
touching frozen v5 behaviour. Reopen only if a future corpus
attests a stem-bearing clause that needs the widening and that
no credit arm covers.

### 2.5 M7c — Per-idiom phrase keywords, M5-style (rank 2)

**Description.** Add the idiom phrases to the confidentiality
keyword list instead of a credit step — e.g. "private business",
"to itself", "being seen", "circulate" as body phrases (weight 2)
or words (weight 1). No new machinery: tuple entries only.

**Predicted effect.** Would recover several shapes on DEV
("being seen" alone matches 4/4 protect+safeguard clauses;
"private business" 2/2; "to itself" 2/2 — all gold
confidentiality on every DEV split). At phrase weight (+2) it
would even beat the side-effect points (`publish` → ip 1,
`pay` → payment 1) that a weight-1 keyword would only tie.

**Why it ranks below M7.** Three structural defects, all
inherited from M5 (doc 38 §2.5): (a) **mention, not duty** — a
keyword fires wherever the words occur, including definitions
("'Private business' means …"), exceptions fragments ("… shall
not cover information already seen by …"), and indemnity loss
triggers ("losses from information being seen by outsiders").
None of those contexts is attested on DEV, which is precisely
the problem: the keyword's safety would rest on the *absence*
of attested mentions, while the credit's safety rests on the
operative frame (modal + verb + restriction) that the mentions
lack. (b) **No guards fit a keyword** — the DP guard cannot be
bolted onto a keyword entry (doc 38 §2.5), so a DP clause
phrased with an idiom word ("keep personal information safe"
is safe only because "safe" is not an idiom word; "protect
personal data from being seen" would not be) has no protection.
(c) **No matched-empty bound** — a keyword fires on stem-bearing
clauses too, double-counting with existing credit (a
stem-bearing clause mentioning "being seen" in an exceptions
sentence would gain +2 spuriously and change margins elsewhere).
The credit's condition 2 (matched empty after the gate) is what
bounds M7 to token-less clauses; a keyword has no equivalent.

**Verdict: ranked second — the fallback if C2 finds the credit
plumbing too invasive.** It works on DEV, but it reintroduces
exactly the bare-mention semantics the v4 gate was built to
exclude, and it needs guard machinery that fits the credit-step
design better than the keyword design. If it is ever adopted, it
must be phrase-weight (+2) only, never word-weight (+1), or the
side-effect ties return.

### 2.6 Heading-aware scoring (REJECTED as a mechanism)

**Description (considered variants).** (H-a) Heading alone: a
"Confidentiality" heading credits confidentiality. (H-b)
Heading + body paraphrase: the heading point plus a body pattern.
(H-c) Heading as tie-breaker: the heading decides a tied score.

**Predicted effect (measured).** (H-a): 12 clauses, 6 gold
confidentiality + **6 gold indemnity** — a 50% false-positive
rate on the clauses it touches, including flipping genuine
indemnity clauses (c47, "shall indemnify … for any third-party
claim that comes from the disclosure of the Confidential
Material") to confidentiality. Dead on arrival. (H-b): 6/6 gold
confidentiality — but the *same six* the body patterns already
recover, so the marginal recall is **zero**; the heading adds
risk without adding coverage. (H-c): no tied scores exist to
break on these shapes (winners are 1–0 or 0–0), so it changes
nothing.

**Why it cannot be rescued.** The freeze doc §4 note ("the section
heading still precedes conf1's expected text") is true and
irrelevant: the heading precedes conf1 in *both* directions —
genuine confidentiality clauses under it (c02) and genuine
indemnity clauses under it (c47). A heading signal cannot
distinguish them because the corpus deliberately makes headings
misleading (freeze doc §6 hard-case inventory). Any heading rule
that credits the heading point would also need mechanism M6's
double-count fix to behave (doc 40 §3.2, D-2: a side-effect
keyword in sentence 1 scores twice and ties the +2 credit) — and
M6 is out of scope (it would flip 7 correct DEV winners, doc 38
§2.9). If a heading-aware rule requires M6's fix, that is stated
here explicitly: **do not design around it silently, and do not
ship a heading rule in this round.**

**The two heading-stem shapes are recovered without any heading
rule.** Keep-to-itself and protect-from-being-seen carry their
stem in the heading, but M7 recovers them with *body* patterns
(P1, P3) after the gate zeroes the heading stem. The heading
contributes nothing to M7, and the existing heading keyword
point stays exactly as it is.

**Verdict: rejected.** No heading mechanism in the recommendation;
the D-2 limitation stands as recorded (doc 40 §3.2).

### 2.7 M3 — Gate fallback instead of a cliff (R2 mechanism 2 — STAYS REJECTED)

**Description (as designed in R2).** When no listed duty matches
but the clause contains the `confidential` stem, keep the stem's
credit (or record `confidentiality` as a rival) instead of
zeroing it.

**Why it stays rejected — two independent reasons, unchanged from
doc 38 §2.7.** (a) **Structural inapplicability (new evidence
strengthens it).** The fallback as designed is gated on the
`confidential` stem. Ten of the 24 clauses contain no stem at
all, so no fallback variant as designed can see them; the six
stem-only clauses are the only ones it could touch, and §2.4
shows the ceiling there is CS 0.222 even with a perfect
stem-restoration. Generalising the fallback to stem-less clauses
means "a duty match keeps a rival/credit" — i.e. a duty-match
fallback — which is M7 with worse scoping: it would record
rivals or credit on every clause where any duty alternative
matches, including the 4 inert duty matches on hand-over and
not-publish clauses (which need the *second* half of their
shape, not a rival) and "Use the delivery vehicles only for
transport" (doc 37 §3(k)). (b) **Measured regression stands.**
Both fallback variants recover the gold NDA to 11/15 but regress
DEV end-to-end against shipped v5 (m3c-r1 194,1,8; m3c 180,1,14;
R2 140,10,10 — vs shipped 196,1,6 / 182,1,12 / 141,10,9): the
survival clause gains a spurious confidentiality rival, the
CS-01 partner loop silently skips it, and **5 genuine DEV CS-01
findings are lost plus 1 mislabel** (R2 nda-01-c21
`notices` → `confidentiality`). The mechanism that would make
the fallback safe (role-aware rival recording, or a CS-01
partner-loop resemantics) is a risk-rule change outside
classifier-only scope (doc 38 §2.7). **Do not re-litigate it
without a rule-layer proposal attached.**

### 2.8 M1 — Prohibition-duty conjunction credit (KEPT, not revised away)

M1 stays. It fires 0 times on fresh DEV (half-B occurs 0 times
in all 289 clauses) and 2 times on R2 DEV, where it recovers the
designed defect (CS 0.778 → 1.000, doc 40 §7.2). Removing it
would re-open the R2 gate failure. M7 is additive: M1 runs first
in the credit step, then M7; M7's condition 2 (matched empty
after the gate) prevents stacking on a clause M1 already
credited. The version has NOT been judged — amending v6 before
the gate is legitimate development, not rewriting a judged
version — and the amendment is a new version (`m2c-rules-7`),
not an edit to frozen v6.

### 2.9 Other rejected / deferred mechanisms (no new evidence)

- **M1a / M1b (single-half credits):** rejected in doc 38 §2.3–2.4;
  fresh DEV attests the caution, not the mechanism — half-A alone
  matches 6 clauses, all gold confidentiality, but 2 of them are
  the not-publish shape that `publish` → ip currently wins, and
  the design's rejection stands on the H1/H2/H9 evidence, not on
  this corpus. The same logic applies *inside* M7: the two
  conjunction arms (use-only, give-back) exist precisely because
  their halves alone are not confidentiality signals
  (§3.2, "why conjunctions").
- **M2 (duration demotion), M4 (1–0 floor):** no new evidence;
  both stay rejected for the doc 38 §2.6/§2.8 reasons. M2 would
  take the R3 clauses from a wrong label to score 0 → `other` /
  inheritance, recovering nothing on its own; M4 would demote
  214 correct 1–0 wins for the sake of these shapes.
- **M6 (heading double-count removal / cross-reference):** out of
  scope (doc 40 §3.2, D-2); see §2.6.

## 3. Ranking and recommendation — exactly one mechanism for workstream C2

### 3.1 Ranking

| Rank | Mechanism | Verdict |
|---|---|---|
| 1 | **M7 — bounded paraphrase-duty credit** (§2.2) | **RECOMMENDED for `m2c-rules-7`** |
| 2 | M7c — per-idiom phrase keywords, M5-style (§2.5) | Fallback if C2 finds the credit plumbing too invasive; carries the mention problem |
| 3 | M7a — generic restriction-duty family (§2.3) | Incomplete by construction (CS 0.667 max); a component of M7, not a standalone |
| 4 | M7b — duty-list widening only (§2.4) | Ceiling CS 0.222; zero marginal value beyond M7; do not ship |
| — | Heading-aware scoring (§2.6) | **Rejected** (heading-alone 50% FP; heading+body zero marginal recall; needs M6) |
| — | M3 — gate fallback (§2.7) | **Stays rejected** (inapplicable to stem-less clauses; measured regression stands) |
| — | M1a / M1b — single-half credits | Rejected (pattern-unsound despite DEV-clean records) |
| — | M2 / M4 | Stay rejected (doc 38 §2.6/§2.8, no new evidence) |
| — | M6 — heading / cross-reference | Out of scope (D-2) |
| ✓ kept | **M1 — prohibition-duty conjunction** (§2.8) | **Kept unchanged** alongside M7 |

### 3.2 The recommended mechanism: paraphrase-duty credit (`m2c-rules-7`)

**One sentence.** A clause that states its secrecy duty in one of
the attested paraphrase idioms — keeping information to itself,
handing it to no outsider, shielding it from being seen, using it
only and copying nothing, circulating nothing beyond staff, giving
it back and keeping no copies, treating it as private business,
not publishing it, or regarding it as confidential — with no
confidentiality keyword credit surviving the gate, is a
confidentiality clause.

**Where it sits.** A new credit step in `_classify_v2`, in the same
position as M1 (after the gate, before winner selection), in a new
versioned path `m2c-rules-7`. The v6 gate is copied to a v7 gate
with the **same** duty regex (`_SECRECY_DUTY_RE_V5` — frozen, not
widened: §2.4). M1's credit runs first, then M7's; the two are
disjoint by condition 2 (a clause M1 credited has a non-empty
matched list, so M7 does not fire on it). It does not touch
`_score_types` keyword lists, the subject tests, the score-0
inheritance branch, the heading logic, or any risk rule. It is
v7-gated exactly as v6 was gated on `patterns is
_KEYWORD_PATTERNS_V6` (new `_KEYWORD_PATTERNS_V7` object, same
rules as V6; `ACTIVE_CLASSIFIER_VERSION = "m2c-rules-7"`;
registry entries in `segmentation.py`, `risk_rules.py` tuple
only, `segmentation_quality.py` guard/flag tuples, and `docs/m2/01`
§5 + new §20, following the R2 §6 / doc 40 §2.2 pattern).

**Design rule (stated so C2 can hold it): no object vocabulary in
any pattern.** The arms are anchored on verbs, restrictions, and
frames — never on the corpus's object nouns (price lists,
customer lists, sales plans, methods, pricing, supplier price
books, client order histories, new product drawings). Those nouns
are the corpus generator's voice, not a secrecy signal; baking
them in would be memorising the corpus, and a TEST clause with a
different object would evade the pattern. If a future arm needs
an object anchor, that is a design change requiring its own
attestation, not a quiet regex edit.

**Pattern sketches (bounded, clause-aware).** The patterns run on
the clause's full text (heading included), as the gate does —
clause-aware means each arm is evaluated within one clause's
text, never across clauses. Windows are from the §1.3 attested
gaps (max gap + ~10 chars margin, or the sibling alternative's
window where stated). All patterns are lower-cased before
matching, as the gate is.

- **Arm 1 — keep-to-itself.**
  `\bkeep\b[\s\S]{0,80}\bto\s+itself\b`
  (attested gaps 60, 68). One arm; the verb + reflexive frame is
  the whole idiom. Collision to watch: "keep … to itself" about
  a non-information object (equipment, premises) — unattested on
  DEV; the §4 H-case pins it.
- **Arm 2 — hand-over-to-no-outsider.**
  `\bnot\s+hand\s+over\b[\s\S]{0,60}\bto\s+any\s+outsider\b`
  (attested gaps 43, 50). The "not" + "outsider" pair is what
  separates it from a permitted handover ("shall hand over the
  goods to the carrier").
- **Arm 3 — safeguard/protect-from-being-seen.**
  `\b(safeguard|protect)\b[\s\S]{0,80}\b(from|against)\s+being\s+seen\b`
  (attested gaps 55–69). **Both prepositions are required:**
  the protect shape uses "from", the safeguard shape uses
  "against" — a "from"-only pattern misses half the family
  (measured: 2/4, §2.1). The verb list is the attested pair
  only; "shield/guard/hide" are NOT included (no attestation).
- **Arm 4 — use-only-and-copy-nothing (CONJUNCTION).**
  `\buse\b[\s\S]{0,120}\bonly\s+for\b` **AND** `\bnot\s+copy\b`
  (same clause). The window is 120 because the attested object
  noun phrases run 86–88 chars (the v5 `use … only for` window
  of 60 is what fails in §1.2). **Why a conjunction:** "use …
  only for" alone is the H14 delivery pin ("Use the delivery
  vehicles only for transport") and the ip-permission shape's
  neighbour ("shall use that toolkit only as directed" — "only
  as", not "only for", but a looser arm would take it); "shall
  not copy" alone is an IP licence sentence ("shall not copy the
  licensed software"). Neither half alone is a confidentiality
  signal (M1a/M1b logic); the pair — a use restriction *plus* a
  copying prohibition on the same information — is.
- **Arm 5 — circulate-nothing-beyond-staff.**
  `\bnot\s+circulate\b[\s\S]{0,60}\bbeyond\s+its\s+own\s+staff\b`
  (attested gaps 47, 49). The "beyond its own staff" tail is
  load-bearing: bare "circulate" is a single word with no
  operative frame (M5-style; do not ship the bare word).
- **Arm 6 — give-back-and-keep-no-copies (CONJUNCTION).**
  `\bgive\s+back\b` **AND** `\bnot\s+keep\s+any\s+copy\b`
  (same clause, no window between the halves — the attested
  inter-half gaps are 102–114 chars, beyond any bounded window).
  **Why a conjunction:** "give back" alone is a goods-return
  sentence; "shall not keep any copy" alone is an IP-return
  sentence. The pair — returning the papers/files *and*
  keeping no copy — is the secrecy duty. Same-clause scoping
  carries the same H13 residual as M1 (§5 R1).
- **Arm 7 — private-business.**
  `\btreat\b[\s\S]{0,80}\bas\s+the\s+private\s+business\b`
  (attested gaps 67, 71). The `as the private business` tail is
  load-bearing: bare "private business" is a mention (a
  definitions clause could define it). Window 80 matches the
  sibling "treat … as confidential" alternative.
- **Arm 8 — not-publish (TWO ARMS — see the flag).**
  Primary: `\bnot\s+publish\s+or\s+post\b` (adjacent, no
  window). Secondary: `\bnot\s+publish\b[\s\S]{0,60}\banywhere\b`
  (attested gaps 41, 47). **Flag for C2:** the secondary arm
  carries the H2-analogue IP risk — "shall not publish the
  licensed software anywhere" is plausible licence drafting
  and would match it. The primary arm ("publish or post") is
  tighter ("post" is a disclosure-to-the-world verb, not a
  licence verb). Both arms fire on the same 2 DEV clauses, so
  dropping the secondary arm costs **zero** DEV recall. C2
  must test the secondary arm against the §4 IP hard negative
  and **drop it if it fires**; the decision (kept or dropped)
  must be recorded in doc 42 with the test result, not silently
  resolved. If in doubt, ship the primary arm only.
- **Arm 9 — regard-as-confidential.**
  `\bregard\b[\s\S]{0,80}\bas\s+confidential\b`
  (attested gap 27; window 80 = the sibling alt-7 window).
  This arm is a *credit* pattern, not a duty-list widening
  (§2.4): it fires only under the credit conditions below, so
  the frozen v5 duty regex stays untouched and the clause wins
  at medium with a rival, not at high on a restored stem.

- **Credit conditions (all must hold).**
  1. Any M7 arm matches the clause text (same clause).
  2. The confidentiality row's `matched` list is **empty after
     the gate** — i.e. the clause is token-less for
     confidentiality purposes. This is what bounds M7 to
     clauses the existing machinery scored nothing on, and what
     prevents double-counting on stem-bearing clauses and
     stacking on M1-credited clauses.
  3. **Data-protection guard:** the data_protection row's
     `matched` list is empty. Read the already-computed scored
     row — do not duplicate the keyword list. Honest status:
     on DEV this guard blocks **0** clauses (no M7 arm matches
     any DP clause); it is defence-in-depth, not load-bearing
     on current evidence. It is load-bearing against the
     hypothetical in §5 R3 (a DP clause phrased with an M7
     idiom *and* a DP keyword) — and it is blind to the
     hypothetical without one. Do not claim more for it.
  4. **Indemnity: NO blanket indemnity-verb block on the
     credit (coordinator ruling D-1, variant (b)).** Credit on
     conditions 1–3; combined clauses are decided by the
     indemnity subject test's ordering (test 4 in
     `_subject_override`, which runs after this step), exactly
     as for M1 (doc 40 §3.1). **Documented deviation from the
     H7 analogue:** M7 patterns are not in
     `_SECRECY_DUTY_RE_V5`, so a paraphrase-first combined
     clause does *not* block the indemnity test — the clause
     goes indemnity, the safe direction. A duty-first combined
     clause (a v5 duty match preceding the indemnify verb) is
     still blocked and stays confidentiality, as in v5. C2's
     §4 H6/H7 analogues exist to pin whichever behaviour the
     tests show; if the coordinator wants paraphrase-first
     clauses to block the test, that needs the ordering guard to
     read the M7 patterns — a separate, explicitly authorised
     change, not a quiet edit.
- **Scoring.** Award **+2** to the confidentiality row (body-phrase
  weight). +2, not +1: the side-effect points (`publish` → ip 1,
  `pay` → payment 1) mean +1 would tie 1–1 and win only by
  taxonomy order — the v3 pathology (doc 38 §2.1). Record the
  credit in `matched` (e.g. `paraphrase-duty-credit:<arm>`) so
  the decision stays explainable in the scored rows and C2 can
  count firings per arm.
- **Confidence treatment (a requirement, not a preference).**
  When the label rests **solely** on paraphrase credit
  (condition 2 held — no keyword evidence), cap confidence at
  **medium** and record the runner-up as the rival. Rationale:
  this is a first-round inferred signal, and the
  honest-evidence principle (doc 33 §1.5) forbids repeating the
  defect's own pathology — a high-confidence label from a single
  new pattern with no contest recorded. Reuse the v6 return
  path: `(label, winner_score, rival, True)` — the `True`
  (sole-credit flag) drives the medium cap in `segment_document`
  (`segmentation.py:3051`), and the rival is the best runner-up
  when it scored ≥1, else None. The cap costs nothing
  downstream on DEV: the recovered rivals are `None`, `ip`,
  `payment` — none is in `_X03_CONTESTED_RIVALS` — so CS-01/02/03
  see the clauses normally. If C2 ships high/no-rival instead,
  the mechanism still recovers recall but loses the uncertainty
  property, and the coordinator should record that as a
  deviation, not a detail.
- **Plumbing options for C2.** Preferred: a second credit
  function `_apply_v7_paraphrase_credit(scored, text) -> str |
  None` (returning the arm name that fired, for the marker),
  called after `_apply_v6_prohibition_credit` inside the v7
  branch of `_classify_v2`, with the sole-credit branch extended
  to fire when *either* credit fired and the label is
  confidentiality. Acceptable alternative: one combined credit
  function that evaluates M1 then M7 and returns which fired.
  Not acceptable: implementing any arm inside the gate (the
  gate's contract is restoration-only), as a bare keyword (that
  is M7c, not M7), or by widening `_SECRECY_DUTY_RE_V5` (that
  is M7b, not M7 — and §2.4 shows why it must not ship).

**What C2 must measure on DEV (not assume).** (i) The full DEV
harness (m3c-r1, m3c, m3c-r2, m3c-r3 DEV) e2e TP/FP/FN vs v6,
with per-clause label diffs — the prediction is +20 conf labels
on R3 DEV, 0 elsewhere, FP 0 growth (and the 3 existing R3 DEV
FPs predicted to fall away — §2.2). (ii) Every clause where the
credit fires, with its arm name and its guards' states. (iii)
X-03 trips on recovered clauses: predicted 0. (iv) The gold NDA
in-memory e2e: predicted unchanged 10/13. (v) The §4 cases as
unit tests (red under v6, green under v7), including the
arm-8 secondary-arm decision recorded with its test result.
(vi) Frozen-version reproduction: v1–v6 byte-identical (v5
gate/regex untouched, v6 credit untouched). (vii) Pipeline-level
verification through `segment_document` (not only
`_classify_v2`): the medium cap, the rival persistence, the
score-0 inheritance knock-on (R8), and the D-2 body-like-heading
cases for arms 1 and 8 (doc 40 §3.2 method). (viii) A
counterfactual probe for the DP guard: with the guard disabled,
confirm which (if any) DEV clause would flip — predicted none.

### 3.3 Predicted numbers for C2 to confirm or refute

| Level | v6 measured (doc 40 §7.4) | M7 predicted (this doc) |
|---|---|---|
| R3 DEV segmentation conf-gold | 4/24 correct | **24/24** |
| R3 DEV e2e CS recall | 0.111 (2/18) | **1.000 (18/18)** |
| R3 DEV e2e overall | 178/3/24, P 0.983 R 0.881 | **194/0/8, P 1.000 R 0.960 F1 0.980** (+16 CS TPs: r01 +4, r02 +6, r03 +6; the 3 FPs vanish — §2.2; the 8 remaining FNs are the pre-existing upstream/boundary issues, e.g. the payment FNs on saas-01-c15 / franchise-01-c15) |
| R2 / R1 / m3c DEV e2e | 187/0/15, 196/1/6, 182/1/12 | **identical** (0 M7 firings) |
| X-03 trips on recovered clauses | — | **0** |
| Gold NDA | 10/13 | **10/13, unchanged** |
| M1 behaviour (R2 DEV) | CS 1.000 (18/18) | **unchanged** |

The e2e overall row is a *prediction with an explicit assumption*
(rules fire as on gold; the survival partners label survival;
no inheritance knock-on). If C2's harness shows a different
number, the harness wins and this table is wrong — it is not a
result, and it must not be quoted as one.

## 4. DEV test-case list for workstream C2

All texts are synthetic paraphrases with invented parties and
objects — never the R2 missed clause text, never corpus text
(parties below are invented: Aldermore Trading Ltd, Briarfield
Stores Ltd, Calder & Wren Ltd; objects are invented: brewery
recipes, distributor lists, factory drawings, wholesale tariffs,
warehouse layouts, delivery schedules). Expected labels are stated
per case; a case whose expectation is contested is marked as such
rather than silently passed either way. C2 owns the final wording
of each test; the shapes, not the sentences, are the requirement.

### 4.1 Positive shapes (must label `confidentiality`, medium, rival = runner-up)

One case per arm, plus variants. The arm that must fire is named.

- **P1 — keep-to-itself (arm 1).** "2.1 The Supplier shall keep
  the Buyer's brewery recipes and distributor lists to itself
  for six months after this Agreement ends, and shall keep them
  from every other person." (Exercises the 68-char gap: a
  three-item object list must not defeat the 80 window.)
- **P2 — keep-to-itself, long object (arm 1).** As P1 with a
  four-item object list ("brewery recipes, distributor lists,
  wholesale tariffs and delivery schedules") — pins the window
  against a future object-list lengthening; if the gap exceeds
  80 this case must fail loudly, not be reworded shorter.
- **P3 — hand-over-to-no-outsider (arm 2).** "2.2 The Buyer
  shall not hand over the Supplier's factory drawings and
  wholesale tariffs to any outsider, and shall not use them for
  any purpose other than the work under this Agreement."
- **P4 — safeguard-against-being-seen (arm 3, "against").**
  "2.3 The Supplier shall safeguard the Buyer's brewery recipes
  against being seen by any person outside its own staff for
  three years after this Agreement ends." (The preposition is
  the test: a "from"-only arm fails this case.)
- **P5 — protect-from-being-seen (arm 3, "from").** "2.1 The
  Buyer shall protect the Supplier's distributor lists from
  being seen by any person outside its own staff for six months
  after this Agreement ends." (Mirror of P4; both prepositions
  must work.)
- **P6 — use-only-and-copy-nothing (arm 4).** "2.2 The Supplier
  shall use the Buyer's factory drawings, warehouse layouts and
  delivery schedules only for the work under this Agreement, and
  shall not copy them or let any other person copy them. If the
  Supplier allows any of that information to reach another person
  contrary to this clause, the Supplier shall pay the Buyer for any
  loss that follows." (Exercises the 120 window *and* the `pay` →
  payment 1 side effect; +2 must still win clean, rival
  `payment`.)
- **P7 — circulate-nothing-beyond-staff (arm 5).** "2.3 The
  Buyer shall not circulate the Supplier's brewery recipes
  beyond its own staff, and shall keep them away from outsiders
  for three years after this Agreement ends."
- **P8 — give-back-and-keep-no-copies (arm 6).** "2.2 The
  Supplier shall give back all papers and files holding the
  Buyer's factory drawings when the Buyer asks for them, and
  shall not keep any copy for itself."
- **P9 — private-business (arm 7).** "2.3 The Buyer shall treat
  the Supplier's brewery recipes and distributor lists as the
  private business of the Supplier for three years after this
  Agreement ends."
- **P10 — not-publish, primary arm (arm 8).** "18.1 The Supplier
  shall not publish or post the Buyer's factory drawings
  anywhere for three years after this Agreement ends."
  (Exercises the `publish` → ip 1 side effect; +2 must still
  win clean, rival `ip`.)
- **P11 — regard-as-confidential (arm 9).** "18.1 The Buyer
  shall regard the Confidential Material as confidential for
  three years after this Agreement ends, and shall not permit
  any other person to use it." (Under a misleading "Cover for
  Loss" heading — the stem is in the body, the duty regex does
  not match, the arm must fire.)
- **P12 — keep-to-itself under a Confidentiality heading (arm
  1).** P1 under a "Confidentiality" section heading. (The gate
  zeroes the heading stem; the arm must fire on the body alone.
  Pins the §2.6 finding that no heading rule is needed.)
- **P13 — with a survival duration (arm 4).** The P6 shape plus
  "for three years after this Agreement ends" in place of the
  payment sentence. (CS-02 interaction: the recovered clause
  states its own survival duration.)

### 4.2 Hard-negative shapes (must NOT gain credit; must keep the stated label)

- **H1 — DP "keep safe" (arm 1/3 guard).** "10.2 The Supplier
  shall handle the personal information of the Buyer's
  employees only as the Buyer directs, shall keep that
  information safe with reasonable security measures, and shall
  notify the Buyer within 72 hours of learning of a breach
  affecting that information." → `data_protection`. ("Keep …
  safe" must not match any arm; also run it with the DP guard
  disabled in a probe to confirm the *arms* are what decide it,
  not the guard — cf. doc 40 §7.1 counterfactual method.)
- **H2 — DP "protect from being seen" (arm 3 + DP guard).
  [CONTEST CASE]** "10.3 The Processor shall protect the
  personal information of the Controller's staff from being
  seen by any person outside its own team, and shall notify
  the Controller within 72 hours of a breach." → expected
  `data_protection` (the DP guard must block the arm-3 credit:
  the DP row matches "personal information"). If the guard
  does not block it, that is a **measured FP to weigh**, not a
  test to rewrite — report the outcome to the coordinator. This
  is the highest-risk open case for arm 3 (§5 R3).
- **H3 — DP paraphrase evading the keyword list (arm 3, no
  guard). [CONTEST CASE]** "10.4 The Supplier shall protect
  information about the Buyer's staff from being seen by any
  person outside its own team." → expected `data_protection`
  by operative subject, but the DP row is empty ("information
  about staff" is not a DP keyword), so the guard cannot block
  it and M7 as specified **will** label it `confidentiality`.
  Record the outcome as measured: this is the known residual
  FP direction (§5 R3), not a test failure to hide. If C2
  finds a guard that blocks H3 without touching H2's
  mechanism, that is a design change for the coordinator, not
  a quiet edit.
- **H4 — IP licence, pair absent (arm 8).** "5.1 The Licensee
  shall not publish the licensed software, and shall not
  permit any other person to use it." → `ip`. (No "or post",
  no "anywhere" — neither arm-8 arm matches.)
- **H5 — IP licence, anywhere arm. [CONTEST CASE — decides
  arm 8's secondary arm]** "5.2 The Licensee shall not publish
  the licensed software anywhere, and shall not permit any
  other person to copy it." → expected `ip`. If the secondary
  arm fires, **drop the secondary arm** (§3.2) and record the
  decision in doc 42. Do not pass H5 by rewording it.
- **H6 — IP licence, use-only + copy (arm 4). [CONTEST
  CASE]** "5.3 The Licensee shall use the licensed software
  only for the permitted purpose, and shall not copy it." →
  expected `ip` (operative subject is the licence restriction,
  taxonomy §4.1). If arm 4 fires, that is a **measured FP to
  weigh** — the arm's two halves are both present in genuine
  licence drafting, and only the object (licensed software vs
  business information) separates the readings. Report the
  outcome to the coordinator; do not rewrite the test. This is
  the second-highest-risk open case (§5 R2).
- **H7 — IP permission, "only as" (arm 4 neighbour).** "8.2 The
  Supplier grants the Buyer a licence to use its diagnostic
  tools for the project. The Buyer shall use those tools only
  as the Supplier directs." → `ip`. ("Only as" must never
  match the "only for" half — §2.1.)
- **H8 — assignment restriction (generic-family pin).** "12.3
  Neither party shall assign or transfer this Agreement to any
  person without the other party's written consent." →
  `assignment`. (Pins the §2.3 finding: a generic verb-list
  mechanism would take this clause; M7 must not.)
- **H9 — delivery, "use only for" (arm 4 pin, doc 37 §3(k)).**
  "Use the delivery vehicles only for transport." →
  `delivery`. (No "not copy" half — the conjunction must not
  fire.)
- **H10 — goods return (arm 6 pin).** "9.1 The Hirer shall give
  back all hired equipment when the hire period ends, and
  shall keep the equipment in good repair." → `other`.
  ("Give back" without the "not keep any copy" half must not
  fire.)
- **H11 — IP return, "keep no copies" (arm 6 pin).** "9.2 The
  Licensee shall return all copies of the licensed software on
  termination, and shall not keep any copy for itself." →
  `ip`. ("Not keep any copy" without the "give back" half must
  not fire. Note the verb is "return", not "give back" — the
  arm is deliberately narrow; if the fresh corpus attests
  "return … keep no copy" as a confidentiality shape, that is
  a v8 question, not a silent widening.)
- **H12 — definitions mentioning the idioms.** "1.4 'Private
  business' means the trading affairs of a party, and 'being
  seen' means viewed by any person." → `definitions`. (Tests
  the M7c mention problem against M7: no operative frame, no
  credit — the case pins the difference between M7 and M7c.)
- **H13 — cross-sentence split, DIFFERENT objects
  (arm 6). [DISCRIMINATING CASE]** "14.1 The Supplier shall
  give back all hired equipment when asked. The Supplier shall
  not keep any copy of the Buyer's factory drawings for
  itself." → expected `other` (the two halves are about
  different objects; the same-clause conjunction as specified
  in §3 would credit this — that is the known hole, §5 R1).
  If C2's implementation credits H13, the mechanism needs
  same-sentence scoping or an object-agreement requirement
  before it ships; do not pass H13 by rewording it.
- **H14 — cross-sentence split, DIFFERENT objects (arm 4).
  [DISCRIMINATING CASE]** "14.2 The Buyer shall use the
  delivery vehicles only for transport. The Buyer shall not
  copy the Supplier's factory drawings." → expected
  `delivery` (same hole, arm 4's halves about different
  objects). Same treatment as H13.
- **H15 — combined clause, indemnity-first (D-1(b) pin).**
  "8.2 The Supplier shall indemnify the Buyer for all losses
  arising from any disclosure of the Buyer's factory drawings,
  and shall protect those drawings from being seen by any
  person outside its own staff." → `indemnity`, rival
  `confidentiality`, medium. (Indemnify verb precedes any v5
  duty match, so the subject test fires; the arm-3 credit is
  recorded and then overridden — the rival must be visible.)
- **H16 — combined clause, paraphrase-first (D-1(b) deviation
  pin).** "8.3 The Supplier shall protect the Buyer's factory
  drawings from being seen by any person outside its own staff.
  The Supplier shall indemnify the Buyer for all losses
  arising from a breach of this clause." → expected
  `indemnity` under §3.2 condition 4 as specified (the M7
  patterns are not in the duty regex, so the indemnity test is
  not blocked — the safe direction). If the coordinator rules
  otherwise, the expectation flips to `confidentiality`,
  rival `indemnity`, medium — record the ruling, do not
  silently change the test.
- **H17 — indemnity under a Confidentiality heading (heading
  pin).** "17.1 The Supplier shall indemnify and hold harmless
  the Buyer for any third-party claim that comes from the
  disclosure of the Confidential Material." → `indemnity`.
  (Heading "Confidentiality" must not contribute; no M7 arm
  matches.)
- **H18 — premises / general restriction.** "11.1 The Tenant
  shall not use the premises for any trade or business, and
  shall keep the premises to itself." → `other`. (Arm 1's
  "keep … to itself" about premises: if the arm fires here,
  the arm needs an information-object anchor — report it,
  do not reword the case.)
- **H19 — cap-plus-treat two-duty clause (doc 37 §3(i)
  regression pin).** → `liability_cap`, override False.
- **H20 — exceptions fragment.** "2.5 This duty does not extend
  to information that is already public or that the Receiving
  Party already knew." → `other`. (No arm matches; the
  exceptions sentence alone is not a secrecy duty.)

### 4.3 Corpus requirements for the next round (workstream D)

The fresh R3 corpus already contains, as DEV material: the ten
paraphrase shapes in a new voice with new objects; the 8 HN
families; both-provisions clauses in both orders (H15/H16
analogues are *not* in the current corpus — add them to the
next round's DEV design); the H2/H3/H6 contest cases (DP
"protect from being seen", DP keyword-evading paraphrase, IP
"use-only + copy") as DEV hard negatives; and the H13/H14
cross-sentence splits. The R2 corpus's hard-negative families
(indemnification for confidentiality breaches, hold-harmless
involving confidential information, losses from disclosure,
liability caps affecting indemnification, "Confidential Material"
defined terms, misleading headings) carry over as regression
families. Nothing in this list is TEST material and nothing here
tunes on TEST.

## 5. Trade-offs and open risks

- **R1 — Same-clause vs same-sentence conjunction (principal
  residual risk, inherited from M1).** M7's two conjunction arms
  (use-only, give-back) evaluate both halves within one clause
  with no sentence guard — the same limitation doc 33 §2.6
  records. H13/H14 show the hole concretely: two halves about
  different objects in one clause would be credited. Mitigations
  available to C2: same-sentence scoping (needs a sentence
  splitter the classifier does not currently have — a new
  component, not a regex tweak), or an object-agreement
  requirement (the object of the second half must corefer to the
  object of the first — "of them" / "of it" anaphora, which is
  how the attested shapes are written). Neither is recommended
  blind: H13/H14 attestation (or non-attestation) on the next
  corpus decides. If the next corpus attests H13-style splits in
  real drafting, same-clause conjunction must not ship as
  specified for those arms.
- **R2 — The IP-pair contests (H5, H6).** A licence clause with
  the full use-only conjunction, or with "shall not publish …
  anywhere", is genuinely ambiguous between the taxonomy's ip
  and confidentiality readings. The recommendation (expected
  `ip`) rests on the operative-subject reading (the clause's
  subject is the licence restriction), but a founder/QA reviewer
  could reasonably read it the other way. Whichever way C2's
  implementation falls, the outcome must be reported as a
  measured decision with the FP/FN cost stated, not absorbed
  into a rewritten test. The arm-8 secondary arm exists to be
  dropped on this evidence (§3.2).
- **R3 — The DP keyword-evading paraphrase (H3).** The DP guard
  reads the data_protection scored row; a DP clause whose
  wording evades every DP keyword ("information about staff"
  instead of "personal information"/"personal data") is
  invisible to the guard, and arm 3 will credit it. This is the
  principal residual FP direction for M7, and it is *not*
  fixable inside the classifier without a DP paraphrase
  mechanism of its own (which would need its own corpus
  attestation). The honest statement is: M7's DP protection is
  exactly as strong as the DP keyword list, and no stronger.
- **R4 — Window margins are thin (n=2 per shape).** Each arm's
  window is grounded in two attestations with ~10 chars of
  margin (§1.3). A TEST variant with a longer object noun phrase
  (a four-item list where DEV has three) could exceed the
  window and miss — the P2 test case exists to make that failure
  loud. The freeze doc §4 shape identity is about shapes, not
  word counts; if TEST object lists run longer than DEV's, M7
  under-recovers. C2 should measure the TEST-adjacent risk by
  reporting the longest attested gap per arm against its window,
  not by assuming the margin holds.
- **R5 — Synthetic-voice attestation only.** The zero-collision
  record is over 1,128 clauses from one generator family
  (four synthetic voices). It proves the arms are precise *on
  those voices*, not safe in general drafting. Real-world
  paraphrases outside the nine arms ("without consent",
  "ensure staff do not", "hold … in confidence" with no stem)
  will still miss — that is the correct trade for this round
  (doc 38 R10: the cost of a miss is one FN; the cost of a
  systematic mislabel is a new confusion direction), but it
  must not be reported as general robustness.
- **R6 — The medium cap is reused plumbing, not new plumbing.**
  M7 reuses the v6 sole-credit return path, so the cap depends
  on C2 wiring the v7 branch identically (condition 2 → sole
  credit → `True` → medium). If C2 implements the credit as a
  bare score bump without the flag, recovered clauses will
  label high with no rival — the defect's own pathology — and
  the coordinator should record that as a deviation.
- **R7 — Guard lists must not drift.** The DP guard must read
  the data_protection scored row (the same keyword tuple the
  scorer uses). A hand-copied DP vocabulary list will drift —
  the R2 "held"/"treats" lesson applies in reverse.
- **R8 — Inheritance knock-on.** Fixing twenty clauses changes
  the score-0 inheritance neighbourhood: in other corpora a
  score-0 sibling could newly inherit `confidentiality` from a
  recovered clause. C2 must check DEV e2e FP counts, not assume
  zero (doc 38 R8). On R3 DEV the predicted effect is the
  opposite (3 FPs fall away, §2.2) — verify, don't assume.
- **R9 — The 18/18 prediction assumes the TEST annotation
  structure mirrors DEV's.** The freeze doc §4 establishes shape
  identity; it does not publish TEST's annotation-to-clause
  mapping (and this doc does not ask for it). If TEST attaches
  its CS annotations differently — e.g. r01 on a c04 shape —
  the recall arithmetic changes even if every clause labels
  correctly. The prediction is conditional; the gate measures
  the truth.
- **R10 — Sibling shapes NOT covered.** Stem-less "hold … in
  confidence" (doc 38 R7) still scores 0 under v6 *and* under
  v7 as specified (neither half-A/half-B nor any M7 arm). So do
  "without consent/authority" variants (doc 38 R4) and
  "ensure/require staff not to" enforcement phrasings (doc 38
  R3). Covering any of them needs its own attested arm with its
  own collision analysis — flag for the next round's corpus
  design, not for v7.
- **R11 — The fallback stays rejected; do not re-litigate
  without a rule-layer proposal.** See §2.7.

## 6. Method note, non-goals, and out-of-scope findings

- **No TEST measurement.** No TEST-gated test ran, the R3 gate
  was not re-run, no TEST label, threshold, or corpus file was
  changed, and no TEST clause text was read. TEST numbers in this
  doc are *predictions* conditional on freeze doc §4, never
  measurements — and §3.3 labels them as such.
- **No code.** No classifier code was written; the regex sketches
  in §3 are specifications for workstream C2, not implementations.
  No frozen version (v1–v6) was modified or re-derived.
- **No risk-rule change proposed.** The CS-01 partner-loop
  behaviour (§2.7) is described, not changed; changing it would
  be a `m3b-rules-3` revision needing its own authorisation.
- **No threshold, label, or taxonomy change proposed.** The FDP
  bar (≤0.30) and the recall bars are not questioned; no gold
  label was changed or challenged. The 24 missed clauses are
  gold `confidentiality` under taxonomy v0.2 §2.2 (a secrecy duty
  expressed as paraphrase), and the classifier's own duty regex
  agrees 8 of them are secrecy duties (§1.2).
- **Version registry (for C2).** `m2c-rules-7` as the new active
  version; v6 frozen; new unit-test file
  `backend/tests/unit/test_segmentation_m2c_r7.py` (85-test scale
  is the v6 precedent, not a requirement — the §4 list is);
  harness default pins and e2e version strings updated test-only
  (doc 40 §9.5 pattern); diagnostic version gates
  (`segmentation_quality.py` `SAME_LABEL_GUARD_VERSIONS` +
  `FLAG_VERSIONS`) extended to v7 by the coordinator (doc 40
  §9.6 precedent); the frozen TEST gate for R3 is workstream E's
  job on the fresh corpus.
- **Out-of-scope observations (documented, not fixed).**
  (a) The `_classify_v2` score-0 winner artefact (taxonomy-first
  `definitions` at score 0) — handled by the caller's score-0
  branch, which surfaces these clauses as `other` through the
  pipeline; intended behaviour, no action (§1.2, fact 1).
  (b) Section headings in the fresh corpus are misleading in
  both directions by design (indemnity under "Confidentiality",
  confidentiality under "Cover for Loss") — corpus design, not a
  classifier defect; it means the heading keyword point is
  noise on this corpus, but it flips nothing on DEV and fixing
  it is M6, out of scope. No action.
  (c) No security findings: the traced paths are deterministic
  pure functions over clause text; contract text is treated as
  data throughout.

## Appendix — probe evidence (summary)

Probes: `~/workspace/pactscope-r3-scratch/a2-probes/`
(`probe_v6_paths.py`, `census_patterns.py`,
`gaps_and_refined.py`, `sim_m7.py`, `generic_family.py`,
`dump_dev.py`, `dump_hn.py`, `cs_annotations.py`).
All probes read DEV material only (R3 DEV-only extract; older
manifests filtered to `split == 'dev'` before any clause text
was touched).

- **v6 decision paths (real code, 289 R3 DEV clauses):**
  conf-gold 4 correct, 16 → `definitions` (score 0), 2 → `ip`,
  2 → `payment`. Duty regex matches 8/24 conf-gold, 0/265
  other clauses. Half-A 6 (all conf), half-B 0. Heading
  "Confidentiality" on 12 clauses: 6 conf + 6 indemnity.
  "Cover for Loss" on 12: 6 conf + 6 indemnity.
- **Candidate-pattern census (1,128 DEV clauses, 4 splits):**
  every refined M7 arm matches only its target shape, 0
  non-confidentiality hits. Colliding probes that shaped the
  design: `keep … safe` → 6 DP clauses only; `only as` → 6 IP +
  6 DP per R3 split (6–12 per older split).
- **Attested gaps (§1.3):** keep→itself 60/68; hand-over→outsider
  43/50; being-seen 55–69; use→only-for 86/88; private-business
  67/71; regard→as-confidential 27; publish→anywhere 41/47;
  circulate→beyond 47/49; give-back→not-keep-copy 102/114.
- **M7 simulation (real v6 gate + subject override, simulated
  credit):** R3 DEV conf-gold 4/24 → 24/24; 20 label changes,
  all gold-confidentiality, 0 new FPs; R2/R1/m3c DEV 0 label
  changes, 0 FPs; predicted CS recall 18/18 = 1.000;
  recovered rivals None/ip/payment → predicted X-03 trips 0.
- **Gold NDA (fixture `m1/gold-nda.pdf`, 3 pages):** no M7 arm
  fires; the use-only first half alone matches clause 2.2, the
  "not copy" half is absent, so the conjunction does not fire.
- **Generic family (measured):** G1 (modal-not + verb list)
  12 R3 matches, 10/20 missed recovered, CS 12/18 = 0.667;
  G2 (+ recipient element) CS 8/18 = 0.444.
- **Duty widening (measured):** W1 (regard) 4 matches, W2 (any
  other person) 2 matches, 0 on older DEV; marginal CS lift
  +2 annotations → 4/18 = 0.222; marginal value beyond M7: 0.
