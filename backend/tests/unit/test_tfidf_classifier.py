"""Unit tests for the TF-IDF classifier (``m2a-tfidf-1``).

Pure tests: no database, no network, no fixture files except the
frozen-segmenter version check (which reads the segmenter module
only). Synthetic mini-corpora are constructed here so the tests do
not depend on the evaluation datasets.
"""

from __future__ import annotations

import pytest

from app.ml.tfidf_classifier import (
    CLASSIFIER_VERSION,
    DEFAULT_CONFIG,
    TAXONOMY_LABELS,
    TfidfConfig,
    classify_segments,
    fit_tfidf,
    is_abstention,
    predict_texts,
    reliably_learned_labels,
    training_support,
)

# A tiny two-label corpus with clearly separated vocabulary, so the
# fitted model is (near-)deterministic in its predictions.
TEXTS = [
    "payment fees invoice payable within thirty days interest",
    "payment the customer shall pay the monthly fee invoice",
    "payment invoice overdue bears interest per month unpaid",
    "termination either party may end agreement notice breach",
    "termination terminate immediately material breach notice",
    "termination ends agreement written notice thirty days",
]
LABELS = ["payment", "payment", "payment", "termination", "termination", "termination"]


def test_label_set_matches_frozen_segmenter() -> None:
    """The 21 labels are the taxonomy v0.2 set, same order as the rules."""
    from app.services.segmentation import CLAUSE_TYPES

    assert TAXONOMY_LABELS == tuple(CLAUSE_TYPES)
    assert len(TAXONOMY_LABELS) == 21
    assert "other" in TAXONOMY_LABELS


def test_segmenter_still_reports_frozen_version() -> None:
    """The frozen segmenter was not touched: it still labels ``m2a-rules-2``."""
    from app.services.segmentation import CLASSIFIER_VERSION as RULES_VERSION
    from app.services.segmentation import SegmentedClause

    assert RULES_VERSION == "m2a-rules-2"
    clause = SegmentedClause(
        ordinal=1,
        clause_number="1.1",
        heading="DEFINITIONS",
        clause_type="definitions",
        text_content="1. DEFINITIONS\n1.1 text",
        start_page=1,
        end_page=1,
        start_char=0,
        end_char=10,
        classification_confidence="high",
    )
    assert clause.classifier_version == "m2a-rules-2"
    assert CLASSIFIER_VERSION == "m2a-tfidf-1"


def test_fit_is_deterministic() -> None:
    """Two fits from the same data + seed give identical predictions."""
    first = fit_tfidf(TEXTS, LABELS)
    second = fit_tfidf(TEXTS, LABELS)
    held_out = [
        "the customer must pay the invoice fee on time",
        "either party may terminate this agreement for breach",
    ]
    assert [p.clause_type for p in predict_texts(first, held_out)] == [
        p.clause_type for p in predict_texts(second, held_out)
    ]
    assert [p.confidence for p in predict_texts(first, held_out)] == [
        p.confidence for p in predict_texts(second, held_out)
    ]


def test_fit_predicts_separated_corpus() -> None:
    model = fit_tfidf(TEXTS, LABELS)
    predictions = predict_texts(
        model,
        ["pay the monthly fee invoice", "terminate for material breach notice"],
    )
    assert [p.clause_type for p in predictions] == ["payment", "termination"]
    for prediction in predictions:
        assert 0.0 <= prediction.confidence <= 1.0
        assert prediction.classifier_version == "m2a-tfidf-1"


def test_ngram_vectorizer_behaviour() -> None:
    """Word bigrams are features: 'governing law' is in the vocabulary."""
    texts = [
        "governing law courts jurisdiction agreement",
        "governing law the laws of england apply",
        "payment fees invoice payable days",
        "payment invoice overdue interest month",
    ]
    labels = ["governing_law", "governing_law", "payment", "payment"]
    model = fit_tfidf(texts, labels)
    assert "governing law" in model.vectorizer.vocabulary_
    assert "governing" in model.vectorizer.vocabulary_
    assert model.vocabulary_size > 0
    # Single-character tokens are dropped by the default token pattern.
    assert "a" not in model.vectorizer.vocabulary_


def test_abstention_rule_threshold_behaviour() -> None:
    """Abstain on 'other' or below-threshold confidence; nothing else."""
    config = TfidfConfig(abstention_threshold=0.15)
    assert is_abstention("other", 0.99, config) is True
    assert is_abstention("payment", 0.14, config) is True
    assert is_abstention("payment", 0.15, config) is False
    assert is_abstention("payment", 0.90, config) is False
    with pytest.raises(ValueError):
        is_abstention("payment", 1.5, config)
    with pytest.raises(ValueError):
        is_abstention("not_a_label", 0.9, config)


