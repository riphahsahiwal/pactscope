# M3-C-R2 · 33 — Root cause: the v4 secrecy-duty gate silences confidentiality

- **Status:** diagnosis only. No code, test, label, or threshold changed.
- **Owner workstream:** B (root-cause analysis)
- **Branch:** `work/m3c-r2-b` (from `work/m3c-r2` @ `17fab58`)
- **Date:** 2026-11-22
- **Classifier measured:** `m2c-rules-4` (active). The v3 baseline is
  `m2c-rules-3`, frozen and selectable.
- **References:** M3-C-R1 completion report
  (`~/workspace/your_files/pactscope-m3c-r1-completion-report-2026-11-21.md`)
  §2/§5/§7/§8.3; test-only remediation report
  (`~/workspace/your_files/pactscope-m3c-r1-test-only-remediation-report-2026-11-22.md`)
  §5/§10; `docs/m3/32` (R1 diagnosis method — imitated here);
  `docs/m3/35` (the exact v4 mechanisms, esp. §2.2, §8);
  `docs/m3/33-m3c-r1-evaluation-corpus.md` §5/§7 (TEST clause inventory —
  used ONLY to trace mechanisms already recorded, never to tune);
  `docs/m2/01` §5/§17 (version registry, v4); `docs/m2/02` §2.2/§2.9/§2.10/§3.1/§4.1
  (operative-effect rules).
- **Method:** real extraction (`parse_document`) + real
  `segment_document(..., classifier_version="m2c-rules-4")` on the fixture
  files, matched to gold clauses by exact span / clause number / text;
  per-type keyword scores from `_score_types` / `_classify_v2`;
  per-clause decision traces from the real segmenter; in-memory
  `evaluate_rules` (m3b-rules-3) on the real gold-NDA segmentation for
  the 11→5 finding delta. Probes in `~/workspace/pactscope-r2-scratch/`
  (`probe1_dev_classify.py`, `probe2_real_segment.py`,
  `probe3_gold_texts.py`, `probe4_gold_e2e.py`, `probe5_headings.py`,
  `probe6b_widenings.py`, `probe7_dev_census.py` — scratch, not in the
  repo). NO pytest gate runs (nothing changed, nothing to gate). NO
  frozen TEST evaluation — the `m3c-r1-eval-1` TEST corpus is spent;
  TEST numbers below are quoted only from the already-recorded gate
  outcome (completion report §7), never measured again.

## 0. Plain-English summary

The v4 fix for the R1 indemnity problem added a guard: the word
"confidential" only counts as evidence for the confidentiality label
when the clause also states a secrecy duty — a "keep … confidential"
or "must not disclose" style duty. The guard's list of duty phrasings
was built from the OLD corpora, where confidentiality clauses say
"keep … confidential" and "shall not disclose". The FRESH corpus
phrases the same duty differently: "shall hold the Confidential
Material in confidence" and "shall treat [a long noun phrase] as
confidential". The guard does not recognise either phrasing — "hold"
is not in its verb list, "in confidence" is not in its object list,
and "treat … as confidential" only allows 40 characters between the
verb and the object while the corpus's noun phrases run 43–55
characters (and one has a line break inside the fixed words "as
confidential" itself).

So on a genuine confidentiality clause the guard strips the only
confidentiality point. The clause then scores zero, and the segmenter
falls back to "other" — or, worse, to `term`, because the sentence
"The duty shall run for the term of this Agreement" contains the
whole word "term", which now wins 1–0, at high confidence, with no
rival recorded. The clause emits nothing: the confidentiality rules
never see it, no finding is made, and no abstention is recorded
either — the loss is silent. On DEV, 17 of 24 confidentiality-gold
clauses mislabel under v4 (14 → `other`, 3 → `term`); on the recorded
TEST gate it is 18 of 24 (14 → `other`, 4 → `term`, 6 correct).
Confidentiality-survival recall falls to 0.444 on DEV and 0.333 on
TEST, down from 1.000 under v3 on DEV.

The same mechanism, one clause at a time, explains the gold-NDA
E2E surface: 6 of the 7 confidentiality-labelled clauses stop being
confidentiality under v4, so 6 of the 11 findings vanish — and one
new, wrong-category finding appears, because a re-labelled clause
("required by law to disclose … shall give prompt notice") is now
read as a notices clause and trips a limitation-period rule about
unstated notice methods.

The good news for the fix round: the failure is narrow and the
evidence for the repair is strong. The duty pattern the guard needs
already exists in the text — it is just not in the guard's list. A
simulated widening (hold … in confidence; treat window 40→80;
protect window 40→120; "shall not pass … to any person";
"disclose only the minimum"; "use … only for"; return/destroy of
Confidential Information) recovers 24/24 confidentiality-gold DEV
clauses with ZERO disturbance to any other DEV clause's label, and
5/7 gold-NDA confidentiality clauses, on a 32-clause fresh synthetic
hard-negative set with 31/32 correct. The one residual (a hold-object
of ~80 characters) is fixed by a wider hold window or by matching
the bare phrase "in confidence", both also with zero DEV disturbance.
The indemnity fix is not threatened by the widening: the indemnity
subject test's position guards (the cover-promise verb must precede
any secrecy-duty verb) keep every indemnity hard negative correct
in the same simulation.

## 1. The pivot clause: `m3c-r1-nda-01-c02`, full decision-path trace

Gold label `confidentiality`; segmented `other`, confidence `low`,
rival `None`, uncertainty flags `[]`. It is one of six identical-shape
clauses (one per DEV contract, `*-01-c02` in all six); the TEST set
has the same six (`*-02-c02`), all recorded as → `other`, low, in
the gate outcome (completion report §7).

### 1.1 The text

> **Heading:** `Confidentiality`
>
> **Body:** "2.1 The Receiving Party shall hold the Confidential
> Material in confidence for 6 months after this Agreement ends.
> This duty shall not cover information that is already public."

(The unnumbered PDFs carry the same body under heading
`CONFIDENTIALITY` with no number. The decision path is identical in
both forms — verified on `m3c-r1-nda-01-c02` and
`m3c-r1-franchise-01-c02`.)

### 1.2 Every signal that fired — v3 vs v4

| Signal | v3 points | v4 points |
|---|---|---|
| Heading `Confidentiality` — `confidential` stem | confidentiality 1 (heading) | stripped by the gate (no duty) → 0 |
| Body `Confidential Material` — `confidential` stem | confidentiality 1 (body) | stripped by the gate → 0 |
| Body `hold … in confidence` | not a keyword, not a duty pattern | not a keyword, not a duty pattern |
| Body `This duty shall not cover …` | `cover` is not a keyword; `shall not cover` is deliberately NOT a duty verb | same |
| Body `for 6 months` | not a classifier signal (it is a CS-02 rule trigger) | same |
| Any other type | none | none |

No other type scores under either version. No subject-test override
fires under either version: there is no indemnify verb, no renewal /
notices / ip / assignment / termination pattern.

### 1.3 Scores, tie-break, confidence, rival

