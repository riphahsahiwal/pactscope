# M3-B-R2 Workstream A — Classifier Audit: commit-graph reconciliation, taxonomy vs classifier inventory, and root-cause attribution

**Status:** AUDIT ONLY. No code changes, no test changes, no branch operations, no commits, no pushes.
**Branch:** `work/m3b-r2` @ `f335f59` (repo `~/workspace/pactscope`).
**Date:** 2026-11-20.
**Authorisation:** M3-B-R2 coordinator brief (founder ordering: audit first; workstream C is blocked on this document).
**Sources read in full:** `~/workspace/your_files/pactscope-m3b-r1-completion-report-2026-11-20.md` §5–§6;
`~/workspace/your_files/pactscope-m3b-completion-report-2026-11-20.md` §6;
`docs/m3/14-m3b-evaluation.md`; `docs/m2/02-taxonomy-annotation.md` (taxonomy v0.2, PROVISIONAL);
`docs/m2/01-segmentation-design.md`; `docs/m2/03-evaluation.md`; `docs/m2/08-evaluation-m2c.md`;
`docs/m3/15-m3b-r1-evaluation-corpus.md`, `docs/m3/16-m3b-r1-heading-interface.md`,
`docs/m3/17-m3b-r1-pattern-fixes.md`; `docs/m3/11-m3b-rules-implementation.md` (read only);
`backend/app/services/segmentation.py` (in full); `backend/app/services/risk_rules.py` (read only).
**Constraints honoured:** D-10 deferred (no legal validation claims; taxonomy v0.2 stays provisional);
CoC-02 retains the approved provisional interpretation (documented, not rewritten);
synthetic data only; no real contracts. `m2a-rules-2` stays frozen and runnable;
`m2c-rules-1` stays preserved and runnable — any fix must be a NEW classifier version.

---

## Plain-English summary

Two things the R1 report said need correcting, and one thing it said needs sharpening.

**First, the commit-graph discrepancy is not a discrepancy.** `62b34fb` is the M3-B
implementation commit and `6b38658` is a docs follow-up on top of it on the same branch
(`work/m3b-incomplete`). Both commits exist, both stay exactly as they are, and no reset,
force-push, or rewrite is needed or permitted. (§0.)

