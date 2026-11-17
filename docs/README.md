# Commercial Contract Analysis & Risk Intelligence System

**Context-aware contract review with evidence-grounded findings and explainable clause relationships.**

> **Project status:** Consolidated documentation baseline dated 17 November 2026. This is a proposed specification, not evidence that the application has been implemented or tested.

## Overview

The system is intended to help legal and commercial reviewers inspect English-language commercial agreements. It will extract and organize clauses, retrieve related context, identify potential review issues, visualize relationships between clauses, preserve source evidence, and produce a human-reviewable report.

The central research question is whether modelling relationships between clauses improves the identification and explanation of contract risks compared with clause-by-clause analysis alone.

**Research/FYP title:** *Context-Aware Commercial Contract Risk Analysis Using Hybrid Retrieval-Augmented Generation and Explainable Clause Dependency Graphs.*

This is decision-support software, not legal advice. Findings are prompts for qualified human review, not conclusions about legality, enforceability, or compliance.

## Intended initial scope

- English-language text-based PDF and DOCX documents.
- Initial contract types: NDAs, commercial service agreements, and vendor/supply agreements.
- Page-aware extraction, clause segmentation, baseline classification, hybrid retrieval, evidence-linked findings, a typed clause dependency graph, reviewer decisions, and report export.
- CPU-first development with no mandatory paid API or GPU inference.
- Private project, separate from PayableFix in repository, database, storage, authentication configuration, secrets, and deployment.

Pakistan-specific legal analysis is not claimed. It requires validated primary legal sources and qualified local legal review before inclusion.

## Proposed technology baseline

| Layer | Baseline | Status |
|---|---|---|
| Web UI | Next.js, React, TypeScript, Tailwind CSS, shadcn/ui, Lucide | Selected direction; versions TBD |
| Document viewer | PDF.js / React PDF | Proposed |
| Graph UI | React Flow | Proposed |
| API | Python + FastAPI + Pydantic | Selected direction |
| Database | Dedicated Supabase PostgreSQL project | Selected direction; configuration TBD |
| Authentication | Supabase Auth | Selected direction |
| Vector search | pgvector | Proposed; extension availability must be confirmed |
| Private file storage | Supabase Storage private bucket or equivalent | Candidate; final decision TBD |
| Parsing | pypdf, pdfplumber, python-docx | Proposed |
| NLP / ML | scikit-learn, Sentence Transformers, optional spaCy | Proposed; benchmark before fixing models |
| Graph analysis | NetworkX | Proposed |
| Local LLM | Ollama, optional and model-dependent | Optional; CPU feasibility must be measured |
| Testing | pytest, httpx, frontend component tests, Playwright | Proposed |

The architecture and decisions are explained in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Start here

1. Read [`docs/PRD.md`](docs/PRD.md) for scope and acceptance criteria.
2. Read [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) and [`docs/DATABASE.md`](docs/DATABASE.md) before creating the scaffold or migrations.
3. Read [`AGENTS.md`](AGENTS.md) before using AI coding agents.
4. Resolve the open decisions in the PRD before uploading real contracts or freezing the schema.
5. Follow [`docs/SETUP.md`](docs/SETUP.md) after the repository scaffold and package manifests exist.

## Documentation map

| File | Purpose |
|---|---|
| [`AGENTS.md`](AGENTS.md) | Operating rules for AI coding agents and contributors |
| [`docs/PRD.md`](docs/PRD.md) | Product requirements, priorities, metrics, user stories |
| [`docs/DESIGN.md`](docs/DESIGN.md) | Design system, screens, components, accessibility |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | System boundaries, stack, pipeline, security, integrations |
| [`docs/DATABASE.md`](docs/DATABASE.md) | Logical schema, tenant isolation, RLS, migrations, retention |
| [`docs/API.md`](docs/API.md) | Proposed REST API contract and examples |
| [`docs/PLAN.md`](docs/PLAN.md) | Phases, dependencies, active work, risks |
| [`docs/TESTING.md`](docs/TESTING.md) | Functional, security, ML evaluation, performance testing |
| [`docs/RULES.md`](docs/RULES.md) | Engineering, security, AI-safety, documentation rules |
| [`docs/SETUP.md`](docs/SETUP.md) | Windows-first development setup and troubleshooting |
| [`docs/MEMORY.md`](docs/MEMORY.md) | Decision log, assumptions, unresolved issues, technical debt |
| [`docs/MERGE_NOTES.md`](docs/MERGE_NOTES.md) | What was merged, conflicts resolved, and what remains TBD |

## Important privacy boundary

The intended hosted architecture uses Supabase for managed identity/database and may use private object storage. Therefore, documents may leave a developer's local machine when uploaded to that hosted environment. Do not upload real client contracts until the owner has approved the provider, region, data-processing terms, retention, access controls, and applicable confidentiality requirements. External LLM APIs remain disabled unless separately approved.

## Status and licensing

- Implementation: **Not verified.** No feature, endpoint, test, or deployment is represented as complete.
- Dataset/model licenses: **TBD.** CUAD, ContractNLI, ACORD, and other candidates must be checked individually for current access, use, training, and redistribution terms.
- Hosting region, retention policy, backups, incident contact, and production readiness: **TBD.**
- Project license: **Private / proprietary.** This documentation does not grant a public license.
