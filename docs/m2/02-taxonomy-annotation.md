# Clause Taxonomy v0.2 and Annotation Framework

**Status:** Proposed / Draft (RULES.md §11). Planning and annotation
guidance only, for M2-A workstream D.

**Taxonomy version:** `0.2` (dated 2026-11-18).

**Scope:** M2 clause identification and segmentation, and the
synthetic evaluation dataset that tests it. Nothing in this document
is implemented. Nothing in it is used by M1. M1 extracts and displays
text; it does not classify clauses.

> **Standing warning — read this first, and read it again wherever
> a label is discussed below:** this taxonomy **remains PROVISIONAL
> until reviewed by an appropriately qualified legal/domain expert**.
> Decision D-10 (who that reviewer is) is **still OPEN** — the
> founder has not named a reviewer. Until that review happens, these
> labels are working definitions for annotation and evaluation only.
> They are **not legally validated**, and they must never be described
> as legally validated, anywhere — not in this document, not in a
> report, and not in the product. A label says what a clause appears
> to do. It never says the clause is legal, valid, enforceable,
> compliant, or safe.

## Summary

In plain English: this document is a labelling guide. It tells a
human annotator (and, later, an M2 evaluator) how to look at one
provision in a contract and decide which of 21 labels fits it best,
where the provision starts and ends, and what to write down when the
answer is unclear.

It builds on the v0.1 draft in `docs/m1/06-taxonomy-risk-rubric.md`
§2. It does not change the label set. The 21 labels are the same.
What v0.2 adds is the detail v0.1 deliberately left out: a
definition, inclusion criteria, and exclusion criteria for every
label; a worked example and a counterexample for every label; rules
for deciding a type, marking a boundary, and recording hierarchy;
rules for overlaps, nested clauses, missing provisions, and ambiguous
cases; and a versioned annotation schema so every annotation can be
traced back to this version of the taxonomy.

All examples in this document are entirely invented. They were
written for this document. They are not copied from any real
contract, and no real contract text appears here. Company names,
amounts, dates, and places in the examples are invented too.

Two rules run through the whole document. First, labels describe
what a clause appears to do, not what it means legally. Second,
when in doubt, record the doubt — with a low confidence score and a
note — rather than forcing a confident-looking label.

## 1. What changed in v0.2

### 1.1 Change log (dated 2026-11-18)

| Change | What happened | Why |
|---|---|---|
| Label set | No change. Still 20 content types plus `other` (21 labels total). | The v0.1 set was deliberately small and has not yet been tested against an annotated dataset. Adding or removing a type before that test would be guessing. |
| Definitions | Every label now has a full plain-English definition, where v0.1 had a one-line definition for most labels. | Annotators cannot agree on a label they cannot define. |
| Inclusion and exclusion criteria | Added for every label (§2). New in v0.2. | Most labelling disagreements are about the border between two types, not about the centre of one type. Criteria draw those borders explicitly. |
| Examples and counterexamples | Added for every label (§2). New in v0.2. | A definition alone does not show what a near-miss looks like. Each counterexample is text that looks like the type but is not it. |
| Annotation guidelines | Added (§3). New in v0.2. | v0.1 gave segmentation rules for M2 implementation; it did not tell an annotator how to decide a type or mark a boundary by hand. |
| Overlap / nested / missing / ambiguous rules | Added (§4). New in v0.2. | These are the cases where silent annotator judgement would otherwise diverge. They are now written down. |
| Annotation schema | Versioned and extended (§5). `taxonomy_version` is now `0.2`; annotator, parent link, secondary candidate, and notes fields are specified. | v0.1 listed the fields M2 must record. v0.2 fixes the field list an annotator must fill in, so annotations made under v0.2 are comparable. |
| `other` vs `unclassified` | Decided: keep `other`, do not add `unclassified` (§6). | Recorded explicitly, with reasons and confidence thresholds. |
| Review status | No change. Still provisional; D-10 still OPEN. | No reviewer has been named and no review has happened. Saying otherwise would be false. |

To be honest about the scale of this change: **v0.2 is a
definitions, criteria, and annotation-guidance change only.** No
label was added, removed, renamed, or redefined in a way that
changes its meaning. If a v0.1 annotation and a v0.2 annotation
disagree, the disagreement should come from the new criteria
clarifying a borderline case — not from a label meaning something
different.

### 1.2 What v0.2 is not

- It is not a legal interpretation of any clause type. A definition
  here is a labelling definition, not legal advice.
- It is not a risk rubric. Risk categories and severity live in the
  v0.1 document §3 and belong to M3, not to this document.
- It is not an implementation specification. It does not say how a
  classifier should be built. It says how a human should label, so
  that a classifier can later be measured against those labels.
- It is not jurisdiction-specific. Nothing here is Pakistan-focused
  analysis. That needs validated primary sources and qualified
  review first (PRD §11), and it is out of scope here.
- It is not approved for use on real contracts. See the standing
  warning at the top of this document, and §7.

### 1.3 How to use this document

Read §2 for the label you are considering, including its exclusion
criteria and its counterexample. Then apply the decision steps in
§3. If two labels still fit, apply §4. Record the result using the
schema in §5. If the provision fits no label, use `other` under §6,
with a low confidence score and a note saying why.

## 2. Clause-type definitions

> **Standing warning (repeated because it applies to every label
> in this section):** these definitions are **provisional** until
> reviewed by an appropriately qualified legal/domain expert.
> D-10 is still OPEN — no reviewer has been named. A label assigned
> under these definitions is a working classification for annotation
> and evaluation. It is **not a legally validated classification**,
> and it must never be described as one.

How to read each entry below. **Definition** says what the clause
appears to do, in plain English. **Inclusion** says what belongs
under the label. **Exclusion** says what explicitly does not belong,
even when it looks similar. **Example** is an invented excerpt that
belongs under the label. **Counterexample** is an invented excerpt
that looks like the label but does not belong under it — the reason
is given in brackets.

A note on headings: a heading is a hint, never a label. A clause
headed "Payment" that in fact ends the agreement is a termination
clause, not a payment clause. See §3.4.

### 2.1 `definitions` — Definitions

**Definition:** a provision that gives a defined meaning to a word
or phrase used elsewhere in the agreement, so that later clauses can
use the short term instead of repeating the long meaning.

**Inclusion:** a sentence or list that says a term "means" something;
a list of defined terms at the start of the agreement; a definition
given inside another clause, where the defining sentence is the
operative part being annotated.

**Exclusion:** a provision that merely uses a defined term without
defining it; a description of goods or services (that is `delivery`);
a statement of what a party must do (that is the clause for that
duty, not a definition).