**Second — and this is the audit's main finding — the R1 report's sentence "the
classifier has no `force_majeure` label" is literally wrong, and acting on it literally
would misdirect workstream C.** The `force_majeure` label exists in all three places
that matter: taxonomy v0.2 defines it (§2.15), the classifier's label set lists it
(`CLAUSE_TYPES`, `segmentation.py`), and the classifier has keywords for it
(`"force majeure"`, `"act of god"`, `"event"`, `"event continues"`). A textbook
force-majeure clause is labelled `force_majeure` with high confidence. What is true —
and what the R1 numbers actually prove — is narrower and more useful: **the label is
ineffective on the phrasing the corpora actually use.** The R1 corpus's force-majeure
clauses never contain the words "force majeure" at all (heading: "Events outside a
party's control"). Their only force-majeure signal is the bare word "event" (score 2),
while their closing exit sentence ("either party may end this agreement") scores 4
for `termination`. So all 11 force-majeure clauses in the R1 corpus — 6 of 6 on TEST —
land in `termination` with high confidence. The fix is to make the *existing* label
fire on attested phrasing, not to invent a new label. (§3, §5 pattern 1.)

**The same shape explains the other five failure patterns.** In every case the label
exists, has keywords, and fires on a clean textbook clause — and then loses on real
corpus phrasing, almost always to a scoring tie or a near-tie resolved against it:
`renewal` ties `term` 2–2 and loses on taxonomy order; `payment` ties or beats
`delivery` on a shared "Delivery and payment" heading; `notices` ties `delivery` 2–2
and loses on taxonomy order, and the word "notify" is not a keyword at all; `ip`
loses because "owns" is not a keyword (only the phrase "ownership of" counts) and
"delivery" is; `termination` loses to `delivery` because the phrase "carry out"
(weight 2) outscores the stem "terminat" (weight 1). The classifier is not missing
labels. It is losing close scoring contests on the exact words the corpora use, and
it records no rival label when it does — so the risk engine, which trusts a single
clause label absolutely (every rule except LP-01 iterates one `of_type(...)` list),
turns each lost contest into a false alarm or a missed risk. (§2, §4, §5.)

**Attribution in brief** (detail and evidence in §4):

| # | Failure pattern | Main cause | Mechanism in one line |
|---|---|---|---|
| 1 | `force_majeure` vs `termination` | (b) classification | FM 2 vs termination 4: bare "event" loses to "may end" + "end this agreement" |
| 2 | `delivery` vs `payment` | (b) classification | Shared heading + "payable" tips payment 3–2 (or a 2–2 tie lost on order) |
| 3 | `renewal` vs `term` | (b) classification | 2–2 tie, `term` earlier in taxonomy order; "renews automatically" misses the "automatically renew" phrase |
| 4 | `notices` vs `delivery` / `other` | (b) classification | 2–2 ties lost on order; "notify" is not a keyword; "fault" scores delivery |
| 5 | `termination` vs `payment` / `delivery` | (b) classification | 4–4 tie broken by heading hit (payment); "carry out" phrase beats "terminat" 3–2 (delivery) |
| 6 | IP misclassified as `delivery` / `other` | (b) classification + (c) rule gap | "owns" is not an ip keyword; but gold IP recall is 0.250 (3/12) even with correct labels — IP-01/IP-03 pattern gap is separate and real |

Boundary segmentation (a) is a real but secondary contributor: one renewal clause was
never segmented at all (D1 c05), and on fresh DEV the TR FDP 0.385 comes from
segmentation-split termination clauses (exit right and notice period in different
segments). It does not explain any of the six patterns above on TEST.

---

## §0. Commit-graph reconciliation

### The question

The previous reference was to `62b34fb` (the original M3-B branch) and the R1 report
cites `6b38658`. Are these two different branches, a rewrite, or the same line?

### Verified answer

They are two commits on the **same branch**, one on top of the other. `62b34fb` is the
M3-B implementation commit; `6b38658` is a docs follow-up on top of it. There is no
rewrite, no divergence, and nothing to repair.

### Commands run and their output

All commands run 2026-11-20 from `~/workspace/pactscope`, branch `work/m3b-r2`,
working tree clean (`git status --short` empty before this document was written).

```
$ git log --oneline work/m3b-incomplete
6b38658 docs: final Playwright numbers for the M3-B failed gate
62b34fb M3-B: deterministic risk candidates (IMPLEMENTED, NOT COMPLETE — TEST gate bars not met)
0f23572 docs: record M3-A commit hash + green CI run in MEMORY.md
4e5d7e4 M3-A: evidence integrity and risk intelligence foundations
...

$ git merge-base --is-ancestor 62b34fb work/m3b-incomplete; echo exit=$?
exit=0        # 62b34fb IS an ancestor of work/m3b-incomplete

$ git show -s --format='%H %s' 62b34fb 6b38658 0f23572 f335f59
62b34fb960f50e7f8179ac41a5856f0dc5cf0f4e M3-B: deterministic risk candidates (IMPLEMENTED, NOT COMPLETE — TEST gate bars not met)
6b38658dc8e9017d9326ccd043900d698d22a127 docs: final Playwright numbers for the M3-B failed gate
0f235723a869703a0bd67d0a8a59877f14ce86de docs: record M3-A commit hash + green CI run in MEMORY.md
f335f59c8dfc85fb9b9764d1e7591495c7ca9368 M3-B-R1: record NOT COMPLETE verdict in PLAN.md + MEMORY.md

$ git log --format='%H %s' -1 main
0f235723a869703a0bd67d0a8a59877f14ce86de docs: record M3-A commit hash + green CI run in MEMORY.md

$ git log --format='%H %s' -1 work/m3b-incomplete
6b38658dc8e9017d9326ccd043900d698d22a127 docs: final Playwright numbers for the M3-B failed gate

$ git log --format='%H %s' -1 work/m3b-r1
f335f59c8dfc85fb9b9764d1e7591495c7ca9368 M3-B-R1: record NOT COMPLETE verdict in PLAN.md + MEMORY.md

$ git log --format='%H %s' -1 work/m3b-r2
f335f59c8dfc85fb9b9764d1e7591495c7ca9368 M3-B-R1: record NOT COMPLETE verdict in PLAN.md + MEMORY.md

$ git merge-base --is-ancestor 6b38658 work/m3b-r1; echo exit=$?
exit=1        # 6b38658 is NOT an ancestor of work/m3b-r1
```

### Branch heads and graph

| Ref | Head | Contents |
|---|---|---|
| `main` | `0f23572` | M3-A record commit; unchanged by all M3-B work |
| `work/m3b-incomplete` | `6b38658` | `6b38658` (docs follow-up) on top of `62b34fb` (M3-B implementation) on top of `0f23572` (`main`) |
| `work/m3b-r1` | `f335f59` | R1 fix round; descends from `62b34fb` (the implementation commit), **not** from `6b38658` — the R1 branch was cut from the implementation commit, so the docs follow-up is not in its history |
| `work/m3b-r2` | `f335f59` | Branched from `f335f59` (same commit as `work/m3b-r1` tip at audit time); this audit is its first content |
| Draft PR #1 | base `main`, head `work/m3b-r1` @ `f335f59` | Draft, unmerged. PR state (draft, CI runs 44739033067 and 44739706220 both success) is as recorded in the R1 report §6; it was not re-verified live in this audit — no browser work was done. Local git state is consistent with it. |

```
0f23572 (main)
   |
   +-- 62b34fb "M3-B: deterministic risk candidates (IMPLEMENTED, NOT COMPLETE ...)"
   |      |
   |      +-- 6b38658 "docs: final Playwright numbers ..."  (work/m3b-incomplete tip)
   |
   +-- 62b34fb -- ... R1 commits ... -- f335f59  (work/m3b-r1 tip, work/m3b-r2 base)
```

### Ruling

**No reset, force-push, or rewrite is needed or permitted to resolve the discrepancy.**
Both commits stay exactly as they are. The two references describe two points on one
line of history: citing `62b34fb` names the implementation, citing `6b38658` names the
branch tip that contains it. Future references should cite the tip (`6b38658`) when
they mean "the M3-B branch as it stands" and `62b34fb` when they mean "the M3-B
implementation commit". Do not touch `main`, `work/m3b-incomplete`, `work/m3b-r1`,
or PR #1.

---

## §1. How the classifier actually scores (read this before the inventory)

All findings below follow from `backend/app/services/segmentation.py` (`_classify`,
`_KEYWORD_RULES` / `_KEYWORD_RULES_V1`, `segment_document`) and were verified by
running the real classifier (`backend/.venv/bin/python`, `segment_document(pages,
classifier_version="m2c-rules-1")`) on synthetic single-clause documents. No probe
result below is invented; every "segmenter says" line is observed output.

Scoring rules that decide every contest in §4:

1. **Keyword matching only, no model.** Each keyword pattern counts at most once per
   region (heading / body). Heading hits weigh 1; body single-word hits weigh 1;
   body multi-word phrase hits weigh 2.
2. **The heading is counted twice.** `_classify(heading, content, ...)` is called
   with `content` = the full clause text, which *includes* the heading line
   (`segmentation.py`, `segment_document`). A word in the heading therefore scores
   once as a heading hit and once again as a body hit. A misleading heading (or a
   first sentence stored as a heading — see `docs/m3/16`) double-counts.
3. **Ties go to a heading hit, then to the earliest type in taxonomy order**
   (`CLAUSE_TYPES`). The taxonomy order is: definitions, confidentiality, term,
   termination, renewal, payment, delivery, warranties, liability_cap, indemnity,
   ip, governing_law, dispute_resolution, assignment, force_majeure,
   data_protection, non_solicitation, notices, entire_agreement, survival, other.
   This systematically favours early labels: `term` beats `renewal`, `payment`
   beats `delivery`, `delivery` beats `ip` and `notices`, `termination` beats
   `force_majeure` on score alone (no tie-break needed there).
4. **Zero score → `other`, low confidence.** A clause with no keyword hit is `other`
   (or inherits a label from its parent/same-section sibling, capped at medium
   confidence). The risk engine never reads `other` clauses (X-01), so a mislabel
   to `other` is a *silent* false negative, while a mislabel to a wrong content
   type is a *loud* false positive.
5. **No rival is ever recorded.** `SegmentedClause` has no `secondary_candidate`
   field, and `secondary_candidate` is not a stored column on `clauses`
   (`backend/app/services/analysis.py` docstring: "it is always None for persisted
   rows"). The engine's X-03 check (medium confidence + rival in another rule
   family → abstain) therefore **cannot fire on a persisted row**. The one
   uncertainty mechanism the design provides for exactly these close contests is
   dead in production. The taxonomy's own rule (§4.1: one primary type, rival in
   `secondary_candidate`, low confidence on a tie) is likewise unimplementable
   until the column exists.
6. **Stems are blunt.** `"event"` matches any "event(s)"; `"terminat"` matches
   terminate/termination; `"term="` is whole-word so it does not match
   "termination". Whole-word markers (`=`) exist precisely because bare stems
   misfire — and the same trap the m2c notes record for `Provider`/`Licensed`
   applies to `Event` (a defined term for a festival — `docs/m2/08` §2.5,
   sponsorship c12, `other` → `force_majeure`).

---

## §2. Taxonomy vs classifier inventory (21 labels)

**Method.** For each label: (i) taxonomy definition quoted from `docs/m2/02`
§2.1–§2.21; (ii) classifier implementation cited by file/line in
`backend/app/services/segmentation.py` (`CLAUSE_TYPES` at lines 133–155;
`_KEYWORD_RULES` at lines 180–235; `_KEYWORD_RULES_V1` overrides at ~322);
(iii) a probe: the taxonomy's own example clause (or a minimally adapted
equivalent) fed through `segment_document` with `classifier_version="m2c-rules-1"`,
recording the predicted label and confidence. Probes are synthetic, one clause per
document, numbered heading.

**Result in one line:** all 21 labels are defined in taxonomy v0.2, all 21 are in the
classifier's label set, all 20 content types have keyword rules, and all 21 fire
correctly on clean textbook phrasing. **No label falls in case (c) — none is missing
from the taxonomy. No label falls in case (b) on textbook phrasing either.** The (b)
cases live one level down: the same labels are ineffective on the *attested corpus
phrasing* documented in §4. The inventory table records the textbook result; the
"Effective on corpus phrasing?" column records the attested result, with the
evidence in §4.

