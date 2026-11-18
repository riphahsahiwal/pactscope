# Expert-Review Package — Clause Taxonomy v0.2

**Package status:** Prepared for a qualified legal/domain expert to pick up cold.
**Taxonomy under review:** v0.2 (`docs/m2/02-taxonomy-annotation.md`, dated 2026-11-18).
**Prepared:** 2026-11-19, as M2-B workstream E (docs only).
**Dataset / classifier referenced:** `m2a-eval-1` (`docs/m2/03-evaluation.md`); classifier `m2a-rules-2` (`docs/m2/01-segmentation-design.md`).

> **⚠ PROVISIONAL — READ THIS FIRST. This warning is unmissable and it is repeated in §8 of this package.**
>
> **Taxonomy v0.2 is PROVISIONAL. NO qualified legal/domain expert has reviewed it. NO reviewer has been named. Decision D-10 (who the reviewer is) is OPEN. Nothing in this package, in taxonomy v0.2, or in the M2-A evaluation is expert-approved or legally validated.**
>
> A label in v0.2 says what a clause *appears to do*. It never says the clause is legal, valid, enforceable, compliant, or safe. Nothing in this package changes that. No version bump (to v0.3 or otherwise) and no change to any label's meaning, definition, or threshold happens without documented review recorded in the review record in §8 of this package.
>
> If you are the reviewer: your verdicts are recorded in §8. If you are anyone else reading this package: do not describe v0.2 as reviewed, approved, or validated.

## 1. Purpose + status

### 1.1 What this package is

A self-contained bundle for the qualified legal/domain expert who will review clause taxonomy v0.2. It collects, in one place, the label set and its definitions (summarised, §2), illustrative examples (§3), the ten hard boundary cases (§4), the annotation rules the labels are used under (§5), and the evaluation evidence that exposes where the taxonomy is weakest (§6). It then turns that evidence into open questions for the reviewer (§7) and provides the record in which the reviewer answers them (§8). What happens after the review is described in §9.

The taxonomy's own review path is `docs/m2/02-taxonomy-annotation.md` §7, which restates `docs/m1/06-taxonomy-risk-rubric.md` §6: before M2 uses the taxonomy, a qualified legal reviewer checks the definitions and the label set against real (properly licensed) or synthetic agreements and records the review; before M3 uses any risk rubric built on these labels, the same reviewer checks the risk categories, the severity meanings, and the evidence rules. The founder decides who that reviewer is (PRD OQ-05, OQ-12; `docs/m1/09-decisions-risks.md` D-10). Until then the taxonomy stays a draft, and M2/M3 planning must not treat it as settled. Pakistan-focused categories are not drafted at all; they need validated primary sources first (PRD §11).

### 1.2 What the reviewer is being asked to do

1. Check each definition in `docs/m2/02` §2 against how the provision is ordinarily understood.
2. Check whether any two labels overlap so much that annotators cannot reliably tell them apart — the ten hard cases in §4 of this package (02 §8) are the first place to look.
3. Check whether any common provision type in the three corpus contract types (NDA, service agreement, supply agreement) has no home in the taxonomy.
4. Check whether the annotation guidelines in 02 §3 and §4 are workable on real text.
5. Answer the findings questions in §7 of this package — as questions, with reasons — and record a verdict per item in the review record (§8).
6. Say, for each boundary in §4, where the line should fall, or that the current line is the right one, with a reason either way.

### 1.3 What the reviewer is NOT being asked to do

- **Not asked to approve the software.** The reviewer is not asked to approve the segmenter (`m2a-rules-2`), the classifier, the API, the database, or any PactScope code. Software correctness is a separate, engineering matter.
- **Not asked to approve the segmentation rules as law.** The boundary-marking rules in 02 §3.3 are annotation mechanics (where a span starts and ends); the reviewer is asked about label *meanings*, not about whether a heading line belongs inside a span.
- **Not asked to approve any real contract.** No real contract text appears in this package or in the taxonomy. All clause text here and in 02 is synthetic and invented. The reviewer is not asked to give legal advice on any real agreement, any real party, or any real dispute.
- **Not asked to judge enforceability, legality, validity, or compliance** of any clause type. The labels describe what a clause appears to do, not what it means legally (02 §1.2).
- **Not asked to approve the risk rubric.** The risk categories and severity scale live in `docs/m1/06` §3 and belong to M3; they are reviewed under a separate step of the same review path (02 §7, step 3).

### 1.4 How to use this package

Read §2 for the label set, then §3–§5 for how the labels are applied. Read §6 for the evidence — the disagreements and the single held-out error are the most informative part of the package. Answer §7 in §8. The full, authoritative definitions are in `docs/m2/02` §2; this package summarises them and points at them, it does not replace them. Where this package and 02 disagree, 02 governs and the disagreement should be recorded in §8.

### 1.5 Scope and limits of the material under review

- **Contract types covered:** NDA, service agreement, supply agreement — the three types in the synthetic corpus (06 §2.1; 02 §7).
- **Jurisdiction:** v0.2 is not jurisdiction-specific and contains no Pakistan-focused analysis (02 §1.2). That needs validated primary sources and qualified review first (PRD §11) and is out of scope here.
- **All clause text in this package is synthetic/invented.** Examples are copied from 02 §2 or written fresh for this package. No real contract text appears anywhere in it.
- **Taxonomy version under review: v0.2 only.** This package makes no label-semantic change, no definition change, and no threshold change. Any change the reviewer recommends is recorded in §8 and becomes a dated change-log entry in a future v0.3 — never a silent edit (02 §5.1; 06 §1).

## 2. Taxonomy v0.2 at a glance — the 21-label set

The label set is unchanged from v0.1 (02 §1.1): 20 content types plus `other`, 21 labels total. v0.2 added a full definition, inclusion criteria, and exclusion criteria for every label, plus a worked example and counterexample for every label (02 §2). The one-sentence definitions below are copied/summarised from 02 §2; the full definitions, inclusion/exclusion criteria, examples, and counterexamples are in 02 §2.1–§2.21, cited per label.

