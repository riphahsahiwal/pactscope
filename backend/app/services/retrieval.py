"""Deterministic keyword + exact-text retrieval over clauses (M3-A,
docs/m3/05).

PURE ranking functions plus one thin service function. No I/O in the
ranking path, no network, no model, no TF-IDF, no new dependencies
(stdlib ``re`` + ``math`` only). The ranking function is defined in
docs/m3/05 §2 BEFORE this implementation; this module is that
definition in code.

Matching method (docs/m3/05 §3): Python token matching over the
clauses of ONE document version. The query never reaches SQL — it
is tokenized and matched in Python, so there is no injection
surface. The SQL layer only does authorization and scoping (the
same membership-join + RLS pattern as the clause list endpoint).

Contract text and the query are untrusted data, never instructions
(AGENTS.md rule 7): nothing in either can trigger a tool call, a
database action, or a privileged operation — this module only reads
them.

Coordinate system: match offsets are ABSOLUTE offsets in the
version-level concatenated text (``segmentation.join_pages``: page
rows joined in page order with a single ``"\\n"`` separator) — the
same system as the clause's own ``start_char``/``end_char``. The
snippet is always an exact substring of the stored ``text_content``.
"""

import math
import re
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.orm import Session

from app.auth.dependencies import CurrentUser
from app.core.errors import ApiError
from app.database.tenant import set_tenant_context
from app.repositories import clauses as clauses_repo
from app.repositories import documents as documents_repo

# Tier bases (docs/m3/05 §2.2–§2.3). The score is an integer ranking
# signal, not a probability and not a relevance judgement.
_TIER_EXACT_PHRASE = 300
_TIER_ALL_TERMS = 200
_TIER_ANY_TERM = 100
_PER_TERM = 10

#: Tokens are maximal runs of ASCII letters/digits (docs/m3/05
#: §2.1). Punctuation is a separator; non-ASCII letters split
#: tokens (stated limit, not a live defect — the corpora are ASCII).
_TOKEN_RE = re.compile(r"[a-z0-9]+")

#: The plain statement returned when a search matches nothing.
NO_MATCH_MESSAGE = "No clauses in this document version match the query."

_MATCH_KINDS = ("exact_phrase", "all_terms", "any_term")


def tokenize(text: str) -> list[str]:
    """Lower-cased ASCII word tokens of ``text``, in order."""
    return _TOKEN_RE.findall(text.lower())


def query_terms(query: str) -> list[str]:
    """Distinct query tokens, in order of first appearance.

    A repeated term counts once. An empty result means the query
    carried no searchable token (blank, or punctuation only).
    """
    seen: list[str] = []
    for token in tokenize(query):
        if token not in seen:
            seen.append(token)
    return seen


def _token_char_spans(text: str) -> list[tuple[str, int, int]]:
    """(token, start, end_exclusive) for every token in ``text``,
    with character offsets into ``text`` itself."""
    return [
        (match.group(0), match.start(), match.end()) for match in _TOKEN_RE.finditer(text.lower())
    ]


@dataclass(frozen=True)
class RankedHit:
    """One clause ranked against a query (pure value, no I/O).

    ``match_start_char`` / ``match_end_char`` are ABSOLUTE offsets
    in the version-level concatenated text; ``snippet`` is the exact
    substring of ``text_content`` at that span.
    """

    clause_id: UUID
    document_version_id: UUID
    clause_number: str | None
    heading: str | None
    clause_type: str
    text_content: str
    start_page: int
    end_page: int
    start_char: int
    end_char: int
    ordinal: int
    score: int
    match_kind: str
    matched_terms: tuple[str, ...]
    match_start_char: int
    match_end_char: int
    snippet: str


def rank_clauses(clauses: list, query: str) -> list[RankedHit]:
    """Rank ``clauses`` (one document version) against ``query``.

    ``clauses`` are clause-like objects with the ``Clause`` row
    fields (``id``, ``document_version_id``, ``clause_number``,
    ``heading``, ``clause_type``, ``text_content``, ``start_page``,
    ``end_page``, ``start_char``, ``end_char``, ``ordinal``).
    Returns the matching clauses only, ordered by score descending
    then ordinal ascending (docs/m3/05 §2.3). Deterministic: the
    result depends only on (clauses, query). Raises ValueError for
    a query with no searchable token.
    """
    terms = query_terms(query)
    if not terms:
        raise ValueError("query has no searchable terms")
    # Phrase matching uses the FULL token sequence (repeats kept):
    # "payment payment" must match two adjacent "payment" tokens,
    # not one. Coverage uses the distinct terms.
    full_tokens = tokenize(query)
    term_set = set(terms)
    ranked: list[RankedHit] = []
    for clause in clauses:
        spans = _token_char_spans(clause.text_content)
        tokens = [token for token, _s, _e in spans]
        token_set = set(tokens)
        matched = tuple(sorted(term for term in term_set if term in token_set))
        if not matched:
            continue
        # Exact phrase: the query's token sequence occurs
        # contiguously in the clause's token list. Single-token
        # queries can never be a phrase (docs/m3/05 §2.2).
        phrase_span: tuple[int, int] | None = None
        if len(full_tokens) >= 2:
            for index in range(len(tokens) - len(full_tokens) + 1):
                if tokens[index : index + len(full_tokens)] == full_tokens:
                    phrase_span = (spans[index][1], spans[index + len(full_tokens) - 1][2])
                    break
        if phrase_span is not None:
            tier = _TIER_EXACT_PHRASE
            kind = "exact_phrase"
            rel_start, rel_end = phrase_span
        else:
            # Earliest occurrence of any matched term; ties break
            # toward the longer term, then the alphabetically first
            # (deterministic; distinct tokens cannot start at the
            # same offset, but the rule is stated anyway).
            best_key: tuple[int, int, str] | None = None
            best_span: tuple[int, int] = (0, 0)
            matched_set = set(matched)
            for token, start, end in spans:
                if token in matched_set:
                    key = (start, -(end - start), token)
                    if best_key is None or key < best_key:
                        best_key = key
                        best_span = (start, end)
            assert best_key is not None  # matched is non-empty
            rel_start, rel_end = best_span
            if len(matched) == len(terms):
                tier = _TIER_ALL_TERMS
                kind = "all_terms"
            else:
                tier = _TIER_ANY_TERM
                kind = "any_term"
        ranked.append(
            RankedHit(
                clause_id=clause.id,
                document_version_id=clause.document_version_id,
                clause_number=clause.clause_number,
                heading=clause.heading,
                clause_type=clause.clause_type,
                text_content=clause.text_content,
                start_page=clause.start_page,
                end_page=clause.end_page,
                start_char=clause.start_char,
                end_char=clause.end_char,
                ordinal=clause.ordinal,
                score=tier + _PER_TERM * len(matched),
                match_kind=kind,
                matched_terms=matched,
                match_start_char=clause.start_char + rel_start,
                match_end_char=clause.start_char + rel_end,
                snippet=clause.text_content[rel_start:rel_end],
            )
        )
    ranked.sort(key=lambda hit: (-hit.score, hit.ordinal))
    return ranked