| Label | Defined in v0.2? | Implemented in `m2c-rules-1`? | Textbook probe result | Effective on corpus phrasing? |
|---|---|---|---|---|
| `definitions` | Yes — §2.1: "a provision that gives a defined meaning to a word or phrase" | Yes — `CLAUSE_TYPES`; keywords `defin`, `shall mean`, `means `, `defined as` | `definitions`, high | Yes (no failures attested) |
| `confidentiality` | Yes — §2.2: what information must be kept secret, who, how long, exceptions | Yes — keywords `confidential`, `non-disclosure`, `proprietary information` | `confidentiality`, high | Yes (no failures attested) |
| `term` | Yes — §2.3: how long the agreement lasts, start, own-terms end | Yes — keywords `term=`, `initial term`, `starts on`, `duration`, `shall remain in effect`, `commence` | `term`, high | **Over-fires**: wins 2–2 ties against `renewal` on taxonomy order (§4.3) |
| `termination` | Yes — §2.4: how/when a party can end early + consequences. Exclusion: "an event outside a party's control that prevents performance, where the span only describes that event (that is `force_majeure`)" | Yes — keywords `terminat`, `may end`, `end this agreement`, `end the agreement` | `termination`, high | **Over-fires**: wins every FM contest 4–2 (§4.1); also wins `assignment`→`termination` (4 clauses, R1 manifest) |
| `renewal` | Yes — §2.5: automatic renewal, length, how to stop it. Exclusion: "the length of the first period (that is `term`)" | Yes — keywords `renew`, `automatically renew`, `auto-renew` | `renewal`, high | **No — ineffective**: 16/28 renewal clauses → `term` (§4.3). "renews automatically" does not match the phrase `automatically renew`; "The term may be extended…" has no renewal keyword at all |
| `payment` | Yes — §2.6: what is paid, when, how, late payment. Exclusion: "a sentence that merely mentions a price inside a clause about something else" | Yes — keywords `payment`, `invoice`, `payable`, `late payment`, `fees`, + v1 `pay=`, `interest=` | `payment`, high | **Over-fires**: wins delivery contests 3–2 / on ties (§4.2); also wins `termination`→`payment` on a heading-hit tie (§4.5) |
| `delivery` | Yes — §2.7: what must be delivered/performed, by when, to what standard, acceptance | Yes — keywords `deliver`, `shipment`, `supply of`, `performance of the services`, + v1 `provide=`/`provides`/`providing`, `carry out`, `availab`, `install`, `fault` | `delivery`, high | **Over-fires**: wins ties vs `notices` and `ip` on taxonomy order; `carry out` (phrase, weight 2) beats `terminat` (§4.4, §4.5) |
| `warranties` | Yes — §2.8: promises that something is true | Yes — keywords `warrant`, `represent and warrant`, + v1 `warrants that` | `warranties`, high | Yes (no failures attested) |
| `liability_cap` | Yes — §2.9: caps the amount payable for a failure, or excludes kinds of loss | Yes — keywords `limitation of liability`, `liability shall not exceed`, `aggregate liability`, `liability cap`, `liability` | `liability_cap`, high | Yes (no failures attested) |
| `indemnity` | Yes — §2.10: one party covers the other's loss/cost/liability in stated situations | Yes — keywords `indemnif`, `indemnity` | `indemnity`, high | Yes as a label; but gold `indemnity` → `payment` cost 3 gold TPs in M3-B (franchise-02-c06, `docs/m3/14` §5.2) |
| `ip` | Yes — §2.11: who owns created work, licences, pre-existing material | Yes — keywords `intellectual property`, `copyright`, `licence=`/`license=` (whole-word in v1), `ownership of`, + v1 `belong`, `publish`, `trade mark`, `trademark` | `ip`, high | **No — ineffective**: "owns all rights" has no keyword (§4.6). Only the phrase `ownership of` and `belong` carry it |
| `governing_law` | Yes — §2.12: which law applies, which courts | Yes — keywords `governing law`, `jurisdiction`, `laws of` | `governing_law`, high | Yes (no failures attested) |
| `dispute_resolution` | Yes — §2.13: how a dispute is handled — negotiation, mediation, arbitration | Yes — keywords `dispute`, `arbitration`, `mediation` | `dispute_resolution`, high | Yes (no failures attested) |
| `assignment` | Yes — §2.14: transfer of rights/duties, consent; change-of-control rights | Yes — keywords `assign`, `change of control` | `assignment`, high | Partial: 4 gold `assignment` clauses → `termination` in the R1 manifest (2 on TEST) — the change-of-control exit sentence ("may end…") outscores `assign` |
| `force_majeure` | Yes — §2.15: what happens when an event outside a party's control prevents performance. Inclusion expressly covers "a right to end the agreement if the event lasts beyond a stated time, where the span's subject is the event itself" | Yes — `CLAUSE_TYPES` line ~148; keywords `force majeure`, `act of god`, `event`, `event continues` (unchanged in v1) | `force_majeure`, high | **No — ineffective on corpus phrasing**: 11/11 → `termination` (§3, §4.1) |
| `data_protection` | Yes — §2.16: how personal data is handled | Yes — keywords `personal data`, `data protection`, `data privacy` | `data_protection`, high | Partial: 5 gold `data_protection` clauses → `other` in the R1 manifest (4 on TEST) — "notify"/"tell" phrasings carry no keyword |
| `non_solicitation` | Yes — §2.17: limits on hiring staff, soliciting customers, competing | Yes — keywords `non-solicit`, `non-compete`, `shall not solicit`, + v1 `employ` | `non_solicitation`, high | Yes (no failures attested in R1) |
| `notices` | Yes — §2.18: how formal communications must be sent to count as received. Exclusion: a duty to tell about a specific event "belongs to `force_majeure` or `data_protection`, not `notices`" | Yes — keywords `notice`, `notices shall`, + v1 `delivered by hand` | `notices`, high | **No — ineffective**: 14/32 → `delivery`, 1 → `other`, 1 → `termination` (§4.4). "notify" is not a keyword |
| `entire_agreement` | Yes — §2.19: the written agreement is the whole deal; how it can be changed | Yes — keywords `entire agreement`, `amendment` | `entire_agreement`, high | Yes (no failures attested) |
| `survival` | Yes — §2.20: which duties continue after the agreement ends, and for how long | Yes — keywords `surviv`, `continue after`, `continues after` | `survival`, high | Partial: gold `other` → `survival` (franchise-02-c27) swapped the CS-01 "checked" span (`docs/m3/14` §5.2) — over-fires on "continue"-family wording |
| `other` | Yes — §2.21: a real provision that fits none of the 20 content types. Exclusion: "`other` is not a label for 'I am unsure between two types'" (§4.4, §6) | Yes — last in `CLAUSE_TYPES`; **no keywords by design** (zero-score label; also the forced label for ambiguous regions and for no-signal clauses, capped at low confidence) | `other`, low | Yes by design — but it is also where keyword gaps land silently (`data_protection` ×5, `ip` ×2, `notices` ×1 in the R1 manifest), and the engine never reads `other` clauses, so those are silent FNs |

**Case counts.** Case (a) defined + implemented + firing on textbook phrasing: **21/21**.
Case (b) defined but unimplemented or ineffective **on attested corpus phrasing**:
`force_majeure`, `renewal`, `payment` (over-firing, not under-firing), `termination`
(over-firing), `delivery` (over-firing), `notices`, `ip` — see §4 for which direction
each fails. Case (c) not in the taxonomy at all: **none**.

**Do not invent a new taxonomy label.** Every label the failure patterns seem to
call for already exists. What is missing is keyword coverage and scoring weight for
the attested phrasings of existing labels — that is workstream C's design space, in
a new classifier version.

---

## §3. The `force_majeure` question — answered explicitly

