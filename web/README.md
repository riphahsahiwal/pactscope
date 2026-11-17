# PactScope web

Next.js 15 (App Router) + React 19 + Tailwind CSS v4 + shadcn/ui-style
components. Local development build for M0.

## Run locally

```bash
npm install
cp .env.example .env.local   # NEXT_PUBLIC_API_URL, default http://127.0.0.1:8001
npm run dev                  # http://127.0.0.1:3001 (3000 is PayableFix's web)
```

The local API must be running on port 8001 and the dev database seeded
(`scripts/seed.py` from the repo root) for sign-in to work. Sign-in is a
local-only stub in M0: enter the seeded synthetic user's email
(`synthetic-reviewer@example.invalid`); no password is used.

## Checks

```bash
npm run typecheck   # tsc --noEmit
npm run lint        # eslint
npm test            # vitest (component tests)
npm run build       # production build
npm run e2e         # Playwright smoke (needs API + seeded dev DB)
```

## Notes

- Design tokens live in `src/app/globals.css` (DESIGN.md §3). Contrast was
  verified with a computed WCAG check (`scripts/contrast-check.py`).
- No hosted deployment in M0. No real authentication: hosted auth is Gate 2.
