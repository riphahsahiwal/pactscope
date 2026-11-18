# M2-B · 07 — TF-IDF Classification Baseline: Design

**Classifier version:** `m2a-tfidf-1`
**Status:** Implemented as an experiment (2026-11-19). NOT on the production
path — the production API stays on the frozen rules classifier
`m2a-rules-2` (docs/m2/01 §5). Activation, if any, is a founder decision
at the M2-B gate.
**Owner workstream:** B (TF-IDF classification experiment)
**Founder authorization:** 2026-11-19 02:35 PKT, §2 (TF-IDF baseline after
the independent evaluation is frozen).
**References:** docs/m2/01 §4 (keyword classifier), docs/m2/02 (21 labels),
docs/m2/03 §5 (metric definitions), §12–§13 (freeze record + independent
evaluation), docs/RULES.md §3 (new-dependency review), §7 (ML rules),
§12 (contract-level splits).

## 0. Summary in plain English

A second classifier is built next to the keyword rules: it turns each
clause's text into word n-gram TF-IDF features and predicts the label
with multinomial logistic regression. It is trained on 57 clauses only
(the DEV split), so it is thin — and the honest numbers in §4 show it.
Nothing about segmentation changes: the frozen segmenter still cuts the
spans, and this classifier only labels them. The experiment exists so
the comparison (workstream C) can measure rules vs TF-IDF on exactly
the same frozen test material, and the founder can decide at the gate
whether TF-IDF is ever activated.

## 1. scikit-learn review (RULES.md §3) — PASS, no blocker

Review done 2026-11-19, BEFORE any pin. Verdict: **PASS**. No blocker
found: no unresolvable advisory, no paid/commercial component, no
GPU or network requirement.

| Check (RULES.md §3) | Finding |
|---|---|
| Proposed version | **scikit-learn 1.9.1** — the current release at review time (`pip index versions` listed 1.9.1 as latest). Released **10 Sep 2026** (PyPI upload date for `scikit_learn-1.9.1.tar.gz` and wheels). |
| License | **BSD-3-Clause**, verified against the actual release, not from memory: the PyPI JSON for 1.9.1 records `"license_expression": "BSD-3-Clause"` with license file `COPYING`, and the project README states it "is distributed under the 3-Clause BSD license". Permissive; commercial use allowed; no AGPL component. |
| Maintenance | Actively maintained. 1.9.0 released 2 Jun 2026 (announced on the project blog 12 Jun 2026), 1.9.1 followed 10 Sep 2026. The 1.9 line is the actively supported line (only the latest minor receives fixes). No end-of-life date announced. |
| Security advisories | `pip-audit -r backend/requirements.lock` (pip-audit 2.10.1, run 2026-11-19 after pinning): **"No known vulnerabilities found"** for the whole lockfile, including scikit-learn 1.9.1 and all six transitive deps below. Known history, checked separately: **CVE-2024-5206** (TfidfVectorizer `stop_words_` token leakage, CVSS 4.7) affects versions ≤ 1.4.1.post1 and was **fixed in 1.5.0** — 1.9.1 is unaffected. **CVE-2020-13092** (`joblib.load` executes code from untrusted files) is a standing property of pickle-based loading, not a version defect: mitigated by §6 (only artifacts this repo produced are ever loaded, and only by inspection tooling, never by the application). |
| Dependency requirements | Six transitive deps, all pinned in `backend/requirements.lock` (see table below). One is new in 1.9: **narwhals** (required by scikit-learn ≥ 1.9, `narwhals>=2.0.1`); **cloudpickle** arrives via `joblib>=1.4.0`. |
| CPU / $0 / environment | CPU-only (prebuilt manylinux wheels; no GPU code, no CUDA). No network at train/eval time — fitting and prediction are local computation on fixture text. Installs in this VM's venv (Python 3.12.3) and in CI on ubuntu-24.04 / Python 3.12 (`pip install -r requirements.lock`). Requires Python ≥ 3.11 (PyPI `requires_python`); the repo uses 3.12, so no conflict. Cost $0 (BSD-licensed library, no service). |

