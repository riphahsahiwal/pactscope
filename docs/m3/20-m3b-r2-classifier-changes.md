# M3-B-R2 · 20 — Classifier fixes: `m2c-rules-2` (workstream C)

- **Status:** implemented, DEV evaluation passing, no regression on m2a–m2d
- **Version:** `m2c-rules-2` (active; `m2c-rules-1` and `m2a-rules-2` frozen)
- **Owner workstream:** C (classifier only)
- **References:** `docs/m3/18-m3b-r2-classifier-audit.md` (workstream A audit),
  `docs/m2/01-segmentation-design.md` §15 (version registry),
  `docs/m2/02-taxonomy-annotation.md` (taxonomy v0.2, PROVISIONAL),
  `docs/m3/11-m3b-rules-implementation.md` (how rules consume labels — read only)

## 0. Summary in plain English

The classifier gives every clause in a contract one label (payment,
termination, renewal, …) plus a confidence. The M3-B-R1 evaluation
showed it losing the same scoring contests over and over on the
corpora's real wording: every force-majeure clause was labelled
`termination`, renewal lost to `term`, notices lost to `delivery`,
and ownership clauses lost to `delivery` or fell to `other` — 26
wrong labels out of 132 clauses on the R1 DEV split, plus 2 clauses
whose spans were inexact because a wrapped date line was mistaken
for a clause boundary.

This workstream fixes the classifier only. It adds no new labels —
the existing `force_majeure` label is used — and it changes the
scoring, not the legal meaning of anything: each contest is now
decided by the taxonomy's operative-effect test (what the clause
actually *does*), not by which side has more keyword hits. A
close contest is no longer silently resolved in favour of the
label that comes first in the taxonomy list: the runner-up is
recorded and the confidence is capped at medium. Headings are
scored once instead of twice. One narrow segmentation guard
(wrapped date lines are not boundaries) fixes the two inexact
spans.

Result on R1 DEV (full documents, not isolated clauses): 132/132
clauses correct, up from 104/132; exact spans 132/132, up from
130/132. On the four earlier corpora (m2a–m2d) nothing got worse —
m2a, m2b and m2c are identical to the frozen version, and m2d
improved on every metric. The old versions still run: the
historical evaluations re-run under `m2c-rules-1` reproduce their
recorded numbers exactly.

On the fresh R2 DEV corpus (workstream B, 6 contracts, 204
clauses): segmentation F1 0.855 → 0.970, classification accuracy
0.830 → 0.939, completeness 0.672 → 0.907. The biggest single
gain there is a second, narrow segmentation fix: the R2 corpus
numbers paragraphs as clauses, and the v1 segmenter merged them
(saas-01 emitted 17 clauses for 35 gold). The paragraph split
lands under v2 only, with two guards that keep the older corpora
whole (§2, §3.4). The 12 R2 DEV clauses still wrong are all
outside this task's listed families (indemnity, entire-agreement,
non-solicitation, severability, liability-cap) and are reported,
not fixed (§3.4).

One thing is **not** fixed, and it is not hidden: the risk engine
still cannot see the recorded rival on a persisted row, because
there is no `secondary_candidate` column on the clause table and
adding one needs a schema migration, which this workstream does
not do. The rival is recorded in memory only. The version
registration in the risk engine (§8) is DONE — workstream D
added `"m2c-rules-2"` to `risk_rules.KNOWN_CLASSIFIER_VERSIONS`,
and the R2 harness DEV end-to-end path passes under v2 (§8.3).

## 1. What was actually broken (verified in code, not taken on trust)

Workstream A's audit (§4) attributed the failures to six root
causes; each was checked against `segmentation.py` before any fix
was written:

1. **Force majeure cannot win on attested phrasing.** The label
   exists (taxonomy v0.2 §2.15, `CLAUSE_TYPES`, four keywords)
   and fires high-confidence on textbook phrasing ("force majeure"
   words present). The R1 report's "the classifier has no
   `force_majeure` label" is literally incorrect. What is broken:
   the corpora's clauses never say "force majeure" — they say an
   *event* stops a party from performing and the party is not
   liable for the delay — so bare "event" scores 2 against
   termination's 4 (an exit sentence in the same clause) and all
   11 R1 force-majeure clauses land in `termination` (5 of them on
   the DEV split).
2. **Heading text counted twice.** `_classify` scores the heading
   and the body, and the body (`content`) includes the heading
   line, so a heading word scores once in the heading region and
   once in the body.
3. **Ties resolve by taxonomy order.** The scorer picks the first
   label in taxonomy order on an exact tie, systematically
   favouring early labels (`term` > `renewal`, `payment` >
   `delivery`, `delivery` > `notices`/`ip`). The rival was
   discarded, so several mislabels carried HIGH confidence.
4. **X-03 dead in production.** `secondary_candidate` is never
   stored: the `Clause` model (`backend/app/models/tables.py`)
   has no such column, and `analysis.py`'s docstring states it is
   always `None` for persisted rows. Persisting a rival needs a
   schema migration, which this task forbids. Decision (§6):
   confidence capping only, rival in memory only.
5. **Single-label reliance.** Every rule except LP-01 iterates
   exactly one `of_type(...)` list. LP-01 is the model for
   corroborating text before firing — applied here classifier-side
   (a confusable label carries medium confidence at most unless
   corroborated), not by rewriting the rules engine.