**One-sentence answer: the classifier DOES have a `force_majeure` label — it is
defined in taxonomy v0.2 §2.15, listed in the classifier's label set, has four
keywords, and fires with high confidence on textbook phrasing — so the R1 report's
sentence "the classifier has no `force_majeure` label" is incorrect, and what is
actually broken is that the label cannot win on the phrasing the corpora use.**

### Evidence, in three parts

**1. The taxonomy defines it.** `docs/m2/02` §2.15, `force_majeure`: "a provision
that says what happens when an event outside a party's control — such as a natural
disaster, war, or a government order — prevents that party from performing."
Inclusion covers "a list or definition of such events; a duty to tell the other party
promptly; suspension of performance while the event lasts; a right to end the
agreement if the event lasts beyond a stated time, where the span's subject is the
event itself." Exclusion: "ending the agreement for breach or convenience unrelated
to such an event (that is `termination`)". The taxonomy's §4.1 worked overlap says
explicitly: "A span that gives a right to end the agreement if a force majeure event
lasts more than 60 days is `force_majeure` when the span's subject is the event and
its consequences, and `termination` only when the span is a standalone ending right
that happens to mention the event as a trigger. In the v0.2 example in §2.15, the
span is `force_majeure` with `termination` as secondary candidate."

**2. The code has it — in both classifier versions.** `CLAUSE_TYPES` in
`backend/app/services/segmentation.py` (line ~148) lists `"force_majeure"`;
`_KEYWORD_RULES` (line ~223) gives it `("force majeure", "act of god", "event",
"event continues")`; `_KEYWORD_RULES_V1` (the `m2c-rules-1` overrides) does not
touch the `force_majeure` entry, so the frozen `m2a-rules-2` and the active
`m2c-rules-1` carry identical force-majeure keywords. The production service passes
`ACTIVE_CLASSIFIER_VERSION = "m2c-rules-1"` explicitly
(`clause_service.py`, line ~91).

**3. The probe: it fires — and it loses.** Three probes, all run through the real
`segment_document` with `m2c-rules-1`:

| Probe | Predicted label | Scores (recomputed from `_KEYWORD_PATTERNS_V1`; heading counts in both regions, §1 rule 2) |
|---|---|---|
| Taxonomy §2.15 example, heading "Force Majeure": "If a flood, earthquake, war, or government order prevents a party from performing, that party is not liable for the delay while the event continues… If the event lasts more than 60 days, either party may end the agreement." | `force_majeure`, high | `force_majeure` 4 (heading hit) vs `termination` 4 (no heading hit) — tie broken by heading hit |
| Same example with the words "force majeure" in the body and no heading | `force_majeure`, high | `force_majeure` 3 vs `termination` 1 |
| **R1-corpus phrasing** (all 11 FM clauses, e.g. distribution-02 c25, saas-02 c38, nda-02 c19): heading "Events outside a party's control", body "If a flood, fire or government order stops a party from performing, that party is not liable for the delay while the event goes on. If the event lasts more than 60 days, either party may end this agreement." | **`termination`, high** | `termination` **4** ("may end" phrase 2 + "end this agreement" phrase 2) vs `force_majeure` **2** (bare "event" heading 1 + body 1). "event continues" does not match "event goes on" / "event lasts"; the words "force majeure" never appear |

**Why the R1 report said what it said — and why it is still wrong as written.**
The report's practical observation is correct: on the R1 corpus, force-majeure
clauses *behave as if* there were no label — 11/11 segmented as `termination`
(manifest count, §4.1), and the M3-A fourth-corpus baseline (`docs/m3/01`,
via `docs/m2/03`) recorded `force_majeure` recall 0.00 — but on n=1 per split, a
plain-language gap ("personal information" / "will start on" family), not a missing
label. For contrast, the same label scored recall 1.00 (n=2) on the m2c TEST split
(`docs/m2/08` §2.3.3) and P/R/F1 1.00 (n=3) in the m2b evaluation (`docs/m2/03`
§13). The label exists and fires when its words are present; the R1 corpus never
gives it its words. The sentence to carry forward is: **"`force_majeure` is defined
and implemented but ineffective on event-only phrasing."** Workstream C must design
against that sentence, not against "no label" — in particular, C must NOT invent a
new label, and must NOT change the taxonomy's legal meaning of `force_majeure` to
force agreement with evaluation labels (CoC-02 constraint, §5).

---

## §4. Root-cause attribution per failure pattern

Attribution codes: **(a)** boundary segmentation, **(b)** clause classification,
**(c)** the risk engine's reliance on a single clause label. Counts below are from
the frozen R1 manifest (`backend/tests/fixtures/m3b-r1-eval/manifest.json`,
`clauses[].label` vs `clauses[].segmented_label`), counted directly in this audit;
score tables are recomputed probes (§1). Rule behaviour is from
`backend/app/services/risk_rules.py` (read only).

### How the risk engine consumes labels (the (c) mechanism, common to all patterns)

Every active rule except one iterates exactly one label list — `ctx.of_type("<label>")`
— and never looks at any other clause type for its primary clause:

- `termination_rights` TR-01–TR-04 iterate `of_type("termination")` (lines ~1804–1980);
- `auto_renewal` AR-01–AR-03 iterate `of_type("renewal")` (~1983–2110);
- `payment_terms` PT-01–PT-03 iterate `of_type("payment")` (~2119–2220), PT-04 pairs
  two `of_type("payment")` clauses (~2221);
- `ip_ownership` IP-01–IP-03 iterate `of_type("ip")` (~2672–2890);
- `liability_cap` LC-01–LC-04 iterate `of_type("liability_cap")`, LC-04 also reads
  `of_type("payment")` and `of_type("indemnity")` as second clauses;
- `indemnity_scope` IS-01–IS-03 iterate `of_type("indemnity")`;
- `confidentiality_survival` CS-01–CS-03 iterate `of_type("confidentiality")`,
  CS-01 also reads `of_type("survival")` as a "checked" second span;
- `governing_law` GL-02–GL-03 iterate `of_type("governing_law")`, GL-03 also reads
  `of_type("dispute_resolution")`;
- `limitation_period` LP-02 iterates `of_type("termination")` + `of_type("notices")`,
  LP-03 iterates `of_type("notices")`;
- `change_of_control` CoC-01–CoC-03 iterate `of_type("assignment")`; **CoC-02
  additionally scans `of_type("termination")` for an exit right** (`"may end"` /
  `"may terminate"`, ~3499–3520) — the scan that the FM mislabel defeats (§4.1).

The **one exception is LP-01** (`_rule_limitation_period_01`): it is explicitly
"label-agnostic cross-clause deadline comparison (design §2.10): any clause type
may carry the deadline pattern", and A-04 never applies to it. LP-01 therefore
survives mislabelling that kills every other rule — the model for what (c)-mitigation
looks like (see §5).

Two further (c) facts: the exclusions X-01 (`other`) and X-02 (low confidence)
mean a clause mislabelled `other` is never even *considered* by any type-filtered
rule; and X-03 (medium + rival) cannot fire on persisted rows because
`secondary_candidate` is never stored (§1 rule 5). So today a wrong upstream label
becomes a risk finding (or a silence) with no friction at all.

### Pattern 1 — `force_majeure` vs `termination`

**Attribution: (b) classification, with the damage done by (c). Not (a): the spans
are segmented correctly; only the label is wrong.**