| # | Label | One-sentence definition (from 02 §2) | Full entry |
|---|---|---|---|
| 1 | `definitions` | A provision that gives a defined meaning to a word or phrase used elsewhere in the agreement. | 02 §2.1 |
| 2 | `confidentiality` | A provision that sets what information must be kept secret, who must keep it secret, for how long, and what the exceptions are. | 02 §2.2 |
| 3 | `term` | A provision that says how long the agreement lasts, when it starts, and (if it has one) when it ends on its own terms — without either party having to end it early. | 02 §2.3 |
| 4 | `termination` | A provision that says how and when a party can end the agreement early, before its term would otherwise run out, and what happens when it does. | 02 §2.4 |
| 5 | `renewal` | A provision that says whether the agreement renews automatically at the end of a period, for how long, and how a party can stop it renewing. | 02 §2.5 |
| 6 | `payment` | A provision that says what is paid, when it is paid, how it is paid, and what happens if payment is late. | 02 §2.6 |
| 7 | `delivery` | A provision that says what must be delivered or performed, by when, to what standard, and how delivery or performance is checked or accepted. | 02 §2.7 |
| 8 | `warranties` | A provision in which a party promises that something is true — about its goods, its services, or its own authority to enter the agreement. | 02 §2.8 |
| 9 | `liability_cap` | A provision that caps the amount one party can be asked to pay for a failure, or excludes certain kinds of loss altogether. | 02 §2.9 |
| 10 | `indemnity` | A provision in which one party agrees to cover the other party's loss, cost, or liability in stated situations — typically a claim by a third party. | 02 §2.10 |
| 11 | `ip` | A provision that says who owns work created under the agreement, what licences are granted, and who owns pre-existing material. | 02 §2.11 |
| 12 | `governing_law` | A provision that says which country's (or state's) law applies to the agreement and which courts can hear a dispute about it. | 02 §2.12 |
| 13 | `dispute_resolution` | A provision that says how a dispute is handled — negotiation, mediation, arbitration, expert determination, or court proceedings — including the steps, in what order, and any deadlines. | 02 §2.13 |
| 14 | `assignment` | A provision that says whether a party can transfer its rights or duties under the agreement to someone else, and whether the other party's consent is needed. | 02 §2.14 |
| 15 | `force_majeure` | A provision that says what happens when an event outside a party's control — such as a natural disaster, war, or a government order — prevents that party from performing. | 02 §2.15 |
| 16 | `data_protection` | A provision that says how personal data about individuals is handled under the agreement, who is responsible for it, and what protections apply. | 02 §2.16 |
| 17 | `non_solicitation` | A provision that limits a party from hiring the other party's staff, soliciting its customers, or competing with it, for a stated time and (where stated) in a stated place. | 02 §2.17 |
| 18 | `notices` | A provision that says how formal communications under the agreement must be sent to count as received — the address, the method, and when they are treated as received. | 02 §2.18 |
| 19 | `entire_agreement` | A provision that says the written agreement is the whole deal between the parties on its subject, that earlier discussions do not count, and how the agreement can be changed. | 02 §2.19 |
| 20 | `survival` | A provision that says which duties continue after the agreement ends, and for how long. | 02 §2.20 |
| 21 | `other` | A provision that is a real provision of the agreement but does not fit any of the 20 content types above. | 02 §2.21 |

Two rules run through the whole taxonomy (02, Summary): labels describe what a clause *appears to do*, not what it means legally; and when in doubt, record the doubt — with a low confidence score and a note — rather than forcing a confident-looking label.

What v0.2 is not (02 §1.2): not a legal interpretation of any clause type; not a risk rubric (risk categories and severity live in 06 §3 and belong to M3); not an implementation specification; not jurisdiction-specific; not approved for use on real contracts.

## 3. Examples + counterexamples (illustrative subset)

Full example + counterexample for **every** label: `docs/m2/02-taxonomy-annotation.md` **§2** (§2.1–§2.21). The subset below is reproduced from 02 §2 so this package reads standalone. **All text below is synthetic and invented** — written for 02, not copied from any real contract; company names, amounts, dates, and places are invented too.

### 3.1 `term` vs `renewal` (02 §2.3 and §2.5)