def search_clauses(
    db: Session,
    user: CurrentUser,
    version_id: UUID,
    query: str,
    *,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[RankedHit], int]:
    """Search one document version's clauses (tenant-authorized).

    Returns (page of ranked hits, total matching clauses before
    paging). Raises 404 for a version the caller cannot see, 422
    for a query with no searchable token. Scope is exactly one
    version — results never cross versions (docs/m3/05 §4).
    """
    terms = query_terms(query)
    if not terms:
        raise ApiError(422, "VALIDATION_ERROR", "The search query must contain a searchable term.")
    set_tenant_context(db, user.user_id)
    version = documents_repo.get_version(db, user.user_id, version_id)
    if version is None:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "The requested resource was not found.")
    # Load every clause of the version (paged through the
    # repository; versions hold tens of clauses for the M1 size
    # classes). The repository's membership join + RLS mean ranking
    # never sees a clause the caller may not see.
    clauses: list = []
    page_offset = 0
    while True:
        page = clauses_repo.list_clauses(
            db, user.user_id, version_id, limit=100, offset=page_offset
        )
        clauses.extend(page)
        if len(page) < 100:
            break
        page_offset += 100
    ranked = rank_clauses(clauses, query)
    return ranked[offset : offset + limit], len(ranked)


# ---------------------------------------------------------------------------
# Benchmark metrics (docs/m3/05 §7.2). Binary relevance only: a clause
# is relevant (gain 1) or not (gain 0). nDCG@10 uses binary gains;
# its ideal ordering is "all relevant clauses first".
# ---------------------------------------------------------------------------


def recall_at_k(ranked_ids: list[str], relevant_ids: set[str], k: int) -> float:
    """Relevant ids in the top ``k`` / all relevant ids (0.0 when
    there are no relevant ids — the query cannot be recalled)."""
    if not relevant_ids:
        return 0.0
    return len(set(ranked_ids[:k]) & relevant_ids) / len(relevant_ids)


def reciprocal_rank(ranked_ids: list[str], relevant_ids: set[str]) -> float:
    """1 / rank of the first relevant hit (1-based), or 0.0."""
    for index, clause_id in enumerate(ranked_ids):
        if clause_id in relevant_ids:
            return 1.0 / (index + 1)
    return 0.0


def ndcg_at_k(ranked_ids: list[str], relevant_ids: set[str], k: int = 10) -> float:
    """nDCG@k with binary gains. 0.0 when there are no relevant ids
    (no ideal ordering exists); 1.0 when every relevant id is ranked
    first, in any order among themselves."""
    if not relevant_ids:
        return 0.0
    top = ranked_ids[:k]
    dcg = sum(1.0 / math.log2(index + 2) for index, cid in enumerate(top) if cid in relevant_ids)
    ideal_count = min(len(relevant_ids), k)
    idcg = sum(1.0 / math.log2(index + 2) for index in range(ideal_count))
    return dcg / idcg if idcg else 0.0


def evaluate_queries(
    per_query_ranked_ids: dict[str, list[str]], relevant_by_query: dict[str, set[str]]
) -> dict[str, float]:
    """Mean Recall@5, Recall@10, MRR, nDCG@10 over the queries.

    Every query in ``relevant_by_query`` must appear in
    ``per_query_ranked_ids`` (a missing ranking is a harness
    failure, not a zero). Queries with no relevant ids are
    excluded from the means and counted separately.
    """
    missing = set(relevant_by_query) - set(per_query_ranked_ids)
    if missing:
        raise ValueError(f"missing rankings for queries: {sorted(missing)}")
    scored = [qid for qid, rel in relevant_by_query.items() if rel]
    if not scored:
        raise ValueError("no query has any relevant clause")
    n = len(scored)
    return {
        "queries": float(n),
        "recall_at_5": sum(
            recall_at_k(per_query_ranked_ids[qid], relevant_by_query[qid], 5) for qid in scored
        )
        / n,
        "recall_at_10": sum(
            recall_at_k(per_query_ranked_ids[qid], relevant_by_query[qid], 10) for qid in scored
        )
        / n,
        "mrr": sum(
            reciprocal_rank(per_query_ranked_ids[qid], relevant_by_query[qid]) for qid in scored
        )
        / n,
        "ndcg_at_10": sum(
            ndcg_at_k(per_query_ranked_ids[qid], relevant_by_query[qid], 10) for qid in scored
        )
        / n,
    }