- **Example clause** (TEST, six identical in shape): supply-02 c35 / distribution-02
  c25 / saas-02 c38 / nda-02 c19 / service-02 c22 / franchise-02 c38 — gold
  `force_majeure`, text: "11. Events outside a party's control | 11.1 If a flood,
  fire or government order stops a party from performing, that party is not liable
  for the delay while the event goes on. If the event lasts more than 60 days,
  either party may end this agreement."
- **Segmenter produced:** one clause, correct span, label `termination`, confidence
  **high**. Scores: `termination` 4 vs `force_majeure` 2 (§3 probe table).
- **Classifier produced:** `termination` — because the corpus never writes the words
  "force majeure", the only FM signal is the bare stem "event" (weight 1 per region),
  and "event continues" does not match "event goes on" / "event lasts".
- **Rule did:** TR-02 (`m3b-termination_rights-02`) fired on all six TEST clauses:
  a `termination` clause with an exit right ("may end") and no notice-period phrase
  is exactly TR-02's trigger. At gold level TR is 1.000/1.000 (R1 §5.1) — the rule
  is correct on correctly labelled text. The six TR-02 FPs are the whole of the
  TEST `termination_rights` FDP failure (7 FPs, FDP 0.467; the seventh is a notices
  clause labelled `termination`, distribution-02 c33 — see pattern 4). The same
  mislabel also cost 3 CoC-02 FNs: CoC-02 scans `termination`-labelled clauses for
  an exit right, finds "either party may end this agreement" in the FM clause, and
  abstains (A-02) — the harness attributes 2 of the 3 as rule-error, but direct
  inspection (R1 §5.4) proves all 3 are upstream. True TEST FN split is therefore
  upstream 21 / rule 5, not the harness's 19 / 7.
- **Manifest scale:** `force_majeure` → `termination`: **11/11 overall, 6/6 TEST**.
  No FM clause in the corpus was ever labelled `force_majeure`.

### Pattern 2 — `delivery` vs `payment`

**Attribution: (b) classification, with the damage done by (c). Not (a).**

- **Example clause** (TEST, deliberate upstream-error case, `docs/m3/15` §7.1):
  supply-02 c02, gold `delivery`: "2. Delivery and payment | 2.1 Delivery and
  payment. The price for each delivery is NZD 28,000, payable on delivery. The
  Supplier must deliver the goods to the Buyer's Dunedin warehouse by the dates in
  schedule 1." (DEV twin: supply-01 c02, same shape.)
- **Segmenter produced:** one clause, correct span, label `payment`, confidence
  **high**. Scores: `payment` 3 vs `delivery` 2 — the shared heading "Delivery and
  payment" gives both a heading hit, and `payment` gains from "payable" plus the
  heading-line word "payment" counted again as body text (§1 rule 2). On the DEV
  twin the contest is a 2–2 tie broken the same way (payment earlier in taxonomy
  order). The taxonomy's own exclusion (§2.6) says a sentence that merely mentions
  a price inside a clause about something else is not payment — the classifier has
  no subject test, only keyword arithmetic, so it cannot apply that exclusion.
- **Classifier produced:** `payment`.
- **Rule did:** PT-01 fired (fee pattern "payable" + no recognised timing pattern —
  "on delivery" is not a timing pattern) and the clause fed PT-04 (bare-currency
  pair). These are 2 of the 3 upstream-error payment FPs on TEST (the third is
  supply-02 c38, pattern 5); TEST `payment_terms` FDP 0.375, failing the 0.30 bar.
  The other 3 TEST payment FPs are rule-error (PT-04 bare-currency pairs, R1 §5.4).
- **Manifest scale:** `delivery` → `payment`: **3 overall, 1 TEST** (the other two
  are DEV). Small count, large consequence: one FP is a third of the TEST
  payment-terms FDP failure.

### Pattern 3 — `renewal` vs `term`

**Attribution: (b) classification, with the damage done by (c). Plus one (a) case
(D1 c05, unsegmented — see below).**

- **Example clause** (TEST): nda-02 c05 / c06, saas-02 c03 / c04, distribution-02
  c03 / c04, service-02 c03 (deliberate case, `docs/m3/15` §7.1), gold `renewal`:
  "3.1(a) When the first two-year term ends, this agreement renews automatically
  for further terms of one year each unless either party gives written notice that
  it does not want to renew."
- **Segmenter produced:** one clause, correct span, label `term`, confidence
  **high**. Scores: `term` 2 vs `renewal` 2 — a tie. `term=` (whole-word) hits
  "term" in heading and body; `renew` hits "renews" / "renew" in heading and body;
  the phrase `automatically renew` does **not** match "renews automatically"
  (word order). Tie-break: both have heading hits, so earliest taxonomy order wins
  — `term` (index 2) over `renewal` (index 4). A second shape is worse: "3.2 The
  term may be extended only if both parties agree in writing before the term ends."
  (nda-02 c07, supply-02 c06) is gold `renewal` but contains no renewal keyword at
  all — "extend" is not in the keyword list — so `term` wins outright.
- **Classifier produced:** `term`.
- **Rule did:** nothing — AR-01–AR-03 iterate only `of_type("renewal")`, so the
  clauses are invisible to the auto-renewal rules. TEST auto-renewal end-to-end
  recall is 0.273 (3/11) against gold recall 1.000 (11/11); all 8 TEST AR FNs are
  upstream. (The R1 report's §5.4 lists the deliberate cases as nda-02 c05/c06,
  service-02 c03, supply-02 c05, saas-02 c03/c04, distribution-02 c03/c04.)
- **Manifest scale:** `renewal` → `term`: **16/28 overall, 11 TEST**.
- **The (a) case:** D1 c05, a renewal clause, was not segmented at all (no segmented
  span overlapped the expected span — `docs/m3/15` §7.2). It is an AR FN with no
  segmenter label. Boundary segmentation is therefore a real contributor to AR
  recall loss, but a minor one (1 clause) next to the 11 TEST mislabels.

### Pattern 4 — `notices` vs `delivery` or `other`

**Attribution: (b) classification, with the damage done by (c). Not (a).**

- **Example clauses** (TEST): distribution-02 c31 / c32, saas-02 c36 / c37,
  franchise-02 c36 / c37, service-02 c21, nda-02 c17 — gold `notices`, e.g.
  "13.2 Any notice about a delivery problem must be sent to the Supplier's
  Christchurch office by email." and "12.4 Any party that learns of a problem with
  the software must tell the other party at once. That party must notify the other
  party within 7 days after it learns of the problem."
- **Segmenter produced:** `delivery`, confidence high/medium, for the
  "delivery problem" / "fault" wordings; `other`, low, for the "notify" wording.
  Scores for c31-shape: `delivery` 2 vs `notices` 2 — a tie, both with heading
  hits, broken by taxonomy order (`delivery` index 6 < `notices` index 17).
  Mechanisms, three of them: (i) the topic word ("delivery", "fault") carries a
  delivery keyword while "notice" only ties it — and the tie-break is
  order-based, not subject-based; (ii) `fault` is a v1 delivery keyword (added
  for support Service Levels, `docs/m2/08` §2.1 row 6) that now scores delivery
  on "notice about a fault"; (iii) **"notify" is not a keyword at all** — the
  notices list is `notice`, `notices shall`, `delivered by hand` — so the
  "must notify … within 7 days" clause scores zero and falls to `other`/low
  (franchise-01 c25; the same shape breaks the LP-01 pair [c24, c25] on DEV).
  Note the taxonomy exclusion that the classifier cannot apply: a duty to tell
  about a specific event belongs to that event's type, not `notices` (§2.18) —
  but here the clauses genuinely are notices clauses, and the classifier still
  loses them to the topic word.