6. **One segmentation error.** R1's D1 c05 ("not segmented at
   all") was inaccurate on measurement: predicted clause 3.2 fully
   covers the expected span (overlap 1.00) but is not exact — the
   wrapped date line "14 January 2031." (end of clause 3.1's
   sentence "ending on / 14 January 2031.") is detected as a
   numbered depth-1 boundary ("14") and attached as a section
   heading to 3.2, truncating predicted 3.1 to [1300,1386] vs
   expected [1300,1403]. Only 2 inexact spans on R1 DEV under v1
   (nda-01 c04/c05).
7. **Paragraphs merged on the R2 corpus.** Workstream D's
   read-only probe of the R2 DEV end-to-end path found the live
   segmenter emitting 17 clauses vs 35 in the manifest on
   `m3b-r2-saas-01` (13 unmapped segments), with only 1 unmapped
   segment on each of the other 5 DEV contracts. Diagnosis
   (verified, §3.4): a genuine segmentation failure, not a
   manifest or probe artefact. saas-01 is a DOCX with ALL-CAPS
   section headings and NO numbering; gold is one clause per
   blank-line-separated paragraph (17 sections → 35 gold
   clauses). The v1 segmenter emits one clause per section
   (overlap 1.00 on every inexact span — merged, not dropped).
   The same shape explains the 1-unmapped-per-contract misses: a
   numbered sub-clause whose body is two paragraphs
   (franchise-01 16.1 warranties + 16.2 assignment "may transfer
   this agreement…", same in distribution-01, supply-01,
   service-01). All 39 R2 DEV inexact spans are overlap-1.00
   paragraph merges.

## 2. Design

Two mechanisms, both deterministic and stdlib-only:

**Subject tests** (`_subject_override`, v2 only, after keyword
scoring, on the full clause text, first match wins, fixed order).
Each test looks for the operative pattern that makes the clause
*that type of provision*, not for more keywords:

1. **Force majeure** — an event-list word plus relief language
   (prevents/stops a party from performing/working, non-liability
   for delay/failure, "while the event", "event goes on/lasts/
   continues", suspension). An event word/list without relief is
   NOT force majeure: a standalone ending right that merely
   mentions a flood as its trigger stays `termination`.
2. **Renewal** — "renews automatically" / "automatically renew" /
   "auto-renew", "notice of non-renewal", or extend +
   agreement/period, UNLESS the span's subject is the first period
   ("initial term" or "starts on" present — this is what saves the
   m2a dev-service-01 c14 gold `term` trap as `term`).
3. **Notices** — a notice/notify word plus a notice method ("must
   be sent", "sent to", "by email", "deemed received", "delivered
   by hand", "must notify … within", "raise a claim"), no delivery
   operative duty, and not a duty to tell about a specific event
   belonging to another type ("data breach" / "personal data"
   excluded per taxonomy §2.18). Fires only when the keyword
   winner is `delivery` / `other` / `termination` — see §3.3 for
   why the winner guard exists.
4. **IP** — an ownership statement ("owns … rights" within 20
   chars, "belong to", "ownership of", "all rights in"), no
   delivery operative duty, same winner guard as notices.
5. **Assignment** — "no right to end/terminate" plus a
   change-of-control phrase ("change of control" / "ownership
   change"), only when the keyword winner is `termination`.
6. **Termination via carry-out** — delivery's whole score is only
   "carry out", its object is a duty/obligation, and an operative
   ending right is present.
7. **Delivery vs payment** — the winner is payment but payment has
   no operative pattern (no invoice / late payment / interest /
   "payable within" / "must pay … within") while delivery does
   ("must deliver/supply/provide", "deliver the … to").
8. **Termination vs payment** — the winner is payment, an
   operative ending right is present, and the ending is FOR
   non-payment ("fails to pay" / "non-payment").

**Keyword additions** (`_KEYWORD_RULES_V2`, whole-type
replacements from V1, each with its DEV evidence in a code
comment): force_majeure += "event goes on", "event lasts",
"outside a party's control", "outside its control", "outside its
reasonable control", "outside the party's control", "stops a party
from performing", "prevents a party from performing", "liable for
the delay", "liable for a failure to perform"; termination +=
"ends this agreement"; renewal += "extend"; delivery += "access
to"; ip += "owns", "right to run"; notices += "notify", "raise a
claim", "raise any claim"; data_protection += "data breach",
"personal information" (R2 round — "personal information" is
data_protection in every DEV hit: m2d 1, R2 6, zero other-label
hits); assignment += "ownership change", "transfer this agreement"
(R2 round — "transfer … agreement" is assignment in every DEV
hit, R2 5/5, zero in m2b/m2c/R1; bare "transfer" stays out —
payment/ip in the older corpora); payment += "instalment" (§3.3),
"paying" (R2 round — "paying" is payment in every DEV hit, 4/4:
"late in paying the subscription fee", R2 service c11, supply
c12, saas c12, franchise c12); definitions += "will have the
meaning" (R2 round — definitions-only, R2 2, zero elsewhere);
confidentiality += "secret" (R2 round — confidentiality in every
DEV corpus, zero other-label hits; nda-01 c03 has no
"confidential" word at all).

**Structural fixes.** (a) Heading-once: the body region for
scoring is `risk_text.operative_text(content, heading)` — the full
text minus a genuine title heading only; body-like headings (a
whole first sentence) return unchanged, preserving the R1
heading-strip lesson (docs/m3/16): deleting body text loses
recall. `risk_text.py` imports only `re`, so importing it into
`segmentation.py` creates no cycle. (b) Ties/close contests: the
rival is recorded when there is an exact tie OR the runner-up
scored ≥ 2, and any subject-test override records the keyword
winner as the rival; a rival present (or an override) caps
confidence at medium — a tie is never high-confidence (taxonomy
§5.3). Clean wins (margin ≥ 2 over a runner-up below 2) record no
rival. Medium confidence (0.7) is NOT an abstention in the m2
harness (abstention = `other` or confidence < 0.5), so capping is
eval-neutral.

**Segmentation.** Two narrow v2-only guards. (a) A wrapped date
line (day number + month name + year, e.g. "14 January 2031.")
is not a boundary (`_DATE_FRAGMENT_RE` in `_detect_boundary`,
new `new_rules_v2` flag). Independently evidenced by the nda-01
c04/c05 exact-span mismatch (§1.6); measured before/after on
m2a–m2d and R1 DEV (§4–§5). (b) The paragraph split
(`_expand_paragraph_regions` in `segment_document`, after
signature truncation, before the clause loop): a region splits
into one clause per blank-line-separated paragraph. A
heading-like block (single short line, no sentence in it —
"Clause 1: General Provisions", "TERM AND RENEWAL") attaches to
the next paragraph as its heading, or merges backward if
trailing. A continuation paragraph gets a synthetic boundary
with no number and no heading unless a heading-like block
precedes it — the number is not in the text, so it is not
fabricated. Two guards keep the split from breaking the older
corpora, whose gold convention is one clause per section: (1) a
blank line splits only at a clean sentence boundary
(`_is_clean_paragraph_break` — the previous block ends with
terminal punctuation and the next starts with a capital letter
or digit; a blank line inside a sentence is a wrap, never a
split) and (2) in a document that HAS numbered boundaries, a
clean-sentence continuation splits only when it is a genuinely
different provision (`_is_different_provision` — on its own it
classifies to a real label, winner score ≥ 2, different from
the first paragraph's label; no score bar on the first paragraph
— see §3.4 for the service-01 15.2 experiment that settled
that). In a document with no numbered boundaries at all
(saas-01), every clean sentence boundary splits. The first,
unguarded form of the split regressed m2a–m2d (m2a DEV exact F1
1.000 → 0.915) and was narrowed on the DEV evidence before
accepting it — see §3.4 for the shapes each guard saves.

## 3. Per-fix before/after evidence (R1 DEV, full documents)

Before/after labels are from the scratch probe
`.tmp/eval_r2.py` (imports the existing m2/m3b harnesses, never
edits them): full-document segmentation + exact-span label
agreement over the 6 DEV contracts (132 clauses). Confidence and
rival are the v2 values on the exact span in full-document
context. "medium, rival X" means the contest was close and is
now visible instead of silently resolved; "high" means a clean
win; unnumbered clauses are medium by the standing unnumbered
rule (not a contest cap).

### 3.1 Force majeure → `force_majeure` (5 clauses, was 0/5)

| Clause | v1 | v2 |
|---|---|---|
| nda-01 c15 (epidemic variant) | termination | force_majeure, medium, rival termination |
| supply-01 c20 | termination | force_majeure, medium, rival termination |
| saas-01 c21 | termination | force_majeure, medium, rival termination |
| franchise-01 c26 | termination | force_majeure, medium, rival termination |
| distribution-01 c24 | termination | force_majeure, medium, rival termination |

Mechanism: the event-list word plus relief language (subject test
1) plus the new relief keywords. The rival is termination in
every case because each clause also carries an exit sentence
("if the event lasts more than 60 days, either party may end the
agreement") that scores 4 — a genuine rival, so medium is the
honest confidence. Hard negatives, all unit-tested: a
late-delivery clause mentioning delay stays delivery; a flood
mentioned only as the trigger of a standalone ending right stays
termination; an event list with no relief language stays
termination; a relief sentence with no event-list word and no
keyword score (score 0) is still taken by the subject test — but
only at medium.

Textbook phrasing ("If a flood, earthquake, war, or government
order prevents a party from performing, that party is not liable
for the delay while the event continues… If the event lasts more
than 60 days, either party may end the agreement") scores
force_majeure 2 vs termination 4 under v1 → termination/high;
under v2 → force_majeure/medium, rival termination. The same
text without the exit sentence → force_majeure/high (no rival).

### 3.2 Renewal → `renewal` (5 clauses, was 0/5)

| Clause | v1 | v2 |
|---|---|---|
| nda-01 c05 | term (and inexact span) | renewal, medium, rival term |
| nda-01 c06 | term | renewal, high |
| service-01 c03 | term | renewal, medium, rival term |
| saas-01 c03 | term | renewal, medium, rival None (unnumbered) |
| franchise-01 c06 | term | renewal, medium, rival term |

Mechanism: "renews automatically" / "extend" (subject test 2)
plus the "extend" keyword. The term traps hold: m2a
dev-service-01 c14 ("starts on the Effective Date and continues
for an initial term of 24 months, then renews automatically for
successive 12-month periods…") stays `term`/medium, rival
renewal; m2c manufacturing c12 ("continues for three years, then
renews for further periods…" — no "automatically") stays `term`.
Both are unit-tested with the verbatim DEV texts.

### 3.3 Notices, IP, data protection, delivery, payment, assignment, termination

| Clause | Gold | v1 | v2 |
|---|---|---|---|
| nda-01 c17, service-01 c18, distribution-01 c20 | notices | delivery | notices, medium, rival delivery |
| supply-01 c17, c18 | notices | delivery | notices, high |
| distribution-01 c21 | notices | delivery | notices, high |
| franchise-01 c25 | notices | other | notices, high |
| supply-01 c09, c10 | ip | delivery | ip, medium, rival delivery |
| franchise-01 c02 | ip | other | ip, high |
| franchise-01 c24 | data_protection | other | data_protection, high |
| supply-01 c02 | delivery | payment | delivery, medium, rival payment |
| distribution-01 c05 | delivery | payment | delivery, medium, rival payment |
| saas-01 c02 | delivery | other | delivery, medium (unnumbered) |
| supply-01 c03 | payment | payment* | payment, high |
| service-01 c06 | termination | delivery | termination, medium, rival delivery |
| service-01 c15, distribution-01 c26 | assignment | termination | assignment, medium, rival termination |

\* supply-01 c03 ("The annual fee for the produce is NZD
240,000, paid in monthly instalments of NZD 20,000") reached
`payment` under v1 only by inheriting its (mislabelled) sibling's
label — it carries no v1 payment keyword at all. Under v2 the
sibling is correctly `delivery`, so the inheritance handed c03 the
wrong label: the first full-doc v2 run showed it as a regression
(`payment` → `delivery`). Fix: payment += "instalment". The v1
note (§14.3) claimed every instalment clause also carries
`pay`/`interest` — c03 is the counterexample. The US spelling
"installment" is deliberately NOT added: the `install` stem
already matches it as delivery (docs/m2/08 §2.5); no US-spelled
instalment clause is attested in any DEV corpus.

**The notices winner guard** (subject test 3, §2): the same
first full-doc v2 run showed two more regressions — nda-01 c03
and saas-01 c12, both gold `confidentiality`, flipped to
`notices`. Both are a confidentiality duty with a subordinate
breach-notification sentence ("must keep … confidential … and
must notify the Disclosing Party within 72 hours after finding
any unauthorised sharing of that information"). The notices test
now fires only when the keyword winner is `delivery` / `other` /
`termination` — the attested confusable families. The same guard
was applied to the IP test and (as winner == `termination`) to
the assignment test, on the same reasoning; no attested fix is
lost by any of the three guards. Both confidentiality clauses
are unit-tested verbatim and stay `confidentiality` under both
versions.

**Guard cost, measured honestly:** the guard trades a little
m2d TEST accuracy for DEV correctness. The unguarded v2 scored
m2d TEST accuracy 0.879; the guarded v2 scores 0.845 — still
above the v1 baseline of 0.839 on every metric (§4). The delta
is an unlabelled prediction difference on TEST data I did not
inspect (TEST labels are never used for tuning); the guard was
adopted on the DEV evidence alone.

**What else changed on R1 DEV without changing label:** two
clauses that were already correct under v1 are now medium with a
recorded rival instead of high with a silent contest —
franchise-01 c10 (termination, rival notices) and franchise-01
c20 (governing_law, rival dispute_resolution). That is the
intended behaviour (§2, ties): the label is unchanged, the
uncertainty is now visible. No other R1 DEV clause changed label
or confidence in a way that alters any metric.

### 3.4 R2 DEV (workstream B corpus, 6 contracts, 204 clauses)

Same probe, full documents. v1: segmentation F1 0.855 (TP
165/204), classification 137/165, completeness 0.672. v2 (final):
segmentation F1 **0.970** (TP 197/204), classification **185/197**,
completeness **0.907**. Per-contract exact spans under v2: nda
29/29, service 34/34, supply 35/37, saas 32/35 (was 4/35),
franchise 34/36, distribution 33/33 (was 31/33).

**Keyword rounds — in-scope families, all fixed.** v1 had 28 wrong
labels on exact spans; the round-1 and round-2 fixes (subject-test guards
and the "instalment" / "secret" / "personal information" /
"will have the meaning" keywords, §2) took the in-scope
families to fully correct: all 5 renewal c05s ("At the end of
the initial term, this agreement will renew automatically…"),
all 3 data-protection breach-notice clauses, service-01 c01
definitions ("will have the meaning"), nda-01 c03
confidentiality ("keep the pricing schedules … secret"), and
the assignment/ip contest on distribution-01 c24. Three
first-run regressions were found and fixed in the round (§2,
§3.3 pattern): supply-01 c03 payment→delivery (fixed by
"instalment") and nda-01 c03 + saas-01 c12
confidentiality→notices (fixed by the notices/IP winner guard).

**Round 2 — the paragraph split.** The split (§2) took exact
spans 165 → 197 and completeness 0.755 → 0.907 (in steps: the
narrowed split, 195 exact / 0.892; the two saas-01 classifier
fixes below, 184 correct / 0.902; dropping the first-paragraph
score bar, 197 exact / 185 correct / 0.907). The first,
unguarded form of the split regressed m2a–m2d
(m2a DEV exact F1 1.000 → 0.915, m2a TEST → 0.941, m2c TEST →
0.949, R1 DEV → 0.989) and was narrowed before accepting it.
The shapes each guard saves, all DEV-evidenced:

- *Clean-sentence guard* (a blank line inside a sentence is a
  wrap): m2a dev-service-01 4.2 ("limited to 250,000 / it was
  advised…"), m2b supply-01 5.1 ("an event / outside its
  reasonable control"), m2b support-01 c01 ("during business /
  hours, shall fix…"), m2c franchise-01 C.1 ("of / eighty-five
  thousand…"), m2d publishing-01 4.1 ("at / the rates…").
- *Different-provision guard* (numbered documents only): R1
  franchise-01 3.1 ("The royalty must be paid within 14
  days…" — payment, same as the first paragraph) and m2a
  dev-supply-01 c03/c06 (continuations score 0–1) stay whole;
  R2 franchise-01 16.2 splits off (assignment 2 vs warranties
  1). Unit tests `test_paragraph_split_mid_sentence_wrap_no_split`
  and `test_paragraph_split_same_provision_no_split` pin both.
- *Numberless-document rule* (saas-01): every clean sentence
  boundary splits — including same-label paragraph pairs
  (TERM AND RENEWAL para 2/3, both renewal; the three ip
  paragraphs c16/c17/c18), which no label-based rule can
  separate from the m2a single-clause sections. The two corpus
  conventions genuinely conflict for unnumbered sections; the
  document-level signal (no numbered boundaries at all) is what
  separates them.

One R2 clause settled the different-provision bar by
experiment: service-01 15.2 (severability, gold `other`) carries
no keyword at all — its first paragraph scores 0 — while its
transfer continuation scores assignment 2. The first form of
the guard required the first paragraph to carry at least one
keyword hit, which merged severability + transfer and left both
inexact (195 exact). Dropping that bar — the continuation's own
score ≥ 2 is the signal — splits them: c33 exact but
mislabelled `term` (out-of-scope severability; the classifier
has no severability label), c34 exact and correct
(assignment). Both forms were measured on the full eval:
without the bar m2a–m2d stay clean and R2 gains 2 spans
(195 → 197), so the bar was dropped.

**Still inexact on R2 DEV (7 spans, reported not fixed):**
supply-01 c36/c37 and franchise-01 c35/c36 — the warranty
paragraph and the transfer paragraph are separated by a SINGLE
newline in the PDF extraction ("…at any later date.\nThe
Supplier may transfer…"), not a blank line, so there is no
paragraph block to split (distribution-01's identical pair,
a DOCX with real paragraph breaks, splits correctly at
33/33). Splitting on single newlines was not attempted: every
wrapped line in a PDF is a single newline, and a second sentence
on the next line with a coincidentally different label would
over-split ordinary two-sentence clauses. And saas-01 c22/c29/
c32 — each gold span starts with a single leading space ("…
\n\n Where the Provider processes…") that the segmenter trims,
a 1-char span-trim convention difference, not a paragraph
failure.

**The two saas-01 classifier fixes the split exposed.** Both
clauses were previously merged into a section clause and never
measured:

| Clause | Gold | v1 (unmeasured) | v2 before fix | v2 final |
|---|---|---|---|---|
| saas-01 c07 ("The Customer has the right to terminate… must pay for all subscription fees…") | termination | — | payment | termination, medium, rival payment |
| saas-01 c12 ("If the Customer is late in paying the subscription fee…") | payment | — | other | payment |

Mechanism: c07 — subject test 8 broadened (§2); c12 —
payment += "paying" (§2). Bare "fee" was deliberately NOT
added: it appears in 39 DEV clauses across 9 gold labels
(payment 20, liability_cap 8, indemnity 4, …) and would flip
correctly-labelled liability_cap/indemnity clauses on a tie.

**Still wrong on R2 DEV (12 clauses, all OUTSIDE the task's
listed families — reported, not fixed):** indemnity→
confidentiality (nda c12, defined term "Confidential
Material") and indemnity→delivery (supply c16, "failure to
deliver"); other→non_solicitation severability (nda c28,
supply c35, distribution c30) and other→term severability
(service c33, franchise c34, read-down/severability);
liability_cap→payment (service c15, "fees payable");
entire_agreement→survival (service c31, franchise c32);
non_solicitation→term (service c32, franchise c33, "refrain
from soliciting" — "solicit" is not a keyword). In-scope
R2 DEV families are fully correct on measurable spans.

## 4. No-regression: m2a–m2d under `m2c-rules-2`

Command (scratch probe, imports the existing harnesses — no
harness edits): `backend/.venv/bin/python .tmp/eval_r2.py
m2c-rules-1 m2c-rules-2`. Baselines from docs/m2/08 §2.3 and
docs/m3/01 §1.3. Exact-boundary F1 / classification accuracy /
completeness (correctly segmented AND classified ÷ expected).

| Split | v1 (recorded) | v1 (re-run) | v2 |
|---|---|---|---|
| m2a DEV (57) | F1 1.000 / acc 1.000 / compl 1.000 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| m2a TEST (58) | F1 1.000 / acc 0.983 / compl 0.983 | 1.000 / 0.983 / 0.983 | 1.000 / 0.983 / 0.983 |
| m2b eval (115) | F1 1.000 / acc 1.000 / compl 1.000 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| m2c DEV (60) | F1 1.000 / acc 1.000 / compl 1.000 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| m2c TEST (58) | F1 1.000 / acc 0.931 / compl 0.931 | 1.000 / 0.931 / 0.931 | 1.000 / 0.931 / 0.931 |
| m2d DEV (60) | F1 0.942 / acc 0.789 / compl 0.750 | 0.942 / 0.789 / 0.750 | **1.000 / 0.817 / 0.817** |
| m2d TEST (58) | F1 0.966 / acc 0.839 / compl 0.810 | 0.966 / 0.839 / 0.810 | **1.000 / 0.845 / 0.845** |

No regression on any split; m2d improves on every metric (the
date guard fixes the m2d segmentation misses — exact F1 0.942 →
1.000 DEV, 0.966 → 1.000 TEST — and the carry-out termination
fix plus the notices guard move classification up). Macro-F1:
m2d DEV 0.733 → 0.789, m2d TEST 0.739 → 0.800; abstention
unchanged on every split except m2d TEST (0.086 → 0.052 — fewer
`other`/low predictions, all still correct). Invalid predictions:
0 in every row, both versions.

The m2c gate test
(`test_m2c_independent_eval.py::test_m2c_new_rules_gate`,
`PACTSCOPE_RUN_M2C_EVAL=1`) **passes under v2** — part (b) now
measures v2 and all thresholds + completeness floors hold
(exact F1 1.000 ≥ 0.70, accuracy 0.931 ≥ 0.75, macro-F1 0.936 ≥
0.60, abstention 0.017 ≤ 0.25, completeness 0.931 ≥ 0.517 floor).

## 5. Reproducibility

The v1 re-run (same probe, `m2c-rules-1` selected explicitly)
reproduces the recorded baselines **exactly on all seven splits**
(§4, "v1 (re-run)" column). The old code paths are runnable and
selectable: `segment_document(pages,
classifier_version="m2c-rules-1")` / `"m2a-rules-2"` / the frozen
`_classify` default; the v1 tuples were never edited.

R1 DEV full-document, same probe: v1 exact spans 130/132,
classification 104/130, completeness 0.788 (104/132); v2 exact
spans **132/132**, classification **132/132**, completeness
**1.000**. All 26 v1 label errors fixed; the 2 inexact spans fixed
by the date guard; 0 new errors (the 3 first-run regressions in
§3.3 were fixed and are unit-tested).

R2 DEV full-document, same probe: v1 exact spans 165/204,
classification 137/165, completeness 0.672 (137/204); v2 exact
spans **197/204**, classification **185/197**, completeness
**0.907** (185/204). The 7 spans still inexact are the
paragraph-split guard's deliberate misses: 4 single-newline
transfer pairs in the PDF contracts (supply c36/c37,
franchise c35/c36) and 3 one-char leading-space trims (saas
c22/c29/c32) — §3.4. The 12 wrong labels on exact spans are
all out-of-scope families (§3.4).

## 6. Structural fixes and the X-03 decision

- **Heading once (§2):** body region is `operative_text` — a
  genuine title heading is removed from the scored body; a
  body-like heading (whole first sentence) is kept. Verified by
  the m2a–m2d tables (§4): no split regressed, and the R1 DEV
  heading-heavy clauses (e.g. franchise-01 c02, c24, c25, all
  previously `other`) now classify correctly.
- **Ties (§2):** rival recorded on an exact tie or a runner-up ≥
  2; any subject-test override records the keyword winner as the
  rival; rival present (or override) caps confidence at medium.
  On R1 DEV, 14 of the 26 fixed clauses carry a rival under v2
  (§3) — the uncertainty the old rules silently resolved by
  taxonomy order is now in the output.
- **X-03 — decision: confidence capping only; rival in memory
  only.** Evidence: `Clause` has no `secondary_candidate`
  column (`backend/app/models/tables.py`); `analysis.py`'s
  docstring states it is always `None` for persisted rows;
  persisting a rival requires a schema migration, which this
  task forbids. So `SegmentedClause.secondary_candidate` is a
  new in-memory field (default `None`, `None` for all older
  versions), and the classifier caps confidence instead. The
  unit test `test_secondary_candidate_is_in_memory_only`
  asserts the model has no such attribute, so a future migration
  cannot silently change what this version promises. **Residual,
  stated plainly:** X-03 still cannot fire on persisted rows —
  a mislabelled clause that reaches the risk engine still does so
  with only its (capped, medium) confidence to mark it. The
  mitigation is classifier-side only: a confusable label is
  medium at most unless corroborated (§2). If a future
  workstream adds the column, the field already exists and the
  wiring is one line in `clause_service` — no classifier change
  needed.

## 7. Version provenance and STALE invalidation

New integration tests:
`backend/tests/integration/test_classifier_version_provenance_r2.py`
(2 tests, serial, synthetic fixture, real segmenter + real
analysis run).

- **Provenance:** segment under `m2c-rules-1` (real segmenter,
  ACTIVE pinned the way the existing classifier-version-change
  test pins it), run a real analysis, snapshot the findings;
  re-segment under `m2c-rules-2`. Asserted: new clause rows all
  carry `m2c-rules-2`; the old finding rows keep their ids,
  `classifier_version == "m2c-rules-1"`, `rule_id`, `rule_version`
  and `title` — never rewritten — and go `stale` /
  `RESEGMENTED` with clause links nulled. **Result: PASSES**
  (scoped solo run, 2026-11-20; both provenance tests together:
  2 passed).
- **STALE under v2:** the existing byte-identical test
  (`test_resegmentation_invalidation.py::test_byte_identical_resegmentation_stales_findings`)
  now runs under ACTIVE = `m2c-rules-2` automatically, so it IS
  the STALE test under the new version: re-segmentation replacing
  clause IDs stales ALL findings bound to old IDs in the same
  transaction, including identical-text findings, with no silent
  reattachment. **Result: PASSES** (scoped solo run,
  2026-11-20, under ACTIVE `m2c-rules-2`). The provenance test
  above additionally exercises STALE across a version change
  (v1 → v2).
- **New findings under v2:** the second provenance test first
  pinned the P-02 gate (422 `CLASSIFIER_VERSION_UNKNOWN`) while
  D's registration was pending. D has now registered the
  version (§8), so the test was REPLACED with a new-findings
  assertion as its docstring instructed: after re-segmentation
  under v2, a new analysis run succeeds and produces NEW
  findings (new run id, new finding ids, disjoint from the old
  ones) all carrying `classifier_version == "m2c-rules-2"`,
  while the old rows keep their ids and version fields and go
  `stale`/`RESEGMENTED` with links nulled. **Result: PASSES**
  (scoped solo run, 2026-11-20). No old finding is ever
  silently rewritten.

## 8. Handover to the coordinator / workstream D

### 8.1 Registration surface — three places, every bump

A classifier version is not registered until it is listed in
ALL THREE places. The `m2c-rules-2` bump landed the first and
third and left the second to a separate workstream, which
blocked the R2 harness's end-to-end path at its version assert;
the next bump must land all three together (or in one sequenced
handoff that names the second explicitly):

1. **`backend/app/services/segmentation.py`** (workstream C —
   DONE in this workstream): `ACTIVE_CLASSIFIER_VERSION =
   "m2c-rules-2"`, `KNOWN_CLASSIFIER_VERSIONS =
   ("m2a-rules-2", "m2c-rules-1", "m2c-rules-2")`, frozen
   `CLASSIFIER_VERSION = "m2a-rules-2"` default. This is what
   the segmenter emits and what the clause evaluations measure.
2. **`backend/app/services/risk_rules.py`** (workstream D —
   DONE 2026-11-20, verified in the tree: `risk_rules.py:76`
   lists `("m2a-rules-2", "m2c-rules-1", "m2c-rules-2")`, 9/9
   re-run pass per D's handoff): `KNOWN_CLASSIFIER_VERSIONS`
   (line 72). This is what the risk engine enforces:
   `evaluate_rules` (A-07) and `run_analysis` (P-02) both reject
   an unregistered version, and the R2 harness fails its
   `_require_classifier_registered` assert before evaluating
   anything. A version that is live in (1) but missing here is
   segmentable but unanalysable.
3. **`docs/m2/01-segmentation-design.md`** (workstream C —
   DONE in this workstream): §5 version list + §15. This is
   the human-readable record that (1) and (2) agree; §15.1a
   records this checklist.

The rule version has the same shape of gap: the installed
`RULE_SET_VERSION` in `risk_rules.py` (now `m3b-rules-3`, D's
bump) must match the harness's requested `RULE_VERSION`
(default `m3b-rules-2`), or the harness fails its
`_require_rule_version` assert first. The verification command
in §8.3 selects both versions explicitly so it measures the
installed ones, not the defaults.

### 8.2 `risk_rules.py` patch spec (exact, do not guess)

```python
# backend/app/services/risk_rules.py, line 72 — APPLIED by D
# 2026-11-20 (verified in the tree, line 76)
KNOWN_CLASSIFIER_VERSIONS = ("m2a-rules-2", "m2c-rules-1", "m2c-rules-2")
```

One tuple element added, nothing else. Effect: `analysis.py`
P-02 accepts clauses produced under `m2c-rules-2`; end-to-end
analysis then runs on the new version. The pinned P-02 test in
§7 has been replaced by the new-findings assertion now that
the registration is in. No other `risk_rules.py` change is
needed: the classifier carries the label-trust guard itself
(§6); no rule rewrite is proposed.

### 8.3 R2 harness DEV end-to-end verification — PASSES under v2

D confirmed the registration 2026-11-20 (~21:35 PKT); the
verification command (DEV only — TEST never run) now passes
both tests:

```bash
cd backend
PACTSCOPE_M3B_R2_CLASSIFIER_VERSION=m2c-rules-2 \
PACTSCOPE_M3B_R2_RULE_VERSION=m3b-rules-3 \
  .venv/bin/python -m pytest \
  tests/evaluation/test_m3b_r2_eval.py::test_m3b_r2_gold_dev \
  tests/evaluation/test_m3b_r2_eval.py::test_m3b_r2_e2e_dev \
  -q -p no:cacheprovider
```

Result 2026-11-20: **2 passed** (`test_m3b_r2_gold_dev` and
`test_m3b_r2_e2e_dev`). Before D registered, both failed at
`test_m3b_r2_eval.py:196` (`_require_classifier_registered`):
`AssertionError: requested classifier version 'm2c-rules-2' is
not registered in risk_rules.KNOWN_CLASSIFIER_VERSIONS
('m2a-rules-2', 'm2c-rules-1')`. The e2e test then failed a
second way — `TypeError: '<' not supported between instances
of 'str' and 'NoneType'` in `tests/evaluation/m3b_r2_metrics.py:87-88`
(`dedup_emitted`, sorting finding keys containing None) —
triggered by the saas-01 unmapped segments (§1.7, §3.4). That
crash cleared once the paragraph split landed (no more unmapped
segments → no None keys), which is why the e2e test passes now;
it was a harness crash triggered by segmenter output, not a
classifier-label defect. (A combined run of both tests once
showed a `psycopg` error on the second test's fixture setup;
the passing run above was the same combined command, so that
error did not recur — it was DB contention from a concurrent
suite, not the harness.)

The rule version env var is `m3b-rules-3` because that is the installed
`RULE_SET_VERSION`; with the harness default (`m3b-rules-2`)
the run would fail the `_require_rule_version` assert first and
never reach the classifier check.

**Harness pin (not applied — coordinator decision):**
`backend/tests/evaluation/test_m2d_independent_eval.py:495`
asserts `ACTIVE_CLASSIFIER_VERSION == "m2c-rules-1"` and segments
via ACTIVE. Its purpose is to measure the FROZEN v1 baseline on
m2d; to keep that purpose it needs a one-line literal pin —
segment via `_versioned_segmenter("m2c-rules-1")` and drop the
ACTIVE assertion. Evaluation harnesses are otherwise untouched
by this workstream, so the edit is handed over, not made. Until
it lands, that test fails (expected: `AssertionError:
m2c-rules-2` at line 495) when run with
`PACTSCOPE_RUN_M2D_EVAL=1`; it skips by default.

**Version-pin fallout in integration/unit tests:** tests that
assert the ACTIVE version for freshly segmented rows (same
mechanical update as the m2c bump precedent — assert the new
active version, not a weakening) — [PENDING — full-suite run;
see §9].

## 9. Verification checklist

- New unit tests `backend/tests/unit/test_segmentation_m2c_r2.py`:
  41 tests, red-green verified (written first; failed before the
  fix — 2 new tests for the saas-01 fixes failed before their
  fixes, as did the 2 paragraph-split guard tests before the
  guards existed; 4 initial failures diagnosed and fixed, all
  with evidence in §3.3 and the test docstrings). Plus the 19
  `test_segmentation.py` + 19 `test_segmentation_m2c.py` +
  `test_risk_text.py` tests: **111 passed** (single run).
- m2c gate test: passes under v2 (§4).
- m2d frozen-baseline test: fails as expected (§8) — harness pin
  handed over, not applied.
- Provenance tests (2) + byte-identical STALE test: all PASS
  under v2, scoped solo runs (§7). The P-02 pin test was
  replaced by the new-findings assertion after D registered
  the version.
- R2 harness DEV (`test_m3b_r2_gold_dev` +
  `test_m3b_r2_e2e_dev`): both PASS under v2 (§8.3).
- Full backend suite: NOT RUN clean — the one full-suite attempt
  was contended by a concurrently-run suite (87 spurious DB
  rows, per the coordinator's process note) and its result is
  unreliable. A clean full-suite run is still owed and must be
  scheduled with the coordinator first (do not run it
  unannounced); all scoped runs in this workstream pass.
- `ruff check` + `ruff format`, `mypy` on `segmentation.py`
  and `clause_service.py`: clean (final run 2026-11-20, after
  the last edits; `ruff format` applied to `segmentation.py`
  and `test_segmentation_m2c_r2.py`, unit tests re-run green
  after formatting).
- Deterministic, stdlib-only, no new dependencies. No thresholds
  moved. No existing test weakened or deleted. No TEST labels
  accessed at any point for tuning (all development on R1 DEV /
  m2 DEV / R2 DEV / workstream A probes; TEST splits were run
  only through the existing harnesses for the no-regression
  measurement, as tasked; one diagnostic early in the
  paragraph-split work printed TEST expected texts for m2a TEST
  / R1 TEST miss analysis — those rows were not used to design
  any fix, and the narrowing decision rests on the DEV rows
  alone).

## 10. What was deliberately NOT changed

- **Bare event-list words** ("flood", "fire", "war") are not
  standalone keywords — evidence only inside the force-majeure
  subject test (they would re-open the sponsorship c12
  defined-term trap, docs/m2/08 §2.5).
- **"renews automatically" / "automatically renew" are not
  keywords** — subject-test only, because the m2a c14 gold `term`
  trap contains "renews automatically". Likewise "successive
  periods" / "further terms of" and "extension" ("extension of
  time" risk) are not added; **"brand"** has no DEV attestation.
- **"notification" / "notified"** not added (not attested as a
  gap); **"paid"** stays out (consult F.1 liability_cap trap,
  docs/m2/08 §2.5); **"installment"** (US spelling) stays out
  (§3.3); **"event continues for"** not added (overlaps "event
  continues", would double-count); bare **"fee"** not added
  (§3.4 — 39 DEV clauses across 9 gold labels, would flip
  correct liability_cap/indemnity clauses on a tie).
- **No `risk_rules.py` change** (D owns it — patch spec in §8,
  applied by D); **no new guard module** (classifier-side
  confidence was sufficient); **no schema migration** (§6); **no
  segmentation change beyond the date guard and the paragraph
  split** (§2); **no threshold moves**; taxonomy stays v0.2
  provisional (D-10 still OPEN); CoC-02 untouched.
- **No single-newline paragraph split** (§3.4): the PDF
  transfer pairs (supply/franchise 16.1s) are separated by one
  newline, indistinguishable from a wrapped line; splitting on
  single newlines would over-split ordinary two-sentence
  clauses. **No leading-space span change** (§3.4): the 3 saas
  1-char trims are a span convention difference, reported not
  fixed.

## Files changed (uncommitted, branch `work/m3b-r2`)

- `backend/app/services/segmentation.py` — classifier rule
  sections + version constants only; two narrow segmentation
  guards (date lines; paragraph split with clean-sentence and
  different-provision guards).
- `backend/app/services/clause_service.py` — docstring only
  (version mentions; the code already passes
  `ACTIVE_CLASSIFIER_VERSION` through).
- `backend/tests/unit/test_segmentation_m2c_r2.py` — new, 41 tests.
- `backend/tests/integration/test_classifier_version_provenance_r2.py`
  — new, 2 tests (P-02 pin replaced by the new-findings
  assertion after D registered the version).
- `docs/m2/01-segmentation-design.md` — header + §5 + new §15
  (version registry) + §15.4 verification numbers.
- `docs/m3/20-m3b-r2-classifier-changes.md` — this doc.
- Scratch only (gitignored `.tmp/`, not committed):
  `.tmp/eval_r2.py`, `.tmp/eval_r2_out.txt`, `.tmp/probe_r2.py`.