**Example:** "In this agreement, 'Delivery Date' means the date
stated in Schedule 2 on which the Supplier must deliver the Goods.
'Goods' means the office chairs listed in Schedule 1."

**Counterexample:** "The Supplier must deliver the Goods by the
Delivery Date." [Uses the defined terms; defines nothing. This is a
`delivery` provision, not a `definitions` provision.]

### 2.2 `confidentiality` — Confidentiality

**Definition:** a provision that sets what information must be kept
secret, who must keep it secret, for how long, and what the
exceptions are.

**Inclusion:** duties not to disclose or use shared business
information; how long the duty lasts; exceptions such as information
already public, or disclosure required by law; return or destruction
of confidential material.

**Exclusion:** handling of personal data about individuals (that is
`data_protection`); ownership of intellectual property (that is
`ip`); a duty that survives after the agreement ends, when the
annotated span only says which duties continue (that is `survival` —
see §4.2 for the overlap).

**Example:** "Each party must keep the other party's pricing lists
and customer names confidential, must not share them with anyone
outside its own staff who need them for this agreement, and must
continue to do so for two years after this agreement ends. This duty
does not apply to information that is already public."

**Counterexample:** "The Supplier must delete all customer names and
email addresses within 30 days of the agreement ending, and must not
send them outside the country." [About personal data about
individuals, not business secrets. This is `data_protection`, not
`confidentiality`.]

### 2.3 `term` — Term and duration

**Definition:** a provision that says how long the agreement lasts,
when it starts, and (if it has one) when it ends on its own terms —
without either party having to end it early.

**Inclusion:** the start date; the length of the initial period; a
fixed end date; a statement that the agreement continues until a
stated event.

**Exclusion:** ending the agreement early by choice or for breach
(that is `termination`); automatic renewal (that is `renewal`); which
duties continue after the end (that is `survival`).

**Example:** "This agreement starts on 1 March 2027 and continues
for two years, ending on 28 February 2029, unless ended earlier
under clause 9."

**Counterexample:** "Either party may end this agreement by giving
60 days' written notice." [That is an early ending by choice, not
the agreement's own lifespan. This is `termination`, not `term`.]

### 2.4 `termination` — Termination

**Definition:** a provision that says how and when a party can end
the agreement early, before its term would otherwise run out, and
what happens when it does.

**Inclusion:** termination for convenience (by notice); termination
for breach, insolvency, or a stated event; notice periods for ending;
consequences of ending, such as payment for work done or return of
materials.

**Exclusion:** the agreement simply reaching its end date (that is
`term`); automatic renewal and how to stop it (that is `renewal`);
an event outside a party's control that prevents performance, where
the span only describes that event (that is `force_majeure` — see
§4.1 for the overlap when the same span also gives a right to end).

**Example:** "Either party may end this agreement at any time by
giving the other party 30 days' written notice. If the Customer
ends the agreement under this clause, it must pay for all work
completed up to the end date."

**Counterexample:** "This agreement ends on 31 December 2027."
[No early ending, no choice, no breach. This is `term`, not
`termination`.]

### 2.5 `renewal` — Renewal / auto-renewal

**Definition:** a provision that says whether the agreement renews
automatically at the end of a period, for how long, and how a party
can stop it renewing.

**Inclusion:** automatic renewal for a further period; the length of
each renewal period; the deadline and method for opting out; renewal
only if both parties agree (an agreed renewal, not automatic, still
belongs here when renewal is the provision's subject).

**Exclusion:** the length of the first period (that is `term`); ending
the agreement early (that is `termination`); a new agreement
negotiated from scratch after expiry (no renewal provision exists
to label).

**Example:** "At the end of the first year, this agreement renews
automatically for further periods of one year each, unless either
party gives at least 45 days' written notice before the renewal date
that it does not wish to renew."

**Counterexample:** "This agreement lasts for one year." [States a
length only. There is no renewal here, automatic or otherwise. This
is `term`, not `renewal`.]

### 2.6 `payment` — Payment terms

**Definition:** a provision that says what is paid, when it is paid,
how it is paid, and what happens if payment is late.

**Inclusion:** fees, prices, and rates; payment dates and invoicing;
method of payment; late-payment interest or charges; set-off or
withholding of payment; expenses and taxes on the price, where the
span's subject is payment.

**Exclusion:** a sentence that merely mentions a price inside a
clause about something else (for example, a termination clause that
says what is payable on ending — that is `termination`); the total
value of the agreement stated as background; delivery of goods or
services (that is `delivery`).

**Example:** "The Customer must pay the monthly fee of 40,000
rupees within 14 days of receiving a correct invoice. If payment is
more than 14 days late, the Supplier may charge interest of 1% per
month on the unpaid amount."

**Counterexample:** "If the agreement is ended under clause 9, the
Customer must pay for all work completed up to the end date."
[Mentions payment, but the provision's subject is ending the
agreement and its consequences. This is `termination`, not
`payment`.]

### 2.7 `delivery` — Delivery / performance

**Definition:** a provision that says what must be delivered or
performed, by when, to what standard, and how delivery or
performance is checked or accepted.

**Inclusion:** description of goods or services to be supplied;
delivery dates, places, and methods; performance standards or
service levels; inspection, testing, and acceptance; remedies for
late or defective delivery stated inside the delivery provision.

**Exclusion:** promises about quality or authority made as a
standalone warranty (that is `warranties`); the price of what is
delivered (that is `payment`); a cap on liability for failure to
deliver (that is `liability_cap`).

**Example:** "The Supplier must deliver 200 office chairs to the
Customer's warehouse in Lahore by 15 April 2027. The Customer may
inspect the chairs within 5 working days and may reject any chair
that is damaged."

**Counterexample:** "The Supplier promises that the chairs will be
free from defects in materials for one year." [A promise about
quality, not a statement of what, when, or where to deliver. This
is `warranties`, not `delivery`.]

### 2.8 `warranties` — Warranties

**Definition:** a provision in which a party promises that something
is true — about its goods, its services, or its own authority to
enter the agreement.

**Inclusion:** promises about quality, fitness, or freedom from
defects; promises that a party has the right and authority to sign;
promises that services will be performed with reasonable skill and
care; disclaimers that limit those promises, where the span's
subject is the promise itself.

**Exclusion:** what must be delivered or performed (that is
`delivery`); a cap on what can be claimed if a promise is broken
(that is `liability_cap`); an agreement to cover the other party's
loss (that is `indemnity`).