### 1.1 Transitive dependencies (pinned, with licenses)

Resolved by installing `scikit-learn==1.9.1` into the repo venv
(2026-11-19) and recording the exact versions pip chose. Licenses from
each package's installed metadata (`pip show` `License-Expression` /
`License`).

| Package | Pinned version | License | Required by |
|---|---|---|---|
| scikit-learn | 1.9.1 | BSD-3-Clause | (direct) |
| numpy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | scikit-learn, scipy |
| scipy | 1.18.1 | BSD-3-Clause | scikit-learn |
| joblib | 1.6.0 | BSD-3-Clause | scikit-learn |
| narwhals | 2.29.0 | MIT | scikit-learn (new in 1.9) |
| threadpoolctl | 3.8.0 | BSD-3-Clause | scikit-learn |
| cloudpickle | 3.1.3 | BSD-3-Clause | joblib |

All seven are permissive (BSD-3-Clause / MIT / 0BSD / Zlib / CC0-1.0);
none is AGPL, none is paid, none phones home. `pip-audit` is a
developer tool only: it was installed into the venv to run the audit
and is deliberately NOT in `pyproject.toml` or `requirements.lock`.

### 1.2 What was pinned, and where

- `backend/pyproject.toml`: `"scikit-learn==1.9.1"` (direct dependency
  only; transitive pins live in the lockfile, per repo convention).
- `backend/requirements.lock`: the seven lines above and nothing else
  (verified by diff: 7 insertions, no other dependency touched).

## 2. Training-data decision — option (b): all of DEV + LOCO CV

**Decision: (b). Use all 57 DEV clauses for training, with
leave-one-contract-out (LOCO) cross-validation for hyperparameter and
threshold choices.**

Why: 57 clauses is too thin to hold out a validation contract and
still train — holding out `dev-nda-02` (7 clauses) would leave 50, and
holding out `dev-service-01` (19 clauses) would leave 38 and remove
the only `dispute_resolution` examples of one shape. LOCO CV uses
every contract as a held-out fold exactly once, so every
hyperparameter/threshold decision is still made on data the fold's
model never saw, while the final model trains on all of DEV.

**Exact contract assignment:**

| Role | Contracts | Clauses |
|---|---|---|
| Training (final fit) | `dev-nda-01`, `dev-service-01`, `dev-supply-01`, `dev-nda-02` | 57 |
| LOCO folds (hyperparameters, threshold) | each contract held out once, model fit on the other three | 57 out-of-fold predictions |
| Validation-only use | LOCO folds only — threshold/hyperparameter choices, never final-fit data selection | — |
| NEVER training/validation | `m2a-eval-1` TEST split (4 contracts, 58 clauses); `m2b-eval-1` corpus (7 contracts, 115 clauses, evaluation-only) | — |

Splits are by contract, never by clause rows (RULES.md §12). No
near-duplicate leakage was introduced: the training texts are the
manifest `expected_text` values (heading + body, exactly as the frozen
segmenter produces them).

## 3. Minimum-support rule and per-class training support

**Rule: support < 3 → reported, never claimed as learned.** A class
with 1–2 training examples has not been learned in any meaningful
sense, and no result may describe it as learned. Support 0 means the
label cannot be predicted at all by a model fit on this data — it is
absent from the model's class list, and any TEST/m2b clause carrying
that label is an automatic miss for TF-IDF. Labels are never merged
or dropped silently: the full 21-label set is the output space, and
the support table travels with every result.

### 3.1 Training support (DEV, 57 clauses)

| Label | Support | Status |
|---|---|---|
| definitions | 6 | learned (≥ 3) |
| liability_cap | 6 | learned |
| confidentiality | 5 | learned |
| delivery | 4 | learned |
| payment | 4 | learned |
| term | 4 | learned |
| termination | 4 | learned |
| warranties | 4 | learned |
| governing_law | 3 | learned |
| notices | 3 | learned |
| dispute_resolution | 2 | reported only |
| entire_agreement | 2 | reported only |
| force_majeure | 2 | reported only |
| ip | 2 | reported only |
| survival | 2 | reported only |
| data_protection | 1 | reported only |
| indemnity | 1 | reported only |
| non_solicitation | 1 | reported only |
| other | 1 | reported only |
| assignment | 0 | **cannot be predicted** |
| renewal | 0 | **cannot be predicted** |

