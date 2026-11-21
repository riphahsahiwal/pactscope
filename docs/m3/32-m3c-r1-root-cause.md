# M3-C-R1 · 32 — Root cause: indemnity clauses labelled confidentiality

- **Status:** diagnosis only. No code, test, label, or threshold changed.
- **Owner workstream:** A (root-cause analysis)
- **Branch:** `work/m3c-r1-a` (from `work/m3c-r1` @ `ae8b62e`)
- **Date:** 2026-11-21
- **Classifier measured:** `m2c-rules-3` (active). Scoring is identical to
  `m2c-rules-2` (`docs/m3/28` §6), so every finding below applies to v2 too.
- **References:** M3-C completion report
  (`~/workspace/your_files/pactscope-m3c-completion-report-2026-11-21.md`)
  §5/§6/§8/§10; `docs/m3/28` (v3 fix); `docs/m3/27` §7 (corpus artefacts);
  `docs/m2/01` §4/§5/§15/§16; `docs/m2/02` §2.2/§2.9/§2.10/§3.1/§4.1;
  `docs/m3/31` (X-03 proposal). Results JSON:
  `~/workspace/pactscope/.tmp/m3c-eval-results.json`.
- **Method:** real extraction (`parse_document`) + real
  `segment_document(..., classifier_version="m2c-rules-3")` on the fixture
  files, matched to gold clauses by exact span; per-type keyword scores
  from `_score_types` / `_classify_v2`; per-FP/FN records from the results
  JSON. Probes in `/tmp/r1a_probe*.py` (scratch, not in the repo). No
  pytest gate runs (nothing changed, nothing to gate).

## 0. Plain-English summary

The segmenter reads each clause and adds up keyword points for every
label. The failing indemnity clause says, in plain words, "Party A will
cover Party B for any losses from using the Confidential Material."
That sentence gives indemnity one point (for the verb "indemnify") and
confidentiality one point (for the word "Confidential" in "Confidential
Material", which is just the name of the thing the loss came from — not
a secrecy duty). One point each is a tie. The tie is broken by a fixed
list order, and confidentiality sits above indemnity on that list, so
confidentiality wins. Every time. In all twelve contracts, the same
clause, the same tie, the same wrong winner.

That one wrong label does double damage. The indemnity rules never see
the clause, so the indemnity findings are never made (12 missed on
TEST). And the confidentiality rules do see it, and correctly fire on
what they are shown — producing 12 false alarms that push the
confidentiality false-discovery rate to 0.400, over the 0.30 bar. The
liability-cap rules are hit a third way: they need the indemnity clause
as a partner, and with it mislabelled they either give up or fire on
the wrong partner clause (17 missed on TEST).

The good news for the fix round: the classifier already knows it is
unsure. On every one of these clauses it records indemnity as the
runner-up ("rival") and caps confidence at medium. But that runner-up
is thrown away when the clause is saved to the database, so the risk
engine can never see it. And a fix that only surfaces the runner-up
would stop the false alarms but would not recover a single missed
indemnity finding — the label itself has to be fixed. Two candidate
label fixes are evidenced on DEV below (an operative-effect subject
test, and a secrecy-duty requirement for the confidentiality keyword),
and a probe pattern separating the two labels fires on 8/8 indemnity
clauses and 0/455 other DEV clauses across both corpora.

## 1. The pivot clause: `m3c-nda-02-c19`, full decision-path trace

Gold label `indemnity`; segmented `confidentiality`, confidence
`medium`, rival `indemnity`, uncertainty flags `[]`. It is one of six
identical-shape clauses (one per TEST contract, `*-c19` in all six);
the DEV set has the same six (`m3c-*-01-c19`).

### 1.1 The text

> **Heading:** `COVER FOR LOSS`
>
> **Body:** "The Receiving Party shall indemnify and hold harmless the
> Disclosing Party for any and all losses howsoever arising from the
> use of the Confidential Material. The Receiving Party shall bear its
> own costs of any claim."

(The numbered contracts carry the same body under heading
`7. Cover for Loss` / clause number `7.1`; the unnumbered PDFs carry
`COVER FOR LOSS` with no number. The decision path is identical in
both forms — verified on `m3c-nda-01-c19` and `m3c-nda-02-c19`.)

### 1.2 Every signal that fired

