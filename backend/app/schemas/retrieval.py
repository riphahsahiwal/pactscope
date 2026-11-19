"""Pydantic schemas for deterministic clause retrieval (M3-A,
docs/m3/05).

A retrieval hit carries the stored clause row's identifying fields
plus the retrieval fields (``score``, ``match_kind``,
``matched_terms``, absolute match offsets, ``snippet``). It
deliberately does NOT reuse ``ClauseOut``: the ranker works from
the clause row fields it needs, and the hit must not invent
values it does not carry (parent id, confidence, classifier
version, created timestamp). The snippet is always an exact
substring of the stored ``text_content`` — never generated or
paraphrased. Cross-tenant searches return 404 and never leak
another tenant's text (same pattern as the clause endpoints).
"""

from uuid import UUID

from pydantic import BaseModel, Field


class RetrievalHitOut(BaseModel):
    """One ranked clause hit, with its exact match reference.

    ``match_start_char`` / ``match_end_char`` are ABSOLUTE offsets
    in the version-level concatenated text (``segmentation.join_pages``),
    the same coordinate system as ``start_char``/``end_char`` — so a
    hit is verifiable by the same check workstream C's evidence
    verifier applies to any evidence span. ``snippet`` equals
    ``text_content[match_start_char - start_char :
    match_end_char - start_char]``.
    """

    id: UUID
    document_version_id: UUID
    clause_number: str | None = None
    heading: str | None = None
    clause_type: str
    text_content: str
    start_page: int
    end_page: int
    start_char: int
    end_char: int
    ordinal: int
    score: int
    match_kind: str
    matched_terms: list[str] = Field(default_factory=list)
    match_start_char: int
    match_end_char: int
    snippet: str

    model_config = {"from_attributes": True}


class RetrievalSearchOut(BaseModel):
    """Ranked search results over one document version's clauses."""

    document_version_id: UUID
    query: str
    items: list[RetrievalHitOut] = Field(default_factory=list)
    total: int = 0
    # Set only when there are zero matches (docs/m3/05 §5): the
    # plain statement "No clauses in this document version match
    # the query."; otherwise null.
    message: str | None = None
