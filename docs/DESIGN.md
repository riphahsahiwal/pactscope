# Design System and UX Specification

**Status:** Proposed design baseline. Exact PayableFix tokens, Figma references, and component APIs remain unverified. Do not present these tokens as copied from PayableFix.

## 1. Design intent

Create a calm, precise legal-review workspace. The contract document and its evidence are the primary objects; the system is not a chatbot-first interface. Reviewers should understand what the system found, why it found it, where the source is, and what remains uncertain.

## 2. Principles

1. **Evidence before interpretation:** show source excerpts and page references beside each material finding.
2. **Reviewer control:** model output is advisory; decisions are explicit and auditable.
3. **Progressive disclosure:** show a scannable summary first, with detailed rationale and source text available on demand.
4. **Calm status communication:** severity must be legible without alarmist color or overstated language.
5. **Consistency:** use a compact token set and reusable components rather than one-off styling.
6. **Accessibility:** keyboard-first interaction, visible focus, contrast, semantic markup, and reduced-motion support.
7. **Dense but readable:** legal reviewers scan many clauses; prioritize typography, spacing, and clear hierarchy.
8. **Honest AI:** use “potential issue” and “review priority”; always distinguish unreviewed model suggestions from reviewer decisions.

**Tone:** neutral, professional, plain English. Avoid absolutes such as “illegal”, “unenforceable”, “compliant”, or “safe”. Prefer “may”, “appears to”, and “review whether”.

## 3. Proposed color tokens

These are initial design proposals from the first documentation set, not verified PayableFix values. Verify all combinations with a contrast checker before implementation.

| Token | Light | Dark | Use |
|---|---|---|---|
| `--bg` | `#FFFFFF` | `#0B1220` | Application background |
| `--surface` | `#F8FAFC` | `#111A2E` | Panels and cards |
| `--surface-raised` | `#FFFFFF` | `#17233D` | Dialogs and popovers |
| `--border` | `#E2E8F0` | `#26334F` | Dividers and outlines |
| `--text` | `#0F172A` | `#E6EBF5` | Primary text |
| `--text-muted` | `#475569` | `#9AA7C0` | Secondary text |
| `--primary` | `#1D4ED8` | `#6EA2FF` | Primary action and links |
| `--primary-fg` | `#FFFFFF` | `#0B1220` | Text on primary action |
| `--focus-ring` | `#2563EB` | `#93BBFF` | Keyboard focus |
| `--priority-high` | `#B91C1C` | `#FF8A8A` | High review priority |
| `--priority-medium` | `#B45309` | `#F5B454` | Medium review priority |
| `--priority-low` | `#15803D` | `#6FD39A` | Low review priority |
| `--priority-verify` | `#6D28D9` | `#B79CFF` | Needs verification |
| `--highlight-evidence` | `#FEF08A` | `#5B4B00` | Source text highlight |
| `--danger` / `--success` | `#B91C1C` / `#15803D` | `#FF8A8A` / `#6FD39A` | Feedback states |

Never convey status or severity by color alone; pair color with visible text and/or an icon.

## 4. Typography, spacing, and layout

### Typography proposal

| Style | Size / line-height | Weight | Use |
|---|---|---|---|
| Display | 30 / 36 | 600 | Page titles |
| H1 | 24 / 32 | 600 | Main section headings |
| H2 | 20 / 28 | 600 | Panel/card titles |
| H3 | 16 / 24 | 600 | Subheadings |
| Body | 16 / 24 | 400 | Main content |
| Body small | 14 / 20 | 400 | Dense panels |
| Caption | 12 / 16 | 400 | Metadata |
| Mono | 13 / 20 | 400 | Clause numbers, hashes, excerpts |

Use a system UI stack or a verified web font such as Inter; use a monospace font for source identifiers/excerpts where useful. Prefer `rem` and preserve browser zoom.

### Layout proposal

- 4 px base spacing scale: 4, 8, 12, 16, 24, 32, 48, 64.
- Desktop 12-column grid; mobile 4-column grid.
- Maximum content width around 1280 px.
- Review workspace uses resizable split panes, initially about 55% document / 45% analysis.
- Proposed responsive breakpoints: 360, 640, 768, 1024, 1280, and 1536 px.
- Under 1024 px, collapse the review workspace into tabs or a single-pane flow.
- Radius: 4 px small, 8 px medium, 12 px large; use elevation sparingly and prefer borders.

## 5. Navigation and screens