| Signal | Value | Points |
|---|---|---|
| Heading `COVER FOR LOSS` — any keyword, any type | none (`cover`, `loss` are not keywords) | 0 |
| Body `indemnify` — `indemnif` stem (`indemnity` type) | 1 body word hit | **indemnity 1** |
| Body `Confidential Material` — `confidential` stem (`confidentiality` type) | 1 body word hit | **confidentiality 1** |
| Body `hold harmless` | not a keyword | 0 |
| Body `any and all losses howsoever arising` | not a classifier signal (it is an IS-01 rule trigger, not a keyword) | 0 |
| Body `bear its own costs of any claim` | no keyword (`claim` alone matches nothing; `raise a claim` needs `raise`) | 0 |
| Body `indemnity` (noun) | absent from this clause (only the verb `indemnify` appears) | 0 |

No other type scores. No subject-test override fires: `_subject_override`
(`segmentation.py:1385`) has eight tests (force majeure, renewal,
notices, ip, assignment, carry-out, delivery-vs-payment,
termination-vs-payment) and **no test for indemnity at all**.

### 1.3 Scores, tie-break, confidence, rival

`_classify_v2` (`segmentation.py:1497`) returns
`('confidentiality', 1, rival='indemnity', overridden=False)`. The
winner key is `(score, heading_hit, -index)` in taxonomy order
(`CLAUSE_TYPES`, `segmentation.py:192`): confidentiality scores
`(1, 0, -1)`, indemnity scores `(1, 0, -9)`. Scores tie, heading hits
tie at 0, so the earliest type in taxonomy order wins —
confidentiality (index 1) over indemnity (index 9). The runner-up
score (1) equals the winner's score, so a rival is recorded
(`_classify_v2` rival rule: tie OR runner-up ≥ 2). Because a rival is
present, confidence is capped at `medium`
(`segment_document`, `segmentation.py:2375`) — never `high`, per
taxonomy §5.3. No uncertainty flag fires: the clause is short, has no
clean-sentence joints, no page span, no ambiguity.

### 1.4 What the two CS false positives are

Both come from the risk rules reading the wrong label and behaving
correctly on it (results JSON, TEST `false_positives`):

- **CS-03 alone** (`m3b-confidentiality_survival-03`, severity low,
  evidence `[c19]`): CS-03 fires on any `confidentiality` clause
  stating no exceptions pattern (`risk_rules.py:2527`). c19 states no
  exceptions pattern, so it fires. Under its gold label the rule
  would never have iterated it.
- **CS-01 paired with the survival clause** (`m3b-confidentiality_survival-01`,
  severity medium, evidence `[c19, c39]`): CS-01 fires on a
  `confidentiality` clause with no survival pattern that no survival
  clause lists (`risk_rules.py:2414`). c19 has no survival pattern,
  and the survival clause c39 lists Clause 2.1 and 2.3 only, so it
  fires. CS-02 does **not** fire on c19 (it needs a survival pattern
  in the body, `risk_rules.py:2471`).

Each of the six TEST `c19` clauses produces exactly these two FPs:
6 × 2 = 12, all the confidentiality false positives on TEST. The DEV
set is identical: 6 contracts × 2 = 12 CS FPs, all citing `c19`.

### 1.5 What the same mislabel costs elsewhere (TEST records)

- **Indemnity scope, 12 FNs, all citing c19.** IS-01/IS-03 iterate
  `of_type("indemnity")` only (`risk_rules.py:1479,1605`) — c19 is
  invisible to them. IS-02 (`risk_rules.py:1519`) is a two-clause
  rule `[indemnity, cap]`; its gold annotations `[c18, c19]` are FN
  for the same reason. c19 alone accounts for 2 indemnity FNs per
  contract (one single-clause, one paired with the cap clause).
- **Liability cap, 17 FNs, all citing c19.** LC-03 (`risk_rules.py:1339`)
  and LC-04 (`risk_rules.py:1389`) both need `_uncapped_indemnity`
  (`risk_rules.py:1327`): the first `indemnity`-labelled clause with
  no cap amount. In the four non-reciprocal contracts there is no
  other indemnity clause, so it returns `None` and both rules abstain
  (A-02) for every cap clause — gold annotations `[cap, ind]` and
  `[pay, cap, ind]` are FN. In the two reciprocal contracts
  (service-02, franchise-02) it returns the correctly-labelled second
  indemnity `c20` instead, so LC-03/LC-04 **fire on the wrong
  partner**: the emissions `[c17, c20]`, `[c18, c20]`,
  `[c12, c18, c20]` do not match the gold keys `[c17, c19]`,
  `[c18, c19]`, `[c12, c18, c19]` — the gold stays FN and the
  emission counts as FP. Those are the 5 liability-cap "rule-error"
  FPs on TEST (and the same 5 on DEV): correct rules, correct labels
  on the clauses cited, wrong evidence set — caused upstream by the
  c19 mislabel, not by a rule defect.