Only **10 of 21** labels reach support ≥ 3; 9 are reported-only and
2 (`assignment`, `renewal`) are absent. The TEST split contains one
`assignment` and one `renewal` clause each — both are automatic
TF-IDF misses, whatever the model does. This is a property of the
authorized training data, not a defect to work around by fitting on
TEST.

## 4. Classifier choice and hyperparameters

**Primary: multinomial logistic regression** (`LogisticRegression`,
`solver="lbfgs"`), over TF-IDF word n-grams (1, 2) of clause text
(heading + body). Why logistic regression, not LinearSVC: native
21-class support (no one-vs-rest wrapper), deterministic with a fixed
solver/seed, and max predicted probability gives a natural abstention
signal — LinearSVC would have needed a separately defined
decision-function margin rule for abstention, which the comparison
needs for both classifiers.

**Final config** (`backend/tests/evaluation/m2b-tfidf-config.json`,
mirrored in `TfidfConfig` defaults):

- Vectorizer: `TfidfVectorizer(ngram_range=(1, 2), lowercase=True,
  sublinear_tf=True, min_df=1, max_df=1.0)`. The default token
  pattern applies (`(?u)\b\w\w+\b`): single-character tokens are
  dropped.
- Classifier: `LogisticRegression(C=2.0, class_weight="balanced",
  solver="lbfgs", max_iter=2000, random_state=42)`.
- Seed: 42 everywhere; no randomness in vectorization.

**How C was chosen (LOCO CV on DEV only, 57 out-of-fold predictions):**

| Config | LOCO accuracy | LOCO macro-F1 |
|---|---|---|
| C=0.5, balanced, sublinear | 0.614 | 0.403 |
| C=1.0, balanced, sublinear | 0.596 | 0.398 |
| **C=2.0, balanced, sublinear (chosen)** | **0.596** | **0.402** |
| C=5.0, balanced, sublinear | 0.596 | 0.399 |
| C=1.0, no class weight, sublinear | 0.368 | 0.198 |

Two findings, both recorded honestly. First, `class_weight="balanced"`
is load-bearing, not cosmetic: without it the model collapses onto
the frequent classes (accuracy 0.368 vs 0.596). Second, C is
near-flat across 0.5–2.0 (accuracy 0.596–0.614, macro-F1 0.398–0.403
— a one-clause difference); C=2.0 was chosen as the tied-best
macro-F1 with a usable probability spread for the abstention
threshold (LOCO max-probability max 0.347 at C=2.0 vs 0.127 at C=0.5).
Sublinear TF on/off changes LOCO accuracy by ≤ 0.002; `True` kept.
The finding is that C does not matter at this data scale — the LOCO
accuracy of ~0.60 against the rules' 1.000 on the same DEV material
is the gap the comparison must report, not tune away.

**Full-DEV fit (for the record only):** vocabulary 1,485 features,
19 classes learned, in-sample train accuracy 1.0. That 1.0 is
memorization (1,485 features, 57 samples), not evidence; the honest
estimate is the LOCO accuracy above.

## 5. Abstention rule

**Rule:** abstain when the predicted label is `other` (no type fits)
OR the max predicted probability is below **0.15**.

**How 0.15 was chosen (validation only):** LOCO out-of-fold
max-probabilities for the chosen config are diffuse — min 0.072,
median 0.107, max 0.347 — because 19 classes share the probability
mass on 57 training clauses. A 0.5 threshold would abstain on
~100% of predictions and carry no information. The threshold is the
smallest grid value (grid 0.10, 0.12, 0.15, 0.18, 0.20, 0.25, 0.30)
at which accuracy on non-abstained LOCO predictions reaches 1.000:

