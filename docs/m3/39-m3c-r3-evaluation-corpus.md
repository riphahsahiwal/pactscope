# M3-C-R3 evaluation corpus — `m3c-r3-eval-1` (freeze record)

- **Dataset:** `m3c-r3-eval-1` — fresh, independent evaluation corpus for the
  M3-C-R3 milestone (third revision cycle of the M3-C confidentiality /
  indemnity defect). All documents are synthetic; no real contracts, names,
  or documents appear anywhere in the corpus, generator, or gate test.
- **Freeze timestamp:** 2026-11-22 21:11 PKT (16:11 UTC).
- **Code head:** branch `work/m3c-r3-b`, on top of `work/m3c-r3` at
  `8352bec` ("M3-C-R2 coordinator: extend segmentation-quality diagnostic
  version gates to m2c-rules-5"). The freeze commit SHA is recorded in the
  M3-C-R3 completion report; the content hashes in §10 identify the frozen
  bytes independently of any commit.
- **Status:** DEV = development material (workstream C develops against the
  DEV-only extract, §13). TEST = untouched final evaluation material —
  evaluated ONCE by workstream E after the implementation freeze, under the
  frozen-gate skill. The corpus is spent after that single judged run and
  must never be reused for tuning, exactly as `m3c-r2-eval-1` is spent now.
- **Generator:** `scripts/generate-m3c-r3-eval-dataset.py` (version 1.0).
- **Gate test:** `backend/tests/evaluation/test_m3c_r3_eval.py` (14 tests).
- **Versions frozen for the judged run:** classifier `m2c-rules-7`
  (created by workstream C2; the installed/active version at authoring time
  is `m2c-rules-5`, which is the gate test's default), rules `m3b-rules-3`,
  schema 0.2, taxonomy 0.2, rubric 0.1. Evaluation namespace
  `5b3b0000-0000-4000-8000-0000000000f7` (R2 was `...f6`).

> **Amendment 2026-11-23 (F-19 Workstream C) — judged rule version was
> `m3b-rules-4`, not v3:** the line above names rules `m3b-rules-3`
> because that was the version in force when this corpus was authored.
> Before the first judged run, the gate file's judged rule version was
> amended v3 → v4 with a dated amendment note
> (`backend/tests/evaluation/test_m3c_r3_eval.py`, lines 253–269), and
> the judged results JSON records `rule_version: m3b-rules-4`. The
> manifest pin (`rule_set_version == "m3b-rules-3"`, the authored-against
> version) was deliberately NOT amended. Keep the three versions
> distinct: **historical manifest pin v3** (authored-against) vs
> **judged gate version v4** (the run that passed 12/12) vs **active
> runtime version v4** (current `RULE_SET_VERSION` on `main`). The
> judged result must not be retroactively represented as a v3 run.
> The corpus is SPENT — the gate must not be re-run. See §12 and the
> R3 completion report §3 / §3.1.
- **Amendment 2026-11-22 (workstream C2):** per the coordinator's
  decision of 2026-11-22 ~21:45 PKT, the judged classifier version is
  `m2c-rules-7` (M7 paraphrase-duty credit, workstream C2), not
  `m2c-rules-6` (M1 only, preserved unchanged). The founder's R3 order
  named v6 when R3 was understood as a single mechanism; the DEV-proven
  coverage gap required a second mechanism in the same round, and
  silently amending v6 would make one version string mean two different
  behaviours. Thresholds (§1), labels, and corpus are untouched by this
  amendment, and the gate has not run.

## §1 Frozen thresholds — the 12 judged bars

Written down BEFORE any run; unchanged by any result. Bars 1–5 and 11–12
are asserted by `_collect_gate_bars` + `_assert_gate_bars` in the gate
test (collect-then-assert: every bar is computed and printed before the
single assert runs — the R2 BAR-7 LESSON; no bar can abort the run before
a later bar is computed and reported). Bar 7 is collected by
`_collect_zero_recall_bar` in the same pass. Bar 6 lives in the
segmentation test; bars 8–10 in the scenario tests.

| # | Bar | Threshold |
|---|-----|-----------|
| 1 | Overall precision | ≥ 0.80 |
| 2 | Overall recall | ≥ 0.60 |
| 3 | Overall FDP | ≤ 0.20 |
| 4 | Per-category FDP, every adequately supported category (≥ 10 gold positives) | ≤ 0.30 |
| 5 | Evidence-verification rejection rate | ≤ 0.05 |
| 6 | Targeted unnumbered-PDF exact-boundary F1 (saas-01, franchise-01, nda-02, franchise-02) | ≥ 0.90 |
| 7 | No supported TEST contract has zero end-to-end recall (every TEST contract carries ≥ 5 gold annotations) | zero such contracts |
| 8 | Incorrectly verified source references | 0 |
| 9 | Cross-tenant leakage | 0 |
| 10 | Stale findings displayed as current | 0 |
| 11 | `confidentiality_survival` recall | ≥ 0.80 |
| 12 | `indemnity_scope` recall | ≥ 0.90 |

`confidentiality_survival` recall 0.90 remains the improvement target —
reported against in the gate run, NOT asserted as a bar.

R3 extras (reported in the gate run, not asserted as separate bars unless
they map to the above): no systematic indemnity/confidentiality confusion;
no reintroduction of the old broad-fallback losses; no unjustified
confidentiality false positives; historical versions reproducible; the
three safety invariants (bars 8–10) zero.

## §2 Voice — Nigeria (eleventh voice)

Prior voices used: England & Wales, Pakistan, Australia/NSW,
Canada/Ontario, Singapore, New Zealand, Australia again, Ireland, South
Africa, Kenya. R3 uses a new Nigerian drafting voice: NGN currency (USD
as second currency), 2034 dates (term 1 April 2034 – 31 March 2035),
forums Lagos (first-dispute forum) / Abuja / Port Harcourt / Ibadan /
Kano, Nigerian Ltd companies, Nigerian place and party names. The
generator's anti-copy guard (`FORBIDDEN_TOKENS`) covers all earlier-voice
tokens (including the Kenyan set: KES, Kenya, Nairobi, Mombasa, Kisumu,
Nakuru, Eldoret, Mara Foods, Aberdare, Rift Valley, Mount Kenya, Tana
River, Turkana, Ngong Hills, Lamu, Kisii, Nyeri, Kericho, Naivasha,
Kilifi, Machakos, Narok, Meru, Thika, Kitale, Embu, Kakamega, Garissa,
Malindi, Voi Pharma, Isiolo, "2033") plus R2 confidentiality sentences
("shade of the sample cartons", "shall run for the term of this
Agreement", "hold the Confidential Material in confidence", "keep the
Confidential Material confidential", "treat the Confidential Material as
confidential", "from unauthorised disclosure", "restrict disclosure of",
"prohibit any unauthorised use or disclosure"). All clause text is
genuinely new synthetic drafting; nothing is copied from R2 or any
earlier corpus.

## §3 Scale and per-category support

12 contracts (6 DEV / 6 TEST, one DEV + one TEST per type: NDA, service,
supply, SaaS, franchise, distribution). **575 clauses (DEV 289 / TEST
286), 403 risk annotations (DEV 202 / TEST 201), 332 hard negatives
(DEV 167 / TEST 165).** Every active risk category meets the founder §5
support target on TEST (≥ 10 positives AND ≥ 10 hard negatives); DEV
meets ≥ 5 + 5 everywhere.

| Category | DEV pos / HN | TEST pos / HN |
|---|---:|---:|
| liability_cap | 29 / 12 | 29 / 12 |
| indemnity_scope | 24 / 18 | 24 / 18 |
| termination_rights | 18 / 12 | 18 / 12 |
| auto_renewal | 12 / 12 | 12 / 12 |
| payment_terms | 22 / 13 | 22 / 12 |
| confidentiality_survival | 18 / 54 | 18 / 54 |
| ip_ownership | 24 / 12 | 24 / 12 |
| governing_law | 13 / 11 | 12 / 10 |
| limitation_period | 24 / 12 | 24 / 12 |
| change_of_control | 18 / 11 | 18 / 11 |

Tightest TEST cell is `governing_law` (12 / 10), as in R2. No gold
annotation exists for any dormant category, anywhere (asserted by the
integrity test).

## §4 Clause shapes (counted separately from risk annotations)

Confidentiality duty shapes — 11 distinct shapes per split, 24 clauses
per split. Ten are token-less (no "confidential"/"confidence" token in
the clause BODY — the section heading "Confidentiality" /
"CONFIDENTIALITY" still precedes conf1's expected text; the body-only
check is the correct test) and one is token-bearing:

| Shape | DEV | TEST |
|---|---:|---:|
| keep-to-itself | 2 | 2 |
| hand-over-to-no-outsider | 2 | 2 |
| safeguard-against-being-seen | 2 | 2 |
| keep-secret | 2 | 2 |
| use-only-and-copy-nothing | 2 | 2 |
| circulate-nothing-beyond-staff | 2 | 2 |
| protect-from-being-seen | 2 | 2 |
| give-back-and-keep-no-copies | 2 | 2 |
| private-business | 2 | 2 |
| not-publish | 2 | 2 |
| regard-as-confidential (token-bearing) | 4 | 4 |

Three variants rotate by position % 3 (V0: nda-01, saas-01, nda-02,
saas-02; V1: service-01, franchise-01, service-02, franchise-02; V2:
supply-01, distribution-01, supply-02, distribution-02); each variant
appears 2 DEV + 2 TEST. Each shape appears in 2 contracts per split.
Body-only token check at generation: ZERO violations; 20 token-less
confidentiality clauses per split.

Misleading non-confidential prohibitions as `confidentiality_survival`
hard negatives — 8 shapes per split, 54 per split:

| Shape | DEV | TEST |
|---|---:|---:|
| clean-confidentiality-duty (conf3 + mis_conf) | 12 | 12 |
| data-processing-obligation | 6 | 6 |
| definitions-exceptions | 6 | 6 |
| ip-permission | 6 | 6 |
| liability-cap-provision | 6 | 6 |
| assignment-restriction | 6 | 6 |
| force-majeure-no-liability | 6 | 6 |
| term-clause | 6 | 6 |

The survival clause is deliberately NOT a CS hard negative: it collides
with the CS-01 annotation's evidence clause set ([conf2, surv]) and the
integrity test rejects same-category collisions. The manifest's
`clause_shapes` table is recomputed from the clauses / hard negatives by
the integrity test, never trusted as written.

## §5 Layouts

| Contract | Kind | Numbering | Typesetting |
|---|---|---|---|
| nda-01 (DEV) | pdf | numbered | generous |
| service-01 (DEV) | docx | numbered | generous |
| supply-01 (DEV) | pdf | numbered | tight |
| saas-01 (DEV) | pdf | unnumbered | generous |
| franchise-01 (DEV) | pdf | unnumbered | bold-small |
| distribution-01 (DEV) | docx | numbered | generous |
| nda-02 (TEST) | pdf | unnumbered | generous |
| service-02 (TEST) | docx | numbered | generous |
| supply-02 (TEST) | pdf | numbered | tight |
| saas-02 (TEST) | docx | numbered | generous |
| franchise-02 (TEST) | pdf | unnumbered | generous |
| distribution-02 (TEST) | pdf | numbered | tight |

Targeted unnumbered-PDF family (bar 6): saas-01, franchise-01, nda-02,
franchise-02. Every PDF contract carries real layout signals (paragraph
gap strictly larger than line pitch; heading larger than body or bold).
Other layout facts: distribution-02 (TEST) has no governing law (see
§9); distribution-01 (DEV) carries the natural A-02 "in due course"
payment clause; saas-01 (DEV) + saas-02 (TEST) carry the ambiguous
good-faith `other` clause. High-cap franchise contracts (cap > fee, no
LC-04): franchise-01 (fee NGN 11,600,000 / cap 20,900,000), franchise-02
(13,100,000 / 21,600,000). Delivery amounts NGN 250,000; mis_ind cap
NGN 750,000.

## §6 Hard-case inventory (R2's hard cases, all included)

- Indemnification for confidentiality breaches (indemnity clauses whose
  trigger is a confidentiality breach).
- Hold-harmless involving confidential information.
- Losses from disclosure (indemnity for losses arising from disclosure
  of confidential material).
- Liability caps affecting indemnification (cap clauses that expressly
  cap indemnity exposure; mis_ind cap NGN 750,000).
- Confidentiality clauses mentioning damages.
- "Confidential Material" defined terms.
- Multiple obligations per clause (clauses carrying more than one
  operative duty).
- Definitions/exceptions with no operative duty (as CS hard negatives).
- Misleading headings (section headings that misdescribe the clause
  beneath them).
- The R2 missed-clause shape is NOT copied: all ten token-less duty
  shapes in §4 are new verbs/objects/structures.

## §7 Freeze discipline — what R3 does differently from R2

R2's freeze-process deviation (disclosed in the R2 completion report §6):
the R2 author aggregated TEST unnumbered contracts' exact-boundary
segmentation as a structural sanity check, and the R2 generator recorded
segmenter `segmented_label` per clause INCLUDING TEST. R3 does neither:

- (a) No TEST segmentation check of any kind was performed, and no
  TEST-material inspection occurred beyond fixture-building. No TEST
  number is reported by the corpus author at all — not even a sanity
  metric. The only TEST numbers in this record are the frozen support
  counts in §3 and the shape counts in §4, which are part of the
  fixture itself.
- (b) The R3 generator contains NO segmenter: no `segment_document`
  import or run, no `segmented_label` / `segmented_confidence` manifest
  fields, no `upstream_errors` key anywhere in the manifest. The
  manifest carries gold only. The integrity test asserts the absence of
  all three keys.
- (c) The gate test's `_evaluate_e2e_split` live `seg_by_manifest`
  attribution (runtime segmenter labels vs gold, computed at run time)
  is the gate's own observation, not a manifest recording, and is
  distinct from the prohibited authoring-time TEST segmentation check.

## §8 Authoring corrections recorded in this corpus

- **R2 ren_b annotation was wrong in detail.** R2's ren_b ("gives notice
  that it does not wish to renew at least 14 days before the term ends")
  matches NO opt-out pattern (`_has_opt_out` False; verified by direct
  probe and by running `evaluate_rules` on R2 gold inputs — AR-01 fires
  on ren_b, AR-02/AR-03 abstain A-02). Gold still matched 1.000 because
  matching is by (category, clause-set), not rule_id. R3 ren_b genuinely
  matches: "gives 14 days' notice before the term ends that it does not
  wish to renew" (RE_A: number+days+notice+opt-out phrase; 14 < 30 so
  AR-02 fires; no "in writing"/"written notice" so AR-03 fires). ren_c
  is clean: "giving 90 days' written notice before that date that it
  does not wish to renew" (AR-02 abstains, 90 ≥ 30; AR-03 abstains on
  "written notice").