`_classify_v2` (`segmentation.py:1704`) under v4:
`_score_types` gives confidentiality 2 (heading 1 + body 1) — then
`_apply_v4_confidentiality_gate` (`segmentation.py:1470`) finds no
`_SECRECY_DUTY_RE` match in the text and re-matches the
confidentiality row excluding the `confidential` keyword, leaving
score 0, heading_hit 0, matched `[]`. Every type now scores 0, so
the winner key `(score, heading_hit, -index)` picks index 0 —
`definitions`, the taxonomy-first type — with score 0 and rival
`None` (`_classify_v2`: `if winner_score == 0: rival = None`).

`segment_document` (`segmentation.py:2590`, the score-0 branch) never
surfaces that `definitions` label: score 0 and not overridden means
"no keyword signal" — the clause is set to `other`, confidence
`low`, and the inheritance branch is tried. c02 is the first clause
of section 2 and its section heading attached to it, so it has no
parent row; the sibling fallback finds no earlier clause with the
same top-level number (2) — c02 IS the first — so nothing is
inherited and the clause stays `other`/`low`/no rival. That is the
whole mechanism for the 14 `other` cases: a score-0 label with
nowhere to inherit from.

Under v3 the same clause scores confidentiality 2 (heading 1 + body
1, the heading word counted twice — once in the heading region, once
in the body, because `operative_text` strips a genuine title heading
from the body but `_score_types` still scores the heading region;
see §2.5) and labels `confidentiality`/`high`/no rival.

### 1.4 What the mislabel costs (DEV, real pipeline)

c02 is the clause behind gold annotation r01 in every contract
(CS-02: a confidentiality clause stating a 6-month survival, below
the 12-month `SURVIVAL_MONTHS` threshold). CS-02 iterates
`of_type("confidentiality")` only (`risk_rules.py:2471`) — c02 is
invisible to it, so r01 is FN in all six DEV contracts (and all six
TEST contracts, per the recorded gate). No other rule sees c02, and
no abstention is recorded for it: CS-01/02/03 never iterate it, so
there is no A-02, no A-01/X-03, nothing in any abstention list.
The loss is visible only as absence.

### 1.5 The second pivot: gold-nda 2.2 — when stripping credit hands the clause to a stranger

Gold-nda clause 2.2 ("The Recipient shall use the Confidential
Information only for the Purpose and shall protect it with at least
the same care as it uses for its own confidential information, and
in any event with reasonable care") shows the other face of the same
mechanism. Under v3 it scores confidentiality 2 (heading 1 + body 1
— the heading here is body-like, the whole first sentence, so the
word "Confidential" scores in both regions) against force_majeure 1
(the bare word "event" in "in any event" is a force_majeure keyword)
and wins 2–1. Under v4 the gate strips both confidentiality points
— the duty regex misses "protect … confidential" across a 55-char
gap (window 40) and "use … only for the Purpose" is not a listed
duty at all — and the clause labels `force_majeure`, confidence
`high`, no rival, on a single stray word. The same shape recurs at
3.1 (EXCLUSIONS → `delivery` on the stray word "fault" in "through
no fault of the Recipient") and 3.2 (→ `notices` on "prompt notice").
Once confidentiality credit is stripped, ANY single stray keyword
decides the clause, at high confidence, with no rival — the
classifier is maximally confident about a label chosen by its
weakest signal. That is the structural hazard the fix must close,
not just the two missing phrasings.

## 2. The 10-point inspection

### 2.1 Why the v4 secrecy-duty regex misses the two phrasings

`_SECRECY_DUTY_RE` (`segmentation.py:1427`) has seven alternatives.
Traced against the exact failing shapes (probe 1 + probe 3, real
segmenter, DEV material):

**"hold … in confidence" — no alternative can match, for two
independent reasons.** The verb list has `keep`, not `hold`; the
object list has `confidential|secret`, not `confidence`. The
failing shape is "shall hold the Confidential Material in
confidence": the verb is "hold" (unlisted) and the object is the
noun "confidence" (unlisted). Even the `keep … confidential`
alternative cannot catch it by accident: "hold" ≠ "keep", and the
object "in confidence" is not "confidential". Verified: duty regex
False on all 12 DEV "hold … in confidence" clauses (6 × c02 +
6 × mis_conf c47/c48). The gap between "hold" and "in confidence"
in the genuine shape is 27 characters (" the Confidential
Material "); the probe-1 "hold gap 5" was measured to the word
"confidential" inside "Confidential Material", not to "in
confidence"). Measured properly: hold→"in confidence" = 27 chars
on every DEV instance.

**"treat [long noun phrase] as confidential" — the 40-char window,
plus a newline trap.** The `treat` alternative is
`\btreat\b[\s\S]{0,40}\bas confidential\b`. The DEV noun phrases:

| Clause | Noun phrase | treat→"as" gap | Result |
|---|---|---|---|
| distribution-01-c03 | "the Manufacturer's price lists and customer lists" (39 incl. spaces) | 39 | MATCH (duty True, correct) |
| saas-01-c03 | "the Licensor's price lists and customer lists" | 36 | MATCH |
| service-01-c03 | "the Provider's methods and pricing" | 36 | MATCH |
| supply-01-c03 | "the Supplier's price lists and customer lists" | 33 | MATCH |
| nda-01-c03 | "the Receiving Party's methods and pricing" | 43 | NO-MATCH (gap > 40) |
| franchise-01-c03 | "the Franchisee's methods and pricing" | 38 | NO-MATCH — gap is INSIDE 40, but the text has "as\nconfidential" (line break) and the regex needs the literal two words "as confidential" with a single space |
| nda-01-c04, service-01-c04, supply-01-c04, distribution-01-c04 | "the Disclosing/Customer's/Supplier's/Manufacturer's price lists and customer lists" | 47 / 47 / 55 / 51 | NO-MATCH (gap > 40) |

So there are THREE distinct failure modes, not two: (a) verb/object
not listed ("hold … in confidence"); (b) window too short (treat
gaps 43–55); (c) a line break inside the fixed tail "as
confidential" (franchise-01-c03, gap 38, fails on the newline
alone). The `keep` alternative does not have failure (c) — its tail
is a single word — but its window (120) is doing almost no work on
this corpus: the gold-NDA 2.1 "keep the Confidential Information
strictly\nconfidential" matches at gap 5, because "Confidential
Information" itself contains "confidential" five characters after
"keep". The 120-char window matters only for the old-corpus shape
"keep the … price lists and customer lists confidential" (~60
chars, docs/m3/32 §4 risk (f)).

**Duty-phrasing families the gate covers vs misses** (attestation
on the 24 DEV confidentiality-gold clauses + 7 gold-NDA
confidentiality clauses, real segmenter):

Covered (duty regex True): "keep … confidential/secret" (≤120);
"(must|shall|will|should) not (disclose|reveal|use|share|publish|
divulge|communicate)"; "not (to)? (disclose|…)"; "never
(disclose|…)"; "duty of confidence"; "(safeguard|protect) …
(confidential|confidentiality)" (≤40); "treat … as confidential"
(≤40, single-space tail). Attested True on 4/24 DEV conf-gold
clauses — exactly the four c03s with treat gaps ≤39 — and on 1/7
gold-NDA confidentiality clauses (2.1, via keep + shall-not-disclose).

Missed (duty regex False, all genuine confidentiality duties):
"hold … in confidence" (12/24 DEV); "treat … as confidential"
with gap 43–55 (6/24 DEV: 2 × c03 + 4 × c04) and with a newline in
the tail (1/24 DEV: franchise-01-c03 — counted in the 6, since
franchise c03 is one of the two c03 misses); "protect … confidential"
with gap 55 (gold-nda 2.2); "use … only for the Purpose" (gold-nda
2.2); "disclose only the minimum required" (gold-nda 3.2); "shall not
pass … to any person" (present in every c03, but the c03s that also
carry a listed duty do not need it); "return or destroy … Confidential
Information" (gold-nda 4.1); "confirm destruction in writing"
(gold-nda 4.2, no Confidential Information mention at all — duty
detection cannot see it; it depends on inheritance, §2.2).