| Threshold | LOCO abstention rate | Kept | Accuracy on kept |
|---|---|---|---|
| 0.10 | 0.439 | 32/57 | 0.875 |
| 0.12 | 0.544 | 26/57 | 0.923 |
| **0.15** | **0.667** | **19/57** | **1.000** |
| 0.18 | 0.737 | 15/57 | 1.000 |
| 0.20 | 0.807 | 11/57 | 1.000 |
| 0.25 | 0.860 | 8/57 | 1.000 |
| 0.30 | 0.912 | 5/57 | 1.000 |

Read the 0.667 plainly: at the chosen threshold the model abstains
on two-thirds of its own out-of-fold predictions. That is far above
the docs/m2/03 §5.4 reference bar (abstention ≤ 0.25) and is a
reported property of the model, not a tuning target. The model's
confident predictions are all correct on LOCO, but it is confident
rarely — the probabilities are uncalibrated (RULES.md §7) and must
never be described as probabilities of correctness.

**Harness-rule discrepancy (workstream C must report both):** the
comparison harness applies the docs/m2/03 §5.4 rule — abstention when
label is `other` OR confidence < 0.5. Under that rule this model's
abstention rate will be near 1.0 on any split, because its max
probabilities essentially never reach 0.5 (LOCO max 0.347). Both
numbers must be reported: abstention under the model's own 0.15 rule
and under the §5.4 0.5 rule. The gap must NOT be closed by rescaling
confidences — that would fabricate calibration the model does not
have.

## 6. Artifact strategy and reproducibility

**Strategy: the gate test RETRAINS from the committed training data
on every run.** 57 clauses train in seconds, so there is no need for
a persisted model blob in the evaluation path, and retraining removes
an entire class of staleness (a blob that no longer matches its
config). `scripts/train-tfidf.py` additionally saves the fitted
artifact + config under `backend/tests/fixtures/m2b-tfidf/` for
inspection only:

- `model.joblib` — `joblib` dump of vectorizer + classifier + config
  + training record. SHA-256
  `c986c3118f00f14013d22243242569600959707d804016dd400bd7af5fb502f9`
  (recorded in `summary.json`; a test asserts the recorded hash
  matches the file on disk).
- `config.json` — the training config as used.
- `summary.json` — classes, support table, vocabulary size (1,485),
  in-sample accuracy (1.0, memorization — see §4).

The persisted artifact is never loaded by the application or by any
gate test. `joblib.load` executes arbitrary code on untrusted files
(CVE-2020-13092), so only artifacts this repository produced may ever
be loaded, and only by inspection tooling.

**Reproducibility evidence (tests, §9):** two fits from the same DEV
data + seed produce identical predictions (labels, confidences, and
abstention flags); the saved artifact predicts identically to a fresh
in-memory fit; the training script re-run into a scratch directory
produces a valid artifact with the same support table.

**Leakage evidence (test):** the fitted vocabulary contains NO token
that appears only in the TEST split or in `m2b-eval-1` — asserted by
comparing the vectorizer's vocabulary against the token sets of the
eval-only corpora. A fit that had touched TEST or `m2b-eval-1` would
fail this test.

## 7. Module and harness protocol

**Module:** `backend/app/ml/tfidf_classifier.py` — pure functions plus
the small `TfidfConfig` / `FittedTfidfModel` dataclasses. No I/O, no
DB, no network. Key API:

- `fit_tfidf(texts, labels, config=DEFAULT_CONFIG) -> FittedTfidfModel`
  — validates inputs (non-empty texts, labels in the 21-label set, ≥ 2
  distinct labels) and records per-class training support.
- `predict_texts(model, texts) -> list[TfidfPrediction]` —
  `clause_type`, `confidence` (max probability, float in [0, 1]),
  `abstained` (the §5 rule), `classifier_version="m2a-tfidf-1"`.
