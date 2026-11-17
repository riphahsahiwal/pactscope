# Merge Notes

**Source packages:** `files.zip` (Set A) and `Commercial_Contract_Analysis_Documentation_Pack.zip` (Set B).  
**Merged baseline date:** 17 November 2026.

## Merge method

The two packages contained the same 12 core Markdown documents. This pack is a curated consolidation, not a blind concatenation. Set B was used as the architectural and status baseline because it is more careful about what is selected, proposed, unverified, or still TBD. Set A supplied additional detail where it strengthened the specification without contradicting that baseline.

## Material retained from Set A

- Stronger problem framing and cross-clause examples.
- More detailed personas and an expanded feature inventory.
- Initial research metrics and baseline/ablation comparisons.
- Detailed clause, evidence-span, and relationship requirements.
- More specific document-review UI, states, accessibility, and design-token proposals.
- Windows PowerShell setup and troubleshooting notes.
- Detailed engineering-agent guardrails and evidence-verification rules.

## Conflicts resolved

| Topic | Consolidated decision |
|---|---|
| Authentication | Supabase Auth is the selected direction. Do not create a parallel custom password/refresh-token identity system. |
| Database and storage | Dedicated Supabase PostgreSQL is the selected direction. Private Supabase Storage is a candidate, not a final decision. A private object-storage alternative remains possible. |
| Local-first privacy | The product may use managed cloud database/storage. Therefore it cannot promise that documents never leave the local machine. External model calls remain disabled unless explicitly approved; local Ollama is optional and benchmark-dependent. |
| PayableFix | Reuse only owner-authorized visual/convention references after inspection. Never reuse its data, database, storage, auth, secrets, or deployment. Exact tokens remain unverified. |
| Dataset licenses | No blanket license claim is retained. CUAD, ContractNLI, ACORD, and other data must be reviewed individually before use or redistribution. |
| Scope | Build vertical slices. OCR, comparison, editable playbooks, jurisdiction-specific analysis, external integrations, and negotiation drafting are deferred or research-dependent. The clause graph remains a core research objective, phased after reliable ingestion and evidence handling. |
| Status | All implementation, deployment, command, endpoint, test, and benchmark claims remain unverified until proven from the actual repository and test output. |

## Decisions that still require owner/reviewer input

- Supabase region/plan and approval to store confidential contracts there.
- Final storage provider and retention/deletion policy.
- Whether MVP is single-user or supports organization collaboration.
- Maximum file size/page count and processing limits.
- Approved clause taxonomy, risk categories, severity rubric, and legal review process.
- Dataset and model licenses/terms.
- Embedding model, local LLM, queue/worker technology, and hosting topology.
- Exact Figma/PayableFix references, after repository/design inspection.

## Important caveat

This merge improves consistency and reduces contradictions in the documentation. It does not verify legal correctness, benchmark validity, provider capabilities, implementation feasibility, or code quality. Those require expert review, current provider checks, and working prototype tests.