**Example:** "The Supplier promises that the software will perform
as described in Schedule 3, and that it has the right to grant the
licence in clause 11. The Supplier does not promise that the
software will work without interruption."

**Counterexample:** "If the software fails, the Supplier's total
liability is limited to the fees paid in the previous 12 months."
[Says nothing about what is promised; it caps the consequence of
failure. This is `liability_cap`, not `warranties`.]

### 2.9 `liability_cap` — Limitation of liability

**Definition:** a provision that caps the amount one party can be
asked to pay for a failure, or excludes certain kinds of loss
altogether.

**Inclusion:** a maximum amount (a sum, or a multiple of fees paid);
exclusions of indirect or consequential loss; carve-outs that say
the cap does not apply to certain things; a statement that a party
has no liability for a stated kind of loss.

**Exclusion:** a promise about quality (that is `warranties`); an
agreement to cover the other party's loss in stated situations
(that is `indemnity` — see §4.1, because the two are often in
adjacent clauses and sometimes in the same span); a statement of
what must be delivered (that is `delivery`).

**Example:** "Neither party's total liability under this agreement
will exceed the fees paid by the Customer in the 12 months before
the claim. Neither party is liable for loss of profits or indirect
losses. This cap does not apply to amounts payable for the services."

**Counterexample:** "The Supplier will cover the Customer's legal
costs if a third party claims the software infringes its rights."
[An agreement to cover a loss, not a cap on liability. This is
`indemnity`, not `liability_cap`.]

### 2.10 `indemnity` — Indemnity

**Definition:** a provision in which one party agrees to cover the
other party's loss, cost, or liability in stated situations —
typically a claim by a third party.

**Inclusion:** who covers whom, for what kinds of claim or loss; any
conditions, such as notice of the claim or control of the defence;
any cap on the indemnity itself, where the span's subject is the
promise to cover.

**Exclusion:** a cap on general liability that is not tied to
covering the other party's loss (that is `liability_cap`); a promise
about quality (that is `warranties`); a general statement that each
party bears its own costs (that is not an indemnity).

**Example:** "The Supplier will cover the Customer against any
losses, costs, and legal fees arising from a third-party claim that
the supplied software infringes that party's rights, provided the
Customer tells the Supplier promptly and lets the Supplier control
the defence."

**Counterexample:** "Each party is responsible for its own legal
costs." [No party covers the other's loss. This is not an indemnity;
if it fits no other type, it is `other` — see §6.]

### 2.11 `ip` — Intellectual property

**Definition:** a provision that says who owns work created under
the agreement, what licences are granted, and who owns pre-existing
material.

**Inclusion:** ownership of deliverables and work product; licences
to use intellectual property, and their scope and duration; ownership
of pre-existing materials and tools; restrictions on copying or
reverse-engineering, where the span's subject is intellectual
property rights.

**Exclusion:** keeping information secret (that is
`confidentiality`); handling personal data (that is
`data_protection`); a promise that work does not infringe someone
else's rights, where the span's subject is the promise (that is
`warranties`) or the promise to cover a resulting claim (that is
`indemnity`).

**Example:** "All reports and designs created by the Supplier for
the Customer under this agreement belong to the Customer once paid
for. The Supplier keeps ownership of its pre-existing templates and
grants the Customer a licence to use them for the Customer's own
business."

**Counterexample:** "The Supplier must keep the Customer's designs
confidential and must not share them with any other customer."
[About secrecy, not ownership or licensing. This is
`confidentiality`, not `ip`.]

### 2.12 `governing_law` — Governing law & jurisdiction

**Definition:** a provision that says which country's (or state's)
law applies to the agreement and which courts can hear a dispute
about it.

**Inclusion:** the chosen governing law; the courts that have
jurisdiction, exclusive or non-exclusive; a statement that a
particular place's courts are the forum.

**Exclusion:** how a dispute is handled before or instead of court
— negotiation, mediation, arbitration (that is
`dispute_resolution`); where notices must be sent (that is
`notices`); where goods must be delivered (that is `delivery`).

**Example:** "This agreement is governed by the laws of Pakistan.
The courts of Lahore have exclusive jurisdiction over any dispute
arising from this agreement."

**Counterexample:** "If a dispute arises, the parties must first try
to resolve it by negotiation for 30 days, and if that fails, by
mediation." [A process for handling disputes, not a choice of law
or court. This is `dispute_resolution`, not `governing_law`.]

### 2.13 `dispute_resolution` — Dispute resolution

**Definition:** a provision that says how a dispute is handled —
negotiation, mediation, arbitration, expert determination, or court
proceedings — including the steps, in what order, and any deadlines.

**Inclusion:** staged processes (negotiate, then mediate, then
arbitrate or litigate); arbitration rules, seat, and language;
time limits for raising a dispute; a requirement to keep performing
during a dispute.

**Exclusion:** the choice of governing law or forum alone (that is
`governing_law`); notice periods for ending the agreement (that is
`termination`); how formal communications must be sent (that is
`notices`).

**Example:** "If a dispute arises, the parties must first negotiate
in good faith for 30 days. If they cannot agree, either party may
refer the dispute to mediation. If mediation fails, the dispute will
be decided by arbitration in Lahore under the rules agreed in
Schedule 4."

**Counterexample:** "This agreement is governed by the laws of
Pakistan." [Chooses the law; says nothing about how a dispute is
handled. This is `governing_law`, not `dispute_resolution`.]

### 2.14 `assignment` — Assignment / change of control

**Definition:** a provision that says whether a party can transfer
its rights or duties under the agreement to someone else, and
whether the other party's consent is needed.

**Inclusion:** a ban on assignment; assignment only with consent;
assignment allowed to a group company or a buyer of the business;
change-of-control rights, such as a right to end the agreement if
the other party is taken over.

**Exclusion:** a ban on hiring the other party's staff (that is
`non_solicitation`); transfer of ownership of work product (that is
`ip`); ending the agreement for a reason other than a transfer or
takeover (that is `termination`).

**Example:** "Neither party may assign its rights or duties under
this agreement to any other person without the other party's written
consent, except that the Supplier may assign to a company in the
same group. If the Customer's ownership changes, the Supplier may
end this agreement by giving 30 days' notice."

**Counterexample:** "Neither party may employ any person who worked
on this agreement for the other party for 12 months after the
agreement ends." [About hiring people, not transferring rights or
duties. This is `non_solicitation`, not `assignment`.]

### 2.15 `force_majeure` — Force majeure

**Definition:** a provision that says what happens when an event
outside a party's control — such as a natural disaster, war, or a
government order — prevents that party from performing.

