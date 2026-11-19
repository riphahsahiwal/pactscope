"""Retrieval benchmark (M3-A, docs/m3/05 §7).

Runs the labelled query set (``m3-retrieval-1``) against the frozen
TEST split of the ``m2c-eval-1`` corpus and prints Recall@5,
Recall@10, MRR, and nDCG@10 (binary gains). No network, no
database, no randomness: the harness loads the frozen manifest +
``queries.json`` from disk and ranks in memory.

The numbers are MEASUREMENTS, not gates — no pass/fail threshold
is set on them. The test fails only if the harness cannot
reproduce them: corpus/query integrity checks (every query targets
a TEST-split contract, every relevant clause id exists in that
contract's corpus, every query has ≥ 1 relevant clause) and a
determinism check (two runs produce byte-identical metric output).

Run explicitly with output shown::

    cd backend
    TMPDIR=$PWD/../tmp .venv/bin/python -m pytest \\
        tests/evaluation/test_retrieval_benchmark.py -v -s
"""

import json
import uuid
from pathlib import Path
from types import SimpleNamespace

from app.services.retrieval import evaluate_queries, rank_clauses

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
MANIFEST_PATH = FIXTURES / "m2c-eval" / "manifest.json"
QUERIES_PATH = FIXTURES / "m3-retrieval" / "queries.json"
DATASET_VERSION = "m2c-eval-1"
QUERY_DATASET = "m3-retrieval-1"


def _uuid_for(name: str) -> uuid.UUID:
    """A deterministic UUID for a manifest clause/contract id (the
    ranker works with UUID ids; the mapping back to manifest ids is
    by this function, so it is invertible in the harness)."""
    return uuid.uuid5(uuid.NAMESPACE_URL, f"pactscope://m3-retrieval/{name}")


def load_corpus() -> dict[str, list[SimpleNamespace]]:
    """TEST-split contracts → clause-like objects from the frozen
    manifest (``expected_text`` + stored offsets — the gold text,
    not re-segmented output, so the benchmark measures retrieval
    alone)."""
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert manifest["dataset_version"] == DATASET_VERSION, manifest.get("dataset_version")
    corpus: dict[str, list[SimpleNamespace]] = {}
    for contract_id in manifest["splits"]["test"]:
        version_id = _uuid_for(contract_id)
        clauses = []
        for clause in manifest["contracts"][contract_id]["clauses"]:
            clauses.append(
                SimpleNamespace(
                    id=_uuid_for(clause["id"]),
                    document_version_id=version_id,
                    clause_number=clause.get("clause_number"),
                    heading=clause.get("heading"),
                    clause_type=clause["label"],
                    text_content=clause["expected_text"],
                    start_page=clause["start_page"],
                    end_page=clause["end_page"],
                    start_char=clause["start_char"],
                    end_char=clause["end_char"],
                    ordinal=clause["ordinal"],
                    manifest_id=clause["id"],
                )
            )
        corpus[contract_id] = clauses
    return corpus


def load_queries() -> dict:
    """The labelled query set, with its provenance header."""
    queries = json.loads(QUERIES_PATH.read_text(encoding="utf-8"))
    assert queries["dataset"] == QUERY_DATASET, queries.get("dataset")
    return queries


def run_benchmark() -> dict:
    """One benchmark run: per-query ranked ids + aggregate metrics.

    Returns a JSON-serializable report (deterministic: same inputs
    → byte-identical ``json.dumps`` output). Raises AssertionError
    on any corpus/query integrity failure — a harness failure, not
    a zero score.
    """
    corpus = load_corpus()
    query_file = load_queries()
    test_contracts = set(corpus)
    per_query_ranked: dict[str, list[str]] = {}
    relevant_by_query: dict[str, set[str]] = {}
    per_query: dict[str, dict] = {}
    for query in query_file["queries"]:
        qid = query["id"]
        contract_id = query["contract_id"]
        assert contract_id in test_contracts, f"{qid}: {contract_id} is not a TEST contract"
        clauses = corpus[contract_id]
        by_manifest_id = {clause.manifest_id: clause for clause in clauses}
        relevant = query["relevant_clause_ids"]
        assert relevant, f"{qid}: no relevant clause"
        for clause_id in relevant:
            assert clause_id in by_manifest_id, f"{qid}: relevant {clause_id} not in corpus"
        hits = rank_clauses(clauses, query["text"])
        # Map ranked hits back to manifest ids via the clause objects.
        ranked_manifest_ids: list[str] = []
        id_to_manifest = {clause.id: clause.manifest_id for clause in clauses}
        for hit in hits:
            ranked_manifest_ids.append(id_to_manifest[hit.clause_id])
        per_query_ranked[qid] = ranked_manifest_ids
        relevant_by_query[qid] = set(relevant)
        first_relevant = next(
            (index + 1 for index, cid in enumerate(ranked_manifest_ids) if cid in set(relevant)),
            None,
        )
        per_query[qid] = {
            "contract_id": contract_id,
            "query": query["text"],
            "relevant_clause_ids": sorted(relevant),
            "rank_of_first_relevant": first_relevant,
            "top_5": ranked_manifest_ids[:5],
        }
    metrics = evaluate_queries(per_query_ranked, relevant_by_query)
    return {
        "dataset": QUERY_DATASET,
        "corpus": query_file["corpus"],
        "relevance_model": query_file["relevance_model"],
        "metrics": metrics,
        "per_query": per_query,
    }


def test_retrieval_benchmark_reproducible_and_reported():  # type: ignore[no-untyped-def]
    """Run the benchmark twice (reproducibility) and print the
    report (metrics are measurements, not gates — nothing here
    asserts a threshold on them)."""
    first = run_benchmark()
    second = run_benchmark()
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    metrics = first["metrics"]
    assert int(metrics["queries"]) == 41
    assert first["corpus"]["clause_count"] == 58
    print()
    print("M3-A retrieval benchmark (m3-retrieval-1 over m2c-eval-1 TEST split)")
    print(f"  queries: {int(metrics['queries'])}  corpus clauses: 58 across 4 contracts")
    print(f"  Recall@5:  {metrics['recall_at_5']:.4f}")
    print(f"  Recall@10: {metrics['recall_at_10']:.4f}")
    print(f"  MRR:       {metrics['mrr']:.4f}")
    print(f"  nDCG@10:   {metrics['ndcg_at_10']:.4f} (binary gains)")
    print("  per-query rank of first relevant hit:")
    for qid, detail in first["per_query"].items():
        print(f"    {qid}: rank {detail['rank_of_first_relevant']}  ({detail['query']})")