def test_predict_marks_low_confidence_abstention() -> None:
    """End to end: a prediction below the threshold carries abstained=True.

    The threshold is a property of the config, so this fits the same
    corpus with a deliberately high threshold and checks the flag
    follows it — it does not depend on the model's probability scale
    for any particular text.
    """
    model = fit_tfidf(TEXTS, LABELS, TfidfConfig(abstention_threshold=0.99))
    (prediction,) = predict_texts(model, ["the customer must pay the invoice fee on time"])
    assert prediction.clause_type == "payment"
    assert prediction.confidence < 0.99
    assert prediction.abstained is True
    confident = fit_tfidf(TEXTS, LABELS, TfidfConfig(abstention_threshold=0.0))
    (kept,) = predict_texts(confident, ["the customer must pay the invoice fee on time"])
    assert kept.abstained is False


def test_invalid_inputs() -> None:
    with pytest.raises(ValueError):
        fit_tfidf([], [])
    with pytest.raises(ValueError):
        fit_tfidf(["some text"], ["payment", "termination"])
    with pytest.raises(ValueError):
        fit_tfidf([""], ["payment"])
    with pytest.raises(ValueError):
        fit_tfidf(["   "], ["payment"])
    with pytest.raises(ValueError):
        fit_tfidf(["text one", "text two"], ["payment", "not_a_label"])
    with pytest.raises(ValueError):
        fit_tfidf(["text one", "text two"], ["payment", "payment"])
    model = fit_tfidf(TEXTS, LABELS)
    with pytest.raises(ValueError):
        predict_texts(model, [""])
    with pytest.raises(ValueError):
        predict_texts(model, ["   "])
    assert predict_texts(model, []) == []


def test_config_round_trip() -> None:
    config = TfidfConfig(classifier_c=2.0, abstention_threshold=0.15)
    restored = TfidfConfig.from_dict(config.to_dict())
    assert restored == config
    assert restored.to_dict() == config.to_dict()
    assert DEFAULT_CONFIG == TfidfConfig.from_dict(DEFAULT_CONFIG.to_dict())
    with pytest.raises(ValueError):
        TfidfConfig.from_dict({**config.to_dict(), "surprise_key": 1})


def test_training_support_and_min_support_rule() -> None:
    support = training_support(["payment", "payment", "term", "other"])
    assert support == {"payment": 2, "term": 1, "other": 1}
    # Support < 3 is reported, never claimed as learned.
    assert reliably_learned_labels(support) == []
    assert reliably_learned_labels({**support, "payment": 3}) == ["payment"]
    with pytest.raises(ValueError):
        training_support(["payment", "not_a_label"])


def test_classify_segments_harness_protocol() -> None:
    """Harness dict protocol: clause_type + confidence in [0, 1].

    Spans are echoed unchanged — this function receives spans and
    returns labels; it never alters a span.
    """
    model = fit_tfidf(TEXTS, LABELS)
    segments = [
        {
            "start_char": 10,
            "end_char": 60,
            "text": "the customer shall pay the monthly fee invoice",
        },
        {
            "start_char": 61,
            "end_char": 120,
            "text": "either party may end this agreement by notice",
        },
    ]
    results = classify_segments(segments, model)
    assert len(results) == 2
    assert [r["clause_type"] for r in results] == ["payment", "termination"]
    for result in results:
        assert 0.0 <= result["confidence"] <= 1.0
        assert isinstance(result["abstained"], bool)
        assert result["classifier_version"] == "m2a-tfidf-1"
    # Spans pass through byte-identical.
    assert results[0]["start_char"] == 10 and results[0]["end_char"] == 60
    assert results[1]["start_char"] == 61 and results[1]["end_char"] == 120
    with pytest.raises(ValueError):
        classify_segments([{"start_char": 0, "end_char": 5}], model)
    with pytest.raises(ValueError):
        classify_segments([{"text": "   "}], model)
    assert classify_segments([], model) == []


def test_model_summary_records_config_and_support() -> None:
    model = fit_tfidf(TEXTS, LABELS)
    summary = model.summary()
    assert summary["classifier_version"] == "m2a-tfidf-1"
    assert summary["training_support"] == {"payment": 3, "termination": 3}
    assert summary["reliably_learned_labels"] == ["payment", "termination"]
    assert summary["vocabulary_size"] > 0
    assert summary["config"]["classifier_c"] == 2.0