- **Example — `term` (02 §2.3):** "This agreement starts on 1 March 2027 and continues for two years, ending on 28 February 2029, unless ended earlier under clause 9."
- **Counterexample — not `term` (02 §2.3):** "Either party may end this agreement by giving 60 days' written notice." [That is an early ending by choice, not the agreement's own lifespan. This is `termination`, not `term`.]
- **Example — `renewal` (02 §2.5):** "At the end of the first year, this agreement renews automatically for further periods of one year each, unless either party gives at least 45 days' written notice before the renewal date that it does not wish to renew."
- **Counterexample — not `renewal` (02 §2.5):** "This agreement lasts for one year." [States a length only. There is no renewal here, automatic or otherwise. This is `term`, not `renewal`.]

Why this pair is in the subset: it is the pair behind the single held-out evaluation error (§6.2). The distinction as written rests on operative effect — duration versus renewal — and the reviewer is asked whether that test is sharp enough (§7, F-01).

### 3.2 `warranties` vs `liability_cap` vs `indemnity` (02 §2.8, §2.9, §2.10)

- **Example — `warranties` (02 §2.8):** "The Supplier promises that the software will perform as described in Schedule 3, and that it has the right to grant the licence in clause 11. The Supplier does not promise that the software will work without interruption."
- **Counterexample — not `warranties` (02 §2.8):** "If the software fails, the Supplier's total liability is limited to the fees paid in the previous 12 months." [Says nothing about what is promised; it caps the consequence of failure. This is `liability_cap`, not `warranties`.]
- **Example — `liability_cap` (02 §2.9):** "Neither party's total liability under this agreement will exceed the fees paid by the Customer in the 12 months before the claim. Neither party is liable for loss of profits or indirect losses. This cap does not apply to amounts payable for the services."
- **Counterexample — not `liability_cap` (02 §2.9):** "The Supplier will cover the Customer's legal costs if a third party claims the software infringes its rights." [An agreement to cover a loss, not a cap on liability. This is `indemnity`, not `liability_cap`.]
- **Example — `indemnity` (02 §2.10):** "The Supplier will cover the Customer against any losses, costs, and legal fees arising from a third-party claim that the supplied software infringes that party's rights, provided the Customer tells the Supplier promptly and lets the Supplier control the defence."

Why this trio is in the subset: it is hard boundary #1 in §4 — the three sit together in most agreements, are often in adjacent clauses, and real drafting blends them.

### 3.3 `confidentiality` vs `data_protection` (02 §2.2 and §2.16)

- **Example — `confidentiality` (02 §2.2):** "Each party must keep the other party's pricing lists and customer names confidential, must not share them with anyone outside its own staff who need them for this agreement, and must continue to do so for two years after this agreement ends. This duty does not apply to information that is already public."
- **Counterexample — not `confidentiality` (02 §2.2):** "The Supplier must delete all customer names and email addresses within 30 days of the agreement ending, and must not send them outside the country." [About personal data about individuals, not business secrets. This is `data_protection`, not `confidentiality`.]
- **Example — `data_protection` (02 §2.16):** "The Supplier will process the Customer's staff contact details only as instructed by the Customer, will keep them secure, will tell the Customer within 48 hours of discovering a data breach, and will delete them within 30 days of the agreement ending."

Why this pair is in the subset: it is hard boundary #2 in §4 — a customer list is both a business asset and personal data about individuals, so a single span can be about both.

### 3.4 `survival` vs the duty itself (02 §2.20)

- **Example — `survival` (02 §2.20):** "Clauses 2 (Confidentiality), 8 (Limitation of Liability), and 10 (Intellectual Property) continue after this agreement ends. Clause 2 continues for two years; clauses 8 and 10 continue without a time limit."
- **Counterexample — not `survival` (02 §2.20):** "Each party must keep the other party's pricing lists confidential for two years after this agreement ends." [States the duty and its duration directly. This is `confidentiality`, not `survival` — even though the duty lasts after the end. See 02 §4.2.]

Why this pair is in the subset: it is hard boundary #4 in §4, and it produced one of the seven recorded rival-label cases (§6.1, `dev-nda-02-c06`).

## 4. Boundary cases for review — the ten hard boundaries (02 §8)

The ten items below are the ten open questions in `docs/m2/02-taxonomy-annotation.md` **§8**, verified against that file and reframed here as questions for the reviewer. Each is a genuine difficulty recorded in v0.2, not a decision taken silently. The reviewer is asked to answer each one in the review record (§8 of this package): confirm the current line, state a better line, or say the item needs a split, a merge, or a new rule — with a reason in every case.

| # | Boundary (02 §8) | Question for the reviewer |
|---|---|---|
| B-01 | `warranties` vs `indemnity` vs `liability_cap` in blended spans (02 §8.1) | A promise ("the software will work"), a promise to cover a loss ("we will cover your costs if it does not"), and a cap ("our liability is limited to the fees paid") are distinct in principle, but real drafting blends them — especially a clause that both promises and caps in one span. Where should the line fall? Is the operative-effect test (02 §4.1: "if this provision were removed, what would the agreement lose?") the right tie-breaker for a blended span, or does a blended span need a primary-label rule of its own — for example, always the promise, always the cap, or a split of the span? |
| B-02 | `confidentiality` vs `data_protection` where a span covers both (02 §8.2) | v0.2 draws the line on the subject: business information versus personal data about individuals. But a customer list is both a business asset and personal data about individuals, and a single span can be about both. Where should the line fall when a span covers both? Is "subject" the right test, or should the test be the duty imposed (secrecy vs handling/deletion/transfer), or something else? |
| B-03 | `termination` vs `force_majeure` when a force majeure span contains an ending right (02 §8.3) | A force majeure clause that ends with "either party may end the agreement if the event lasts more than 60 days" contains a termination right. v0.2 labels the span `force_majeure` with `termination` as secondary candidate when the event is the subject. Is that the right rule, or could a reasonable annotator label it the other way — and where is the boundary between "the event's consequences" and "a standalone ending right"? |
| B-04 | `survival` vs the duty itself (02 §8.4) | A clause stating a confidentiality duty lasting two years after the end is `confidentiality` (02 §2.20 counterexample); a clause listing duties as continuing is `survival`. Real drafting often does both in one span ("Clause 2 continues for two years, during which each party must keep pricing secret"). v0.2 says: label on the span's main job, record the rival. Is that the right rule, or should the reviewer state a better one? |
| B-05 | `definitions` inside operative clauses (02 §8.5) | Definitions are often given inline ("'Delivery Date' means…") inside a delivery or payment clause, rather than in a definitions section. v0.2 says the defining sentence is annotated as `definitions` only where it is the operative part being annotated — but whether to split an inline definition out of its host clause, or annotate the host clause as one span, is not settled. Which reading should the annotation rule adopt, and should the evaluation test both readings on synthetic examples before a rule is fixed? |
| B-06 | `entire_agreement` — one label or two? (02 §8.6) | The label covers both "this is the whole deal" and "changes must be in writing". Those are two different jobs, and a document may have them in separate clauses. v0.2 keeps them under one label, following v0.1, because splitting them now would be guessing. Do they belong together, or should the label be split? |
| B-07 | `payment` vs `delivery` when price is tied to milestones (02 §8.7) | A milestone provision ("40,000 rupees on delivery of the first 100 chairs") is about both payment and delivery. v0.2 says: label on the span's main job — but in practice the main job is often genuinely ambiguous. Is the operative-effect test enough here, or does this pair need a sharper rule (for example, a rule based on which half of the provision would fail first, or a standing instruction to record the rival)? |
| B-08 | `non_solicitation` scope (02 §8.8) | The label covers non-solicitation and non-compete, but the two restrict different things (hiring people and customers vs competing at all), and enforceability questions around non-competes are jurisdiction-sensitive. v0.2 does not attempt to separate them and does not address enforceability at all. Should the label be split, and what (if anything) should the taxonomy say about the scope of each half? |
| B-09 | Confidence-band calibration (02 §8.9) | The bands in 02 §5.3 are uncalibrated by design (RULES.md §7). Nobody yet knows whether annotators using these bands agree with each other, or whether a score of 0.7 from one annotator means the same as 0.7 from another. Is the band structure (high 0.80–1.00 / medium 0.50–0.79 / low <0.50) meaningful without inter-annotator agreement data, and what measurement would the reviewer require before the bands are treated as calibrated? |
| B-10 | The `other` rate threshold (02 §8.10) | v0.1 says a high `other` rate means the taxonomy is incomplete. v0.2 does not set a number for "high" — no measured baseline exists yet, and setting a threshold now would be inventing a metric (RULES.md §9.9). What `other` rate, measured on what kind of material, should count as "high" — and should the threshold be set after the first annotated synthetic dataset is measured, as v0.2 proposes? |

## 5. Annotation guidance summary

The full rules are in `docs/m2/02-taxonomy-annotation.md` **§3** (annotation guidelines) and **§4** (overlapping, nested, missing, ambiguous). This section summarises them; where it and 02 disagree, 02 governs.

### 5.1 Decision steps, in order (02 §3.1)

Work through these steps for each provision, in this order, and record the step at which the decision was made in the notes field when the case was not straightforward:

1. **Read the whole provision, not just its first sentence.** The operative effect is often in the second or third sentence. A clause that starts with a price and ends by ending the agreement is a termination clause.
2. **Ask: what does this provision appear to do?** Match the answer to the definitions in 02 §2, not to the words it happens to contain. A clause that mentions "payment" is not a payment clause unless payment is its subject. This is the single most common error.
3. **Check the exclusion criteria** of the best-fitting label. If the provision falls under an exclusion, it does not belong there, however similar the words look.
4. **Check the nearest rival label.** If two labels fit, apply 02 §4.1 (primary type plus a note naming the rival). Do not pick the first label that fits.
5. **If no label fits, use `other`** under 02 §6, with a low confidence score and a note saying what the provision does and why no label fits.
6. **If the text is not a provision at all** — a heading alone, a signature block, a recital ("Background"), a schedule title with no operative content — do not annotate it as a clause. Never label non-operative text `other` to fill a gap.

### 5.2 What counts as a clause; boundaries; headings (02 §3.2–§3.4)

- A clause is a provision with operative content: it creates, limits, or describes a duty, a right, a definition, or a rule for how the agreement works (02 §3.2). Do not annotate document titles, signature blocks, header dates/party names, recitals with no operative content, schedule titles with no operative text, or a table of contents.
- A clause boundary is a structural fact, not a fixed word window (02 §3.3). Start at the clause's heading (if any) or its number, and include the heading in the annotated span; end immediately before the next clause's heading or number, or at the end of the document or schedule section. Sub-clauses are annotated as separate clauses with a parent link (02 §3.5), unless a sub-clause has no operative content on its own. Uncertain boundaries are stored with a low confidence score and shown as uncertain — never silently merged or split.
- **The heading is a hint. The body is the evidence. When they disagree, the body decides** (02 §3.4). A heading that matches the body confirms the label; it does not prove it. A heading that does not match the body is ignored for labelling, and the mismatch is recorded in the notes field.
- Hierarchy is preserved, never re-numbered (02 §3.5). A sub-clause is labelled on its own operative content, not inherited from its parent. Overlapping spans between a parent and its sub-clauses are expected and are not an error; overlapping spans between two clauses at the same level are an error (02 §4.1).
- PDF clauses record `start_page`/`end_page`; a clause split by a page break is one clause, never two (02 §3.6). DOCX clauses leave page fields empty (NULL) — page numbers are never invented for a DOCX (02 §3.7).

### 5.3 One label per span; rivals; nested; missing; ambiguous (02 §4)

- **One-label-per-span (02 §4.1).** Assign exactly one primary type. Never double-label in v0.2. Record the rival in the `secondary_candidate` field, with a note explaining why the primary was chosen over the rival. Choose the primary by **operative effect**, not by word count: if this provision were removed, what would the agreement lose? The answer that names the provision's main job is the primary type. If the two candidates are genuinely tied after the operative-effect test, choose the more specific label over the more general one, record the tie in the notes, and set the confidence score to reflect it (a tie is never a high-confidence annotation). No double-labelling exception is used in v0.2.
- **Nested clauses (02 §4.2).** A sub-clause is annotated separately, with its own type, offsets, and confidence, and a `parent_clause_id` pointing at its parent. A sub-clause that states the duty itself is labelled on what it does; a sub-clause that only says a duty continues is `survival`, even when it sits inside a confidentiality clause. Never flatten a hierarchy to make annotation easier.
- **Missing provisions (02 §4.3).** A provision the taxonomy expects but the document lacks is recorded as missing — never invented, and no span is labelled to fill the gap. A missing provision is **only judged against an explicitly chosen and reviewed playbook** (RULES.md §9.6; 06 §3.4). "The taxonomy lists this type" is not, by itself, a reason to expect it in a given document. An NDA with no delivery clause is not missing a delivery clause. If no reviewed playbook has been chosen for the document, do not record missing provisions at all.
- **Ambiguous clauses and boundaries (02 §4.4).** Annotate an ambiguous clause once, as a single clause, with `other` only if no type fits — and with a low confidence score and a note saying what is ambiguous. Do not split an ambiguous span into two invented clauses. If two types fit and the tie cannot be broken, apply §4.1: one primary type, the rival in `secondary_candidate`, low confidence, and a note. Do not use `other` merely because the choice between two fitting types was hard — `other` means no type fits, not "I could not choose" (see 02 §6).

### 5.4 The `other` decision and the confidence bands (02 §6, §5.3)

- **`other` vs `unclassified` (02 §6, decided 2026-11-18): keep `other`; do NOT add `unclassified`.** `other` is a positive statement — "I read this provision, and it belongs to none of the 20 content types" — not a shrug. It does not mean "I could not choose between two types" (that is §4.1) and it does not mean "the text is unclear" (that is a low confidence score plus a note under §4.4). Uncertainty is expressed through the low confidence score plus the notes field, not through a second catch-all.
- **Confidence bands (02 §5.3):** high 0.80–1.00 (the type is clear from the operative text; no serious rival); medium 0.50–0.79 (the type fits, but a rival was considered, or the boundary or wording left some doubt — record the rival in `secondary_candidate` and the reason in `notes`); low below 0.50 (the annotator is not confident — record the reason in `notes`; this is where `other` belongs). `classification_confidence` is an **uncertainty score, not a probability** (RULES.md §7). A tie between two types is never scored above 0.79. An `other` annotation is never scored above 0.79 in v0.2.
- **Schema (02 §5.2):** every annotation records `taxonomy_version` `0.2` and `schema_version` `0.2`, one `clause_type`, an optional `secondary_candidate`, character offsets, `classification_confidence`, annotator and `annotator_type`, `review_status` (`unreviewed` / `reviewed` / `disputed`), and `notes`. Annotations made under v0.1 remain v0.1 annotations; they are not silently re-labelled as v0.2 (02 §5.1).

## 6. Evaluation disagreements — the evidence the reviewer must see

The evaluation is `docs/m2/03-evaluation.md` (dataset `m2a-eval-1`: 8 contracts, 115 clauses — DEV 57 / TEST 58, split by contract, never by clause rows). All clause text in the dataset is synthetic and invented. The reviewer should see the disagreements, not just the headline scores, because the disagreements are where the taxonomy — as opposed to the software — is being tested.

Headline result for context (`docs/m2/03` §11, held-out TEST split, coordinator-run 2026-11-18, classifier `m2a-rules-2`): segmentation exact F1 **1.000** (58/58), classification accuracy **0.983** (57/58), macro-F1 **0.946**, abstention rate **1.7%** (1/57 predictions). Per-class precision/recall/F1 is 1.00 for every class except `renewal` (0.00, n=1) and `term` (P 0.75 / R 1.00 / F1 0.86, n=3). The single error and the seven rival-label cases below are the taxonomy-relevant evidence; the segmentation score is a software result and is not the reviewer's concern.

### 6.1 The seven `secondary_candidate` rival-label cases (03 §3.6)

Seven expected clauses record a `secondary_candidate` — the rival label seriously considered, with the primary chosen by operative effect (02 §4.1). Verified against `docs/m2/03-evaluation.md` §3.6:

| # | Clause | Primary | Rival | Why (as recorded in 03 §3.6) |
|---|---|---|---|---|
| 1 | `dev-nda-01-c09` (3.2) | `termination` | `term` | The span's job is ending the agreement, not defining its duration. |
| 2 | `test-nda-01-c08` (3.2) | `termination` | `term` | Same as above. |
| 3 | `dev-nda-02-c06` (3.1) | `survival` | `confidentiality` | The span only says duties continue; listing continuation is survival (02 §4.2). |
| 4 | `dev-service-01-c02` (1.2) | `delivery` | `notices` | The span's job is providing an account manager; the 30-day notice is incidental. |
| 5 | `dev-service-01-c14` (7.1) | `term` | `renewal` | The span defines duration and renewal together; duration is the primary effect. |
| 6 | `dev-supply-01-c10` (6.2) | `force_majeure` | `termination` | The span's subject is the event and its consequences (02 §4.1 worked example). |
| 7 | `test-supply-01-c08` (5.2) | `force_majeure` | `termination` | Same as above. |

Three of these rival picks also appeared as actual classifier errors on the DEV split (03 §8.1, item 7): 7.1 `term`→`renewal`, 6.2 `force_majeure`→`termination`, 3.1 `survival`→`confidentiality` — each recorded as `secondary_candidate` in the manifest. That the documented rivals are exactly the labels a rule-based classifier also confuses is evidence the rival pairs are genuinely close, not that the classifier is at fault. The reviewer is asked, for each row, whether the recorded primary is the right one — and, where it is a judgement call, what would make it a rule rather than a judgement call (see §7, F-02).

Note on case 5 (`dev-service-01-c14`, 7.1): the span defines duration *and* renewal together, and duration was chosen as the primary effect. That is the same duration/renewal boundary behind the single held-out error in §6.2, and the reviewer should consider the two together.

### 6.2 The M2-A held-out error: `renewal` predicted as `term`

- **Clause:** `test-service-01-c15` — expected `renewal`, predicted `term` (03 §11).
- **What it is:** the single classification error on the held-out TEST split (57/58 correct). It is also the whole of the `renewal` per-class result: `renewal` precision/recall/F1 0.00 (n=1), and `term` precision 0.75 / recall 1.00 / F1 0.86 (n=3) — the one false `term` prediction is this clause.
- **Why the reviewer must see it:** the error sits exactly on the `term`/`renewal` boundary. The classifier's keyword rules (01 §4) treat duration language as `term`; a span that states a duration and then renews can therefore be read as `term`. The question for the reviewer is a taxonomy question, not a software question: is the v0.2 distinction — `term` is the agreement's own lifespan, `renewal` is whether it renews and how to stop it (02 §2.3, §2.5) — sharp enough to be applied reliably, or does a span that does both need a sharper test (see §7, F-01)? The reviewer should also note the evidence is thin: there is exactly one `renewal` clause in the TEST split, so this error is a single data point, not a measured failure rate for the label.

### 6.3 The M2-A keyword traps that were fixed by rule changes

During M2-A, the first segmenter (`m2a-rules-1`) failed the DEV evaluation gate honestly (segmentation exact F1 0.355; classification accuracy 0.680 — 03 §8), and the rewrite to `m2a-rules-2` fixed six root causes plus seven further label defects found by a per-clause diagnostic (M2-A completion report §2, "The v1 → v2 story"; 01 §4–§5). Four of those fixes were keyword traps. They are listed here so the reviewer can see them — **framed explicitly as engineering fixes, not legal judgements**:

| # | Trap (as fixed in `m2a-rules-2`) | What was changed (engineering) | Question for the reviewer — please confirm or correct the underlying label reasoning |
|---|---|---|---|
| T-01 | `term` matched inside `termination` / `terminate` | `term` is now a whole-word match (trailing word boundary added; 01 §4, "Keyword notes"). | Is "term" as a standalone word the right signal for the `term` label, or does ordinary drafting use "term" in senses (e.g. "terms of this agreement", "during the term") that the label definition in 02 §2.3 should exclude explicitly? |
| T-02 | `continues for` counted as a `term` signal | `continues for` removed from the `term` keywords (01 §4). | The trigger was "the event continues for more than 60 days" — a force-majeure sense, not a term. Is that the right reading of the label boundary: does "continues for" belong to `force_majeure` (02 §2.15) when the subject is an event, and should 02 say so? |
| T-03 | `service` / `services` counted as `delivery` signals | `service`/`services` removed from the `delivery` keywords (01 §4). | As a defined term, "services" appears in nearly every clause of a services agreement and carries no signal. Is the underlying label reasoning right — i.e. does mere mention of services not make a provision a `delivery` provision (02 §2.7) — or should the definition draw this line explicitly? |
| T-04 | `indemnity` was missed by the `indemnif` stem | `indemnity` listed alongside the `indemnif` stem (01 §4). | The noun "indemnity" does not contain the stem "indemnif…". This was a spelling/stemming gap, not a label dispute. The reviewer is asked only to confirm that the `indemnity` label in 02 §2.10 covers the noun form as well as the verb/adjective forms — which it appears to do already. |

The other v1 → v2 fixes (section headings attaching to the first sub-clause; quoted-term definitions as boundaries; signature blocks ending the last clause; preamble emitting no clause; the weak-boundary rule restricted to genuine numbered lines; parent/section label inheritance; `event continues` added as a force-majeure phrase — 01 §4; M2-A report §2) were segmentation mechanics, not label reasoning, and are not questions for the reviewer. They are recorded here only so the reviewer can see that the held-out scores in §6 were produced after those fixes, on rules frozen before the TEST run — no rule, label, or threshold was changed on the TEST split (03 §11).

### 6.4 The same-generator caveat

DEV and TEST contracts come from the same synthetic generator, so the held-out split measures generalisation across contracts built the same way, not across real-world contract drafting (03 §11; M2-A report §4, "The caveat"). A 1.000 exact segmentation F1 and 0.983 classification accuracy on synthetic material built from the same templates the rules were developed against is a baseline working, not a claim that the segmenter will score the same on real contracts. It will score lower there. The next stage must measure that on independently built material, not by re-tuning these rules (M2-B authorisation).

**What this means for the review:** the reviewer should treat the §6.1–§6.3 evidence as evidence about *this synthetic material and these label definitions*, not as evidence about real-world drafting. A label boundary that looks clean on `m2a-eval-1` may still be unclear on real text, and a boundary that produced one error here may be a systematic problem there. The reviewer's judgement on the boundaries in §4 is therefore the evidence that matters most — the evaluation can only show where the current definitions already strain, not where they will strain next.

### 6.5 Known limitations the reviewer should know about (01 §10)

From `docs/m2/01-segmentation-design.md` §10, the limitations that touch the taxonomy or its evaluation:

- Classification is keyword-only: a provision whose operative words match no rule falls back to inheritance, then to `other`/low. Rival labels recorded as secondary candidates in the evaluation dataset are resolved by the scoring rules, not by a human review step — that review (D-10) is still open and the taxonomy stays provisional.
- A title-case single-line orphan heading (a lone "Term" with no body and no sub-clause) is kept as a clause; only ALL-CAPS orphan headings are dropped. No such case exists in the DEV split.
- A sub-clause under an attached section heading has parent NULL (the heading is not a clause row), so hierarchy is flat at that level; the section label still reaches the sub-clause through its attached heading and through inheritance.
- No clause is ever emitted for text the rules cannot place; gaps in coverage are visible as unclaimed spans, by design.

## 7. Findings for the reviewer — questions, NOT label changes

The items below are taxonomy problems exposed by the M2-A evaluation, phrased as **open questions**. **Nothing in this section changes any label meaning, definition, or threshold.** No label is renamed, redefined, split, merged, or re-scoped here. Each finding records what the evidence showed, asks the reviewer a question, and leaves the answer — and any resulting taxonomy action — to the review record in §8.

| ID | Finding (what the M2-A evidence showed) | Question for the reviewer |
|---|---|---|
| F-01 | `renewal` vs `term` distinguished by operative effect as 02 §2.3/§2.5 and §4.2 claim — but the distinction produced the single held-out error (`test-service-01-c15`, expected `renewal`, predicted `term`; §6.2) and one of the seven rival cases (`dev-service-01-c14`, 7.1, where the span defines duration *and* renewal together and duration was chosen as primary; §6.1). | Is `renewal` vs `term` distinguished by operative effect as 02 §4.2 claims, or does the distinction need a sharper test? For a span that states a duration and then provides for renewal in the same span, what test should an annotator apply — and should the test be written into 02 §2.3/§2.5 as an explicit rule (for example, a stated priority, or a split point), or is the current operative-effect test sufficient? |
| F-02 | Blended spans recur across the rival cases: `termination`/`term` (two cases), `force_majeure`/`termination` (two cases), `survival`/`confidentiality` (one case), `delivery`/`notices` (one case), `term`/`renewal` (one case) — §6.1. In each case the primary was chosen by operative effect (02 §4.1) and the rival recorded in `secondary_candidate`. | Do blended spans (notably warranties/indemnity/liability-cap, but also the five pairs in §6.1) need a primary-label rule beyond "operative effect"? For example: a stated priority order between specific pairs; a rule that the span's *consequence* (what happens if the provision is breached or triggered) decides the label; or a rule that a span doing two jobs is split where the document's own structure allows it. Or is operative effect, plus the recorded rival, enough? |
| F-03 | The confidence bands (high 0.80–1.00 / medium 0.50–0.79 / low <0.50, 02 §5.3) are uncalibrated by design (RULES.md §7; 02 §8.9). Nobody yet knows whether annotators using these bands agree with each other, or whether a score of 0.7 from one annotator means the same as 0.7 from another. The evaluation dataset assigns expected confidences of 0.9 (numbered), 0.7 (unnumbered), 0.3 (ambiguous/`other`) as annotation metadata, not as measured agreement (03 §3.6). | Is the confidence-band calibration (high 0.80–1.00 / medium 0.50–0.79 / low <0.50) meaningful without inter-annotator agreement data? What measurement should be required before the bands are treated as calibrated — for example, a stated number of annotators, a stated agreement metric, or a stated threshold — and should the bands themselves change if that measurement fails? |
| F-04 | `other` has no numeric "high rate" threshold (02 §8.10; 02 §6). v0.1 says a high `other` rate means the taxonomy is incomplete; v0.2 deliberately sets no number because no measured baseline exists and setting one now would be inventing a metric (RULES.md §9.9). The evaluation's two deliberately ambiguous regions are each one clause labelled `other` with expected low confidence 0.3 (03 §3.5), and the held-out abstention rate is 1.7% (1/57 predictions, the held-out `other` clause — 03 §11). | What `other` rate, measured on what kind of material, should count as "high" — and should that threshold be set only after the first annotated synthetic dataset is measured, as v0.2 proposes? Should the threshold distinguish `other`-as-genuinely-out-of-taxonomy (notes describe a coherent provision type the taxonomy lacks) from `other`-as-uncertainty (notes describe doubt), as 02 §6 proposes? |
| F-05 | The keyword traps in §6.3 were fixed by engineering changes (whole-word `term`, dropping `continues for` and `service`/`services`, adding `indemnity` alongside the stem). Each fix embeds an assumption about what the label *means* — e.g. that mere mention of services does not make a provision a `delivery` provision. Those assumptions are not currently stated in the label definitions in 02 §2. | Should the definitions in 02 §2 state these exclusions explicitly (for example, in `delivery`, that mention of services alone does not qualify; in `term`, that "continues for" in an event context is not a term signal), or is the current definition + exclusion-criteria structure already sufficient and the keyword rules merely an implementation detail the reviewer need not bless? |
| F-06 | `entire_agreement` covers two jobs — "this is the whole deal" and "changes must be in writing" (02 §8.6; 02 §2.19) — and a document may have them in separate clauses. v0.2 keeps them under one label, following v0.1, because splitting them now would be guessing. No evaluation case in `m2a-eval-1` separates the two jobs, so there is no measurement either way. | Should `entire_agreement` stay one label or be split into two (whole-deal vs amendments)? What evidence would the reviewer want before deciding — for example, synthetic examples of each job in isolation, or evidence that annotators confuse the two? |
| F-07 | `non_solicitation` covers non-solicitation and non-compete in one label (02 §8.8; 02 §2.17). The two restrict different things, and enforceability questions around non-competes are jurisdiction-sensitive. v0.2 does not attempt to separate them and does not address enforceability at all. | Should `non_solicitation` stay one label or be split, and does the answer depend on jurisdiction — in which case should the taxonomy record that the label is jurisdiction-sensitive and defer the split until the Pakistan-focused analysis (PRD §11) is in scope? |
| F-08 | Inline definitions inside operative clauses are unsettled (02 §8.5): whether to split an inline definition ("'Delivery Date' means…") out of its host clause, or annotate the host clause as one span, is not decided in v0.2. The evaluation dataset treats sub-clauses as separate clauses (03 §3.3) but does not test inline definitions as a separate case. | Should an inline definition be split out of its host clause, annotated as part of the host clause, or handled by a rule the reviewer states (for example, split only when the defining sentence is the operative part being annotated, per 02 §4.2 — and if so, how is "operative part" to be judged)? Should the evaluation test both readings on synthetic examples before a rule is fixed? |
| F-09 | The `survival` vs duty-itself boundary (02 §8.4; §3.4 of this package) produced a rival case (`dev-nda-02-c06`, survival vs confidentiality; §6.1) and a DEV-split classifier error on the same pair (03 §8.1). Real drafting often does both in one span ("Clause 2 continues for two years, during which each party must keep pricing secret"). | Is "label on the span's main job, record the rival" the right rule for a span that both lists continuation and states the duty — or should the rule be sharper (for example, that a span stating the duty is always the duty's type, and only a span that does nothing but list continuation is `survival`)? |
| F-10 | The `force_majeure`/`termination` boundary (02 §8.3; §6.1 cases 6–7) is thin: a force majeure span containing an ending right was labelled `force_majeure` with `termination` as secondary candidate, and the classifier made the opposite choice on the DEV split (03 §8.1). The boundary between "the event's consequences" and "a standalone ending right" is stated in words but has no test an annotator can apply mechanically. | What test distinguishes "the event's consequences" (→ `force_majeure`) from "a standalone ending right" (→ `termination`) — for example, whether the ending right is stated as a consequence of the event's duration, whether it could be exercised without the event, or whether the span would still be a termination provision if the event paragraph were removed? |
| F-11 | The evaluation evidence is thin for rare labels: exactly one `renewal` clause in the TEST split (n=1; §6.2), and per-class figures on the DEV split rested on only 25 exact matches and were explicitly reported as noisy (03 §8). A single error therefore moves a whole per-class score from 1.00 to 0.00. | Given that thinness, should the reviewer treat the held-out per-class scores as evidence about the *labels* at all — or only as evidence that the dataset needs more examples of rare labels (notably `renewal`) before any label-level conclusion is drawn? And how many examples of a label should a dataset contain before its per-class score is treated as informative? |

## 8. Review record template

> **⚠ PROVISIONAL — repeated here because this is where the status changes.**
> Taxonomy v0.2 is **PROVISIONAL**; D-10 is **OPEN**; no qualified reviewer has been named and no review has happened. This record is blank until a reviewer fills it in. **Nothing in this package, and nothing in this record, presents the taxonomy as expert-approved.** The record below is the only place a review verdict is recorded. Do not record a verdict anywhere else (not in 02, not in a report, not in the product) without also recording it here with a date.

### 8.1 How to fill in this record

- One row per item reviewed: each label definition (02 §2.1–§2.21), each boundary rule (§4, B-01–B-10), each findings question (§7, F-01–F-11), and each annotation-guidance rule the reviewer wishes to comment on (02 §3–§4).
- **Verdict** is one of: `kept` (the item stands as written in v0.2), `changed` (the item is revised — the revision is described in the Reason column and becomes a v0.3 change-log entry), or `rejected` (the item is removed or replaced — the replacement is described in the Reason column).
- **Reason** must be given for every verdict, including `kept` (a one-line reason is enough for `kept`; `changed` and `rejected` need the full reasoning and the exact replacement wording where applicable).
- **Resulting taxonomy action** is one of: `none` (no change; the item stands), or `v0.3 change log entry` (the change is recorded in the dated change log of the next taxonomy version, with the date and the reason — see §9). No other action is permitted: in particular, **no silent edits** — a change that is not recorded here and in the v0.3 change log has not happened.
- Rows may be added for items the reviewer raises that are not listed here. Rows must not be deleted.
- The sign-off block in §8.3 is filled in only when the review is complete. Until it is filled in, the review is not complete, and v0.2 remains provisional.

### 8.2 Record table

| Item | Verdict (kept / changed / rejected) | Reason | Resulting taxonomy action (none / v0.3 change log entry) |
|---|---|---|---|
| `definitions` — 02 §2.1 | _[to be filled in by the reviewer]_ | | |
| `confidentiality` — 02 §2.2 | _[to be filled in by the reviewer]_ | | |
| `term` — 02 §2.3 | _[to be filled in by the reviewer]_ | | |
| `termination` — 02 §2.4 | _[to be filled in by the reviewer]_ | | |
| `renewal` — 02 §2.5 | _[to be filled in by the reviewer]_ | | |
| `payment` — 02 §2.6 | _[to be filled in by the reviewer]_ | | |
| `delivery` — 02 §2.7 | _[to be filled in by the reviewer]_ | | |
| `warranties` — 02 §2.8 | _[to be filled in by the reviewer]_ | | |
| `liability_cap` — 02 §2.9 | _[to be filled in by the reviewer]_ | | |
| `indemnity` — 02 §2.10 | _[to be filled in by the reviewer]_ | | |
| `ip` — 02 §2.11 | _[to be filled in by the reviewer]_ | | |
| `governing_law` — 02 §2.12 | _[to be filled in by the reviewer]_ | | |
| `dispute_resolution` — 02 §2.13 | _[to be filled in by the reviewer]_ | | |
| `assignment` — 02 §2.14 | _[to be filled in by the reviewer]_ | | |
| `force_majeure` — 02 §2.15 | _[to be filled in by the reviewer]_ | | |
| `data_protection` — 02 §2.16 | _[to be filled in by the reviewer]_ | | |
| `non_solicitation` — 02 §2.17 | _[to be filled in by the reviewer]_ | | |
| `notices` — 02 §2.18 | _[to be filled in by the reviewer]_ | | |
| `entire_agreement` — 02 §2.19 | _[to be filled in by the reviewer]_ | | |
| `survival` — 02 §2.20 | _[to be filled in by the reviewer]_ | | |
| `other` — 02 §2.21 | _[to be filled in by the reviewer]_ | | |
| B-01 — warranties / indemnity / liability_cap (blended spans) | _[to be filled in by the reviewer]_ | | |
| B-02 — confidentiality / data_protection (both subjects) | _[to be filled in by the reviewer]_ | | |
| B-03 — termination / force_majeure (ending right in event span) | _[to be filled in by the reviewer]_ | | |
| B-04 — survival vs the duty itself | _[to be filled in by the reviewer]_ | | |
| B-05 — definitions inside operative clauses | _[to be filled in by the reviewer]_ | | |
| B-06 — entire_agreement: one label or two | _[to be filled in by the reviewer]_ | | |
| B-07 — payment / delivery (milestone pricing) | _[to be filled in by the reviewer]_ | | |
| B-08 — non_solicitation scope | _[to be filled in by the reviewer]_ | | |
| B-09 — confidence-band calibration | _[to be filled in by the reviewer]_ | | |
| B-10 — `other` rate threshold | _[to be filled in by the reviewer]_ | | |
| F-01 — renewal vs term: operative effect or a sharper test? | _[to be filled in by the reviewer]_ | | |
| F-02 — blended spans: a primary-label rule beyond operative effect? | _[to be filled in by the reviewer]_ | | |
| F-03 — confidence bands meaningful without inter-annotator agreement? | _[to be filled in by the reviewer]_ | | |
| F-04 — what `other` rate counts as "high"? | _[to be filled in by the reviewer]_ | | |
| F-05 — should keyword-trap exclusions be stated in the definitions? | _[to be filled in by the reviewer]_ | | |
| F-06 — entire_agreement: stay one label or split? | _[to be filled in by the reviewer]_ | | |
| F-07 — non_solicitation: stay one label or split? | _[to be filled in by the reviewer]_ | | |
| F-08 — inline definitions: split, keep in host, or a stated rule? | _[to be filled in by the reviewer]_ | | |
| F-09 — survival vs duty: is "main job" the right rule? | _[to be filled in by the reviewer]_ | | |
| F-10 — force_majeure vs termination: what test distinguishes them? | _[to be filled in by the reviewer]_ | | |
| F-11 — thin evidence for rare labels: what counts as informative? | _[to be filled in by the reviewer]_ | | |
| Annotation guidance — 02 §3 (decision steps, boundaries, headings, hierarchy, PDF/DOCX) | _[to be filled in by the reviewer]_ | | |
| Annotation guidance — 02 §4 (overlap, nested, missing, ambiguous) | _[to be filled in by the reviewer]_ | | |
| Annotation guidance — 02 §5.3 (confidence bands) and §6 (`other` decision) | _[to be filled in by the reviewer]_ | | |
| _[Additional item raised by the reviewer — add rows as needed]_ | _[to be filled in by the reviewer]_ | | |

### 8.3 Sign-off block — LEFT BLANK

**This block is intentionally blank. No reviewer has been named (D-10 OPEN). No name, qualification, or date is recorded here, and none has been invented anywhere in this package.**

| Field | Entry |
|---|---|
| Reviewer name | _[to be filled in — blank until a reviewer is named under D-10]_ |
| Qualification (to be filled in) | _[to be filled in — blank until a reviewer is named under D-10]_ |
| Date of review | _[to be filled in — blank until the review is complete]_ |
| Scope reviewed | Taxonomy v0.2 (`docs/m2/02-taxonomy-annotation.md`), as presented in this package — definitions (§2), boundaries (§4), annotation guidance (§5), and findings (§7). The software, the segmentation rules as code, the risk rubric (06 §3, M3), and any real contract are out of scope (see §1.3). |
| Overall verdict | _[to be filled in by the reviewer — e.g. taxonomy accepted as v0.2 / accepted subject to the recorded v0.3 changes / not accepted, with reasons in §8.2]_ |
| Founder decision on D-10 (reviewer named) | _[to be filled in — blank until the founder names the reviewer]_ |

Until this block is filled in, the taxonomy remains provisional and D-10 remains open. A filled-in §8.2 table without a filled-in sign-off block is a draft review, not a completed one.

## 9. What happens after review

1. **Taxonomy changes get a dated change log + version bump (v0.3).** Every `changed` or `rejected` verdict in §8.2 becomes a dated entry in the change log of the next taxonomy version (following the form of the v0.2 change log in 02 §1.1), and the taxonomy version changes to v0.3. Annotations made under v0.2 remain v0.2 annotations; they are not silently re-labelled as v0.3 (02 §5.1). A revisit under v0.3 creates a new annotation record (or a dated revision entry) stating it was made under v0.3 and why it differs, if it does.
2. **No silent edits.** A change to a legal meaning needs qualified review first (02 §5.1; 06 §1). No definition, label meaning, or threshold is edited in place without a dated change-log entry and a version bump. The reviewer's findings, and the founder's decision on D-10, are recorded with dates (02 §7).
3. **The M2-B independent evaluation and TF-IDF comparison are unaffected by this package.** They measure the v0.2 labels as-is: the independent evaluation runs on separately authored synthetic material with `m2a-rules-2` frozen, and the TF-IDF baseline is compared against the rules baseline on exactly the same frozen test material. This package changes no label, no rule, and no threshold, so it cannot change those measurements. If the review later produces v0.3, the M2-B measurements stand as measurements of v0.2, and any re-measurement under v0.3 is a new, separately recorded evaluation — not a revision of the M2-B numbers.
4. **The risk rubric is reviewed separately.** Before M3 uses any risk rubric built on these labels, the same reviewer checks the risk categories, the severity meanings, and the evidence rules (02 §7, step 3; 06 §6, step 3). That review is not part of this package and is not authorised by it.
5. **Use on real contracts stays out of scope until review.** Until the review in §8 is complete and recorded, the only permitted uses of the taxonomy are annotation of synthetic documents and evaluation of M2 segmentation and classification against those annotations (02 §7). Any use on a real contract, or any presentation of a label as a legal conclusion, is out of scope.

## Sources (verified)

- `docs/m2/02-taxonomy-annotation.md` — taxonomy v0.2: definitions §2 (§2.1–§2.21), annotation guidelines §3 (§3.1–§3.7), overlap/nested/missing/ambiguous rules §4 (§4.1–§4.4), schema §5 (§5.1–§5.3), `other` decision §6, review path §7, open questions §8 (ten items).
- `docs/m2/03-evaluation.md` — dataset `m2a-eval-1`: secondary candidates §3.6 (seven cases), ambiguous regions §3.5, splits §4, thresholds §6, DEV smoke run §8 (§8.1), held-out TEST result §11 (single error `test-service-01-c15`).
- `docs/m2/01-segmentation-design.md` — classifier `m2a-rules-2`: classification and keyword notes §4, known limitations §10, evaluation §11.
- `docs/m1/06-taxonomy-risk-rubric.md` — taxonomy v0.1: label set §2.2, review and approval path §6, risk rubric §3 (M3, out of scope for this review).
- PactScope M2-A completion report (19 November 2026), §§2–4 — the v1 → v2 fixes and keyword traps, the taxonomy summary, the held-out results, and the same-generator caveat.
- `docs/m1/09-decisions-risks.md` — D-10 (reviewer decision, OPEN); PRD OQ-05, OQ-12 (reviewer); PRD §11 (Pakistan-focused analysis needs validated primary sources and qualified review).
