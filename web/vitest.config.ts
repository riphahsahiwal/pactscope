import path from "node:path";
import { defineConfig } from "vitest/config";

export default defineConfig({
  esbuild: {
    // Match Next.js: JSX without importing React.
    jsx: "automatic",
  },
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  test: {
    environment: "jsdom",
    // globals: true makes afterEach available, which is what
    // @testing-library/react's auto-cleanup hooks into — without it,
    // renders from earlier tests stay mounted and queries find
    // duplicate elements (found by the M1 component tests, 2026-11-18).
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
  },
});
