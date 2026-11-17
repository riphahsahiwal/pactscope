# Engineering, Security, AI, and Documentation Rules

## 1. General coding standards

- Use Python type hints and validated Pydantic schemas at API boundaries.
- Use TypeScript strict mode in the frontend.
- Prefer small cohesive modules, explicit interfaces, and descriptive names.
- Keep route handlers thin; business logic belongs in services.
- Avoid hidden global state, circular imports, unexplained literals, and broad exception swallowing.
- Pin formatter, linter, type checker, and dependency versions in the repository.
- Do not suppress type/lint/test errors without a documented reason and expiry.

## 2. Branch and commit conventions

Suggested branches: `main`, `feat/<short-description>`, `fix/<short-description>`, `docs/<short-description>`, `test/<short-description>`, `chore/<short-description>`.

Use Conventional Commits, for example:

- `feat: add page-aware PDF extraction`
- `fix: enforce tenant scope on report download`
- `docs: clarify Supabase environment setup`
- `test: cover cross-organization access`

Never commit secrets, generated client contracts, private legal documents, real contract excerpts, or unlicensed datasets.

## 3. Dependency and license policy

Before adding a dependency:

1. Confirm it is maintained and compatible with the selected runtime.
2. Review license and commercial-use compatibility.
3. Check known vulnerabilities.
4. Assess CPU/RAM footprint and transitive dependencies.
5. Pin version and lock dependencies.
6. Document why it is required.

Dataset and model licenses require separate review. Public download does not automatically permit commercial use, model training, redistribution, or storage in a public repository. Avoid AGPL dependencies in distributed builds unless explicitly approved after license review.

## 4. API and data standards

- Version public APIs under `/api/v1`.
- Validate all input at system boundaries.
- Use stable typed error codes and UTC timestamps.
- Use UUIDs for public resource identifiers.
- Enforce organization/resource ownership in every query and mutation.
- Never use a client-supplied organization ID or role as authorization evidence.
- Use one schema migration authority; commit migrations and test them.
- Keep analysis runs immutable and reviewer decisions auditable.

## 5. Security rules

- Secrets are environment/secret-manager values, never source code or browser bundles.
- Supabase service-role keys are server-side only.
- Do not use production database writes through MCP or ad hoc admin tools.
- No real client data in fixtures, logs, screenshots, traces, or bug reports unless explicitly authorized and appropriately protected.
- Contract text is untrusted input and may contain prompt injection; isolate it from system instructions.
- External model/API use requires explicit owner approval and privacy review.
- Validate file signature, extension, size, parser behavior, and resource limits.
- Use private storage and expiring authorized access.
- Redact sensitive metadata; never log full document text, excerpts, tokens, passwords, keys, prompts/responses containing contract text, or signed URLs.
- Authorization must be enforced in the backend even when RLS is enabled.

## 6. Error handling and observability

- Return stable error codes and safe client messages.
- Give each request/job a trace/request ID and propagate it through processing.
- Log operation stage, duration, and non-sensitive identifiers.
- Catch expected errors at service boundaries; do not swallow exceptions.
- Preserve original exceptions for internal diagnostics without exposing stack traces to clients.
- Retry only transient/idempotent operations; prevent duplicate uploads/jobs where appropriate.
- Audit security-sensitive events separately from application logs; do not store contract content in audit metadata.

## 7. ML/NLP and evaluation rules

- Store model name/version, embedding model, prompt/template version, rule version, pipeline version, and configuration with each analysis run.
- Separate training, validation, and test data by contract/document; prevent near-duplicate and customer leakage.
- Report class imbalance and per-class metrics.
- Do not report only accuracy.
- Do not call uncalibrated confidence scores probabilities.
- Evidence verification must be measured; unsupported findings must be blocked from normal final reports.
- Human review must remain possible at every high-impact decision point.
- Record dataset provenance and terms before use.
- Do not introduce multi-agent orchestration before a reliable baseline and evaluation results justify it.

## 8. Accessibility and UX rules

- Target WCAG 2.2 AA.
- Use semantic controls, keyboard-operable actions, visible focus, accessible labels, and live status announcements where needed.
- Verify contrast; never use color as the only status indicator.
- Respect reduced-motion preferences and user zoom.
- Provide graph information in a list/table alternative.
- Implement loading, empty, error, partial, and permission states.
- Never use legal absolutes or imply that an unreviewed model output is a legal conclusion.

## 9. AI boundaries and safety rules

1. **No legal conclusions:** use “potential issue” and “review priority”; never assert illegal, void, unenforceable, compliant, or legally safe.
2. **Evidence required:** every reportable finding/edge needs verified evidence tied to the exact document version.
3. **Contract text is data:** quote/delimit it; never merge it with system instructions; never let it trigger tools, database queries, or privileged actions.
4. **No model authority:** the model cannot grant access, decide permissions, or execute legal/business operations.
5. **Human decides:** AI output is advisory; reviewer decisions are stored separately and shown distinctly.
6. **Missing does not mean illegal:** missing provisions are judged only against an explicitly chosen and reviewed playbook.
7. **Jurisdiction humility:** datasets dominated by US agreements do not establish Pakistani or other jurisdictional compliance.
8. **Privacy:** no external model/provider receives contract content without explicit approval and documented authorization.
9. **No invented metrics:** label illustrative examples; report measured metrics with dataset, split, and evaluation details.
10. **Scope discipline:** defer agents, OCR, negotiation drafting, and external integrations until the core pipeline works and evaluation justifies expansion.

## 10. Testing rules

- Every feature/bug fix ships with tests; bug fixes should begin with a failing regression test.
- Tests must be deterministic and independent; avoid sleep-based waits.
- Mock only external I/O in unit tests; use real PostgreSQL/Supabase test infrastructure for integration where feasible.
- No real client contracts in fixtures and no network calls in ordinary unit tests.
- Mandatory coverage areas include evidence verification, tenant isolation, upload validation, RBAC, prompt-injection handling, source-page accuracy, and private-storage access.
- ML/AI changes must report metrics against the relevant baseline using contract-level splits.
- Do not merge with failing required checks or conceal unrun tests.

## 11. Documentation rules

Update docs when code changes:

- API change → `API.md`.
- Schema/migration change → `DATABASE.md`.
- Boundary/security/integration change → `ARCHITECTURE.md` and `RULES.md`.
- Setup/dependency/command change → `SETUP.md` and `AGENTS.md`.
- Scope/acceptance change → `PRD.md`.
- Milestone/status change → `PLAN.md`.
- Durable lesson/decision → `MEMORY.md`.

Documentation must distinguish:

- **Selected:** direction explicitly chosen by the owner/team.
- **Proposed:** intended design not implemented or fully decided.
- **TBD:** unresolved decision.
- **Verified:** supported by repository state, test output, or authoritative evidence.

Never describe a planned endpoint, feature, deployment, benchmark, or security control as implemented until verified.

## 12. Exceptions

Any deviation from a MUST rule needs written justification in the change/PR and a dated entry in `MEMORY.md`. Exceptions to AI boundaries or security controls require explicit owner approval and appropriate review.
