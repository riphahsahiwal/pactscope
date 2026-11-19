"""Unit tests for deterministic retrieval (M3-A, docs/m3/05).

Pure-function tests only — no database, no network. Covers the
ranking tiers and ordering, the ordinal tie-break, zero results,
ambiguous results (ranked candidates, never a single forced
answer), snippet exactness against absolute offsets, single-token
and blank queries, determinism (same inputs twice → byte-identical
JSON), and the benchmark metric functions against hand-computed
cases. Fixture clause text is synthetic.
"""

import json
import uuid
from types import SimpleNamespace

import pytest

from app.services.retrieval import (
    evaluate_queries,
    ndcg_at_k,
    query_terms,
    rank_clauses,
    recall_at_k,
    reciprocal_rank,
    tokenize,
)


def _clause(text: str, ordinal: int, start_char: int = 0) -> SimpleNamespace:
    """A clause-like object with the fields ``rank_clauses`` reads."""
    return SimpleNamespace(
        id=uuid.UUID(int=ordinal + 1),
        document_version_id=uuid.UUID(int=99),
        clause_number=str(ordinal + 1),
        heading=None,
        clause_type="other",
        text_content=text,
        start_page=1,
        end_page=1,
        start_char=start_char,
        end_char=start_char + len(text),
        ordinal=ordinal,
    )


def _version_text(clauses: list[SimpleNamespace]) -> str:
    """The version-level concatenated text (join_pages: single
    "\\n" separator), with each clause's offsets fixed to it."""
    parts: list[str] = []
    offset = 0
    for clause in clauses:
        if parts:
            parts.append("\n")
            offset += 1
        clause.start_char = offset
        clause.end_char = offset + len(clause.text_content)
        parts.append(clause.text_content)
        offset += len(clause.text_content)
    return "".join(parts)


def test_tokenize_case_folding_punctuation_and_repeats():
    assert tokenize("Confidential Information, SECRET!") == [
        "confidential",
        "information",
        "secret",
    ]
    assert tokenize("ground-floor retail space") == ["ground", "floor", "retail", "space"]
    assert tokenize("members' personal data") == ["members", "personal", "data"]
    assert query_terms("pay pay rent") == ["pay", "rent"]


def test_exact_phrase_beats_all_terms_beats_any_term():
    phrase = _clause("The parties must keep confidential information secret.", 0)
    all_terms = _clause("Confidential matters. Keep this information secret.", 1)
    any_term = _clause("The parties must keep records.", 2)
    hits = rank_clauses([any_term, all_terms, phrase], "keep confidential information secret")
    assert [h.clause_id for h in hits] == [phrase.id, all_terms.id, any_term.id]
    assert [h.match_kind for h in hits] == ["exact_phrase", "all_terms", "any_term"]
    assert hits[0].score > hits[1].score > hits[2].score
    # Score formula: tier base + 10 per matched distinct term.
    assert hits[0].score == 300 + 10 * 4
    assert hits[1].score == 200 + 10 * 4
    assert hits[2].score == 100 + 10 * 1


def test_phrase_matches_across_newline_and_punctuation():
    clause = _clause("This Agreement is governed by the laws\nof New South Wales.", 0)
    hits = rank_clauses([clause], "governed by the laws of New South Wales")
    assert len(hits) == 1
    assert hits[0].match_kind == "exact_phrase"
    assert hits[0].snippet == "governed by the laws\nof New South Wales"


def test_phrase_does_not_match_substrings():
    # "pay" must not phrase-match inside "payment".
    clause = _clause("The buyer must make payment within thirty days.", 0)
    hits = rank_clauses([clause], "must pay")
    assert len(hits) == 1
    assert hits[0].match_kind == "any_term"  # only "must" matches
    assert hits[0].matched_terms == ("must",)


def test_repeated_term_phrase_needs_two_adjacent_tokens():
    one = _clause("The buyer must pay the fee.", 0)
    two = _clause("Pay pay the fee now.", 1)
    hits = rank_clauses([one, two], "pay pay")
    assert [h.match_kind for h in hits] == ["exact_phrase", "all_terms"]
    assert hits[0].clause_id == two.id