1. Sign in / recovery.
2. Dashboard / contract list.
3. Contract upload.
4. Contract detail (metadata, document versions, analysis runs).
5. **Document review workspace** — document viewer, clause list, findings, evidence, review controls.
6. Clause dependency graph, with an accessible list alternative.
7. Report view and export.
8. Settings / organization members.
9. Playbooks (deferred until the playbook feature is approved).
10. Contract comparison (deferred).

Suggested primary navigation: Dashboard, Contracts, Reports, Settings; show Playbooks only when implemented. Breadcrumbs should identify contract and current review context.

## 6. Core reusable components and states

| Component | Required states / behavior |
|---|---|
| Button | Default, hover, focus-visible, active, disabled, loading; semantic variants |
| Text input / select | Empty, filled, focus, error with message, disabled |
| Upload dropzone | Idle, drag-over, uploading, accepted, validation error, processing |
| Contract card / table row | Default, hover, selected, loading, empty list |
| Finding card | Collapsed/expanded; unreviewed, confirmed, rejected, edited, uncertain |
| Evidence excerpt | Quote, section/page, “open source”; verified/unverified state |
| Document viewer | Loading, page error, page navigation, selection/highlight, text alternative |
| Clause panel | Clause type, section, page range, classification uncertainty |
| Graph canvas | Node/edge selection, filtering, keyboard-accessible details, list alternative |
| Progress stepper | Queued, parsing, segmenting, analyzing, graphing, verifying, ready, failed |
| Toast / alert | Success, information, recoverable error; persistent errors need action |
| Disclaimer | Visible on analysis views and included in reports |
| Dialog | Focus management, escape handling, clear confirm/cancel labels |

## 7. Document review workspace

- Keep source document visible and navigable alongside analysis.
- Clicking a clause or evidence reference should move the viewer to the corresponding page and highlight the best available span.
- Show page and section references as explicit text.
- Separate model-generated findings from reviewer decisions.
- Show extraction quality and uncertainty when source boundaries are imperfect.
- Avoid hiding raw source text behind an AI summary.
- When evidence cannot be mapped to the source, label it as unsupported and prevent it from appearing as verified evidence in reports.

## 8. Icons, imagery, and interaction

- Use Lucide icons with consistent sizing and stroke weight.
- Icon-only controls require accessible names and tooltips.
- Avoid stock photography in the product UI; use restrained empty-state illustrations only when useful.
- Do not use decorative animation to imply intelligence or confidence.
- Keyboard shortcuts may be introduced only if discoverable, documented, and disableable.
- Do not make essential actions hover-only.

## 9. Accessibility target: WCAG 2.2 AA

- Text contrast: at least 4.5:1 for normal text; 3:1 for large text and relevant UI graphics/components.
- All actions keyboard-operable with visible focus and logical tab order.
- Target at least 24×24 CSS px for minimum pointer target where applicable; aim for 44×44 on touch layouts.
- Use semantic HTML first; add ARIA only where native semantics are insufficient.
- Every form field has a visible label; errors are associated with controls.
- Announce processing status using an appropriate live region.
- Respect `prefers-reduced-motion`; no essential auto-playing animation.
- Ensure 200% zoom and reflow support; non-workspace pages should remain usable at narrow widths.
- Provide a structured list/table alternative for graph information.
- Expose extracted document text and evidence highlights in a screen-reader-accessible form.

## 10. Empty, loading, partial, and error patterns

| State | Required treatment |
|---|---|
| No contracts | Explain the first action and keep the disclaimer visible |
| No findings | Say no potential issues were surfaced for this review profile; explicitly state this does not prove the contract is risk-free |
| Loading | Skeletons for content lists; progress stages for long-running analysis |
| Processing | Show current stage and allow safe navigation away and back |
| Partial model failure | Explain which components failed and what results remain available |
| Scanned / no text | Show extraction limitation; do not imply full review |
| Recoverable error | Explain cause and provide retry where safe |
| Permission denied | Explain access limitation without exposing whether another tenant's resource exists |
| Report unavailable | Preserve review state and show a safe retry path |

## 11. Motion

Use motion only for functional feedback such as opening panels, highlighting a selected evidence span, or showing progress. Keep transitions restrained (roughly 150–250 ms), disable non-essential motion under `prefers-reduced-motion`, and never use animation as a substitute for status text.

## 12. Design handoff

Figma link and exact PayableFix references: **TBD**. Before implementation, inspect the actual authorized reference and record exact token values and reusable patterns. Do not invent that an existing reference was inspected.