- `classify_segments(segments, model) -> list[dict]` — the
  comparison-harness entry point. Each input segment is a dict with a
  `"text"` key (clause text: heading + body, sliced from the document
  by the caller) and optionally `"start_char"` / `"end_char"`.
  Returns one dict per segment, in order, with `"clause_type"`,
  `"confidence"`, `"abstained"`, and `"classifier_version"`. Any
  `"start_char"` / `"end_char"` present on the input is echoed
  unchanged — the function receives spans and returns labels; it
  never alters a span.
- `training_support(labels)`, `reliably_learned_labels(support,
  min_support=3)`, `is_abstention(clause_type, confidence, config)`,
  `TfidfConfig.to_dict()` / `from_dict()` (config round-trip used by
  the saved evaluation config).

**Saved evaluation config:**
`backend/tests/evaluation/m2b-tfidf-config.json` — vectorizer params,
classifier + hyperparams, seed, dataset + training-data versions,
minimum-support rule, abstention threshold + selection rule, LOCO
results, and the training-support table. A test asserts it matches
the code defaults.

**Training script:** `scripts/train-tfidf.py` (deterministic, no
network, no DB; `--out-dir` overrides the default artifact
directory). Loads DEV only — it raises on any other dataset version.

## 8. Production boundary (what was NOT changed)

- The production API path stays on `m2a-rules-2`. Nothing in this
  workstream edits `backend/app/services/segmentation.py` (FROZEN —
  SHA-256 verified unchanged at the end of work, §9),
  `backend/app/services/clause_service.py`, any migration, or any
  route. TF-IDF is an experiment until the founder approves
  activation at the M2-B gate.
- Segmentation is unchanged: TF-IDF classifies the frozen segmenter's
  spans only. Tests assert the segmenter still reports
  `classifier_version == "m2a-rules-2"` and that TF-IDF returns the
  segmenter's spans unchanged.

## 9. Verification (run 2026-11-19)

| Check | Result |
|---|---|
| `segmentation.py` SHA-256 (end of work) | `8175e735ff1b1ea2a83adcd609e32f7997b13f8d02500618ee33b85144126d24` — identical to the frozen value (docs/m2/03 §12) |
| Unit + training tests (`pytest tests/unit/test_tfidf_classifier.py tests/evaluation/test_tfidf_training.py -q`, cwd `backend/`) | **20 passed** (13 unit + 7 training, incl. determinism, leakage, support table, script round-trip, committed-artifact SHA, segmenter-untouched) |
| `ruff check` on new/changed files | clean |
| `ruff format --check` on new/changed files | clean |
| `mypy app/ml/` | clean, no issues |
| `pip-audit -r backend/requirements.lock` (pip-audit 2.10.1) | **No known vulnerabilities found** |
| Training script run | `scripts/train-tfidf.py` exits 0; artifact SHA-256 `c986c311…502f9` recorded in `summary.json` |

No test was run against TEST or `m2b-eval-1` as training data, and no
hyperparameter or threshold was chosen on either. The comparison
numbers on those corpora belong to workstream C.

## 10. Limitations — read before quoting any number

- **57 clauses cannot train a 21-class text classifier.** Only 10
  labels have support ≥ 3; 2 labels have no training data at all.
  LOCO accuracy 0.596 / macro-F1 0.402 is the honest generalization
  estimate on same-generator material, against the rules' 1.000 on
  the same DEV split.
- **Probabilities are diffuse and uncalibrated.** Median LOCO
  max-probability 0.107; the 0.15 abstention threshold leaves a
  0.667 LOCO abstention rate, and the §5.4 0.5 rule would abstain on
  nearly everything. Confidence here is a ranking signal at best.
- **In-sample accuracy 1.0 is memorization**, not evidence (1,485
  features vs 57 samples).
- **Same-generator caveat (docs/m2/03 §11):** DEV and TEST share one
  synthetic generator, so even the comparison's TEST numbers measure
  same-generator generalization, not real-world drafting. The
  independent `m2b-eval-1` numbers are the stronger check, and they
  belong to workstream C.
- **Taxonomy stays provisional** (D-10 open): no label here is
  legally validated, and no TF-IDF output is a legal conclusion.