**Inclusion:** a list or definition of such events; a duty to tell
the other party promptly; suspension of performance while the event
lasts; a right to end the agreement if the event lasts beyond a
stated time, where the span's subject is the event itself.

**Exclusion:** ending the agreement for breach or convenience
unrelated to such an event (that is `termination`); a delivery
delay caused by the party's own planning (that is `delivery`, or
no force majeure provision at all); a general excuse for late
performance with no event outside the party's control.

**Example:** "If a flood, earthquake, war, or government order
prevents a party from performing, that party is not liable for the
delay while the event continues, provided it tells the other party
within 5 working days. If the event lasts more than 60 days, either
party may end the agreement."

**Counterexample:** "If the Supplier is late delivering, the
Customer may end the agreement." [Late delivery with no event
outside the Supplier's control. This is `termination`, not
`force_majeure`.]

### 2.16 `data_protection` — Data protection

**Definition:** a provision that says how personal data about
individuals is handled under the agreement, who is responsible for
it, and what protections apply.

**Inclusion:** what personal data is processed and for what purpose;
who decides how it is used and who processes it on instructions;
security, breach notification, and deletion duties for personal data;
cross-border transfer rules for personal data.

**Exclusion:** secrecy of business information that is not personal
data (that is `confidentiality`); ownership of intellectual property
(that is `ip`); a general duty to keep records (that is `other`
unless it fits another type).

**Example:** "The Supplier will process the Customer's staff contact
details only as instructed by the Customer, will keep them secure,
will tell the Customer within 48 hours of discovering a data breach,
and will delete them within 30 days of the agreement ending."

**Counterexample:** "The Supplier must keep the Customer's pricing
lists secret for two years." [Pricing lists are business
information, not personal data about individuals. This is
`confidentiality`, not `data_protection`.]

### 2.17 `non_solicitation` — Non-solicitation / non-compete

**Definition:** a provision that limits a party from hiring the
other party's staff, soliciting its customers, or competing with it,
for a stated time and (where stated) in a stated place.

**Inclusion:** bans on hiring or soliciting named or described
staff; bans on soliciting customers; non-compete restrictions;
the duration and scope of the restriction.

**Exclusion:** a ban on transferring the agreement itself (that is
`assignment`); a duty of secrecy (that is `confidentiality`); a
general statement that the parties are independent businesses (that
is `other` unless it fits another type).

**Example:** "For 12 months after this agreement ends, neither party
may employ any person who was a senior employee of the other party
and worked on this agreement, or directly solicit the other party's
customers for competing services."

**Counterexample:** "The Supplier must not disclose the Customer's
customer list to any third party." [About disclosure, not about
hiring or competing. This is `confidentiality`, not
`non_solicitation`.]

### 2.18 `notices` — Notices

**Definition:** a provision that says how formal communications
under the agreement must be sent to count as received — the address,
the method, and when they are treated as received.

**Inclusion:** notice addresses (postal, email); permitted methods
(post, email, hand delivery); when a notice is deemed received;
a duty to tell the other party if an address changes.

**Exclusion:** a duty to tell the other party about a specific event,
such as a force majeure event or a data breach (that belongs to
`force_majeure` or `data_protection`, not `notices` — the notice
is part of that duty); a notice period for ending the agreement
(that is `termination`); the content of a report (that is
`delivery` or `other`).

**Example:** "Any notice under this agreement must be in writing and
sent to the address stated in Schedule 1, by post or email. A notice
sent by email is treated as received on the next working day after
sending."

**Counterexample:** "The Supplier must tell the Customer within 5
working days if a flood prevents delivery." [A duty to report a
specific event, inside a force majeure provision. This is
`force_majeure`, not `notices`.]

### 2.19 `entire_agreement` — Entire agreement / amendments

**Definition:** a provision that says the written agreement is the
whole deal between the parties on its subject, that earlier
discussions do not count, and how the agreement can be changed.

**Inclusion:** a statement that the agreement is the entire
agreement; exclusion of prior representations or side agreements;
a rule that changes must be in writing and signed; a statement
about whether oral changes count.

**Exclusion:** which duties continue after the agreement ends (that
is `survival`); a definition of a term (that is `definitions`); a
statement that the agreement can be assigned (that is
`assignment`).

**Example:** "This agreement is the entire agreement between the
parties about the supply of the Goods. It replaces all earlier
discussions and agreements on that subject. It can only be changed
by a written document signed by both parties."

**Counterexample:** "The duties in clauses 2 and 7 continue after
this agreement ends." [About duties continuing, not about the
agreement being the whole deal. This is `survival`, not
`entire_agreement`.]

### 2.20 `survival` — Survival

**Definition:** a provision that says which duties continue after
the agreement ends, and for how long.

**Inclusion:** a list of clauses or duties that survive ending or
expiry; the length of time each surviving duty lasts; a statement
that ending the agreement does not affect rights already accrued.

**Exclusion:** the duty itself (for example, the confidentiality duty
in its own clause is `confidentiality`; a survival clause only lists
it as continuing); how the agreement ends (that is `termination`);
the agreement's own lifespan (that is `term`).

**Example:** "Clauses 2 (Confidentiality), 8 (Limitation of
Liability), and 10 (Intellectual Property) continue after this
agreement ends. Clause 2 continues for two years; clauses 8 and 10
continue without a time limit."

**Counterexample:** "Each party must keep the other party's pricing
lists confidential for two years after this agreement ends."
[States the duty and its duration directly. This is
`confidentiality`, not `survival` — even though the duty lasts
after the end. See §4.2.]

### 2.21 `other` — Other / unclassified

**Definition:** a provision that is a real provision of the
agreement but does not fit any of the 20 content types above.

**Inclusion:** any operative provision that fits no other label —
for example, a provision on costs of the agreement, on severability
(if part is invalid the rest stands), on waiver (not enforcing a
right once does not give it up), on counterparts, on language, on
the parties being independent businesses, or on audit and record
keeping, where none of those fits another type.

**Exclusion:** a provision that fits another type, even poorly —
`other` is not a label for "I am unsure between two types" (see
§4.4 and §6); a heading, a signature block, a recital, or a
schedule title with no operative content (those are not clauses to
annotate at all — see §3.2); a provision the annotator wishes
existed but does not (a missing provision is recorded as missing,
never labelled — see §4.3).

**Example:** "If any part of this agreement is found to be invalid,
that part will be removed and the rest of the agreement will
continue in force."

**Counterexample:** "The Supplier must deliver 200 office chairs by
15 April 2027." [Fits `delivery` clearly. Labelling it `other`
because the annotator did not read §2.7 would be wrong.]