- **Classifier produced:** `delivery` (or `other`).
- **Rule did:** LP-03 (`notices` clause with no address/method pattern) never sees
  the `delivery`-labelled notices clauses — TEST limitation_period has 4 FNs, all
  upstream, all `notices`→`delivery`/`other` mislabels (R1 §5.4). LP-01, being
  label-agnostic, is the only limitation rule that can still fire on them.
  distribution-02 c33 (gold `notices` → `termination`) additionally produced the
  seventh TEST TR FP (R1 §5.4).
- **Manifest scale:** `notices` → `delivery`: **14/32 overall, 8 TEST**;
  `notices` → `other`: 1; `notices` → `termination`: 1 (TEST). This is the
  largest mislabel family in the corpus by count.

### Pattern 5 — `termination` vs `payment` or `delivery`

**Attribution: (b) classification, with the damage done by (c). Not (a).**

- **Example clause, payment direction** (TEST, observed during authoring, not
  planted — `docs/m3/15` §7.1): supply-02 c38, gold `termination`: "15. Ending
  for non-payment | 15.1 The Supplier may end this agreement at once if the Buyer
  fails to pay any amount when due. The Supplier must give written notice, and no
  time to fix the failure applies. If the Supplier ends this agreement under this
  clause, the Buyer must pay all fees for the rest of the term."
- **Segmenter produced:** label `payment`, confidence **high**. Scores: `payment`
  4 vs `termination` 4 — a tie, broken by the heading hit: the heading "Ending
  for non-payment" contains "payment" but no termination keyword, so payment has
  the heading hit and termination does not. The payment score is built from
  "pay" (whole-word, in "fails to pay" and "must pay") + "fees" + the heading
  word "payment" counted twice (§1 rule 2). The termination score is built from
  "may end" (phrase, 2) + "end this agreement" (phrase, 2) — but "ends this
  agreement" (with the -s) matches neither phrase, so the second exit sentence
  contributes nothing.
- **Rule did:** PT-01/PT-02 fired on it (R1 §5.4) — payment FPs — and TR-03/TR-04
  (the gold annotations on this clause) never fired — termination FNs. One
  mislabelled clause yields both an FP and an FN, as in M3-B's
  distribution-02-c22 case (`assignment` → `termination`: a CoC FN + a TR-02 FP,
  `docs/m3/14` §5.2).
- **Example clause, delivery direction** (TEST): saas-02 c22 (DEV twin service-01
  c06), gold `termination`: "9.2 If either party fails to carry out an important
  duty under this agreement, the other party has the right to terminate this
  agreement at once by giving written notice, and no time to fix the failure
  applies."