## 2. The 8-point inspection

### 2.1 Keyword and heading signals

The indemnity keyword set (`_KEYWORD_RULES_V2`, `segmentation.py:533`)
is exactly two stems: `indemnif` and `indemnity`, both single words
(weight 1 each in the body). The confidentiality set is
`confidential`, `non-disclosure`, `proprietary information`, `secret`.
On the failing clauses the only hits are `indemnif` (from "indemnify")
and `confidential` (from "Confidential Material") — one point each.
The heading contributes nothing in any failing clause: "Cover for
Loss" contains no keyword for any type, in either its numbered
(`7. Cover for Loss`) or unnumbered (`COVER FOR LOSS`) form. The
control case proves the point: the second indemnity clause `c20`
("shall indemnify and hold harmless the Provider for all claims
arising from the Customer's breach") names no Confidential Material,
scores indemnity 1–0 with no rival, and labels correctly in both
contracts that have it (service-01-c20 `high`, franchise-01-c20
`medium` — medium only because the unnumbered form has no number).

### 2.2 Operative-text signals

The classifier has **no operative-phrase signal for indemnity**. The
clause's operative content — the promise to cover loss — is expressed
by "shall indemnify and hold harmless … for any and all losses", and
none of "hold harmless", "any and all losses", "howsoever arising",
or "bear its own costs" is a keyword. The only indemnity evidence the
classifier can see is the single verb stem. By contrast the
confidentiality point comes from a defined term used as the *object*
of the loss ("losses … from the use of the Confidential Material"),
not from any secrecy duty: the clause contains no "keep … confidential",
no "must not disclose", no duration, and no exceptions — nothing in
taxonomy §2.2's inclusion list. The classifier cannot tell an
operative verb from a topic noun, because no subject test exists for
this pair (see §1.2). A probe pattern for the operative cover-promise
("indemnify / hold harmless … loss / claim / cost / liability" within
60 characters) fires on 8/8 indemnity-gold clauses and 0/455
non-indemnity DEV clauses across both corpora (m3c 0/259, R2 0/196) —
the operative signal exists in the text; the classifier does not look
for it. Conversely, a secrecy-duty verb ("keep … confidential/secret",
"must/shall not disclose/reveal/use/share") is present in 18/18 m3c
and 12/12 R2 confidentiality-gold clauses — the confidentiality side
of the distinction is equally detectable.

### 2.3 Conflicting keyword matches

The conflict is a 1–1 tie, and it is the *whole* story on this corpus:
every failing clause is exactly confidentiality 1 vs indemnity 1,
with no other type scoring. Measured on the real segmenter:

- m3c DEV: 6/6 failing clauses at 1–1 (all `c19`).
- m3c TEST: 6/6 at 1–1 (trace only, same shape).
- R2 DEV: the same tie appears once more (`m3b-r2-nda-01-c12`,
  "will indemnify … for any and all losses howsoever arising from
  the use of the Confidential Material", confidentiality 1 vs
  indemnity 1), plus a second indemnity tie with a different rival:
  `m3b-r2-supply-01-c16` scores delivery 1 ("failure to deliver
  the Goods") vs indemnity 1 ("indemnify") — the loss trigger names
  a delivery failure, and delivery wins the tie by taxonomy order
  (index 6 < 9). The mechanism generalises: any single topic word
  in the loss trigger ties with the single indemnity verb, and
  taxonomy order picks the topic.

No failing clause is a close contest with a margin (e.g. 2–1); all
are exact ties. No failing clause has a heading hit for either side.

### 2.4 Label ranking and tie-breaking

The R2-audit finding (heading text counted twice, ties resolving by
taxonomy order) is **half still present in v3, and the half that
matters here is the taxonomy-order tie-break**:

- **Taxonomy-order tie-break: present and decisive.** The winner key
  `(score, heading_hit, -index)` (`_classify_v2`, `segmentation.py:1497`)
  resolves the 1–1, 0–0 tie for confidentiality because it precedes
  indemnity in `CLAUSE_TYPES`. This is the proximate decider on all
  12 failing clauses in m3c and both indemnity ties in R2 DEV. The
  heading tie-break cannot help: both heading hits are 0.
- **Heading counted twice: present, but only for body-like headings,
  and it does NOT decide c19.** `_classify_v2` scores the body as
  `operative_text(content, heading)` (`risk_text.py:173`): a genuine
  title heading is stripped from the body, so it scores once (in the
  heading region). "Cover for Loss" / "COVER FOR LOSS" is a genuine
  title by every `is_title_heading` test (`risk_text.py:144` — ≤40
  chars, no period, no finite verb, under half the clause, followed
  by a line break), so it is stripped and counted once — and it
  carries no keyword anyway. Verified: `operative_text` on both c19
  forms removes the heading. The double count survives only where the
  stored heading is body-like (a whole first sentence, which
  `operative_text` returns unchanged by design — the R1 heading-strip
  lesson). Measured consequence on DEV: `m3c-service-01-c11`
  (termination, gold) stores the whole clause as its heading; "pay"
  then scores 1 (heading) + 1 (body) = 2, reaching the rival
  threshold and recording rival `payment` on a correctly-labelled
  clause — a spurious rival that would trip X-03 (see §2.5/§4). The
  R2 analogue is `m3b-r2-service-01-c15` (liability_cap → payment):
  heading = whole clause, payment 4 (2 heading + 2 body) vs
  liability_cap 2 (1 + 1) — the double count amplifies the margin
  but does not flip the winner there. So: double-counting is real in
  v3, it corrupts rival recording on body-like headings, but it is
  not a cause of the indemnity failures.

### 2.5 Confidence assignment

Every mislabelled indemnity clause carries **medium** confidence —
never high, never low. That is forced: a rival present (or an
override) caps confidence at medium (`segmentation.py:2375`), and all
12 failing clauses carry the rival. Measured distributions on matched
clauses:

- m3c DEV: mislabels 10 medium / 4 low / 0 high (the 4 low are the
  score-0 payment→`other` cases, §5). All matched: 131 high /
  113 medium / 6 low.
- R2 DEV: mislabels 10 medium / 2 high / 0 low. The 2 high-confidence
  mislabels are `non_solicitation` → `term` (`m3b-r2-service-01-c32`,
  `m3b-r2-franchise-01-c33`): a single whole-word "term" in the body
  decides them at high confidence with no rival.

Implication for Option B (confidence proxy, `docs/m3/31`): a
"not-high ⇒ uncertain" rule would catch all 12 c19s on this corpus,
but it is the wrong instrument in both directions. It is *too broad*:
113/250 m3c DEV clauses are medium (and 80/197 on R2 DEV) — abstaining
on all of them suppresses far more correct findings than the 26
clauses X-03 would trip (see §2.6). And it is *too narrow*: it cannot
catch high-confidence mislabels, which exist (2 on R2 DEV). Confidence
is a three-word label; it cannot name the rival pair, so it cannot
distinguish "contested indemnity/confidentiality" from "contested
termination/notices" or "merely unnumbered".

### 2.6 In-memory `secondary_candidate` generation

Rival rule (`_classify_v2`): a rival is recorded when there is an
exact tie, when the runner-up scored ≥ 2, or when a subject test
overrides the keyword winner (the winner is then the rival). A clean
win (margin ≥ 2 over a runner-up below 2) records no rival. A
score-0 clause records no rival. Measured on the real segmenter:

**m3c-eval-1 DEV** (250 matched clauses):

| | n | rival present | rival == gold |
|---|---|---|---|
| Indemnity-gold mislabelled as confidentiality | 6 | 6 | **6** |
| Confidentiality-gold mislabelled as indemnity | 0 | — | — |
| All mislabels | 14 | 6 | 6 |
| Correctly-labelled clauses carrying a rival | 48 | 48 | — (rival ≠ gold by definition) |
| All matched clauses carrying a rival | 54 | 54 | 6 |

**m3c-eval-1 TEST** (trace only, from the recorded gate): 14 matched
mislabels; indemnity→confidentiality 6/6, rival present 6/6,
rival == gold 6/6, all medium. Confidentiality→indemnity 0.

**R2 DEV `m3b-r2-eval-1`** (197 matched clauses, second sample):

| | n | rival present | rival == gold |
|---|---|---|---|
| Indemnity-gold mislabelled (→confidentiality 1, →delivery 1) | 2 | 2 | **2** |
| Confidentiality-gold mislabelled as indemnity | 0 | — | — |
| All mislabels | 12 | 3 | 3 |
| Correctly-labelled clauses carrying a rival | 47 | 47 | — |
| All matched clauses carrying a rival | 50 | 50 | 3 |

So the rival is **always present and always correct on the
indemnity failures** (8/8 across both DEV samples, 6/6 on TEST) — but
it is **not** generally the gold label: only 6/54 (m3c) and 3/50 (R2)
of rival-carrying clauses have the rival as gold. The other 48/47 are
correctly-labelled clauses with a genuine runner-up (the commonest:
termination with rival `notices`, 8 on m3c DEV; renewal/assignment
with rival `notices`; liability_cap with rival `payment`). The rival
is informative exactly when the primary is wrong — which is why
persisting it is necessary but not sufficient: it tells the engine a
clause is contested, not which side is right.

The other 8 m3c DEV mislabels carry **no rival**: 4× payment→`other`
(score 0, low confidence — short payment clauses split from their
heading, docs/m3/27 §7) and 4× `other`→`non_solicitation` (score 0,
inherited label from the "Staff and Severability" section, medium
confidence via the inheritance cap). Those are different mechanisms
(inheritance / no signal), not tie losses, and no rival-based check
can catch them.

**X-03 trip census (primary role, exact `_exclusion_reason`
condition: medium + rival in `_RIVAL_PRIMARY_TYPES` + rival ≠ own
category's primary).** m3c DEV: 26 trips — 6 on mislabelled clauses
(all c19, the intended catches) and **20 on correctly-labelled
clauses** (8 termination + 4 renewal + 7 assignment with rival
`notices`, 1 termination with rival `payment`). R2 DEV: 21 trips —
2 mislabelled, 19 correct. Finding-level cost on m3c DEV (gold
annotations citing the 20 correct-trip clauses): 12 annotations —
9 termination_rights (primary-role loss) and 1 change_of_control
(c11 as second clause; rival `payment` ≠ `assignment`); the 2
limitation_period citations are exempt because their rival
(`notices`) *is* that category's primary. Projected DEV outcome if
X-03-as-designed were the only change (arithmetic on the recorded
FP/FN lists, **not** a measured engine run): CS FPs 12 → 0
(FDP 0.400 → 0.000), TP 153 → 143, FP 18 → 6, FN 41 → 51,
P 0.960 / R 0.737 / FDP 0.040. The per-category FDP bar would pass
on the letter — while losing 10 correct findings and leaving
indemnity recall at 0.250 and liability_cap recall at 0.414. X-03 is
a precision guard, not a fix for the binding failure.

### 2.7 Source clause type passed to risk rules

The rules read exactly one label source: the persisted
`clause.clause_type`, via `_Ctx.by_type` (`risk_rules.py:880-901`)
and `of_type()` (`risk_rules.py:900`). Every rule in the three
affected families iterates it and nothing else: IS-01/02/03 iterate
`of_type("indemnity")`; CS-01/02/03 iterate
`of_type("confidentiality")`; LC-03/LC-04 iterate
`of_type("liability_cap")` and take their partner from
`of_type("indemnity")` / `of_type("payment")`. No rule re-reads
clause text to second-guess the label, and no other label source
exists in the engine. The verifier's gate check (`analysis.py:332-362`)
mirrors `_exclusion_reason` exactly. This is why a single upstream
mislabel propagates without any downstream resistance: the engine
trusts the label completely.

### 2.8 Multi-clause rules dependent on the correct indemnity label

| Rule | Pattern (gold clause sets) | How the c19 mislabel breaks it |
|---|---|---|
| LC-03 (`risk_rules.py:1339`) | `[cap, first uncapped indemnity]` | `_uncapped_indemnity` finds no indemnity (non-reciprocal) → A-02 abstain; or finds `c20` (reciprocal) → fires on wrong partner, gold FN + FP |
| LC-04 (`risk_rules.py:1389`) | `[cap, indemnity, first payment clause]` | Same as LC-03 (needs the same `_uncapped_indemnity`); gold `[c12, c18, c19]` FN on every contract |
| IS-02 (`risk_rules.py:1519`) | `[indemnity, last cap clause]` | Iterates indemnity clauses only; c19 invisible → gold `[c18, c19]` FN |
| IS-01 / IS-03 (`risk_rules.py:1479,1605`) | `[indemnity]` (single clause) | Same invisibility → FN (IS-01+IS-03 merge into one annotation per clause set) |
| CS-01 (`risk_rules.py:2414`) | `[confidentiality, last survival clause]` | **Inverted:** c19 wrongly enters the pattern → FP `[c19, c39/c40]` |
| CS-03 (`risk_rules.py:2527`) | `[confidentiality]` (single clause) | **Inverted:** c19 wrongly enters → FP `[c19]` |

The recorded nda-02 spans from the completion report §6 are exactly
these patterns: `c17+c19` (LC-03), `c12+c18+c19` (LC-04),
`c18+c19` (IS-02). Every liability_cap FN on TEST (17/17) and every
indemnity_scope FN (12/12) cites c19; on DEV it is 29/41 FNs (17 LC +
12 IS). The remaining FNs are segmentation losses, not
classification: 12 on DEV (ip/governing_law/payment in saas-01 /
franchise-01, the page-3 modal-pitch merges, docs/m3/27 §7) and 8 on
TEST (franchise-02 merges + nda-02 payment c14).

## 3. Ranked root causes

1. **No operative-effect test for the indemnity/confidentiality pair
   — the decisive cause.** The classifier's only indemnity evidence
   is a verb stem, and its only confidentiality evidence on these
   clauses is a defined-term noun. Keyword arithmetic equates them
   (1–1), but taxonomy §3.1 step 2 / §4.1 requires the decision by
   operative effect ("what would the agreement lose if this provision
   were removed?") — a promise to cover loss vs a secrecy duty. The
   eight existing subject tests (`_subject_override`) cover other
   pairs and this pair has none, so the operative test is never
   applied. Evidence: §1.2 table; the cover-promise probe separates
   the labels 8/8 vs 0/455 on DEV.
2. **The taxonomy-order tie-break decides the tie for the wrong
   label.** With scores and heading hits tied, `-index` picks
   confidentiality (index 1) over indemnity (index 9). The order is
   arbitrary with respect to this pair — it is the taxonomy's
   listing order, not an evidentiary ranking. Evidence: §1.3; the
   same tie resolves the other way for no pair on this corpus
   (no confidentiality→indemnity mislabel exists in either sample).
3. **The `confidential` stem fires on a defined term with no
   secrecy-duty requirement.** "Confidential Material" is a defined
   term (defined in §1 of every contract) naming the subject matter
   of the loss. The stem treats that mention as confidentiality
   evidence of the same weight as a secrecy duty. Evidence: the
   single confidentiality point on every failing clause comes from
   that defined term; all 30 confidentiality-gold clauses across
   both DEV samples carry a secrecy-duty verb, so the distinction is
   available in the text.
4. **The indemnity side has only one point of evidence, and its
   heading carries none.** "Cover for Loss" contains no keyword;
   "hold harmless" and the broad loss trigger are not keywords; the
   noun "indemnity" does not appear in the failing bodies. The
   clause's operative content is richer than its keyword score (one
   verb stem). Evidence: §2.1/§2.2; the ind_b control (no topic word
   → 1–0 clean win) shows the failure needs only one stray topic
   word to appear.
5. **The recorded contest is discarded at persist, so the engine
   cannot act on it.** `secondary_candidate` is populated in memory
   (`segmentation.py:2400`) but the persist path
   (`clause_service.py:221`, `Clause` model `tables.py:257`) has no
   such column, and the X-03 check reads it with `getattr`
   (`risk_rules.py:1001`, `analysis.py:362`) so it is always `None`
   on persisted rows — X-03 cannot fire, in the engine or in the
   verifier's gate check (both code comments say so). The only
   surviving trace is `medium` confidence, which is too coarse
   (§2.5). Evidence: §2.6 census; X-03 trip projection.
6. **Contributing, not causal for c19: body-like headings double-count.**
   Where the stored heading is a whole first sentence, its words score
   in both regions, inflating scores and manufacturing rivals (c11:
   spurious `payment` rival on a correct termination clause; R2 c15:
   margin amplified 4–2). It does not decide c19 (genuine title,
   counted once, no keywords), but any fix that relies on score
   margins or rival thresholds inherits this distortion. Evidence:
   §2.4.

## 4. Candidate fix mechanisms for workstream C (ranked)

Stated generally, over clause text — never over TEST wording. Expected
effects are measured on DEV (m3c DEV, checked against R2 DEV); TEST
numbers are quoted only as the already-recorded gate outcome, never as
tuning evidence.

1. **Indemnity subject test (new `_subject_override` test, same shape
   as the existing eight).** Rule: when a clause's operative text
   contains a promise by one party to cover the other party's
   loss / claims / costs (operative verbs "indemnify", "hold
   harmless", "cover … against/for … loss/claim", with the loss,
   claim, cost, or liability as the object), the label is `indemnity`
   — regardless of a defined-term mention of confidential material
   or other topic words in the loss trigger. It should fire only
   when the cover-promise is the clause's operative subject (first
   operative sentence / main verb), and only when the keyword winner
   is a type other than indemnity. Expected effect: fixes the 6 DEV
   + 2 R2 DEV indemnity mislabels (all carry the pattern); recovers
   IS recall and the LC-03/LC-04 second clause; removes the 12 CS
   FPs at source. Risk: the hard negatives it must survive are
   (a) a genuine confidentiality clause that also states a
   cover-promise for breach of the secrecy duty — the
   operative-subject guard (first operative sentence) must keep
   those confidentiality; (b) a liability_cap clause that caps an
   indemnity (taxonomy §4.1 worked overlap — "liability under the
   indemnity in clause 7 is limited to …") — a cap statement must
   not trigger the test; (c) a warranties clause whose remedy is
   covering an IP-infringement claim — taxonomy §2.11 says that
   promise *is* indemnity, so the test firing there is correct, but
   the boundary with a pure quality promise must be kept; (d) an
   indemnity whose loss trigger names another type's topic word
   (delivery failure, IP infringement, personal data — the R2
   supply-01-c16 shape) — the test must beat delivery/ip/
   data_protection topic words too, not only confidentiality.
2. **Secrecy-duty requirement for `confidential` stem credit.**
   Rule: the `confidential` keyword counts only when the clause
   also states a secrecy duty (a "keep … confidential/secret" duty
   or a "must/shall not disclose/reveal/use/share" prohibition);
   a bare defined-term mention ("Confidential Material",
   "Confidential Information" as a noun phrase naming subject
   matter) without such a duty scores nothing for confidentiality.
   Expected effect: the failing clauses drop to confidentiality 0
   vs indemnity 1 — a clean win, no tie, no rival; fixes the same
   12. DEV evidence: 18/18 m3c + 12/12 R2 confidentiality-gold
   clauses carry a secrecy-duty verb, so the requirement does not
   cost genuine confidentiality recall on DEV. Risk: (e) a genuine
   confidentiality clause whose secrecy duty is phrased without
   those verbs (e.g. "The Receiving Party owes a duty of confidence
   in respect of …", "shall safeguard …") — the duty-verb list must
   be built from DEV attestation, not assumed; (f) the long-object
   gap (c04: "keep the … price lists and customer lists confidential"
   spans a line break and ~60 characters — any window must cross
   newlines and cover the object list); (g) interaction with the
   definitions clause that *defines* "Confidential Material" — it
   must stay `definitions` (it does today via "means" hits; the
   change must not disturb that). Either mechanism 1 or 2 alone
   fixes the failure; doing both is defence in depth but the two
   must be measured independently so their interaction is visible.
3. **Tie-break by operative verb on 1–1 ties.** Rule: when the top
   two scores tie at 1–1 with no heading hit, prefer the label whose
   matched keyword is the operative verb of the clause's first
   operative sentence over a label whose keyword is a noun-phrase
   topic mention. Expected effect: fixes the same ties as (1),
   including the R2 delivery tie; leaves non-tie close contests
   untouched (they keep their recorded rival for X-03). Risk: needs
   a definition of "operative verb" robust enough not to reintroduce
   the R1 heading-strip problem; hard negatives are the existing
   1–1 ties that resolve correctly today — c09/c38 (termination /
   assignment vs `notices`, where the operative verb *is*
   termination / assignment, so they still resolve correctly) — the
   mechanism must be validated against every DEV 1–1 tie, not only
   the failing ones.
4. **Persist `secondary_candidate` (Option A, `docs/m3/31`) + enable
   X-03.** Precision guard only. Expected effect (projected DEV
   arithmetic, §2.6): CS FDP 0.400 → 0.000, but indemnity recall
   stays 0.250, liability_cap recall stays 0.414, and ~10 correct
   findings (9 termination_rights + 1 change_of_control) are put at
   risk. Ranked below the label fixes because it trades recall for
   precision and leaves the binding recall failure untouched. Risk:
   the rival is recorded on 48 correctly-labelled DEV clauses; the
   X-03 condition as written trips on 20 of them (mostly rival
   `notices` on termination/renewal/assignment clauses — a
   procedural "written notice" word). Before building it, workstream
   C should decide whether the rival-`notices` trip is acceptable
   or whether the X-03 condition needs the rival to be a
   *contested operative subject*, not any runner-up ≥ 2.
5. **Option B confidence proxy — not recommended.** "Not-high ⇒
   uncertain" would catch the 12 c19s (all medium) but would abstain
   on 113/250 m3c DEV clauses (vs 26 X-03 trips), cannot name the
   rival pair, and misses high-confidence mislabels entirely (2 on
   R2 DEV). If used at all, use it only as a stop-gap with its own
   evaluation; it is not X-03 and must not be described as such
   (`docs/m3/31`).
6. **Considered and ranked last: re-weight the `indemnif` stem to 2.**
   Fixes the tie by brute force (indemnity 2 vs confidentiality 1),
   but the blast radius is unmeasured: any clause that merely
   mentions indemnifying (e.g. a liability_cap clause citing "the
   indemnity in clause 7", or a confidentiality clause noting an
   indemnity for breach) would gain 2 indemnity points. The subject
   test (1) achieves the same fix with the operative-subject guard;
   prefer it.

Also noted for workstream C, not a fix mechanism: the heading "Cover
for Loss" carries no signal, but adding a heading keyword for it is
not recommended — "cover" is generic (insurance cover, "cover" as a
verb elsewhere) and the operative-verb test is strictly better
evidence.

**Hard-negative shapes the chosen mechanism must survive** (derived
from the two DEV corpora and taxonomy §2/§4.1 — the R1 authorisation
§4 hard-negative list was not provided to this workstream; workstream
C must check the chosen mechanism against that list before building):
(a)–(g) above, plus (h) the R2 liability_cap→payment shape (a cap
clause whose exception sentence names "fees payable" — any
indemnity test must not disturb the payment/liability_cap contest,
where the rival is already correct and X-03 is the right guard);
(i) the severability inheritance shape (score-0 clauses inheriting a
section label — a subject test must not fire on a clause with no
operative content of its own); (j) the short-payment-clause shape
(score 0, `other`/low — same guard as (i)).

## 5. Non-goals (what was not found / could not be established)

- **No TEST tuning.** Fix mechanisms are stated generally and
  evidenced on DEV (m3c DEV + R2 DEV). TEST numbers are quoted only
  from the already-recorded gate outcome to trace mechanisms, never
  as a basis for a rule.
- **No threshold, label, or taxonomy change proposed.** The FDP bar
  (≤0.30) is not questioned; no gold label was changed or challenged.
  All 12 failing clauses are gold `indemnity` under taxonomy v0.2
  §2.10 (a promise to cover loss), and the classifier's own rival
  agrees.
- **No engine run with X-03 enabled.** The §2.6 projection is
  arithmetic on the recorded FP/FN lists under a stated assumption,
  not a measured run. Workstream C/D must measure it if X-03 is
  built.
- **No R2 TEST measurement.** The second sample is R2 DEV only; R2
  TEST was not touched.
- **The page-3 modal-pitch merge mechanism was not investigated.**
  The 12 DEV / 8 TEST FNs that do not cite c19 are segmentation
  losses (merged LAW AND DISPUTES / IP sections, docs/m3/27 §7);
  they are attributed here, not root-caused — that is extraction /
  segmentation work, not classification.
- **The R1 authorisation §4 hard-negative list was not available to
  this workstream.** §4's shapes are derived from the corpora and
  the taxonomy instead; the coordinator should confirm the chosen
  mechanism against the actual §4 list.
- **First-line indent, multi-column, and other unhandled layout
  signals were not examined** (docs/m3/28 §8) — out of scope for a
  classification diagnosis.
- **Whether the 1–1 tie shape occurs in real-world drafting** (as
  opposed to these synthetic corpora) was not established — the
  corpora are synthetic by construction, and the fix mechanisms are
  justified on the operative-effect principle (taxonomy §3.1/§4.1),
  not on corpus frequency.
- **No security findings.** Per the supporting `security-review`
  skill (HIGH-confidence findings only): no vulnerability was
  identified in the code paths traced — the classifier and rules are
  deterministic pure functions over fixture text; contract text is
  treated as data throughout. Nothing to report.