def test_tie_break_is_clause_ordinal():
    # Terms present but NOT adjacent, so no clause is an exact
    # phrase: all three are all_terms with the same score.
    first = _clause("The buyer must, on demand, pay the rent.", 0)
    second = _clause("The seller must, on demand, pay the rent.", 1)
    third = _clause("The agent must, on demand, pay the rent.", 2)
    hits = rank_clauses([third, first, second], "must pay rent")
    # Same score for all three (all_terms, 3 terms) → document order.
    assert [h.ordinal for h in hits] == [0, 1, 2]
    assert {h.score for h in hits} == {200 + 10 * 3}


def test_within_tier_more_terms_outrank_fewer():
    few = _clause("The buyer must pay.", 0)
    many = _clause("The buyer must, each month, pay the rent.", 1)
    hits = rank_clauses([few, many], "must pay rent month")
    assert [h.clause_id for h in hits] == [many.id, few.id]
    assert hits[0].match_kind == "all_terms"
    assert hits[1].match_kind == "any_term"


def test_single_token_query_is_all_terms_not_phrase():
    clause = _clause("The Lessee must indemnify the Lessor.", 0)
    hits = rank_clauses([clause], "indemnify")
    assert len(hits) == 1
    assert hits[0].match_kind == "all_terms"
    assert hits[0].score == 200 + 10


def test_zero_results_and_blank_query():
    clause = _clause("The buyer must pay rent.", 0)
    assert rank_clauses([clause], "arbitration mediation") == []
    assert rank_clauses([], "pay rent") == []
    with pytest.raises(ValueError):
        rank_clauses([clause], "   ")
    with pytest.raises(ValueError):
        rank_clauses([clause], "!!!...")


def test_ambiguous_query_returns_ranked_candidates_not_one_answer():
    # "dispute" appears in three clauses with different coverage;
    # the function returns all three, ranked, with scores — the
    # caller decides, nothing is forced to a single answer.
    c0 = _clause("Any dispute goes to arbitration in Sydney.", 0)
    c1 = _clause("The courts of Sydney have jurisdiction over any dispute.", 1)
    c2 = _clause("The parties must settle any dispute by negotiation.", 2)
    hits = rank_clauses([c0, c1, c2], "dispute Sydney arbitration")
    assert len(hits) == 3
    assert hits[0].clause_id == c0.id  # all three terms
    assert hits[0].match_kind == "all_terms"
    assert [h.match_kind for h in hits[1:]] == ["any_term", "any_term"]
    assert hits[1].clause_id == c1.id  # two terms outrank one
    assert hits[1].score == 100 + 10 * 2
    assert hits[2].clause_id == c2.id
    assert hits[2].score == 100 + 10 * 1
    assert all(h.score > 0 for h in hits)


def test_snippet_is_exact_substring_at_absolute_offsets():
    c0 = _clause("1. Confidentiality\nEach party shall keep confidential information secret.", 0)
    c1 = _clause("2. Term\nThis agreement shall remain in effect for two years.", 1)
    joined = _version_text([c0, c1])
    hits = rank_clauses([c0, c1], "confidential information secret")
    assert len(hits) == 1
    hit = hits[0]
    assert hit.match_kind == "exact_phrase"
    # Snippet is an exact substring of the stored text_content...
    rel_start = hit.match_start_char - hit.start_char
    rel_end = hit.match_end_char - hit.start_char
    assert hit.text_content[rel_start:rel_end] == hit.snippet
    assert hit.snippet in hit.text_content
    # ...and the absolute offsets slice the same span out of the
    # version-level concatenated text (the verifier's check).
    assert joined[hit.match_start_char : hit.match_end_char] == hit.snippet
    assert hit.start_char <= hit.match_start_char < hit.match_end_char <= hit.end_char


def test_term_match_span_is_earliest_matched_term():
    clause = _clause("Rent is due monthly. Pay rent on the first day.", 0)
    hits = rank_clauses([clause], "pay rent monthly")
    assert len(hits) == 1
    # All three terms match (all_terms); the span is the earliest
    # matched term ("rent" in "Rent is due ...").
    assert hits[0].match_kind == "all_terms"
    assert hits[0].snippet == "Rent"
    assert hits[0].matched_terms == ("monthly", "pay", "rent")