- **Segmenter produced:** label `delivery`, confidence **high**. Scores:
  `delivery` 3 vs `termination` 2 vs `notices` 2. The v1 phrase `carry out`
  (weight 2 in body, plus 1 in heading) outscores the stem `terminat` (weight 1
  per region). The whole clause is a single-line DOCX sub-clause, so the entire
  sentence is also the stored heading — the "carry out" phrase is counted in both
  regions. This is a direct collision between a v1 keyword added for delivery
  (`carry out`, research 2.1's only delivery signal, `docs/m2/08` §2.1 row 6) and
  a termination clause that happens to use the same verb.
- **Rule did:** nothing for termination (invisible to TR rules — a TR FN) and
  nothing for delivery either (no delivery rule fires on it) — a pure recall loss.
  It also breaks the CoC-02 pair [c06, c15] on DEV (`docs/m3/15` §7.2: the partner
  clause c15 is correctly `assignment`, but the termination partner is invisible).
- **Manifest scale:** `termination` → `payment`: 1 (TEST); `termination` →
  `delivery`: **2 overall, 1 TEST**.

### Pattern 6 — IP clauses misclassified as `delivery` or `other` (and the IP-01/IP-03 recall gap)

**Attribution: (b) classification for the mislabelled part AND (c) rule gap for
the correctly-labelled part. The two must not be conflated — they have different
fixes and different owners.**

**6a. The classification part.**

- **Example clauses:** supply-02 c23, gold `ip`: "9.2 The Buyer owns all rights
  in the delivery dockets made under this agreement." → `delivery`, high.
  supply-01 c09/c10, gold `ip`: "All delivery dockets made under this agreement
  belong to the Supplier as soon as they are made." / "…belong to the Customer,
  and the Supplier has no right in them." → `delivery`, high. franchise-02 c22,
  gold `ip`: "BRAND OWNERSHIP | The Franchisee owns all rights in the brand made
  under this agreement." → `other`, low. franchise-01 c02, gold `ip`: "Grant of
  franchise | The Franchisor gives the Franchisee the right to run a burger
  restaurant under the Kiwi Burger name in Dunedin." → `other`, low.
- **Segmenter produced:** `delivery` where the word "delivery" appears (the
  delivery-docket clauses), `other` where it does not. Scores for c23-shape:
  `delivery` 2, `ip` **0** — "owns all rights" contains no ip keyword: the list
  is `intellectual property`, `copyright`, `licence=`/`license=`, `ownership of`,
  `belong`, `publish`, `trade mark`, `trademark`. "Owns" is not listed (only the
  phrase `ownership of`); "rights" is not listed; "brand" is not listed. For
  c09-shape the contest is `delivery` 2 vs `ip` 2 on `belong` — a tie broken by
  taxonomy order (`delivery` 6 < `ip` 10). For c22/c02 there is no ip signal at
  all, so the clause falls to `other`/low — and, by X-01/X-02, becomes invisible
  to every rule.
- **Rule did:** nothing on the mislabelled clauses — IP-01–IP-03 iterate only
  `of_type("ip")`. The R1 report attributes 4 of the 9 TEST IP FNs as upstream:
  two split pairs whose partners are labelled `delivery`/`other`, plus two
  singles labelled `delivery`/`other` (R1 §5.4). (Per-clause manifest counts for
  TEST are `ip` → `delivery` 1, `ip` → `other` 1; the pair partners are counted
  under their own clauses in the manifest — the R1 adjudication, which counts
  annotation-level effects, is the authority for the 4.)
- **Manifest scale:** `ip` → `delivery`: **3 overall, 1 TEST**; `ip` → `other`:
  **2 overall, 1 TEST**.

**6b. The rule part (separate).**

- With **correct labels**, gold `ip_ownership` recall on TEST is **0.250 (3/12)**
  (R1 §5.1) — 9 FNs, of which 5 are rule-error on correctly labelled `ip`
  clauses. DEV gold IP was perfect, so DEV-driven development did not cover
  TEST's IP phrasings (R1 §5.1, §7). This is a genuine held-out pattern gap in
  the rules, not an upstream error, and it does not fail any bar (there is no
  per-category recall bar) — but it is the largest gold-level weakness.
- **What the rules miss:** IP-01 fires only when the body contains an
  `_OWNERSHIP_PHRASES` member (`belong to`, `belongs to`, `owned by`, `vests in`,
  `shall be owned by` — `risk_rules.py` ~2454) plus no pre-existing-material
  pattern; "owns all rights" matches none of them. IP-03's ownership-statement
  comparison (`_ownership_statements` / `_ownership_conflict`) misses the TEST
  conflict phrasings that the R1 Group 9 fix (ownership-statement comparison +
  "keeps ownership", `docs/m3/17`) covered only in their DEV shapes. The fix
  for 6b is rule-pattern work (workstream C's rule side, or a later round); the
  fix for 6a is classifier work. Neither fix substitutes for the other: fixing
  the classifier alone would still leave gold IP recall at 0.250 on correctly
  labelled clauses, and fixing the rules alone would still lose the 4 upstream
  FNs.

### Attribution summary

| # | Pattern | (a) Boundary | (b) Classification | (c) Single-label rule reliance | Evidence anchor |
|---|---|---|---|---|---|
| 1 | FM → termination | No | **Yes — primary** | Yes — TR-02 fires on the wrong label; CoC-02 abstains on it | 11/11 FM → termination; FM 2 vs term. 4 |
| 2 | delivery → payment | No | **Yes — primary** | Yes — PT-01/PT-04 fire on the wrong label | supply-02 c02; payment 3 vs delivery 2 |
| 3 | renewal → term | Minor (D1 c05 unsegmented) | **Yes — primary** | Yes — AR rules never see `term` clauses | 16/28 → term; 2–2 tie lost on order |
| 4 | notices → delivery/other | No | **Yes — primary** | Yes — LP-03 never sees `delivery` clauses; LP-01 (label-agnostic) survives | 14/32 → delivery; 2–2 tie lost on order; "notify" unkeyworded |
| 5 | termination → payment/delivery | No | **Yes — primary** | Yes — PT fires on c38; TR never sees either clause | c38 tie 4–4 lost on heading hit; c22 "carry out" 3 vs "terminat" 2 |
| 6 | IP → delivery/other (+ IP rule gap) | No (split pairs contribute) | **Yes — for 4/9 TEST FNs** | **Yes — for 5/9 TEST FNs (rule gap on correct labels)** | "owns" unkeyworded; gold IP recall 0.250 |

**What (a) does explain (for the record, outside the six patterns):** the fresh-DEV
`termination_rights` FDP 0.385 — 5 TR-02 FPs on segmentation-split termination
clauses where the exit right and its notice period land in different segments, so
TR-02 reads a notice-less exit (R1 §1.2, §7). The rule is identical at gold level
(TR FDP 0.000). That is a boundary problem, not a classification problem, and it
is out of this audit's six patterns but must not be mistaken for one of them.

---

## §5. Design choices for workstream C (recommendations, not implementation)

These are design inputs for C. No code is written here, and no rule, keyword, or
threshold is changed by this document. The binding constraints are: `m2a-rules-2`
stays frozen and runnable; `m2c-rules-1` stays preserved and runnable; the fix
must ship as a **new classifier version** (new version string, branched behaviour
exactly as m2c did from m2a — frozen tuple never edited, new behaviour branched on
the version, baseline reproduction pinned by test).

### 5.1 How to distinguish a genuine standalone termination provision from a clause explaining remedies when extraordinary events prevent performance

Apply the taxonomy's own operative-effect test (`docs/m2/02` §3.1 step 2, §4.1) as
a classifier rule, not as a slogan: **ask what the provision would lose if removed.**
If removing it loses the event-relief (suspension of performance, non-liability for
delay, duty to notify of the event), it is `force_majeure` even if it also contains
an exit sentence; if removing it loses only an ending right, it is `termination`.
Concretely, for C to design (not implement here):

- An event vocabulary + relief pattern should jointly outweigh exit phrases:
  an event list (flood, fire, war, government order, epidemic, natural disaster)
  *together with* "stops/prevents … from performing" *and* "not liable for the
  delay" / suspension language is a force-majeure subject, not a passing mention.
  Today the only FM signal in such a clause is the bare stem "event" (weight 1),
  while the exit sentence contributes two phrases (weight 4). The weighting is
  inverted relative to the subject.
- The taxonomy already licenses this reading: §2.15 inclusion expressly covers an
  exit right "where the span's subject is the event itself", and §4.1's worked
  overlap resolves the 60-day-exit span as `force_majeure` with `termination` as
  secondary candidate. C should implement that resolution — including recording
  the rival — rather than re-deciding the meaning.
- Do **not** change legal meanings to force agreement with evaluation labels.
  In particular, the CoC-02 scope question (design letter: an exit right counts
  if it is in "a termination clause of the same version"; gold wants a
  CoC-specific exit) stays a D-10 question under the approved provisional
  interpretation. If C's classifier starts labelling FM clauses `force_majeure`,
  CoC-02 will stop abstaining on them as a side effect — that is a consequence of
  correct labelling, not a re-interpretation of CoC-02, and it must be reported as
  such, not smuggled in as a scope change.

### 5.2 How to handle hard negatives containing `terminate`, `notice`, `delay`, `end`

- **Negative evidence must count.** Today every keyword is positive evidence only.
  A hard negative is a clause where a rival's keywords are present but the subject
  is elsewhere: "notice of non-renewal" inside a renewal clause, "terminate" inside
  a force-majeure exit sentence, "delay" inside a force-majeure relief sentence,
  "end" inside a term clause ("when the term ends"), "delivery" inside a notices
  clause ("notice about a delivery problem"). C should design subject tests, not
  longer keyword lists: e.g. a `notice` hit that is the *object* of a delivery/fault
  topic ("notice about X") is weaker evidence for `notices` than a `notice` hit
  that states the method/address/deemed-receipt rule; a `terminat`/`may end` hit
  inside a clause whose event-relief pattern is present is weaker evidence for
  `termination` than the same hit standing alone.
- **Word-order and morphology variants must be covered before new words are added.**
  Attested misses that are pure form variants: "renews automatically" vs the phrase
  `automatically renew`; "ends this agreement" vs the phrase `end this agreement`;
  "event goes on" / "event lasts" vs the phrase `event continues`; "notify" vs the
  keyword `notice`; "owns" vs the phrase `ownership of`; "extend" as a renewal
  verb. Each of these is a one-line pattern gap, and each cost a whole category's
  recall or precision. C should enumerate the attested variants first (from the
  manifests, not from imagination) and only then consider new vocabulary.
- **Defined-term traps need a general treatment, not one-off removals.** The same
  trap class recurs: `Provider` (delivery), `Licensed Software` (ip), `Event` =
  festival (force_majeure, m2c sponsorship c12), `event` = the FM event (this
  audit). A bare stem that is also a defined term should require corroboration
  (a second signal from the same family) rather than scoring alone. Removing bare
  `event` outright would break the DEV manufacturing 7.1 force-majeure clause
  (`docs/m2/08` §2.1 row 7) — the notes already record this; C must not repeat
  that trade without measuring it.

### 5.3 How to preserve ambiguous cases and allow an uncertain classification where justified

- **Keep `other`/low for genuinely ambiguous regions** (taxonomy §4.4: "An invented
  split is worse than an honest `other`"). The segmenter's existing behaviour —
  duplicate top-level numbers and weak-boundary regions kept whole as one
  `other`/low clause (`docs/m2/01` §4) — is correct and must survive the new
  version. Ambiguity must never be resolved by forcing a content label so a rule
  can fire.
- **Record the rival.** The taxonomy (§4.1) requires one primary type plus the
  rival in `secondary_candidate` with a note, and a tie is never high-confidence
  (§5.3). Today that is unimplementable: `secondary_candidate` is not a stored
  column and X-03 cannot fire (§1 rule 5). C (with the coordinator, since this is
  a schema-adjacent decision) should make the runner-up a first-class output of
  the new classifier version — stored, returned, and visible to the engine — so
  that a 2–2 tie is *recorded as a tie* instead of silently resolved by taxonomy
  order. At minimum, a tie (or a margin of 1 with both sides scoring) should cap
  confidence at medium, per taxonomy §5.3 ("a tie is never a high-confidence
  annotation") — several of the §4 mislabels currently carry **high** confidence,
  which is what lets them sail through every rule and exclusion.
- **Allow an uncertain classification where justified.** Where two labels tie after
  the subject tests, the honest output is a medium-confidence primary with a named
  rival — not a coin flip by taxonomy order. The engine already has the abstention
  for this (X-03); it only needs the data to fire on. Any design in which the new
  classifier still emits high-confidence single labels on 2–2 ties has not fixed
  the problem this audit documents.

### 5.4 How to prevent a wrong upstream label from automatically becoming a high-priority risk warning

- **Text-level corroboration before firing.** A rule that trusts a single label
  should also check that the clause text contains the subject matter of the
  finding it is about to emit. Examples for C to design: TR-02 should require the
  exit right to be the clause's operative subject (not merely present in a
  closing sentence of an event clause); CoC-02's termination scan should require
  the exit right to sit in a clause whose subject is ending, not in any span that
  happens to carry the `termination` label; PT-01 should require a payment
  subject, not merely a price mention (the taxonomy §2.6 exclusion, currently
  unenforced). The check must be a *text* check on the operative text, not a
  second label lookup — otherwise it is the same trust, moved one step.
- **Let LP-01's design be the model.** LP-01 is label-agnostic by definition and
  is the only rule that survives mislabelling. C should consider, per rule family,
  whether the primary-clause lookup can be widened to "label X *or* text pattern
  Y" (with the label still required for the *category* of the finding, so a
  delivery clause cannot become a termination finding on text alone) — or,
  more conservatively, whether a medium-confidence primary with a rival in
  another rule family should abstain (X-03) instead of firing. Either is a design
  decision for C with the coordinator; neither is taken here.
- **Severity and surfacing should reflect label confidence.** A candidate whose
  primary clause is medium-confidence (or whose rival is another rule family)
  should not present identically to a high-confidence finding. The candidate
  already carries `source_confidence` (`risk_rules.py`, `RuleCandidate`); whether
  the UI or the gate uses it is outside this audit, but C should not design a
  classifier whose confidence signal is then ignored downstream.
- **Do not fix (c) by weakening the rules on correct input.** Gold-level TR is
  1.000/1.000 and gold-level AR is 1.000/1.000 (R1 §5.1). Any (c)-mitigation that
  trades gold-level recall for end-to-end FDP has the trade backwards — the
  R1 report's own lesson (§1.2, Group 1 trading 3 TPs for 7 FPs) applies here
  too. The mitigation must be conditioned on *label uncertainty*, not applied
  blindly.

### 5.5 What to do about `force_majeure` (given §3)

- **Use the existing taxonomy label.** It exists in v0.2 §2.15, it exists in the
  classifier, and it fires on textbook phrasing. No new label, no rename, no
  taxonomy change. Taxonomy v0.2 stays provisional (D-10 OPEN); nothing in C's
  work should present the label as legally validated.
- **Fix the scoring, not the meaning.** The gap is that event-only phrasing
  ("Events outside a party's control" + "the event goes on/lasts") scores 2
  against termination's 4. C's design should add event-list + relief-pattern
  evidence (the §5.1 subject test) so the attested phrasing wins — and should
  verify the fix against the *attested* clauses (the 11 R1 FM clauses, the m2d
  plain-language FM clause) rather than against freshly invented textbook
  examples, which already pass.
- **Keep the bare `event` stem under control.** It is both the only FM signal in
  the attested clauses and a defined-term trap (festival "Event"). C should not
  delete it (manufacturing 7.1) and should not promote it alone (sponsorship
  c12); it needs corroboration — event list, relief language, or the phrase
  "outside a party's control" — before it can outscore an exit phrase.

### 5.6 Versioning and verification (binding)

- The fix ships as a **new classifier version** (new version string; the name is
  C's choice). `m2a-rules-2` stays frozen and runnable; `m2c-rules-1` stays
  preserved and runnable, with its baseline reproduction tests passing unchanged.
  No frozen tuple is edited; all new behaviour is branched on the version, as
  m2c did from m2a.
- Verification must reproduce the §4 evidence: the new version should be run over
  the attested clauses (the R1 manifest's mislabelled clauses, by clause id) and
  the per-pattern counts in §4 must move — not merely over fresh textbook
  examples, which already pass under `m2c-rules-1`. The R1 TEST corpus is spent
  and must not be tuned against; verification against it is measurement, and any
  tuning must use DEV or a second fresh corpus, per the founder's no-tuning rule.
- The evaluation harness's label-based attribution (§2.4 of `docs/m3/14`) should
  be kept, but C should note its known blind spot: the CoC-02 pair was
  misattributed by the harness (2 rule-error) until direct inspection proved
  upstream (R1 §5.4). Attribution that only compares the evidence-pair clauses'
  labels misses second-order label effects (a wrong label on a *scanned* clause,
  not an evidence clause).

---

## Appendix A — Probe method (reproducibility)

- Environment: repo `~/workspace/pactscope`, branch `work/m3b-r2` @ `f335f59`;
  `backend/.venv/bin/python`; `segment_document(pages,
  classifier_version="m2c-rules-1")` with one-clause synthetic documents
  (`types.SimpleNamespace(page_number=1, text=...)` pages). No database, no
  network, no real contracts.
- Textbook probes (§2): the taxonomy's own §2 example clause for each label (or a
  minimally adapted equivalent), numbered heading, single clause per document.
  All 21 predicted as recorded.
- Score tables (§3, §4): recomputed from `_KEYWORD_PATTERNS_V1` with the same
  weighting as `_classify` (heading 1, body word 1, body phrase 2, once per
  pattern per region) — with the heading text included in the body region,
  matching `_classify(heading, content)` where `content` is the full clause
  text. The segmenter predictions quoted alongside each score table are the
  observed `segment_document` outputs for the same text, not the recomputation.
- Manifest counts (§4): counted directly from
  `backend/tests/fixtures/m3b-r1-eval/manifest.json` (`clauses[].label` vs
  `clauses[].segmented_label`), whole corpus and TEST split separately. The
  headline counts: `force_majeure`→`termination` 11/11 (6/6 TEST);
  `renewal`→`term` 16/28 (11 TEST); `notices`→`delivery` 14/32 (8 TEST);
  `ip`→`delivery` 3 (1 TEST), `ip`→`other` 2 (1 TEST); `delivery`→`payment` 3
  (1 TEST); `termination`→`payment` 1 (TEST); `termination`→`delivery` 2
  (1 TEST); `assignment`→`termination` 4 (2 TEST); `data_protection`→`other` 5
  (4 TEST).

## Appendix B — What this audit does NOT do

- No code changes, no test changes, no branch operations, no commits, no pushes.
  The working tree after this audit contains exactly one change: this document,
  uncommitted, at `docs/m3/18-m3b-r2-classifier-audit.md`.
- No legal validation claims (D-10 OPEN). Taxonomy v0.2 stays provisional. The
  CoC-02 scope disagreement is recorded as a D-10 question, not resolved.
- No threshold was moved, no gold label was changed, no evaluation was re-run.
  The R1 TEST corpus is spent; nothing here tunes against it.
- The R1 report's sentence "the classifier has no `force_majeure` label" is
  corrected here on the evidence in §3. The correction is to the *description* of
  the defect, not to any number: the R1 gate numbers (TR FDP 0.467, PT FDP 0.375,
  NOT COMPLETE) are unaffected by it.