The gate's selectivity on DEV is otherwise perfect in the other
direction: duty regex True on 0/259 non-confidentiality DEV clauses,
including 0/18 indemnity-gold clauses. The gate never fires where it
should not on DEV; it fails only by silence where it should fire.

### 2.2 Why the confidentiality label sometimes becomes `other`

Two steps, both verified on the real pipeline (probe 2 + probe 7):

1. **The gate zeroes the score.** After the gate, the clause's only
   confidentiality evidence is gone, and (for c02 and mis_conf) no
   other type scores at all. `_classify_v2` returns the
   taxonomy-first label `definitions` with score 0 — an artefact of
   the winner key `(0, 0, -index)` starting at index 0, never a real
   classification.
2. **The score-0 branch in `segment_document` converts it to
   `other` (or inherits).** `segmentation.py:2590`: `score == 0 and
   not overridden` → `clause_type = "other"`, confidence `low`,
   rival `None` — then the inheritance branch tries the parent
   (same top-level number, label ≠ `other`) and then the nearest
   earlier same-top-number sibling. Whether a score-0 clause ends
   up `other` or inherits something else depends entirely on what
   its earlier same-section sibling labelled:
   - c02 (first clause of section 2, section heading attached → no
     parent; no earlier same-top sibling) → `other`/`low` in all
     6 DEV contracts.
   - mis_conf c47/c48 (first clause of section 18, same shape) →
     `other`/`low` in all 6 DEV contracts.
   - c04 in UNNUMBERED contracts (no clause number → top number
     None → the sibling rule is skipped) → `other`/`low`
     (franchise-01-c04, saas-01-c04).
   - c04 in NUMBERED contracts inherits from c03: `term` where c03
     went `term` (nda-01-c04), `confidentiality` where c03 stayed
     correct (distribution/service/supply-01-c04 — the 3 clauses
     the inheritance branch SAVES, §2.3).

   So `other` is not a classification the segmenter "chose" — it is
   the score-0 fallback, reached because the gate removed the only
   evidence and the inheritance branch found nothing to inherit.
   The 14 `other` cases on DEV (12 above + franchise/saas c04) and
   the 14 on the recorded TEST gate are the same mechanism. Note
   the asymmetry with R1: in R1 the mislabelled clauses carried a
   rival and medium confidence; here the mislabelled clauses carry
   NO rival and LOW confidence — the classifier does not even record
   that it is unsure. There is nothing for X-03 to trip on (§2.8).

### 2.3 Why some clauses become `term`

The `term` cases are the score-0 story with one extra word. Once
the gate strips confidentiality credit, the clause "The duty shall
run for the term of this Agreement" still contains the whole word
"term" — a `term` keyword (`term=`, whole-word) scoring 1. No other
type scores. The winner is `term`, 1–0, a clean win: no rival
(runner-up 0 < 2 and ≠ winner score), and — because the clause is
numbered and neither overridden nor rival-carrying — confidence
`high` (`segmentation.py:2620`: `elif numbered: confidence =
"high"`). The highest-confidence mislabel in the corpus is produced
by the weakest possible evidence: a single duration word in a
subordinate sentence.

Attested on the real pipeline (DEV): nda-01-c03 → `term`/`high`,
nda-01-c04 → `term`/`medium` (inherited from c03, §2.2),
franchise-01-c03 → `term`/`medium`. That is 3 `term` cases on DEV.
The recorded TEST gate has 4 `term` cases (completion report §7
confusion: confidentiality → `term` 4). The §7 FN list records
c03 → `term` in nda-02, franchise-02 and distribution-02; the 4th
is, by the DEV-observed inheritance mechanism, a c04 inheriting
`term` from a `term`-labelled c03 in a numbered contract
(distribution-02's c04 is the only candidate: its c03 is recorded
→ `term` and it is numbered). **The exact 4th TEST clause was not
directly established** — TEST was not re-run; this is an inference
from the recorded counts plus the DEV mechanism, and workstream C
should treat it as such.