def test_no_stemming_no_stopword_removal():
    # Whole-word matching, stated limit (docs/m3/05 §2.5):
    # "contributions" does not match "contribute", "governed" does
    # not match "governing" — and "of" still counts as a term.
    clause = _clause("Each Party must contribute to the Joint Venture.", 0)
    assert rank_clauses([clause], "contributions") == []
    assert rank_clauses([clause], "governed laws") == []
    hits = rank_clauses([clause], "joint venture contribute")
    assert len(hits) == 1
    assert hits[0].match_kind == "all_terms"


def test_determinism_byte_identical_json():
    c0 = _clause("The buyer must pay rent monthly in advance.", 0)
    c1 = _clause("The seller must pay the fee on delivery.", 1)
    c2 = _clause("Any dispute goes to arbitration.", 2)

    def run() -> str:
        hits = rank_clauses([c2, c0, c1], "must pay rent")
        return json.dumps(
            [
                {
                    "id": str(h.clause_id),
                    "score": h.score,
                    "match_kind": h.match_kind,
                    "matched_terms": list(h.matched_terms),
                    "match_start_char": h.match_start_char,
                    "match_end_char": h.match_end_char,
                    "snippet": h.snippet,
                }
                for h in hits
            ],
            sort_keys=True,
        )

    assert run() == run()


def test_metric_functions_against_hand_computed_cases():
    # Ranked: [relevant, irrelevant, relevant]. Relevant = {a, c}.
    ranked = ["a", "x", "c"]
    relevant = {"a", "c"}
    assert recall_at_k(ranked, relevant, 5) == 1.0
    assert recall_at_k(ranked, relevant, 1) == 0.5
    assert recall_at_k(ranked, relevant, 2) == 0.5
    assert reciprocal_rank(ranked, relevant) == 1.0
    # DCG@10 = 1/log2(2) + 1/log2(4) = 1 + 0.5 = 1.5; IDCG for two
    # relevant = 1/log2(2) + 1/log2(3) ≈ 1.6309 → nDCG ≈ 0.9197.
    assert ndcg_at_k(ranked, relevant, 10) == pytest.approx(0.9197207891481876)
    # First relevant at rank 3, second at rank 4 → MRR contribution
    # 1/3; nDCG: DCG = 1/log2(4) + 1/log2(5); IDCG (2 relevant) =
    # 1 + 1/log2(3) → ≈ 0.5706.
    ranked2 = ["x", "y", "a", "c"]
    assert reciprocal_rank(ranked2, relevant) == pytest.approx(1 / 3)
    assert ndcg_at_k(ranked2, relevant, 10) == pytest.approx(0.5706417189553201)
    # No relevant ids → all zeros, never a division error.
    assert recall_at_k(ranked, set(), 5) == 0.0
    assert reciprocal_rank(ranked, set()) == 0.0
    assert ndcg_at_k(ranked, set(), 10) == 0.0
    # No relevant hit at all → MRR 0, nDCG 0, recall 0.
    assert reciprocal_rank(["x", "y"], relevant) == 0.0
    assert ndcg_at_k(["x", "y"], relevant, 10) == 0.0
    assert recall_at_k(["x", "y"], relevant, 5) == 0.0


def test_evaluate_queries_means_and_missing_ranking_failure():
    per_query = {"q1": ["a", "x"], "q2": ["x", "b"]}
    relevant = {"q1": {"a"}, "q2": {"b"}}
    metrics = evaluate_queries(per_query, relevant)
    assert metrics["queries"] == 2.0
    assert metrics["recall_at_5"] == 1.0
    assert metrics["mrr"] == pytest.approx((1.0 + 0.5) / 2)
    with pytest.raises(ValueError, match="missing rankings"):
        evaluate_queries({"q1": ["a"]}, relevant)
    with pytest.raises(ValueError, match="no query has any relevant"):
        evaluate_queries({"q1": []}, {"q1": set()})
