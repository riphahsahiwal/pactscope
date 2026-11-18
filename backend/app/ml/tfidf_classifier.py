"""TF-IDF clause classifier (M2-B workstream B, experiment ``m2a-tfidf-1``).

Word n-gram TF-IDF features over clause text (heading + body) with a
multinomial logistic-regression classifier. This is an EXPERIMENT: the
production API path stays on the frozen rules classifier
``m2a-rules-2`` (``app.services.segmentation``) and nothing in this
module is called by the API, the clause service, or the segmenter.

Design (docs/m2/07-tfidf-design.md):

- Training data is the ``m2a-eval-1`` DEV split ONLY (57 clauses,
  4 contracts). The vectorizer vocabulary, the classifier, and every
  hyperparameter/threshold choice are fit on DEV (or on leave-one-
  contract-out folds of DEV) and NEVER on the TEST split or on the
  independent ``m2b-eval-1`` corpus.
- Segmentation is UNCHANGED: this classifier receives already-cut
  spans and returns labels only. It never alters a span.
- Deterministic: fixed ``random_state`` everywhere, deterministic
  ``lbfgs`` solver, no randomness in vectorization.
- Pure functions: no I/O, no database, no network. Artifact
  saving/loading lives in ``scripts/train-tfidf.py`` (and is its job
  alone), never here.

Abstention (docs/m2/07 §5): a prediction abstains when the predicted
label is ``other`` OR the max predicted probability is below
``abstention_threshold`` (0.15, chosen on leave-one-contract-out
out-of-fold probabilities from DEV only). The confidence returned is
the raw max probability — an UNCALIBRATED score (RULES.md §7), never
a probability of correctness. Note for the comparison harness
(workstream C): docs/m2/03 §5.4 counts an abstention as label
``other`` OR confidence < 0.5. Under that rule this model's
abstention rate will be far higher than under its own 0.15 rule,
because its probabilities are diffuse on 57 training clauses; both
numbers must be reported, not reconciled by rescaling.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

CLASSIFIER_VERSION = "m2a-tfidf-1"

#: Minimum training support for a label to be reported as learned.
#: Support < 3 means "reported, never claimed as learned" (docs/m2/07 §3).
MIN_SUPPORT = 3

#: Fixed seed used by every stochastic step (the ``lbfgs`` solver is
#: deterministic given a seed; vectorization has no randomness).
RANDOM_STATE = 42

#: The 21 taxonomy v0.2 labels, in the same order as
#: ``app.services.segmentation.CLAUSE_TYPES`` (docs/m2/02 §2).
#: A unit test asserts the two stay equal.
TAXONOMY_LABELS: tuple[str, ...] = (
    "definitions",
    "confidentiality",
    "term",
    "termination",
    "renewal",
    "payment",
    "delivery",
    "warranties",
    "liability_cap",
    "indemnity",
    "ip",
    "governing_law",
    "dispute_resolution",
    "assignment",
    "force_majeure",
    "data_protection",
    "non_solicitation",
    "notices",
    "entire_agreement",
    "survival",
    "other",
)


@dataclass(frozen=True)
class TfidfConfig:
    """All hyperparameters for one ``m2a-tfidf-1`` fit.

    Chosen by leave-one-contract-out cross-validation on the DEV split
    only (docs/m2/07 §4). ``to_dict`` / ``from_dict`` is the round-trip
    used by the saved evaluation configuration
    (``backend/tests/evaluation/m2b-tfidf-config.json``).
    """

    ngram_range: tuple[int, int] = (1, 2)
    lowercase: bool = True
    sublinear_tf: bool = True
    min_df: int = 1
    max_df: float = 1.0
    # LogisticRegression(C=2.0, solver="lbfgs", class_weight="balanced").
    # ``balanced`` is load-bearing, not cosmetic: without it the model
    # collapses onto the frequent classes (LOCO accuracy 0.37 at C=1.0
    # vs 0.60 balanced). C is near-flat across 0.5–2.0 in LOCO; 2.0 is
    # the tied-best macro-F1 with a usable probability spread for the
    # abstention threshold (docs/m2/07 §4).
    classifier_c: float = 2.0
    class_weight: str = "balanced"
    solver: str = "lbfgs"
    max_iter: int = 2000
    random_state: int = RANDOM_STATE
    # Abstention threshold on max predicted probability (docs/m2/07 §5).
    abstention_threshold: float = 0.15
    min_support: int = MIN_SUPPORT

    def to_dict(self) -> dict[str, Any]:
        """Serialize to plain JSON-able values."""
        data = asdict(self)
        data["ngram_range"] = list(self.ngram_range)
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TfidfConfig:
        """Rebuild from :meth:`to_dict` output (unknown keys rejected)."""
        known = set(cls.__dataclass_fields__)
        unknown = set(data) - known
        if unknown:
            raise ValueError(f"unknown TfidfConfig keys: {sorted(unknown)}")
        values = dict(data)
        values["ngram_range"] = tuple(values.get("ngram_range", (1, 2)))
        return cls(**values)

    def build_vectorizer(self) -> TfidfVectorizer:
        """Fresh unfitted vectorizer from this config."""
        return TfidfVectorizer(
            ngram_range=self.ngram_range,
            lowercase=self.lowercase,
            sublinear_tf=self.sublinear_tf,
            min_df=self.min_df,
            max_df=self.max_df,
        )

    def build_classifier(self) -> LogisticRegression:
        """Fresh unfitted classifier from this config."""
        return LogisticRegression(
            C=self.classifier_c,
            class_weight=self.class_weight,
            solver=self.solver,
            max_iter=self.max_iter,
            random_state=self.random_state,
        )


DEFAULT_CONFIG = TfidfConfig()


@dataclass
class TfidfPrediction:
    """One classification result for one clause span."""

    clause_type: str
    confidence: float  # max predicted probability; UNCALIBRATED (RULES.md §7)
    abstained: bool
    classifier_version: str = CLASSIFIER_VERSION


@dataclass
class FittedTfidfModel:
    """A fitted vectorizer + classifier plus its training record."""

    vectorizer: Any
    classifier: Any
    config: TfidfConfig = field(default_factory=TfidfConfig)
    classes: tuple[str, ...] = ()
    training_support: dict[str, int] = field(default_factory=dict)

    @property
    def vocabulary_size(self) -> int:
        """Number of n-gram features in the fitted vocabulary."""
        return len(self.vectorizer.vocabulary_)

    def summary(self) -> dict[str, Any]:
        """Deterministic, JSON-able record of this fit (no text)."""
        return {
            "classifier_version": CLASSIFIER_VERSION,
            "config": self.config.to_dict(),
            "classes": list(self.classes),
            "classes_learned": len(self.classes),
            "labels_with_support": len(self.training_support),
            "training_support": dict(sorted(self.training_support.items())),
            "reliably_learned_labels": reliably_learned_labels(
                self.training_support, self.config.min_support
            ),
            "vocabulary_size": self.vocabulary_size,
        }


def training_support(labels: list[str]) -> dict[str, int]:
    """Per-class counts for a training label list (all 21 labels listed)."""
    support = {label: 0 for label in TAXONOMY_LABELS}
    for label in labels:
        if label not in support:
            raise ValueError(f"unknown taxonomy label: {label!r}")
        support[label] += 1
    return {label: count for label, count in support.items() if count > 0}


def reliably_learned_labels(support: dict[str, int], min_support: int = MIN_SUPPORT) -> list[str]:
    """Labels whose training support reaches ``min_support``.

    Labels below the threshold are REPORTED, never claimed as learned
    (docs/m2/07 §3). Labels with zero support are absent from
    ``support`` and are never learnable by a model fit on that data.
    """
    return sorted(label for label, count in support.items() if count >= min_support)


def _validate_texts_labels(texts: list[str], labels: list[str]) -> None:
    if not texts:
        raise ValueError("training data is empty: no clause texts given")
    if len(texts) != len(labels):
        raise ValueError(f"texts ({len(texts)}) and labels ({len(labels)}) differ in length")
    for index, text in enumerate(texts):
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"clause text at index {index} is empty or not a string")
    for label in labels:
        if label not in TAXONOMY_LABELS:
            raise ValueError(f"unknown taxonomy label: {label!r}")
    if len(set(labels)) < 2:
        raise ValueError("training data needs at least two distinct labels")


def fit_tfidf(
    texts: list[str],
    labels: list[str],
    config: TfidfConfig = DEFAULT_CONFIG,
) -> FittedTfidfModel:
    """Fit vectorizer + classifier on (text, label) pairs.

    ``texts`` are clause texts (heading + body, as produced by the
    frozen segmenter). The caller owns the training-data decision:
    this function fits exactly what it is given and records the
    per-class support so the caller can report it.
    """
    _validate_texts_labels(texts, labels)
    vectorizer = config.build_vectorizer()
    features = vectorizer.fit_transform(texts)
    classifier = config.build_classifier()
    classifier.fit(features, labels)
    classes = tuple(str(c) for c in classifier.classes_)
    return FittedTfidfModel(
        vectorizer=vectorizer,
        classifier=classifier,
        config=config,
        classes=classes,
        training_support=training_support(labels),
    )


def is_abstention(clause_type: str, confidence: float, config: TfidfConfig) -> bool:
    """The ``m2a-tfidf-1`` abstention rule (docs/m2/07 §5).

    Abstain when the predicted label is ``other`` (no type fits) or
    the max predicted probability is below the validation-chosen
    threshold. ``confidence`` must be a probability in [0, 1].
    """
    if not 0.0 <= confidence <= 1.0:
        raise ValueError(f"confidence {confidence!r} is not in [0, 1]")
    if clause_type not in TAXONOMY_LABELS:
        raise ValueError(f"unknown taxonomy label: {clause_type!r}")
    return clause_type == "other" or confidence < config.abstention_threshold


def predict_texts(model: FittedTfidfModel, texts: list[str]) -> list[TfidfPrediction]:
    """Classify clause texts with a fitted model (spans untouched).

    Returns one :class:`TfidfPrediction` per input text, in order.
    """
    for index, text in enumerate(texts):
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"clause text at index {index} is empty or not a string")
    if not texts:
        return []
    features = model.vectorizer.transform(texts)
    probabilities = model.classifier.predict_proba(features)
    predictions: list[TfidfPrediction] = []
    for row in probabilities:
        best_index = int(row.argmax())
        label = str(model.classes[best_index])
        confidence = float(row[best_index])
        predictions.append(
            TfidfPrediction(
                clause_type=label,
                confidence=confidence,
                abstained=is_abstention(label, confidence, model.config),
            )
        )
    return predictions


def classify_segments(
    segments: list[dict[str, Any]], model: FittedTfidfModel
) -> list[dict[str, Any]]:
    """Classify already-segmented clauses — the comparison-harness entry point.

    Each input segment is a dict with a ``"text"`` key (the clause text:
    heading + body, sliced from the document by the caller) and
    optionally ``"start_char"`` / ``"end_char"``. Returns one dict per
    segment, in order, with ``"clause_type"``, ``"confidence"`` (float
    in [0, 1]), ``"abstained"`` (this model's own rule), and
    ``"classifier_version"`` (``"m2a-tfidf-1"``). Any ``"start_char"``
    / ``"end_char"`` present on the input is echoed unchanged — this
    function receives spans and returns labels; it never alters a span.

    The harness dict protocol mirrors docs/m2/03 §7: ``clause_type`` +
    ``confidence`` float in [0, 1].
    """
    texts: list[str] = []
    for index, segment in enumerate(segments):
        text = segment.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"segment at index {index} has no usable 'text'")
        texts.append(text)
    predictions = predict_texts(model, texts)
    results: list[dict[str, Any]] = []
    for segment, prediction in zip(segments, predictions, strict=True):
        result: dict[str, Any] = {
            "clause_type": prediction.clause_type,
            "confidence": prediction.confidence,
            "abstained": prediction.abstained,
            "classifier_version": CLASSIFIER_VERSION,
        }
        for key in ("start_char", "end_char"):
            if key in segment:
                result[key] = segment[key]
        results.append(result)
    return results