## 3. Annotation guidelines

### 3.1 The decision steps, in order

Work through these steps for each provision, in this order, and
record the step at which the decision was made in the notes field
when the case was not straightforward.

1. **Read the whole provision, not just its first sentence.** The
   operative effect is often in the second or third sentence. A
   clause that starts with a price and ends by ending the agreement
   is a termination clause.
2. **Ask: what does this provision appear to do?** Match the answer
   to the definitions in §2, not to the words it happens to contain.
   A clause that mentions "payment" is not a payment clause unless
   payment is its subject. This is the single most common error.
3. **Check the exclusion criteria** of the best-fitting label. If
   the provision falls under an exclusion, it does not belong there,
   however similar the words look.
4. **Check the nearest rival label.** If two labels fit, apply §4.1
   (primary type plus a note naming the rival). Do not pick the
   first label that fits.
5. **If no label fits, use `other`** under §6, with a low confidence
   score and a note saying what the provision does and why no label
   fits.
6. **If the text is not a provision at all** — a heading alone, a
   signature block, a recital ("Background"), a schedule title with
   no operative content — do not annotate it as a clause. Record
   it as not-a-clause only if the schema requires an entry; otherwise
   skip it. Never label non-operative text `other` to fill a gap.

### 3.2 What counts as a clause to annotate

A clause is a provision with operative content: it creates, limits,
or describes a duty, a right, a definition, or a rule for how the
agreement works. Numbered clauses, lettered sub-clauses, and
un-numbered paragraphs with operative content all count.