Why only c03 and never c02/c04 directly: c02 and c04 contain no
"term" word ("for 6 months" / "for three years" — durations, not
the word "term"); only c03 carries "The duty shall run for the term
of this Agreement". The `term` outcome is therefore an accident of
which subordinate sentence the drafter used, not of the duty's
substance. Under v3 the same word was present and harmless:
confidentiality 1 vs term 1 tied, and confidentiality won the tie
by taxonomy order (index 1 < term's index) with rival `term`
recorded — the v3 label was right for the wrong reason (tie-break),
and v4 removes the tie instead of resolving it.

### 2.4 Defined terms and confidentiality vocabulary

Four distinct roles for "Confidential …" vocabulary, traced
separately — the gate conflates the first two and ignores the
last two:

- **Defined term as the OBJECT of another clause's operative verb
  ("Confidential Material" in an indemnity clause).** This is the
  R1 failure. Under v4 it is handled: the gate strips the stem's
  credit (no duty present) and the indemnity subject test fires.
  Indemnity-gold DEV: 18/18 correct under v4 (probe 1). No
  regression here; the widening must preserve it (§2.7).
- **Defined term as the OBJECT of a secrecy duty ("hold the
  Confidential Material in confidence", "treat … as confidential",
  "keep … Confidential Information … confidential").** The defined
  term is the thing the duty protects. The gate treats this exactly
  like the previous case — a bare mention with no duty — because
  the duty phrasing itself is unlisted. This is the R2 failure:
  the gate cannot distinguish "Confidential Material as the object
  of a loss" from "Confidential Material as the object of a secrecy
  duty" when the duty verb is "hold" or "treat" with a long object.
- **The definitions clause itself ("'Confidential Material' means
  …").** Unaffected by the gate: it is decided by the `definitions`
  keywords ("defin", "shall mean", "means ") scoring 2+, not by
  the `confidential` stem. All 6 DEV definitions-gold clauses label
  `definitions` under v4 (probe 7; franchise-01 medium, the rest
  high). The gate must not disturb this — a widening that added a
  duty alternative matching "means … Confidential" would not change
  it either, since definitions already outscores confidentiality
  there, but workstream C should verify the margin, not assume it.
- **Exceptions fragments ("This duty shall not cover information
  that is already public", "The obligations in clause 2 do not
  apply to information that …").** These state NO duty — they
  carve out of one. The gate correctly finds no duty in them
  ("shall not apply" is deliberately not a duty verb, and "do not
  apply" is not one either). But the fragment's label then depends
  on whatever stray keyword survives: gold-nda 3.1 → `delivery`
  ("fault"), 3.2 → `notices` ("notice"). The fragment is a
  confidentiality-adjacent clause whose confidentiality is
  established only by cross-reference ("clause 2", "confidentiality
  obligation" in 3.1(c)) — the classifier has no cross-reference
  signal for confidentiality, and the gate's duty test cannot see
  a duty that lives in another clause. This is a genuine limit of
  any per-clause duty test (§5).

### 2.5 Heading signals

Heading signals create no ADDITIONAL error on the fresh DEV corpus,
but the double-count is real, large, and decisive on the gold NDA:

- **Measured on the real pipeline (fresh DEV, 276 clauses): 117
  have body-like headings** — the stored heading is a whole first
  sentence, so `operative_text` returns the content unchanged and
  the heading's words score in BOTH regions (probe 8). Zeroing the
  heading flips NO winner on this corpus (0/117). On manifest
  texts (stored section headings only, no body-like headings):
  0 flips on m3c-r1 DEV (283 clauses) and m3c DEV (267), 3 flips
  on R2 DEV (204) — and all 3 flips are gold-correct WITH the
  heading (liability_cap ×2, delivery ×1), i.e. zeroing the heading
  would BREAK them. This is the same evidence base as doc 35 §8's
  STOPPED fix (7 currently-correct DEV winners would flip):
  the heading point is load-bearing for genuinely-headed clauses,
  and the double-count cannot be removed globally without losing
  them.
- **Decisive on gold-nda 2.2 under v3:** the body-like heading
  ("The Recipient shall use the Confidential Information only for
  the…") lets "Confidential" score heading 1 + body 1 = 2, beating
  force_majeure 1 ("in any event"). Under v4 the gate strips both
  points, so the double-count is irrelevant to the v4 outcome
  there — but it is the reason v3's margin was 2–1 rather than a
  1–1 tie, and the reason v3 recorded NO rival on 2.2. The v3
  label was right, but its confidence (high, no rival) overstated
  the evidence: the entire margin was one word counted twice.
- **The misleading-heading control still behaves:** the §19
  mis_conf clause (gold confidentiality, heading "Cover for Loss")
  labels `confidentiality` under v3 and `other` under v4 — the
  heading carries no keyword either way, so the heading is not
  the cause there; the body duty phrasing is. Conversely the §18
  mis_ind clause (gold indemnity, heading "Confidentiality")
  labels `indemnity` under v4 in all 6 DEV contracts — the heading
  keyword ("Confidentiality" = 1 heading point) is now gated out
  and the subject test fires. Heading keywords are neither
  necessary nor sufficient for the R2 failure; they are a
  second-order amplifier that workstream C must not disturb while
  fixing the gate (§4, mechanism 6).

### 2.6 Whether the 40-character limit is appropriate

No — for `treat`, and for `protect`/`safeguard`; yes, in effect,
for `keep`. Measured distributions of genuine verb→object gaps on
DEV material (real segmenter + regex probes):

| Pattern | Window | Genuine gaps attested (DEV + gold-NDA) | Covered | Missed |
|---|---|---|---|---|
| `keep … confidential/secret` | 120 | 5 (gold-nda 2.1, trivially via "Confidential Information"); ~60 (old-corpus "keep the … price lists and customer lists confidential", docs/m3/32 §4(f)) | all attested | none |
| `treat … as confidential` | 40 | 33, 36, 36, 39 (pass); 43, 47, 51, 55 (fail); 38 + newline in tail (fail) | 4/9 | 5/9 |
| `(safeguard\|protect) … (confidential\|confidentiality)` | 40 | 55 (gold-nda 2.2) | 0/1 | 1/1 |
| `hold … in confidence` | — (no alternative) | 27 (all 12 DEV instances); ~80 (synthetic long object, probe 6 HN20) | 0/12 | 12/12 |

A `treat` window of 60 covers all 8 DEV treat gaps (max 55); 80
covers them with margin (probe 6: treat-60 and treat-80 both
recover 12/24 DEV conf-gold, vs 4/24 baseline — the extra 8 are
the 2 c03s + 4 c04s + 2 more via inheritance). A `protect` window
of 120 covers gold-nda 2.2 (gap 55) and recovers it (probe 6: M3
gold-nda 3/7 vs baseline 2/7). A `hold` window of 40 covers the
attested genuine gap (27); 80–120 also covers the synthetic
long-object shape (~80) with zero DEV disturbance (probe 6:
hold-40/80/120 all recover 16/24 DEV, 0 non-conf disturbed).

**What a wider window risks catching.** The dangerous cross-gaps
are in INDEMNITY clauses, where "hold harmless" sits ~84–137
characters before the word "confidential" (in "Confidential
Material"): measured hold→"confidential" gaps on DEV indemnity
clauses are 84, 84, 84, 84, 84, 84, 86, 86, 88, 88, 92, 92, 119,
122, 122, 126, 129, 137 (min 84). Two protections exist, and both
were verified:
(a) The `hold … in confidence` alternative needs the literal words
"in confidence" as the object — NO indemnity-gold DEV clause
contains "in confidence" at all, so even a 120-char hold window
cannot match one on DEV (probe 6: hold-120, 0 disturbed).
(b) If such a phrase DID occur in an indemnity clause, the
subject-test position guard decides by ORDER: the indemnify verb
must precede the duty match (probe 6 HN13: an indemnity clause
containing "held the pricing data in confidence" stays
`indemnity` under every widening simulated, because the verb
comes first).
The residual risk of a wider window is therefore NOT indemnity
capture on any attested shape — it is cross-sentence capture in
clauses that genuinely contain two duties (a "treat X …" in one
sentence and "as confidential" referring to something else in a
later sentence). No such shape is attested on DEV; the fresh
evaluation corpus (workstream A) must contain one as a hard
negative, because a window of 80–120 spans sentence boundaries
and the regex has no sentence guard.

### 2.7 Whether broadening the pattern could accidentally capture indemnity clauses

Tested directly: 20 fresh synthetic hard negatives + 12 positives
(probe 6b, in-memory monkeypatched duty regex — no code changed),
each candidate widening alone and combined. The dangerous overlaps,
one by one:

| Overlap shape | Expected | v4 | COMBINED_ALL (all widenings) | Mechanism that keeps it correct |
|---|---|---|---|---|
| Indemnification for a confidentiality breach ("shall indemnify … for losses arising from the disclosure of the Confidential Material") | indemnity | indemnity | indemnity | Subject test: indemnify verb + loss object; verb precedes any duty match. "disclosure" is not a duty verb. |
| Hold-harmless involving confidential information ("shall hold harmless … against any claim relating to the use of the Confidential Information") | indemnity | indemnity | indemnity | Subject test fires; "hold harmless" is an indemnity verb form, and the hold…in-confidence alternative needs the literal "in confidence". |
| Losses from disclosure ("shall indemnify … for all losses … from the unauthorised disclosure of Confidential Information") | indemnity | indemnity | indemnity | Subject test; "disclosure" (noun) matches no duty alternative. |
| Liability cap affecting indemnification ("aggregate liability … under the indemnity in clause 7 shall not exceed £100,000") | liability_cap | liability_cap | liability_cap | No operative indemnify verb before the cap → cap guard blocks the subject test; no duty match. |
| Confidentiality clause mentioning damages ("If [party] discloses … in breach of this clause, [other] may recover damages") | other (no duty verb — remedies sentence) | other | other | No duty alternative matches a remedies sentence; the `confidential` stem is gated out. (Note: this probe's "expected" is a judgement call — the sentence has no secrecy duty, so the gate cannot see it. §5.) |
| Defined term in a definitions clause ("'Confidential Material' means …") | definitions | definitions | definitions | "means"/"defin" outscore; no duty match. |
| Both provisions, confidentiality-first ("shall keep … confidential … shall indemnify … for losses from a breach") | confidentiality, rival indemnity | confidentiality | confidentiality | Position guard: duty precedes verb → subject test blocked; conf keeps credit. |
| Both provisions, indemnity-first ("shall indemnify … shall also keep … confidential") | indemnity, rival confidentiality | indemnity | indemnity | Position guard: verb precedes duty → subject test fires; duty survives as rival at medium. |
| Indemnity with its own cap (cap AFTER the verb) | indemnity | indemnity | indemnity | Cap guard: cap after verb does not block. |
| Cap + treat-as-confidential in the same clause ("cap … does not apply to any claim under the indemnity. [Party] shall treat the pricing schedules as confidential.") | liability_cap | liability_cap | liability_cap | Cap statement precedes the duty; subject test needs an indemnify VERB, and "treat … as confidential" is a duty, not a cover-promise. (Two operative subjects in one clause — genuinely contested; the label follows the first.) |
| Indemnity for a data incident ("shall indemnify … for losses from a breach of data protection law") | indemnity, rival data_protection | indemnity | indemnity | Subject test; no `confidential` stem present at all. |
| Confidentiality clause mentioning damages after a duty ("shall keep … confidential. Any breach shall entitle [other] to damages.") | confidentiality | confidentiality | confidentiality | Duty in the first sentence keeps the stem's credit; "damages" scores nothing. |
| Good-faith "treat one another fairly" | other | other | other | "treat … fairly" matches no treat alternative (needs "as confidential"). |
| "Keep accurate records of deliveries" | delivery | delivery | delivery | "keep" without a confidential object matches nothing. |
| "Protect its own staff and equipment" | other | other | other | "protect" without a confidential object within the window matches nothing. |
| "Use the delivery vehicles only for transport" | delivery | delivery | delivery | The use-only alternative matches, but the clause contains no `confidential` stem — the gate only gates that stem, so the match is inert. This is the key scope limit: **a duty-pattern false positive can only hurt a clause that also contains "confidential"**. |

Aggregate simulation result (probe 6b): COMBINED_ALL recovers DEV
conf-gold 24/24 (baseline 4/24), disturbs ZERO non-confidentiality
DEV clauses (0/259 label changes), recovers gold-NDA confidentiality
5/7 (baseline 2/7), and scores 31/32 on the synthetic set. The one
synthetic miss is HN20 (hold with an ~80-char object) under the
40-char hold window — fixed by hold-80, hold-120, or the bare
"in confidence" alternative (M8), each with 0 DEV disturbance.
No widening, alone or combined, flipped ANY indemnity-gold DEV
clause or ANY synthetic indemnity hard negative to confidentiality.

### 2.8 Whether X-03 can affect these classifications

No — X-03 is blind to the entire R2 failure, in both directions.
Variant C triggers on medium confidence + recorded
`secondary_candidate` in the {indemnity, confidentiality,
liability_cap} triangle (`risk_rules.py:989-1046`,
`_exclusion_reason`). Measured on the real pipeline over all 6 DEV
contracts (probe 7): **Variant C trips 0 times**. Every missed
confidentiality clause carries rival `None`:

- Score-0 misses (`other`/`low`): rival is `None` by construction
  (`_classify_v2`: score 0 → rival None). 14/14 on DEV.
- `term` misses: clean 1–0 wins, runner-up 0, so no rival.
  3/3 on DEV (nda-01-c03 high, nda-01-c04 medium via inheritance,
  franchise-01-c03 medium). The nda-01-c03 case is the worst:
  `term`/`high`/no rival — the classifier's most confident output
  on a wrong label, with no contest recorded anywhere.
- The 2 unmapped conf clauses (franchise/saas c47 — present as
  segments, see §2.2) are `other`/`low`/no rival as well.

Consequence for the rules: CS-01/02/03 iterate
`of_type("confidentiality")` and never encounter the mislabelled
clauses, so they record NO abstention for them — not A-02, not
A-01/X-03. The failure mode is **silent non-emission**, not
abstention. The DEV e2e abstention rate for confidentiality_survival
(0.667 on TEST) is the abstentions on the clauses that DID label
correctly (CS-02 A-02 on clauses with no survival pattern, etc.),
not on the missed ones. X-03 cannot recover a single missed
confidentiality finding, because there is no rival to persist and
no medium-confidence trip to take: the rival is absent precisely
where the label is wrong. This is the inverse of R1, where every
failing clause carried the correct rival (6/6 on TEST) and X-03
could at least abstain the false positives. Here the contest that
X-03 needs does not exist — the gate destroyed the evidence before
the rival could be computed. Any workstream-C fix that relies on
rival persistence to catch this failure is misconceived; the label
itself must be fixed.

One X-03 side-effect is visible on the gold NDA, in the opposite
direction: under v3 the ip rules abstained A-01/X-03 on clause 5.1
("NO LICENCE", gold ip, rival `confidentiality` — a spurious rival
from the heading double-count, §2.5); under v4 the rival is gone
and the same three ip abstentions are recorded as A-02 instead.
The count is unchanged (3), the reason changes. X-03's only
gold-NDA trip under v3 was on a CORRECTLY labelled clause.

### 2.9 Multi-clause findings

**CS-01 (paired, [confidentiality, last survival clause])** — the
main casualty. CS-01 fires on a confidentiality clause with no
survival pattern when no survival clause lists it by number
(`risk_rules.py:2414`). The fresh survival clause ("The
confidentiality duties set out above shall continue in force after
this Agreement ends…") lists NO clause numbers, so
`_cross_ref_to` is always False and CS-01 fires on every
confidentiality clause without its own survival pattern. Under v4
the clause is usually not confidentiality at all, so CS-01 never
iterates it. The survival clause itself is intact under v4 on all
6 DEV contracts (probe 7 + text-match verification: survival/high
or /medium everywhere) — the partner is present; the anchor is
missing. Annotation r02 ([c03, c40], medium) is FN wherever c03
mislabels (nda-01, franchise-01 on DEV; nda-02, franchise-02,
distribution-02 on TEST per the recorded gate).

**CS-02 (single, [confidentiality] with a short survival duration)**
— lost with c02. CS-02 fires on a confidentiality clause stating
a survival duration below 12 months (`risk_rules.py:2471`).
c02 ("for 6 months") is the only such clause; it labels `other`
everywhere, so annotation r01 ([c02], low) is FN in all 6 DEV and
all 6 TEST contracts. No partner clause is involved.

**CS-03 (single, [confidentiality] stating no exceptions pattern)**
— lost with c03. CS-03 fires on a confidentiality clause stating
none of "does not apply / except / already public / required by
law / independently developed / public domain"
(`risk_rules.py:2527`). c03 states none of those (its "shall not
pass them to any person" is a prohibition, not an exceptions
pattern), so annotation r03 ([c03], low) is FN wherever c03
mislabels. Note the asymmetry: c04 DOES state an exceptions
pattern ("shall not cover information that is already public…"),
so CS-03 would abstain A-02 on c04 even if it labelled correctly
— c04's loss shows up only in CS-01 (r02 cites c03, not c04) and
in segmentation recall, not in an additional e2e FN.

**LC-03/LC-04 (partner effects) — none.** Both need
`_uncapped_indemnity`, the first `indemnity`-labelled clause with
no cap amount. Indemnity labels are 18/18 correct on DEV and TEST
under v4; LC-03/LC-04 recall is 1.000 in both splits. The v4
widening must not disturb this: the indemnity subject test's
position guards are load-bearing for LC-03/LC-04 as well as for
IS-01/02/03.

**Per-contract DEV e2e arithmetic (recorded gate run, §5):**
confidentiality_survival recall 0.444 = 8/18 annotations. The 8
that survive are exactly r02+r03 in the 4 contracts whose c03
labels correctly (distribution, service, supply, saas); the 10
that fail are r01 in all 6 contracts (c02 → `other`) + r02+r03
in nda-01 and franchise-01 (c03 → `term`). On TEST the same
arithmetic gives 6/18: r02+r03 survive in the 3 contracts whose
c03 labels correctly (service-02, supply-02, saas-02, per the
recorded FN list naming c03 → `term` in nda-02, franchise-02 and
distribution-02).

### 2.10 Which gold-NDA findings disappear and why

Verified by running the REAL pipeline in-memory (probe 4:
`parse_document` + `segment_document` + `evaluate_rules`,
m3b-rules-3, no DB): v3 gives **11 candidates / 15 abstentions**,
v4 gives **5 candidates / 7 abstentions** — byte-consistent with
the live Playwright evidence (remediation report §5: "5 potential
issues … Candidates: 5 · Abstentions: 7 · Rejected verification:
0"). The spec's v3 expectation ("11 candidates, all
`confidentiality_survival`, 15 abstentions") is reproduced exactly
by the in-memory run, so the per-finding table below is measured,
not inferred.

v3 clauses labelled `confidentiality`: 2.1, 2.2, 2.3, 3.1, 3.2, 4.1,
4.2 (7 clauses). v4: 2.1 and 2.3 only (2 clauses). The 11→5 delta:

| # | Finding (v3) | Gold clause | v3 label | v4 label | Mechanism |
|---|---|---|---|---|---|
| 1 | CS-01 medium on 2.1 | 2.1 "shall keep … strictly confidential and shall not disclose it" | confidentiality/high | confidentiality/high | SURVIVES — duty regex matches (keep, ≤120; "shall not disclose"). |
| 2 | CS-01 medium on 2.2 | 2.2 "shall use … only for the Purpose and shall protect it … for its own confidential information … in any event" | confidentiality/high | **force_majeure/high** | Gate strips conf (protect gap 55 > 40; "use only for" unlisted); stray "event" (force_majeure keyword) wins 1–0. Heading double-count (conf 2 under v3) masked it. |
| 3 | CS-01 medium on 2.3 | 2.3 "shall ensure each Representative is bound by confidentiality obligations …" | confidentiality/high | confidentiality/high | SURVIVES — by ACCIDENT: the extracted text includes the page footer "MUTUAL NON-DISCLOSURE AGREEMENT — PAGE 2 OF 3", and "NON-DISCLOSURE" is a confidentiality keyword the gate does NOT strip (only the `confidential` stem is gated). Without the footer, this clause scores 0 and inherits `force_majeure` from 2.2. |
| 4 | CS-01 medium on 3.1 | 3.1 EXCLUSIONS ("obligations in clause 2 do not apply to information that … (c) … not under a confidentiality obligation; (d) … without use of the Confidential Information") | confidentiality/medium, rival delivery | **delivery/high** | Gate strips conf (exceptions fragment states no duty); stray "fault" ("through no fault") is a delivery keyword and wins 1–0. v3 tied 1–1 and confidentiality won by taxonomy order. |
| 5 | CS-01 medium on 3.2 | 3.2 "required by law … to disclose … shall give prompt notice … shall disclose only the minimum required" | confidentiality/medium, rival notices | **notices/high** | Gate strips conf ("disclose only the minimum" is a disclosure LIMITATION, not a listed prohibition — the duty list only has "shall NOT disclose" forms); "notice" wins 1–0. |
| 6 | CS-01 medium on 4.1 | 4.1 "shall promptly return or destroy all copies of the Confidential Information …" | confidentiality/high | **other/low** | Gate strips conf (return/destroy is not a listed duty); no other type scores → score 0 → `other`. |
| 7 | CS-01 medium on 4.2 | 4.2 "shall confirm destruction in writing within 10 business days" | confidentiality/medium | **other/low** | Score 0 under BOTH versions (no keyword at all) — under v3 it inherited `confidentiality` from its parent 4.1; under v4 the parent is `other`, so there is nothing to inherit. Inheritance cascade: one stripped parent poisons its sibling. |
| 8 | CS-03 low on 2.1 | 2.1 | confidentiality/high | confidentiality/high | SURVIVES (same clause as #1). |
| 9 | CS-03 low on 2.2 | 2.2 | confidentiality/high | force_majeure/high | Same mechanism as #2. |
| 10 | CS-03 low on 2.3 | 2.3 | confidentiality/high | confidentiality/high | SURVIVES (footer accident, as #3). |
| 11 | CS-03 low on 4.2 | 4.2 | confidentiality/medium | other/low | Same mechanism as #7. (CS-03 does NOT fire on 3.1/3.2 under v3 either — both state exceptions patterns, so CS-03 abstains A-02 on them.) |

Net: 7 CS findings vanish (CS-01 on 2.2, 3.1, 3.2, 4.1, 4.2; CS-03
on 2.2, 4.2) and 1 new finding appears, so the candidate count moves
11 → 5 (−6 net). The new finding is
**limitation_period-03 (low) on 3.2** — LP-03 iterates
`of_type("notices")` and fires on a notices clause stating no
address/method pattern; 3.2 ("shall give prompt notice") has none,
so the re-labelled exceptions clause is now presented as a
limitation-period issue. The v4 run therefore does not merely lose
findings; it re-routes one clause into the wrong rule family.
Abstentions fall 15 → 7 for the same reason: CS-02 abstentions
drop 7 → 2 (only 2.1, 2.3 remain confidentiality), and the three
ip abstentions change reason from A-01/X-03 (spurious rival on
5.1) to A-02 (§2.8).

## 3. Ranked root causes

1. **The secrecy-duty list was built from the old corpora's
   phrasings and does not contain the fresh corpus's two dominant
   duty phrasings — the decisive cause.** `_SECRECY_DUTY_RE` has
   no `hold … in confidence` alternative (verb "hold" unlisted,
   object "confidence" unlisted) and its `treat … as confidential`
   alternative is windowed at 40 characters against noun phrases
   of 43–55 characters, with a literal single-space tail that a
   line break defeats. The gate therefore strips the only
   confidentiality evidence from 20/24 DEV confidentiality-gold
   clauses (16/24 on the real pipeline after inheritance saves 3,
   plus 1 more via the footer accident on the gold NDA). Evidence:
   §2.1 attestation table; duty regex True on 4/24 DEV conf-gold
   vs 0/259 other DEV clauses.
2. **The gate is all-or-nothing on a single stem, with no
   fallback.** When the duty test fails, the `confidential` stem
   scores zero — not reduced, not rivalled, zero — and the clause
   drops to the score-0 path. There is no partial credit, no
   "confidential mention without a recognised duty" signal, and no
   rival recorded. The classifier's output on these clauses
   (`other`/`low`, or `term`/`high`) carries no trace of the
   destroyed evidence. Evidence: §1.3, §2.2; `_classify_v2`
   score-0 → rival None.
3. **The score-0 inheritance branch amplifies single-clause
   failures into section-wide ones — in both directions.** A
   stripped clause inherits its nearest same-top-number sibling's
   label: `term` where the sibling went `term` (nda-01-c04),
   `confidentiality` where the sibling stayed correct
   (distribution/service/supply-01-c04), `other` where there is no
   sibling (c02, mis_conf, unnumbered c04). The branch also
   creates the gold-nda 4.2 cascade: a clause with NO keyword at
   all under either version flips from `confidentiality` to `other`
   purely because its parent was stripped. Evidence: §2.2, §2.10
   rows #7/#11.
4. **Once confidentiality credit is stripped, a single stray
   keyword decides the clause — at high confidence, with no
   rival.** "event" → force_majeure, "fault" → delivery,
   "notice" → notices, "term" → term: each wins 1–0 on one word
   from a subordinate phrase ("in any event", "through no fault",
   "prompt notice", "for the term of this Agreement"). The
   classifier has no minimum-evidence floor and no "this single
   point came from a subordinate phrase" check. Evidence: §1.5,
   §2.3, §2.10 rows #2/#4/#5.
5. **The duty regex's fixed windows (40) and fixed tails
   ("as confidential") are not grounded in the attested gap
   distribution.** The 40-char `treat` window and the 40-char
   `protect` window were set without the fresh corpus's noun
   phrases (43–60) in view, and the literal-space tail breaks on
   ordinary PDF line-wrapping. The 120-char `keep` window shows
   the contrast: set generously, it covers everything attested.
   Evidence: §2.6 table.
6. **Contributing, not causal: the heading double-count and the
   footer accident hide the failure's shape.** The double-count
   (117/276 real-pipeline DEV clauses have body-like headings)
   gave v3 a 2–1 margin on gold-nda 2.2 where the true evidence
   was 1–1, and recorded no rival — so v3 looked more confident
   than it was. The "NON-DISCLOSURE" page footer rescues gold-nda
   2.3 under v4 by accident (an ungated keyword in boilerplate
   text), so the gold-NDA surface understates the gate's miss rate
   by one clause. Neither causes any v4 miss; both distort how
   the miss rate reads. Evidence: §2.5, §2.10 row #3.
7. **X-03 cannot see the failure (structural, not a bug).**
   Variant C needs a medium-confidence rival in the triangle; the
   gate destroys the rival along with the score (§2.8). The
   failure is therefore invisible to every uncertainty mechanism
   in the system — it can only be caught by classification recall
   measurement, which no judged bar covers for this category.

## 4. Candidate fix mechanisms for workstream C (ranked)

Stated generally, over clause text — never over TEST wording.
Expected effects are measured on DEV (m3c-r1 DEV manifest texts +
real pipeline) and on the gold-NDA fixture; TEST numbers are quoted
only as the already-recorded gate outcome, never as tuning evidence.
All widenings below were SIMULATED in-memory (monkeypatched duty
regex, probe 6b) — no code was changed. Each mechanism is stated
with the hard negatives it must survive (§2.7 table).

1. **Add the missing duty phrasings to the gate (one mechanism,
   four sub-additions — ranked first as a set, because no single
   sub-addition recovers more than two-thirds of the loss).**
   - (a) `hold … in confidence`: `\bhold\w*\b[\s\S]{0,40}\bin
     confidence\b` (window 40 covers the attested 27-char gap;
     80–120 also covers a synthetic ~80-char object, probe 6b
     HN20, with 0 DEV disturbance — or use the bare phrase
     `in confidence`, which recovers the same 12 DEV clauses with
     no window at all and 0 disturbance). Expected effect alone:
     DEV conf-gold 4/24 → 16/24 (the 12 hold clauses), 0
     non-conf disturbed.
   - (b) Widen `treat … as confidential` 40 → 80 AND make the tail
     newline-tolerant (`as\s+confidential`). Expected effect
     alone: 4/24 → 12/24 (the 8 treat clauses), 0 disturbed.
     60 also covers all attested DEV gaps (max 55); 80 is margin
     against longer real-world noun phrases. The tail fix alone
     recovers franchise-01-c03 (gap 38, newline).
   - (c) Widen `(safeguard|protect) … (confidential|confidentiality)`
     40 → 120. Expected effect alone: DEV unchanged (no protect
     phrasing in fresh DEV), gold-NDA 2/7 → 3/7 (recovers 2.2).
   - (d) Add the remaining attested duty verbs: "shall not pass /
     give / show / send / provide … to any person" (c03's
     non-disclosure duty — alone: 4/24 → 6/24 DEV, the two c03s
     with gaps >40); "disclose only the minimum (required)"
     (gold-nda 3.2 — alone: gold 2/7 → 3/7); "use … only for"
     (gold-nda 2.2's second duty — alone: gold 2/7 → 3/7);
     "(return|destroy) … confidential" (gold-nda 4.1 — alone:
     gold 2/7 → 3/7).
   - **Combined (a)+(b)+(c)+(d): DEV conf-gold 24/24, 0/259
     non-confidentiality DEV clauses disturbed, gold-NDA 5/7,
     synthetic hard negatives 31/32** (only the ~80-char hold
     object misses under a 40-char hold window; hold-80/120 or
     the bare "in confidence" phrase fixes it, still 0
     disturbed). Hard negatives it must survive: every row of
     the §2.7 table — in particular the indemnity clauses
     containing "Confidential Material/Information" (position
     guards must stay in place: the indemnify verb must precede
     any duty match, and the cap guard must stay), the
     cap-plus-treat two-duty clause, and the definitions clause.
     Risk: a wider window spans sentence boundaries (no sentence
     guard in the regex) — the fresh corpus (workstream A) must
     contain a cross-sentence hard negative for each widened
     window, and workstream C must measure it before choosing
     60 vs 80 vs 120.
2. **Give the gate a fallback instead of a cliff: when no listed
   duty matches but the clause contains the `confidential` stem,
   keep a rival instead of zeroing the score.** E.g. score the
   stem at its normal weight but record `confidentiality` as the
   rival of whatever wins (or cap the winner at medium and record
   the rival), so the contest survives to X-03 and to recall
   measurement. Expected effect: does not by itself recover any
   label — it converts silent non-emission into a visible,
   abstainable contest. Ranked second because it is a safety net,
   not a fix: without mechanism 1 the labels stay wrong, and
   X-03 abstaining on them would trade the recall loss for an
   abstention loss. But it directly addresses root cause #2 and
   #7: no future gate change should be able to destroy evidence
   without recording the contest. Hard negative: the R1 indemnity
   clauses — a bare "Confidential Material" mention with no duty
   must NOT re-acquire confidentiality credit as a rival that
   then abstains a correct indemnity finding (the rival must be
   recorded, but X-03 Variant C must not trip on a rival whose
   primary is a correct indemnity label — the Variant C condition
   already requires rival ≠ primary, and the indemnity primary
   with a confidentiality rival is exactly the R1 shape that
   Variant C was narrowed to catch; workstream C/E must decide
   the interaction explicitly, not by accident).
3. **Minimum-evidence floor for single-point winners.** When the
   winning score is 1 and the point comes from a single word in a
   subordinate phrase ("in any event", "through no fault",
   "prompt notice", "for the term"), do not emit a high-confidence
   label — cap at medium and record the runner-up, or fall back
   to `other`/`low` with inheritance. Expected effect: does not
   recover any confidentiality label, but it stops the worst
   symptom (high-confidence `force_majeure`/`delivery`/`notices`/
   `term` on one stray word) and makes the failure visible. Ranked
   third because it is generic (it would touch every 1–0 win in
   the system — 30+ correct 1–1 ties and many clean 1–0 wins
   resolve correctly today) and needs a definition of
   "subordinate phrase" that does not reintroduce the R1
   heading-strip problem. Workstream C should measure it against
   every DEV 1–0 win before adopting it, and should NOT adopt it
   as a substitute for mechanism 1.
4. **Treat the footer/boilerplate problem explicitly.** The
   gold-nda 2.3 rescue by the "NON-DISCLOSURE" page footer shows
   the gate's re-match searches text the classifier should not be
   scoring (page furniture). Options: strip known footer/header
   lines before classification, or exclude the `non-disclosure`
   keyword from footer text. Expected effect: gold-nda 2.3 would
   label `other` (or inherit `force_majeure` from 2.2) instead of
   `confidentiality` — i.e. it makes the measured recall WORSE
   and more honest. Ranked fourth because it is a measurement-hygiene
   fix, not a recall fix, and it must land together with
   mechanism 1 (which recovers 2.3 through its own text anyway —
   "bound by confidentiality obligations" needs a duty reading,
   see mechanism 5). Do NOT land it alone: it would drop the
   gold-NDA count from 5 to 4 with no benefit.
5. **Considered, not recommended as a primary mechanism:
   "confidentiality obligations" / "confidentiality duties" as a
   duty signal.** Gold-nda 2.3 ("bound by confidentiality
   obligations no less strict than those in this Agreement") and
   3.1(c) ("not under a confidentiality obligation") and the
   fresh survival clause ("The confidentiality duties set out
   above shall continue…") all mention a confidentiality
   obligation without stating a duty verb. Counting the phrase as
   duty evidence would recover gold-nda 2.3 without the footer
   and would let 3.1 keep a confidentiality rival. Risk: it is a
   TOPIC mention, not a duty — it is exactly the shape the R1
   gate was built to exclude ("Confidential Material" as a noun
   phrase). It must not be added as a bare keyword; if workstream
   C wants it, it needs an operative frame ("bound by …",
   "subject to …", "shall continue") that distinguishes an
   obligation being imposed from one being mentioned. No DEV
   attestation exists for such a frame — the fresh corpus should
   supply one before this is adopted.
6. **Considered and ranked last: remove the heading double-count
   (doc 35 §8, STOPPED).** Zeroing the heading region for
   body-like headings flips 0 winners on the fresh DEV corpus
   (probe 8) but 7 currently-correct winners on the older DEV
   corpora (doc 35 §8) — including the R2 liability_cap and
   delivery winners that depend on their heading point. It fixes
   nothing in the R2 failure (the gate strips heading and body
   points together) and would break correct labels. Do not revive
   it in this round. The narrower version — counting a body-like
   heading's words ONCE (in the body region only, not the heading
   region) — is untested and should be measured separately if
   anyone proposes it; it would change gold-nda 2.2's v3 margin
   from 2–1 to 1–1, which is a measurement question, not a fix.

**Hard-negative shapes the chosen mechanism must survive** (from
§2.7, plus the R1 set in docs/m3/32 §4 (a)–(j) and docs/m3/35 §3):
indemnification for a confidentiality breach; hold-harmless
involving Confidential Information; losses from disclosure;
liability caps affecting indemnification; confidentiality clauses
mentioning damages; defined terms containing "Confidential
Material"; both-provisions-in-one-clause in both orders; indemnity
with its own cap; cap-plus-treat two-duty clauses; exceptions
fragments; good-faith "treat … fairly"; "keep records";
"protect staff"; "use vehicles only for transport"; indemnity for
a data incident; and a cross-sentence hard negative for EACH
widened window (a "treat/hold/protect" verb in one sentence and
"as confidential"/"in confidence"/"confidential" referring to
something else in a later sentence).

## 5. Non-goals (what was not found / could not be established)

- **No TEST tuning.** Fix mechanisms are stated generally and
  evidenced on DEV (m3c-r1 DEV, real pipeline + manifest texts),
  the gold-NDA fixture, and fresh synthetic probes. TEST numbers
  are quoted only from the already-recorded gate outcome
  (completion report §7) to trace mechanisms, never as a basis
  for a rule. The exact 4th TEST `term` clause (§2.3) is an
  inference from the recorded counts plus the DEV inheritance
  mechanism, not a directly established fact — TEST was not
  re-run.
- **No threshold, label, or taxonomy change proposed.** The FDP
  bar (≤0.30) and the recall bars are not questioned; no gold
  label was changed or challenged. All 24 fresh-corpus
  confidentiality clauses are gold `confidentiality` under
  taxonomy v0.2 §2.2 (a secrecy duty, in hold/treat phrasing),
  and the classifier's own v3 output agrees.
- **No engine run with a widened gate.** The §2.7/§4 simulation
  numbers are in-memory `_classify_v2` runs with a monkeypatched
  duty regex (probe 6b) — they measure classification only, not
  end-to-end findings. Workstream C must measure the end-to-end
  effect on the fresh corpus (workstream A) before claiming any
  recall recovery.
- **No R2 TEST measurement.** The fresh corpus `m3c-r2-eval-1`
  (workstream A) was not complete at the time of writing; its DEV
  split was not available to this workstream. All DEV evidence
  here is from `m3c-r1-eval-1` DEV, the older DEV corpora, and
  the gold-NDA fixture.
- **The two unmapped DEV segments were not root-caused.**
  Franchise-01 segments 41 clauses against 47 gold, saas-01 46
  against 47 — the merged clauses are a segmentation/extraction
  matter (docs/m3/33 §7 records the same shape), not
  classification; the conf-gold clauses themselves are all
  present as segments, so the classification census is unaffected.
- **Whether "confidentiality obligations" (mechanism 5) is a
  safe duty signal was not established** — no DEV attestation
  exists for an operative frame around it; it is recorded as a
  candidate for the fresh corpus, not as evidence.
- **Whether the widened windows over-capture in real-world
  drafting was not established** — the corpora are synthetic by
  construction, and the window choices (60/80/120) are justified
  on the attested gap distribution plus the hard-negative set in
  §2.7, not on real-world frequency. A cross-sentence hard
  negative for each widened window is owed by the fresh corpus.
- **The payment_terms FNs (c14 → `other` under both v3 and v4)
  were not investigated** — pre-existing, not v4-caused
  (completion report §8.3).
- **No security findings.** Per the supporting `security-review`
  skill (HIGH-confidence findings only): no vulnerability was
  identified in the code paths traced — the classifier, gate and
  rules are deterministic pure functions over fixture text;
  contract text is treated as data throughout. Nothing to report.
