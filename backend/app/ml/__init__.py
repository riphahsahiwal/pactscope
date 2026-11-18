"""Machine-learning adapters (feature extraction, classifiers, evaluation).

``tfidf_classifier`` is the M2-B TF-IDF classification experiment
(``m2a-tfidf-1``); it is not on the production API path, which stays
on the frozen rules classifier ``m2a-rules-2``.
"""

from app.ml.tfidf_classifier import (
    CLASSIFIER_VERSION,
    DEFAULT_CONFIG,
    MIN_SUPPORT,
    TAXONOMY_LABELS,
    FittedTfidfModel,
    TfidfConfig,
    TfidfPrediction,
    classify_segments,
    fit_tfidf,
    predict_texts,
    reliably_learned_labels,
    training_support,
)

__all__ = [
    "CLASSIFIER_VERSION",
    "DEFAULT_CONFIG",
    "MIN_SUPPORT",
    "TAXONOMY_LABELS",
    "FittedTfidfModel",
    "TfidfConfig",
    "TfidfPrediction",
    "classify_segments",
    "fit_tfidf",
    "predict_texts",
    "reliably_learned_labels",
    "training_support",
]