Do not annotate: document titles; signature blocks; dates and
party names in the header (they are document metadata, not clauses);
recitals that only state background ("The Customer wishes to buy
chairs...") with no operative content; a schedule title with no
operative text under it; a table of contents.

A recital that does contain an operative statement (for example, a
recital that states a licence is granted) is annotated on its
operative content, with a note that it sits in the recitals.

### 3.3 Marking boundaries

A clause boundary is a structural fact, not a fixed word window
(v0.1 §2.4; AGENTS.md rule 10). Follow the document's own structure.

- **Start** at the clause's heading (if any) or its number, and
  include the heading in the annotated span. The heading is part of
  the clause for boundary purposes, even though it is never the
  basis for the label (§3.4).
- **End** immediately before the next clause's heading or number,
  or at the end of the document or schedule section.
- **Sub-clauses** (for example 1.1, 1.1(a)) are annotated as
  separate clauses with a parent link (§3.5), unless the sub-clause
  has no operative content on its own and only makes sense as part
  of the parent — in that case annotate the parent as one clause
  and note the sub-structure in the notes field.
- **List items** inside a clause (bullets, (a), (b), (c)) are part
  of that clause, not separate clauses, unless a list item is
  itself a headed or numbered sub-clause with its own operative
  subject.
- **Tables** are segmented as their containing clause's content in
  v0.2, following v0.1 §2.4, unless the M2 evaluation justifies
  table-aware segmentation. A table that stands alone as a schedule
  (for example, a price list with no surrounding operative text) is
  not a clause.
- **Cross-references** ("subject to clause 8", "as defined in
  clause 1") do not change the boundary. They are recorded as a
  note, not as a reason to merge or split.
- **Uncertain boundaries** are stored with a low confidence score
  and shown as uncertain — never silently merged or split (v0.1
  §2.4). If the boundary is genuinely unclear, say so in the notes
  field and give the confidence score that reflects it.

### 3.4 Headings vs body text

The heading is a hint. The body is the evidence. When they disagree,
the body decides.

- A heading that matches the body confirms the label; it does not
  prove it. Still read the body.
- A heading that does not match the body is ignored for labelling.
  Record the mismatch in the notes field (for example, "Heading
  says 'Payment'; body ends the agreement — labelled
  `termination`").
- A clause with no heading is labelled on its body alone. Do not
  invent a heading.
- A heading with no body under it (a heading followed immediately
  by the next heading) is not a clause. Do not annotate it.
- Headings are included in the annotated span (§3.3), and the
  heading text is recorded in the `heading` field exactly as written
  — or left empty (NULL) when there is none. Never invent heading
  text.

### 3.5 Hierarchy (parent / subclause)

Preserve the document's own numbering and hierarchy (1, 1.1,
1.1(a)) where detected; never re-number (v0.1 §2.4).

- Every annotation records its `parent_clause_id` when it is a
  sub-clause, and leaves it empty (NULL) when it is a top-level
  clause.
- A sub-clause is labelled on its own operative content, not
  inherited from its parent. A sub-clause under a `payment` heading
  that in fact caps liability is a `liability_cap` clause with a
  parent link to the payment clause.
- A sub-clause that only elaborates the parent (for example, a
  sub-clause that lists what counts as a force majeure event, inside
  a force majeure clause) keeps the parent's label, unless its
  operative subject is genuinely different.
- The parent's span covers its sub-clauses for boundary purposes,
  but the parent and each sub-clause are separate annotations with
  their own offsets and confidence scores. Overlapping spans
  between a parent and its sub-clauses are expected and are not an
  error; overlapping spans between two clauses at the same level
  are an error (see §4.1).

### 3.6 Clauses that span pages (PDF)

For PDF documents, page numbers are part of the annotation.

- Record `start_page` and `end_page` for every annotation. A clause
  that starts on page 3 and ends on page 4 records both pages.
- Character offsets (`start_char`, `end_char`) are measured on the
  extracted text in document order, across the page break. The page
  break itself is not content and is not included in the span.
- A clause that is split by a page break is one clause, not two.
  Never split a clause at a page boundary.
- A header, footer, or page number printed on the page is not part
  of the clause. Exclude it from the span.
- If extraction has merged or dropped text at the page break (a
  known extraction-fidelity risk, L4 risk R-03), record the
  uncertainty in the notes field and lower the confidence score.
  Do not guess the missing words.

### 3.7 Clauses that flow without pages (DOCX)

For DOCX documents, there is no paginated original in M1 — the
viewer is text-only (decision D-13). Page numbers therefore do not
exist for DOCX annotations.

- Leave `start_page` and `end_page` empty (NULL) for DOCX clauses.
  Never invent page numbers for a DOCX.
- Character offsets (`start_char`, `end_char`) are measured on the
  extracted text in document order, as for PDF.
- A clause that flows across what would be a page break in a printed
  copy is one clause. The absence of pages changes nothing about
  the boundary.
- Headings in DOCX are identified by paragraph style or by the
  document's own numbering, not by font size alone. A bold paragraph
  with no number and no operative content under it is not a clause
  heading.
- Footnotes, where the extractor exposes them, are not part of the
  clause they are attached to unless the footnote text itself is
  operative. Record a footnote's use in the notes field.

## 4. Rules for overlapping, nested, missing, and ambiguous clauses

### 4.1 Overlapping clauses — one span, two candidate types

One span of text can appear to fit two types. This is normal, and
it is the most common source of annotator disagreement. The rule
in v0.2 is:

- **Assign exactly one primary type.** Never double-label in v0.2.
  A single annotation has one `clause_type`.
- **Record the rival** in the `secondary_candidate` field, with a
  note explaining why the primary was chosen over the rival.
- **Choose the primary by operative effect**, not by word count.
  Ask: if this provision were removed, what would the agreement
  lose? The answer that names the provision's main job is the
  primary type.
- **If the two candidates are genuinely tied** after applying the
  operative-effect test, choose the more specific label over the
  more general one, record the tie in the notes field, and set the
  confidence score to reflect it (see §5.3 — a tie is never a
  high-confidence annotation).
- **No double-labelling exception is used in v0.2.** The task brief
  for this document allowed a justified exception; none is justified
  here, because a second label would break the one-label-per-span
  assumption the M2 evaluation will rely on, and the
  `secondary_candidate` field already preserves the information a
  second label would carry. If a future evaluation shows that a
  real, repeated class of provisions genuinely needs two labels,
  that change needs a dated taxonomy change and qualified review —
  not a quiet exception in one annotation.

Worked overlaps (all examples invented):

- A span that caps an indemnity ("the Supplier's liability under
  the indemnity in clause 10 is limited to 100,000 rupees") is
  `indemnity` when the span's job is to set the indemnity's terms,
  and `liability_cap` when its job is to cap liability generally
  with the indemnity mentioned only as an example. Record the
  rival either way.
- A span that gives a right to end the agreement if a force majeure
  event lasts more than 60 days is `force_majeure` when the span's
  subject is the event and its consequences, and `termination` only
  when the span is a standalone ending right that happens to mention
  the event as a trigger. In the v0.2 example in §2.15, the span is
  `force_majeure` with `termination` as secondary candidate.
- A span that lists which duties continue after the end, where one
  of those duties is confidentiality, is `survival` (see §4.2).

### 4.2 Nested clauses

Nested clauses are expected, not a problem. Apply §3.5.

- A sub-clause is annotated separately, with its own type, offsets,
  and confidence, and a `parent_clause_id` pointing at its parent.
- A sub-clause that states the duty itself (for example, a
  confidentiality duty written as sub-clause 2.1 inside a clause
  headed "Confidentiality and Survival") is labelled on what it
  does — `confidentiality` — not on the parent heading.
- A sub-clause that only says a duty continues (for example,
  "Clause 2 continues for two years after this agreement ends")
  is `survival`, even when it sits inside a confidentiality clause.
  The test is the same as §4.1: what does this span appear to do?
  Listing continuation is survival; stating the duty is the duty's
  own type.
- Never flatten a hierarchy to make annotation easier. If the
  document nests, the annotations nest.

### 4.3 Missing provisions — record as missing, never invent

A provision the taxonomy expects but the document lacks is recorded
as missing. It is never invented, and no span is labelled to fill
the gap.

- A "missing" record is a separate entry, not a clause annotation.
  It names the expected type (for example, `liability_cap`), the
  reason it was expected, and the playbook or checklist it was
  expected against.
- **A missing provision is only judged against an explicitly chosen
  and reviewed playbook** (RULES.md §9.6; v0.1 §3.4). "The taxonomy
  lists this type" is not, by itself, a reason to expect it in a
  given document. An NDA with no delivery clause is not missing a
  delivery clause — delivery is not expected in an NDA.
- Never write the missing text, never guess what it would have said,
  and never assign it a confidence score as if it had been observed.
  A missing record has no offsets and no text content.
- If no reviewed playbook has been chosen for the document, do not
  record missing provisions at all. Record the absence of a
  playbook in the notes instead.

### 4.4 Ambiguous clauses and boundaries

When a clause or its boundary is genuinely ambiguous:

- **Annotate it once, as a single clause, with `other` only if no
  type fits** — and with a low confidence score and a note saying
  what is ambiguous. Do not split an ambiguous span into two
  invented clauses in the hope that each half will fit a label.
  An invented split is worse than an honest `other`: it creates two
  false annotations instead of one honest uncertain one.
- **If two types fit and the tie cannot be broken**, apply §4.1:
  one primary type, the rival in `secondary_candidate`, low
  confidence, and a note. Do not use `other` merely because the
  choice between two fitting types was hard — `other` means no
  type fits, not "I could not choose" (see §6).
- **If the boundary is ambiguous** (it is unclear where one clause
  ends and the next begins), annotate the best-supported boundary,
  set a low confidence score, and describe the alternative boundary
  in the notes field. Never annotate both candidate boundaries as
  separate clauses.
- **If the text itself is unclear** (for example, extraction has
  garbled the words), annotate on the best reading, lower the
  confidence score, and note the garbling. Do not correct the text
  in the annotation.

## 5. Versioned taxonomy and annotation schema

> **Standing warning:** the schema below records annotations made
> under a **provisional** taxonomy. D-10 is still OPEN. No
> annotation recorded under this schema is legally validated.

### 5.1 Versioning

- `taxonomy_version`: `0.2` for every annotation made under this
  document. The version is part of the annotation, not a property
  of the document alone.
- `schema_version`: `0.2` for the field list in §5.2. If the field
  list changes, the schema version changes with it, and the change
  is recorded with a date and a reason.
- Annotations made under v0.1 remain v0.1 annotations. They are not
  silently re-labelled as v0.2. If a v0.1 annotation is revisited
  under v0.2, the revisit creates a new annotation record (or a
  dated revision entry) that states it was made under v0.2 and why
  it differs, if it does.
- The change log in §1.1 is the version record for v0.2. Future
  versions must carry their own dated change log in the same form,
  and any change to a legal meaning needs qualified review first
  (v0.1 §1).

### 5.2 Annotation schema — fields per annotation

Every annotation records the following fields. Fields marked
"required" must be filled in for the annotation to be complete.
"NULL allowed" means the field is left empty when the information
does not exist — never invented.

| Field | Required? | Meaning |
|---|---|---|
| `annotation_id` | Required | Stable identifier for this annotation (UUID). One annotation, one id. |
| `document_id` | Required | The document the clause comes from. |
| `document_version` | Required | The immutable document version the annotation applies to (evidence must tie to the exact version — RULES.md §9.2). |
| `clause_id` | Required | Stable identifier for the clause within the document. |
| `clause_number` | NULL allowed | The document's own clause number (for example, "9.2"). NULL when the document gives none. Never re-numbered. |
| `heading` | NULL allowed | The heading text exactly as written. NULL when there is none. Never invented. |
| `clause_type` | Required | One label from §2 (21 labels). Exactly one primary type; never two. |
| `secondary_candidate` | NULL allowed | The rival label, when §4.1 applies. NULL when no rival was seriously considered. |
| `text_content` | Required | The exact annotated text (the span), as extracted. |
| `start_char` / `end_char` | Required | Character offsets of the span in the extracted text, in document order. |
| `start_page` / `end_page` | NULL allowed | Page numbers (PDF only). NULL for DOCX, and NULL when the page cannot be determined. Never invented. |
| `ordinal` | Required | The clause's position in document order (1st, 2nd, 3rd clause, and so on). |
| `parent_clause_id` | NULL allowed | The `clause_id` of the parent clause, for a sub-clause. NULL for a top-level clause. |
| `classification_confidence` | Required | An uncertainty score from 0 to 1 (see §5.3). Never a probability unless calibrated (RULES.md §7). |
| `taxonomy_version` | Required | `0.2` for annotations under this document. |
| `schema_version` | Required | `0.2` for the field list in this table. |
| `classifier_version` | NULL allowed | The model/rule version, when the annotation was produced by a classifier. NULL for a purely human annotation; the annotator field then carries the provenance. |
| `annotator` | Required | Who made the annotation: a named human annotator, or the classifier identifier. Never anonymous. |
| `annotator_type` | Required | `human` or `machine`. A machine annotation that a human reviewed records both: the machine as annotator and the reviewer in `notes` (or a separate review record). |
| `review_status` | Required | `unreviewed`, `reviewed`, or `disputed`. A human annotator's own work starts as `unreviewed` until a second person reviews it; a disputed annotation records the dispute in `notes`. |
| `notes` | NULL allowed | Free text: why this type was chosen, the rival considered, boundary uncertainty, heading/body mismatch, garbled text, or anything else a later reader needs. Empty only when the annotation was straightforward. |

A missing-provision record (§4.3) is a different record, not an
annotation: it has no `text_content`, no offsets, and no confidence
score. It records the expected type, the playbook it was expected
against, and the reason.

### 5.3 Confidence — what the number means, and the thresholds

`classification_confidence` is an **uncertainty score**, not a
probability (RULES.md §7). A score of 0.85 does not mean "85%
likely to be correct" unless the score has been calibrated and the
calibration is documented. Until calibration exists, treat the
score as a graded statement of how sure the annotator was, on the
bands below.

| Band | Score | Meaning | What to do |
|---|---|---|---|
| High | 0.80 – 1.00 | The type is clear from the operative text; no serious rival. | Record normally. |
| Medium | 0.50 – 0.79 | The type fits, but a rival was considered, or the boundary or wording left some doubt. | Record the rival in `secondary_candidate` and the reason in `notes`. |
| Low | Below 0.50 | The annotator is not confident. The provision may fit no type well, or two types may be tied, or the boundary may be unclear. | Record the reason in `notes`. If no type fits, this is where `other` belongs (see §6). A low-confidence annotation is a flag for review, not a failure. |

Rules for the score:

- The score reflects confidence in the **type label**, not in the
  boundary. Boundary uncertainty is recorded in `notes` and, where
  it is the main doubt, also lowers the score.
- A tie between two types (§4.1) is never scored above 0.79.
- An `other` annotation is never scored above 0.79 in v0.2, because
  `other` means no type was a good fit — that is itself a form of
  uncertainty. (If a provision is plainly a severability clause and
  `other` is plainly the right home for it, the score may sit at
  the top of the low/medium range — but the reason must be in the
  notes.)
- A score is never assigned by a model alone without the evidence
  that justifies it, and a score is never presented to a user as a
  probability.

## 6. The `other`-vs-`unclassified` decision — recorded explicitly

**Decision (recorded 2026-11-18, v0.2): KEEP `other`. Do NOT add
`unclassified`.**

There is one catch-all label, `other`, and it stays the only one.
No second catch-all (`unclassified`, `unknown`, or any similar
label) is added in v0.2.

**What `other` means:** a real provision that fits no type in §2.
It is a positive statement — "I read this provision, and it belongs
to none of the 20 content types" — not a shrug. A severability
provision is `other` because severability is a real provision with
no home in the taxonomy, not because the annotator gave up.

**What `other` does not mean:** it does not mean "I could not
choose between two types" (that is §4.1: one primary type plus a
`secondary_candidate`), and it does not mean "the text is unclear"
(that is a low confidence score plus a note under §4.4). Using
`other` for either of those hides information the evaluation needs.

**How uncertainty is expressed instead of a second catch-all:**
through the low `classification_confidence` score plus the
thresholds in §5.3, and through the `notes` field. An `other`
annotation always carries a confidence score below 0.80 and a note
saying what the provision does and why no type fits. A reviewer can
then tell, from the data alone, whether `other` is being used for
genuinely out-of-taxonomy provisions (notes describe a coherent
provision type the taxonomy lacks) or for annotator uncertainty
(notes describe doubt between two types, or unclear text). A second
catch-all would blur exactly that distinction: two buckets for
"does not fit" would let the same provision land in either bucket
depending on the annotator's mood, and the evaluation could not tell
them apart.

**When this decision should be revisited:** if the M2 evaluation
shows `other` being used often (a high `other` rate means the
taxonomy is incomplete, not that the classifier is wrong — v0.1
§2.1), the response is to examine what the `other` provisions have
in common and consider adding a real type with a definition,
inclusion and exclusion criteria — not to add a second catch-all.
If a future evaluation shows a repeated, well-defined gap, a new
type is added with a dated change log and qualified review. If the
evaluation instead shows `other` being used for uncertainty, the
response is annotator guidance and calibration, not a new label.

**No genuine reason to differ was found.** The brief for this
document invited a different answer if a genuine reason existed.
None did: a second catch-all adds a distinction without a
difference, and the confidence-plus-notes mechanism already
expresses uncertainty in a way that can be measured. This decision
is recorded here so a future reader can see it was considered and
rejected deliberately, not overlooked.

## 7. Review path — what must happen before this taxonomy is used on real contracts

> **Standing warning:** this taxonomy **remains PROVISIONAL until
> reviewed by an appropriately qualified legal/domain expert**.
> D-10 is still OPEN. The founder has not named a reviewer.

The review path from v0.1 §6 still applies, unchanged by v0.2:

1. This document is a planning and annotation artefact. It is not
   approved for use on real contracts.
2. Before M2 uses the taxonomy, a qualified legal reviewer checks
   the definitions and the label set against real (properly
   licensed) or synthetic agreements and records the review.
3. Before M3 uses any risk rubric built on these labels, the same
   reviewer checks the risk categories, the severity meanings, and
   the evidence rules.
4. The founder decides who that reviewer is (PRD OQ-05, OQ-12;
   `docs/m1/09-decisions-risks.md` D-10). Until then, the taxonomy
   stays a draft, and M2 planning must not treat it as settled.
5. Pakistan-focused categories are not drafted here at all. They
   need validated primary sources first (PRD §11).

What the reviewer is asked to check, concretely: whether each
definition in §2 matches how the provision is ordinarily understood;
whether any two labels overlap so much that annotators cannot
reliably tell them apart (the hard cases in §8 are the first place
to look); whether any common provision type in the three corpus
contract types (NDA, service agreement, supply agreement) has no
home in the taxonomy; and whether the annotation guidelines in §3
and §4 are workable on real text. The reviewer's findings, and the
founder's decision on D-10, are recorded with dates. The taxonomy
version changes when the review changes it — not before.

Until that review, the only permitted uses of this taxonomy are
annotation of synthetic documents and evaluation of M2 segmentation
and classification against those annotations. Any use on a real
contract, or any presentation of a label as a legal conclusion, is
out of scope.

## 8. Open questions — where the lines were hard to draw

These are genuine difficulties, not papered over. Each is a
question for the qualified reviewer (when named under D-10) and for
the M2 evaluation to measure, not a decision taken silently here.

1. **`warranties` vs `indemnity` vs `liability_cap`.** The three
   sit together in most agreements and are often in adjacent
   clauses. A promise ("the software will work"), a promise to
   cover a loss ("we will cover your costs if it does not"), and a
   cap ("our liability is limited to the fees paid") are distinct
   in principle, but real drafting blends them — especially a clause
   that both promises and caps in one span. The operative-effect
   test (§4.1) is the tie-breaker, but annotator agreement on
   blended spans is expected to be low, and the evaluation should
   measure it per pair.
2. **`confidentiality` vs `data_protection`.** Business secrets and
   personal data overlap in practice: a customer list is both a
   business asset and personal data about individuals. v0.2 draws
   the line on the subject (business information vs personal data
   about individuals), but a single span can be about both, and the
   primary-type choice will be a judgement call. The evaluation
   should measure this pair specifically.
3. **`termination` vs `force_majeure` when the span gives an ending
   right.** A force majeure clause that ends with "either party may
   end the agreement if the event lasts more than 60 days" contains
   a termination right. v0.2 labels the span `force_majeure` with
   `termination` as secondary candidate when the event is the
   subject — but a reasonable annotator could label it the other
   way, and the boundary between "the event's consequences" and
   "a standalone ending right" is thin.
4. **`survival` vs the duty itself.** A clause that states a
   confidentiality duty lasting two years after the end is
   `confidentiality` (§2.20 counterexample); a clause that lists
   duties as continuing is `survival`. Real drafting often does
   both in one span ("Clause 2 continues for two years, during
   which each party must keep pricing secret"). v0.2 says: label on
   the span's main job, record the rival. The reviewer should
   confirm this is the right rule, or state a better one.
5. **`definitions` inside operative clauses.** Definitions are often
   given inline ("'Delivery Date' means...") inside a delivery or
   payment clause, rather than in a definitions section. v0.2 says
   the defining sentence is annotated as `definitions` only where
   it is the operative part being annotated — but whether to split
   an inline definition out of its host clause, or annotate the
   host clause as one span, is not settled. The M2 evaluation
   should test both readings on synthetic examples before a rule
   is fixed.
6. **`entire_agreement` — one label or two?** The label covers both
   "this is the whole deal" and "changes must be in writing".
   Those are two different jobs, and a document may have them in
   separate clauses. v0.2 keeps them under one label, following
   v0.1, because splitting them now would be guessing. The reviewer
   should say whether they belong together.
7. **`payment` vs `delivery` when price is tied to milestones.**
   A milestone provision ("40,000 rupees on delivery of the first
   100 chairs") is about both payment and delivery. v0.2 says:
   label on the span's main job. In practice the main job is often
   genuinely ambiguous, and the secondary-candidate field will
   carry the weight here.
8. **`non_solicitation` scope.** The label covers non-solicitation
   and non-compete, but the two restrict different things (hiring
   people and customers vs competing at all), and enforceability
   questions around non-competes are jurisdiction-sensitive. v0.2
   does not attempt to separate them and does not address
   enforceability at all — that is a legal question for the
   reviewer, not an annotation question. Whether the label should
   be split is an open question for review.
9. **Confidence calibration.** The bands in §5.3 are uncalibrated
   by design (RULES.md §7). Nobody yet knows whether annotators
   using these bands agree with each other, or whether a score of
   0.7 from one annotator means the same as 0.7 from another. The
   M2 evaluation must measure inter-annotator agreement and, if
   the bands do not hold up, revise them with a dated change log.
   Until then, no confidence score in this system is a probability.
10. **The `other` rate threshold.** v0.1 says a high `other` rate
    means the taxonomy is incomplete. v0.2 does not set a number
    for "high" — no measured baseline exists yet. Setting a
    threshold now would be inventing a metric (RULES.md §9.9). The
    threshold should be set after the first annotated synthetic
    dataset is measured, and recorded then.

## Sources

- `docs/m1/06-taxonomy-risk-rubric.md` — v0.1 taxonomy (20 content
  types plus `other`), segmentation rules (§2.4), review path (§6).
- `docs/m1/09-decisions-risks.md` — D-10 (reviewer decision, OPEN).
- `docs/RULES.md` — §7 (confidence is an uncertainty score, never
  a probability unless calibrated), §9 (provisional labels; missing
  provisions only against a chosen reviewed playbook; no invented
  metrics), §11 (status labels: Selected / Proposed / TBD /
  Verified).
- `docs/AGENTS.md` — rule 11 (cautious language: "potential issue",
  "review priority", "appears to" — never assert illegality,
  invalidity, enforceability, compliance); rule 10 (boundaries are
  structural facts, not fixed word windows).
- `docs/PRD.md` — OQ-05, OQ-12 (reviewer), §11 (Pakistan-focused
  analysis needs validated primary sources and qualified review).
