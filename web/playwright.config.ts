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
