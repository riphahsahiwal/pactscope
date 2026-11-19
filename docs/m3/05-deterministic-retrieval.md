# M3-A: Deterministic Retrieval Baseline

Workstream D — keyword + exact-text retrieval over segmented clauses.
Status: **implemented** (service `backend/app/services/retrieval.py`,
endpoint `GET /documents/{version_id}/clauses/search`); benchmark
measured, not gated (see §7).

## 1. What retrieval is for

A reviewer looking at one document version wants the clauses that
answer a question — "where is the late-payment interest clause?" —
without reading the whole contract. Retrieval returns ranked clause
hits with exact source references, so a hit can be verified against
the stored text (workstream C's evidence verifier) and so the
reviewer never has to trust a paraphrase. It is a **baseline**:
keyword + exact-text matching only. No embeddings, no vector search,
no hosted search service, no LLM inference, no TF-IDF touch, no new
dependencies (stdlib + SQLAlchemy only, CPU-trivial).

## 2. Ranking function (defined BEFORE implementation)

Matching is over the stored `text_content` of the clauses of ONE
document version (see §4 for the scope decision). The query is
tokenized; every clause is scored; clauses with no match are
excluded; the rest are ordered by score, then by clause ordinal.

### 2.1 Tokenization and normalization

- **Case folding:** `str.lower()` on both query and clause text.
  `Confidential` and `confidential` are the same token.
- **Tokens:** `re.findall(r"[a-z0-9]+", text.lower())` — maximal
  runs of ASCII letters/digits. Punctuation is a separator, never
  part of a token: `ground-floor` is two tokens (`ground`,
  `floor`); `members'` is `members`; `1,500,000` is `1`, `500`,
  `000`. Non-ASCII letters (e.g. `é`) do NOT form tokens — they
  split them. The synthetic corpora are ASCII, so this is a stated
  limit, not a live defect (see §2.5).
- **Query terms:** the distinct tokens of the query, in order of
  first appearance. A repeated term counts once for coverage.
  Phrase matching (§2.2) uses the full token sequence, repeats
  kept, so `payment payment` must match two adjacent `payment`
  tokens, not one.
- **Phrase matching** is on **token sequences**, not on raw
  substrings: the query's token sequence must occur as a contiguous
  subsequence of the clause's token list. This makes phrase
  matching immune to line breaks, extra whitespace, and
  punctuation in the stored text, and it prevents the substring
  trap where `pay` would "match" inside `payment`.

### 2.2 Match tiers (highest first)

| Tier | Name | Condition | Base |
|---|---|---|---|
| 3 | `exact_phrase` | The query has ≥ 2 tokens and its token sequence occurs contiguously in the clause's token list | 300 |
| 2 | `all_terms` | Every distinct query term occurs as a whole token in the clause | 200 |
| 1 | `any_term` | At least one distinct query term occurs as a whole token in the clause | 100 |
| 0 | no match | No query term occurs | — (excluded) |

A single-token query can never be `exact_phrase` (a one-token
"phrase" is just a term); it is `all_terms` when the term occurs,
which for one term is the same condition as `any_term`.

### 2.3 Score and ordering

```
matched_terms = distinct query terms occurring as whole tokens in the clause
score = tier_base + 10 * len(matched_terms)
```

The score is an integer. It is monotone in tier first, then in
term coverage: an `exact_phrase` hit always outranks an
`all_terms` hit, which always outranks an `any_term` hit, and
within a tier a hit matching more distinct query terms outranks
one matching fewer. The score is a **ranking signal, not a
probability and not a relevance judgement** (RULES.md §7): a
higher score means "more of the query matched, more exactly", not
"more legally relevant".

Ordering is total and deterministic:

1. `score` descending.
2. `ordinal` ascending (the clause's position in the version —
   the stable tie-break; two clauses with the same score always
   come back in document order).
3. Nothing else. No randomness, no wall-clock, no database row
   order: the candidate set is sorted in Python by the key above
   after being loaded in ordinal order, so the result depends only
   on (version clauses, query).

Pagination (`limit`/`offset`) applies **after** ranking, so page
boundaries are stable for a fixed query.

### 2.4 Match span and snippet

Every hit carries the exact span of the match, as **absolute
offsets in the version-level concatenated text** — the same
coordinate system as the clause's own `start_char`/`end_char`
(`segmentation.join_pages`: page rows joined in page order with a
single `"\n"` separator):

- `exact_phrase`: the span of the matched token sequence (first
  token start → last token end).
- `all_terms` / `any_term`: the earliest occurrence of any matched
  term; ties (two terms starting at the same offset — impossible
  for distinct tokens, but stated for completeness) break toward
  the longer term, then the alphabetically first term.

`match_start_char` / `match_end_char` are absolute; the snippet is
`text_content[match_start_char - start_char :
match_end_char - start_char]` — always the stored text or an exact
substring of it, never generated or paraphrased. The invariant
`concatenated_text[match_start_char:match_end_char] == snippet`
holds by construction and is asserted in tests.

### 2.5 Stated limits of the matching method

- **No stemming.** `contributions` does not match `contribute`;
  `governed` does not match `governing`; `laws` does not match
  `law`. Whole-word matching is exact by design (it is what makes
  the baseline explainable), and the benchmark (§7) shows where it
  costs recall. A stemmer is a future milestone, not a silent fix.
- **No stopword removal.** Every query term counts, including
  `the`, `of`, `by`. This is deliberate: in legal text there is no
  safe stopword list (a term that is noise in one clause is the
  operative word in another — `by` in "delivered by hand"), and
  dropping terms would make `all_terms` silently weaker than the
  user asked for. The cost is that a query padded with common
  words needs all of them to reach `all_terms`; it still matches
  at `any_term` with the coverage count visible in the score.
- **ASCII tokens only** (`[a-z0-9]+`). Non-ASCII letters split
  tokens. All corpora in this project are ASCII; a non-ASCII
  contract would still retrieve (its ASCII words match), but a
  query term containing non-ASCII letters would tokenize away.
- **No synonyms, no semantic match.** `end` does not match
  `terminate`. The baseline finds what the words say, nothing
  more.
- **Per-version corpus.** Ranking loads every clause of the
  version into memory (tens of clauses for the M1 size classes).
  If a version ever held thousands of clauses this would need a
  SQL-side pre-filter; that is out of scope for M3-A.

## 3. Matching method decision

**Python token matching over clause text** (load the version's
clauses, tokenize and rank in Python), NOT SQL `ILIKE` / `LIKE`
patterns.

Reasons, recorded before implementation:

1. The tiered ranking (phrase > all-terms > any-term, plus a
   coverage count) is a small pure function over token lists. In
   SQL it would be a per-term `ILIKE` disjunction plus a
   hand-rolled scoring expression — harder to read, harder to
   test, and still not indexable without a full-text-search
   extension.
2. The per-version corpus is small (tens of clauses). Loading it
   and ranking in Python is CPU-trivial and keeps the ranking
   logic unit-testable without a database.
3. No new dependency and no Postgres extension beyond what the
   project already has. SQL `ILIKE` would also have needed
   escaping of `%`/`_` in user input (the query is untrusted
   data); Python token matching has no injection surface at all —
   the query never reaches SQL.
4. Determinism is easier to prove in Python: one sort key, no
   query-planner order dependence.

The SQL layer still does the authorization and scoping work: the
repository loads only clauses of the requested version that the
caller may see (membership join + RLS, the same pattern as the
clause list endpoint). Ranking never sees a clause the caller is
not allowed to see.

## 4. Scope decision

**Default (and only) scope in M3-A: one document version.**

`GET /documents/{version_id}/clauses/search?q=...` searches the
clauses of exactly that version. Results never cross versions:
a query scoped to version A returns no clause from version B,
even when B belongs to the same contract and the same tenant
(tested explicitly — see §6).

**No contract-scoped search in M3-A.** The task allowed it as an
explicit opt-in; it is NOT implemented. Rationale: a
contract-scoped search would mix clauses from different versions
of the same contract, and a hit would then need its version
disambiguated in every consumer (viewer, verifier, report) — a
cross-version identity question that belongs to the M3-B risk /
report design, not to this baseline. If a later milestone adds
it, it must be an explicit parameter (e.g. `scope=contract`),
default off, with the version of every hit shown. The endpoint
takes no scope parameter today, so there is no silent
cross-version behaviour to discover later.

## 5. Endpoint and hit shape

```
GET /api/v1/documents/{version_id}/clauses/search?q=...&limit=20&offset=0
```

- Auth: required; no token → 401. Cross-tenant version → 404
  with no leak (same pattern as the clause list endpoint:
  membership check first, then load).
- `q`: required, non-blank after stripping; blank → 422.
  `limit` 1–100 (default 20), `offset` ≥ 0 (default 0).
- Response: `document_version_id`, the echoed `query`, `items`
  (ranked hits), `total` (all matching clauses, before paging),
  and `message` — set only when there are zero matches, to the
  plain statement "No clauses in this document version match the
  query."; otherwise `null`.

A hit is a `ClauseOut` plus the retrieval fields:

| Field | Meaning |
|---|---|
| `id`, `document_version_id`, `clause_number`, `heading`, `clause_type`, `text_content`, `start_page`, `end_page`, `start_char`, `end_char`, `ordinal` | The stored clause row, exactly as `GET /clauses/{id}` returns it |
| `score` | Integer ranking score (§2.3) |
| `match_kind` | `exact_phrase` / `all_terms` / `any_term` |
| `matched_terms` | Distinct matched query terms, sorted alphabetically (deterministic) |
| `match_start_char`, `match_end_char` | Absolute offsets in the version concatenated text (§2.4) |
| `snippet` | Exact substring of `text_content` at the match span (§2.4) |

### 5.1 Alignment with workstream C (evidence verifier)

At the time this workstream started, workstream C's
`docs/m3/03-evidence-verifier.md` did not exist yet, so the hit
shape was defined from the `Clause` row fields
(`id`, `document_version_id`, `start_page`, `end_page`,
`start_char`, `end_char`, `text_content`) — the same fields the
verifier must check. C's document appeared during this run and
was checked afterwards (read-only; no C file touched): its
`EvidenceReference` is (`document_version_id`, `clause_id`,
`source_page` = the clause's `start_page`, `start_char`,
`end_char` — absolute offsets into the version-level
concatenated text). The hit carries every one of those fields,
and its match span (`match_start_char`/`match_end_char`) is in
the same absolute coordinate system, so a retrieved hit is
verifiable by the same check the verifier applies to any
evidence span: `concatenated_text[match_start_char:
match_end_char] == snippet`, with `source_page` for the match
being the page holding `match_start_char` (within the clause's
`start_page`–`end_page` range). No separate reference shape is
needed and no field renaming is required — the only difference
is naming (`id` vs `clause_id`), which the verifier's
`build_reference` step already bridges when constructing a
reference from a stored clause row.

### 5.2 What retrieval never does

- Never returns a fabricated snippet: `snippet` is always an
  exact substring of the stored `text_content`.
- Never returns a single forced answer for an ambiguous query:
  every matching clause is returned as a ranked candidate with
  its score and match kind; the caller decides.
- Never invents a zero-result explanation: zero matches is an
  empty list plus the plain statement in `message`.
- Never treats the query as instructions (AGENTS.md rule 7):
  the query is tokenized and matched, never executed; it cannot
  trigger a tool call, a database action, or a privileged
  operation. Contract text is likewise data, never instructions.

## 6. Tests

- **Unit** (`backend/tests/unit/test_retrieval.py`): ranking
  tiers and ordering, tie-breaking by ordinal, zero results,
  ambiguous results (several candidates with scores, no forced
  single answer), snippet exactness (snippet is a substring of
  `text_content` and equals the absolute-offset slice), single-
  token queries, blank query rejection, determinism (same inputs
  twice → byte-identical JSON), and the metric functions
  (Recall@k, MRR, nDCG@10) against hand-computed cases.
- **API** (`backend/tests/api/test_retrieval_endpoints.py`):
  401 without a token; cross-tenant version → 404 with no text
  leak; cross-document boundary (version A search returns no
  clause from version B of the same contract/tenant); happy path
  with ranking order asserted; zero-result message; blank `q` →
  422; determinism over HTTP (same request twice → identical
  body); pagination after ranking.
- **Benchmark** (`backend/tests/evaluation/test_retrieval_benchmark.py`):
  runs the labelled query set against the frozen corpus and
  prints the metrics (§7). No pass/fail threshold on the numbers
  themselves — they are measurements, not gates — but the test
  fails if the harness cannot reproduce them (corpus/query
  integrity checks, determinism check).

## 7. Benchmark

### 7.1 Corpus and query set

- **Corpus:** the TEST split of the frozen `m2c-eval-1` corpus
  (`backend/tests/fixtures/m2c-eval/manifest.json`, dataset
  version `m2c-eval-1`): 4 contracts, 58 clauses
  (`m2c-jv-01` 17, `m2c-lease-01` 16, `m2c-sponsorship-01` 12,
  `m2c-warehousing-01` 13). Each contract is one retrieval scope
  (one document version), matching the endpoint's version scope.
  Clause text is the manifest's `expected_text` with its stored
  offsets — the frozen gold text, not re-segmented output, so the
  benchmark measures retrieval alone, not segmentation.
- **Query set:** `backend/tests/fixtures/m3-retrieval/queries.json`
  — 41 queries, authored separately from the clause text as
  reviewer-style questions (e.g. "overdue amounts bear interest
  two per cent"), each labelled with the contract it targets and
  its relevant clause ids. Provenance is recorded in the file
  header: queries were written by reading the gold clause texts
  only to judge relevance, never copied verbatim from a clause
  (one query is a deliberate exact-phrase probe and is marked as
  such). Contract-level split: queries target TEST-split
  contracts only; no DEV-split contract is queried (AGENTS.md
  rule 12 — splits grouped by contract).
- **Relevance model:** binary. A clause is relevant (gain 1) or
  not (gain 0); there is no graded relevance, so nDCG@10 is
  reported with binary gains and its ideal ordering is "all
  relevant clauses first, in rank order". This is stated, not
  invented: no graded judgements were collected.

### 7.2 Metrics

For each query, the ranked list is cut at k over its own
contract's clauses. Recall@k = relevant retrieved in the top k /
all relevant for that query. MRR = mean over queries of
1 / rank of the first relevant hit (0 if none in the list).
nDCG@10 = DCG@10 / IDCG@10 with binary gains,
DCG = Σ rel_i / log2(i + 2) for ranks i = 0..9, IDCG the same sum
over the ideal ordering (all relevant first). Reported as means
over the 41 queries. The harness also prints per-query ranks so
a miss can be traced to a query, not just an average.

### 7.3 Results

Run 2026-11-19 (reproduced twice, byte-identical):
`TMPDIR=$PWD/../tmp .venv/bin/python -m pytest
tests/evaluation/test_retrieval_benchmark.py -v -s` — 1 passed.

| Metric | Value |
|---|---|
| Queries | 41 |
| Corpus clauses (TEST split) | 58 across 4 contracts |
| Recall@5 | **1.0000** |
| Recall@10 | **1.0000** |
| MRR | **0.9878** |
| nDCG@10 (binary gains) | **0.9897** |

Every query recalls all of its relevant clauses within the top 5,
and 40 of 41 queries have their first relevant hit at rank 1. The
two imperfect queries both trace to the stated whole-word limit
(§2.5), not to a ranking bug:

- **q-jv-06** ("governing law New South Wales", nDCG@10 0.6309):
  the relevant clause `m2c-jv-01-c15` ranks 2nd, behind the
  definitions clause `c01`. Neither clause matches `governing` or
  `law` as whole words (`governed`, `laws` in the text), so both
  match exactly the same three terms (`new`, `south`, `wales`)
  and the ordinal tie-break puts `c01` first. A stemmer would fix
  this one; the baseline does not have one, by design.
- **q-jv-01** ("joint venture contributions cash", nDCG@10 0.9469):
  all three relevant clauses are in the top 5, but `c05` (further
  funding) ranks 5th: it matches only `joint` + `venture`
  (`contribute`, not `contributions`), tying with the definitions
  clauses `c01`/`c02`, which win the ordinal tie-break.

Reading: the baseline is strong on this synthetic set because the
queries were authored with the corpus's vocabulary in mind — these
numbers describe the baseline on reviewer-style queries over short
synthetic contracts, not on arbitrary user wording. They are
measurements for the next milestone to beat, not a claim that
keyword retrieval is "solved".

### 7.4 Reproducing

```bash
cd ~/workspace/pactscope/backend
TMPDIR=$PWD/../tmp .venv/bin/python -m pytest tests/evaluation/test_retrieval_benchmark.py -v -s
```

No network, no database, no randomness: the harness loads the
frozen manifest + `queries.json` from disk and ranks in memory.
The test asserts the run is reproducible (two runs produce
byte-identical metric output) and fails if any query references
a contract or clause id that is not in the corpus.

## 8. Open items

- **Stemming / morphology** (§2.5): the benchmark's misses are
  dominated by whole-word limits (`contributions` vs
  `contribute`, `governed` vs `governing`). A future milestone
  may add a light stemmer; it must be a versioned change to the
  ranking function with the benchmark re-run, not a silent tweak.
- **Contract-scoped search**: not implemented (§4); needs a
  cross-version hit-identity decision first.
- **Non-ASCII queries**: tokenization is ASCII-only (§2.5).
- **Scale**: per-version in-memory ranking; revisit if a version
  ever holds thousands of clauses (§2.5).