- **ren_c wrap fix (found in DEV diagnostics, fixed before freeze).**
  The first ren_c draft ("... by giving 90 days' written notice before
  that date that it does not wish to renew ...") wrapped at width 78
  with a "3.4 " number prefix so the line break fell INSIDE "does not
  wish to renew" ("wish to\nrenew") in the four numbered-PDF contracts;
  the RE_A opt-out pattern needs the phrase contiguous, so `_has_opt_out`
  returned False and AR-01 fired on a clause authored as clean — 2 DEV
  gold false positives (nda-01-c09, supply-01-c09; DEV gold FDP 0.010
  before the fix). The wording was changed generator-wide to "Either
  party may stop the renewal by giving 90 days' written notice that it
  does not wish to renew, served before the renewal date. Otherwise
  this Agreement shall renew automatically for further periods of one
  year each." — the opt-out phrase now sits immediately after the
  notice, survives the wrap numbered and unnumbered (verified by direct
  regex probe at width 78 with and without the prefix), and DEV gold
  is 1.000 (see §11). ren_b was checked the same way and does not split
  in any layout. No other clause text was changed for this fix.

## §9 Coverage gaps

- `m3c-r3-distribution-02` (TEST) has no governing-law clause: the
  dormant absence is recorded as coverage gaps
  (`m3b-governing_law-01`, `m3b-missing_provision-01`), never as an
  annotation (asserted by the integrity test).

## §10 Hashes (frozen bytes)

Dataset hash (SHA-256 of `json.dumps(manifest["contracts"],
sort_keys=True)` UTF-8 — exactly as R2 computed it):

```
af6aafd2d40bf56d194ab8a1c8eabf4185cfb9b4557b2d181c65cbc8ee695508
```

Manifest file SHA-256:

```
f8a1a4adce406f46675c0f68c42b418fb11432e0117b11deb0d2ff53e9b85101
```

Per-file SHA-256 (all files under `backend/tests/fixtures/m3c-r3-eval/`):

| File | SHA-256 |
|---|---|
| m3c-r3-distribution-01.docx | d765948a3c37c6a7e51816bdba2abe892f47f15112bcbd89481651e09e6d33e2 |
| m3c-r3-distribution-02.pdf | 79b22b3d4b0a8fb88aaa1824463a8720874df5411d168d0409a75ff6fa333276 |
| m3c-r3-franchise-01.pdf | 85753cd1f37e71530db7f6ca77371e6e86692cfaa03330378ae667e00a0a1ad6 |
| m3c-r3-franchise-02.pdf | 078bc0248c0024988ec9878805b722ded06fd01653d1d5094bd9a6cb6499448a |
| m3c-r3-nda-01.pdf | ef5d8d48ccf2ff52e3487d095c73ef9fc3f6c8ad86cfb6b5d6ee62cff94ae8c9 |
| m3c-r3-nda-02.pdf | 1e60b3a1d3aa0383fd794fa0e1cdc85b85d5a0dec1dad9c361ec60834911223c |
| m3c-r3-saas-01.pdf | 6551f0d9b459776a9e311cf239e9f6bca4680ccca3f703b4390f9dbab83fb621 |
| m3c-r3-saas-02.docx | a39ff6d31ad1c52718c8336bf59bc8d105686b6169e982c46181f49a1d6b1141 |
| m3c-r3-service-01.docx | f1fe4e7fb63fcad3aac42e0e9e6c6a1e30c2bea1cb728ea38cdb9454598b3200 |
| m3c-r3-service-02.docx | 37da5ece481c752607ef4dbe1192333861b5d40d43262cddc8bf6a09b74dd99c |
| m3c-r3-supply-01.pdf | 1ed2bbd08b402b4a2a61284d3154d011c92ed4f53d9b719a320d9dd3e4886b9d |
| m3c-r3-supply-02.pdf | 8df0a4ce70750513c289d9377ebf8c2d2afde0c4a513bfdc402d845215af1d2e |
| manifest.json | f8a1a4adce406f46675c0f68c42b418fb11432e0117b11deb0d2ff53e9b85101 |

Determinism: the determinism test regenerates twice in place and requires
byte-identical fixture SHA-256s; it passes on the frozen corpus. The
integrity test recomputes the dataset hash from the canonical contracts
map and verifies every per-file SHA-256.

## §11 DEV baselines (diagnostics only — never TEST)

Recorded from DEV-mode runs of the gate test (no gate env var; TEST tests
skipped). These are development baselines for workstream C, NOT gate
results. Classifier at authoring: `m2c-rules-5` / rules `m3b-rules-3`.

- **Gold DEV: P 1.000 / R 1.000 / F1 1.000, FDP 0.000, 0/167 hard
  negatives emitted, 202/202 TPs, severity agreements 202/202.** Every
  category 1.000/1.000. (Before the §8 ren_c fix: P 0.990 / FDP 0.010
  with 2 auto_renewal FPs; after the fix: clean.)
- **End-to-end DEV: P 0.983 / R 0.881 / F1 0.930, FDP 0.017,
  evidence-verification rejection 0.000.** Per category: liability_cap,
  indemnity_scope, termination_rights, auto_renewal, limitation_period,
  change_of_control all R 1.000; payment_terms R 0.909; governing_law
  R 0.846; ip_ownership R 0.833; **confidentiality_survival R 0.111**
  (2 of 18) — the R3 targeted defect as designed: gold is 1.000, but
  end-to-end the `m2c-rules-5` segmenter does not label the token-less
  duty clauses (c02/c03) as confidentiality, so the CS rules never see
  them; all 16 CS end-to-end false negatives involve c02/c03 (and the
  c40/c41 survival evidence). The 24 DEV end-to-end false negatives
  break down as CS 16, ip_ownership 4, payment_terms 2, governing_law 2.
  Per-contract end-to-end recall on DEV is non-zero for all six
  contracts (min 0.719, franchise-01).
- **Segmentation DEV: exact-boundary F1 0.975 (P 0.989 / R 0.962;
  278/289 expected, 281 predicted, 0 invalid); targeted unnumbered-PDF
  family F1 0.924 (P 0.966 / R 0.885; 85/96 expected, 88 predicted);
  matched-only classification accuracy 0.878, macro-F1 0.844.**
  Weakest DEV contract is franchise-01 (exact F1 0.876; 41/48 segments,
  2 unmapped: ip + dispute_resolution ordinals 21–22); saas-01 47/48
  (1 unmapped: non_solicitation ordinal 41); all other DEV contracts
  exact (nda-01, service-01, supply-01, distribution-01 all F1 1.000).
- **Scenario tests (DEV material):** stale-after-resegmentation,
  invalid-reference-rejected, cross-tenant-isolated,
  zero-incorrectly-verified-refs — all pass (bars 8–10 hold on DEV).
- **Abstention scenarios, no-m2/m3b-corpora check, dataset integrity,
  dataset determinism:** all pass in the full DEV-mode file run
  (11 passed, 3 TEST-gated skipped).

## §12 Gate command (workstream E, once, after implementation freeze)

> **Amendment 2026-11-23 (F-19 Workstream C) — read before using this
> command:** the command below is the **as-authored** text (it shows
> `PACTSCOPE_M3C_R3_RULE_VERSION=m3b-rules-3`). The judged gate run
> used **`m3b-rules-4`** — the gate file default was amended v3 → v4
> before the first run (dated amendment, gate test lines 253–269) and
> the results JSON records `rule_version: m3b-rules-4`. **Do not run
> this command now: the corpus `m3c-r3-eval-1` is SPENT and the gate
> must never be re-run for tuning on any head.** The command is
> preserved verbatim below as the historical record of what workstream
> E was given, not as current execution guidance.

```sh
PACTSCOPE_RUN_M3C_R3_EVAL=1 \
PACTSCOPE_M3C_R3_CLASSIFIER_VERSION=m2c-rules-7 \
PACTSCOPE_M3C_R3_RULE_VERSION=m3b-rules-3 \
python -m pytest backend/tests/evaluation/test_m3c_r3_eval.py
```

Run from the repo `backend/` directory against the local test database
(`pactscope_test`, port 5433). The test conftest reads the repo-root
`.env` for `DATABASE_URL_SUPERUSER` (migrations run as superuser) — a
worktree checkout needs that file present (symlink to the main checkout's
`.env`, which is gitignored); without it the session migration fixture
sets `DATABASE_URL` to the empty superuser URL and the run fails before
any test. Never run the gate concurrently with other workstreams' pytest
runs (shared scratch DB). Never run the gate twice: one judged run, then
the corpus is spent.

## §13 Separation — DEV-only extract for workstream C

- `backend/tests/fixtures/m3c-r3-eval-dev-only/` + a `DEV-ONLY-MANIFEST`
  note listing exactly which files are DEV. The full corpus stays on
  branch `work/m3c-r3-b` only. TEST labels/material never reach
  workstream C.

## §14 Spent corpora (must never be reused for tuning)

`m2a`–`m2d-eval-1`, `m3b-eval-1`, `m3b-r1-eval-1`, `m3b-r2-eval-1`,
`m3c-eval-1`, `m3c-r1-eval-1`, `m3c-r2-eval-1`, and after the single
judged run, `m3c-r3-eval-1` itself. The gate test asserts the fixture
directory contains only `m3c-r3-*` files plus `manifest.json`.
