import { defineConfig } from "@playwright/test";

/**
 * Playwright smoke tests (local gate only — not run in CI).
 *
 * Requires the local API on port 8001 and the dev DB seeded
 * (scripts/seed.py) before running. The web dev server is started
 * automatically on port 3001 (3000 is PayableFix's web on this machine).
 */
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  reporter: "list",
  // Test timeout 120 s (was Playwright's 30 s default): on this
  // 1.5-CPU VM the viewer suites sit at/over 30 s even when healthy
  // (clause-panel PDF test 29.6 s in the M3-B-R1 full run; both
  // overflow tests expired at 30.3 s) because cold Turbopack
  // compiles eat the clock. 120 s is the ceiling segment-action and
  // risk-candidates already set per-file; making it global removes
  // the trap for the two files that lacked it. Smoke tests run in
  // 1.4–5.2 s, so the higher ceiling costs them nothing.
  timeout: 120_000,
  use: {
    baseURL: "http://127.0.0.1:3001",
    trace: "on-first-retry",
  },
  webServer: {
    command: "npm run dev -- -p 3001",
    url: "http://127.0.0.1:3001/sign-in",
    reuseExistingServer: true,
    timeout: 120 * 1000,
  },
});
