import path from "node:path";

import { expect, test, type Browser } from "@playwright/test";

/**
 * M1 E2E: the full vertical slice in the real integrated app —
 * sign in → create a contract → upload → extraction → viewer.
 * Uses the seeded dev database and the gold fixtures; never uploads
 * a real contract. The API must be running on :8001 (the Playwright
 * config starts the web dev server on :3001).
 */

// One seeded user per upload test: the API allows 10 uploads/hour
// per user, and repeated gate runs share the dev database, so the
// tests rotate through the corpus users instead of burning one
// account's quota (found 2026-11-18: the reviewer hit 429 mid-run).
const EMAILS = [
  "synthetic-operator-a@example.invalid",
  "synthetic-operator-b@example.invalid",
  "synthetic-operator-c@example.invalid",
];
const FIXTURES = path.resolve(
  __dirname,
  "../../backend/tests/fixtures/m1",
);
const API_BASE = "http://127.0.0.1:8001";

async function signIn(page: import("@playwright/test").Page, email: string) {
  await page.goto("/sign-in");
  await page.waitForLoadState("networkidle");
  await page.getByLabel("Email").fill(email);
  await page
    .getByRole("button", { name: "Sign in (local development)" })
    .click();
  // 30 s, not 15 s: in the M3-B-R2 trial full run the dev-token POST
  // returned 200 but the dashboard navigation still had not landed
  // within 15 s under VM contention (this file's overflow test).
  // Same URL pattern; the wait is for the frontend navigation.
  await expect(page).toHaveURL(/\/dashboard/, { timeout: 30_000 });
}

async function createContract(page: import("@playwright/test").Page) {
  const title = `E2E Contract ${Date.now()}`;
  await page.goto("/contracts/new");
  await page.getByLabel("Title").fill(title);
  await page.getByLabel(/Contract type/).fill("nda");
  await page.getByRole("button", { name: "Create contract" }).click();
  await expect(page).toHaveURL(/\/contracts\/[0-9a-f-]+/, { timeout: 15_000 });
  await expect(
    page.getByRole("heading", { name: title }),
  ).toBeVisible();
  return title;
}

async function uploadFixture(
  page: import("@playwright/test").Page,
  filename: string,
) {
  await page
    .getByLabel("Choose a contract file")
    .setInputFiles(path.join(FIXTURES, filename));
  await expect(page.getByText(filename)).toBeVisible();
  await page.getByRole("button", { name: /^Upload$/ }).click();
}

async function tokenOf(page: import("@playwright/test").Page): Promise<string> {
  const token = await page.evaluate(() =>
    sessionStorage.getItem("pactscope_token"),
  );
  if (!token) throw new Error("no session token");
  return token;
}

// Warm the dev server: compile the sign-in, contract-create, and
// viewer routes once, before any test's clock runs. Same pattern as
// segment-action.spec.ts / risk-candidates.spec.ts (M2-B/M2-C
// lesson): cold Turbopack compiles are slow on this VM — the first
// /sign-in compile is ~19 s under contention, and the viewer route
// (react-pdf) is heavier still. The warm-up reuses an existing
// version from the dev DB (seeded runs leave plenty); if none exists
// yet it is skipped. Best-effort: a failure here must not fail the
// suite, it only means the first test compiles cold. No upload is
// performed, so the 10/hour/user quota is untouched.
test.beforeAll(async ({ browser }: { browser: Browser }) => {
  const ctx = await browser.newContext({ baseURL: "http://127.0.0.1:3001" });
  const page = await ctx.newPage();
  try {
    await signIn(page, EMAILS[0]);
    await page.goto("/contracts/new");
    await page.waitForLoadState("networkidle");
    const token = await tokenOf(page);
    const contracts = (await (
      await page.request.get(`${API_BASE}/api/v1/contracts`, {
        headers: { Authorization: `Bearer ${token}` },
      })
    ).json()) as { items: { id: string }[] };
    for (const contract of contracts.items.slice(0, 5)) {
      const versions = (await (
        await page.request.get(
          `${API_BASE}/api/v1/contracts/${contract.id}/documents`,
          { headers: { Authorization: `Bearer ${token}` } },
        )
      ).json()) as { items: { id: string }[] };
      const first = versions.items[0];
      if (!first) continue;
      await page.goto(
        `/contracts/${contract.id}/documents/${first.id}`,
      );
      await page.waitForLoadState("networkidle");
      break;
    }
  } catch {
    // Warm-up is best-effort (see comment above).
  } finally {
    await ctx.close();
  }
});

test("PDF happy path: upload gold NDA → ready → viewer shows its pages", async ({
  page,
}) => {
  await signIn(page, EMAILS[0]);
  await createContract(page);
  await uploadFixture(page, "gold-nda.pdf");
  await expect(page.getByText("Upload accepted.")).toBeVisible();
  await expect(
    page.getByText(/Extraction complete — 3 pages ready/),
  ).toBeVisible({ timeout: 30_000 });
  await page.getByRole("link", { name: "Open document" }).click();
  await expect(page).toHaveURL(/\/documents\/[0-9a-f-]+/);
  // The pages panel lists the extracted text of page 1.
  await expect(
    page.getByText("MUTUAL NON-DISCLOSURE AGREEMENT", { exact: false }).first(),
  ).toBeVisible({ timeout: 30_000 });
  // Page navigation moves to page 2.
  await page.getByRole("button", { name: "Next", exact: true }).click();
  // 15 s, not the 5 s default: the viewer re-render after navigation
  // exceeded 5 s under VM contention once (keyboard-nav below in the
  // M3-B-R1 full run); the expected value is unchanged.
  await expect(page.getByLabel(/Page number/)).toHaveValue("2", {
    timeout: 15_000,
  });
  await expect(page.getByText("Page 2", { exact: true }).first()).toBeVisible();
});

test("DOCX happy path: upload gold MSA → ready → flowing-text view", async ({
  page,
}) => {
  await signIn(page, EMAILS[1]);
  await createContract(page);
  await uploadFixture(page, "gold-msa.docx");
  await expect(page.getByText("Upload accepted.")).toBeVisible();
  await expect(
    page.getByText(/Extraction complete — 1 page ready/),
  ).toBeVisible({ timeout: 30_000 });
  await page.getByRole("link", { name: "Open document" }).click();
  await expect(page).toHaveURL(/\/documents\/[0-9a-f-]+/);
  await expect(
    page.getByText(/DOCX files have no pages, so the text is shown as one flowing document/),
  ).toBeVisible();
  await expect(
    page.getByText("SYNTHETIC FIXTURE", { exact: false }).first(),
  ).toBeVisible();
});

test("oversized upload is rejected with the 10 MB message", async ({
  page,
}) => {
  await signIn(page, "synthetic-reviewer@example.invalid");
  await createContract(page);
  await page
    .getByLabel("Choose a contract file")
    .setInputFiles(path.join(FIXTURES, "oversized.pdf"));
  await expect(
    page.getByText(/larger than the 10 MB limit/),
  ).toBeVisible();
});

test("wrong file type is rejected before upload", async ({ page }) => {
  await signIn(page, "synthetic-reviewer@example.invalid");
  await createContract(page);
  // A .txt file fails the client pre-check; nothing is uploaded.
  await page
    .getByLabel("Choose a contract file")
    .setInputFiles({
      name: "notes.txt",
      mimeType: "text/plain",
      buffer: Buffer.from("not a contract"),
    });
  await expect(
    page.getByText(/Only PDF and DOCX files are accepted/),
  ).toBeVisible();
});

test("encrypted PDF is rejected with the password message", async ({
  page,
}) => {
  await signIn(page, EMAILS[2]);
  await createContract(page);
  await uploadFixture(page, "encrypted.pdf");
  await expect(
    page.getByText(/password-protected/),
  ).toBeVisible({ timeout: 15_000 });
});

test("viewer is keyboard-navigable with arrow keys", async ({ page }) => {
  await signIn(page, EMAILS[0]);
  await createContract(page);
  await uploadFixture(page, "gold-nda.pdf");
  await expect(
    page.getByText(/Extraction complete — 3 pages ready/),
  ).toBeVisible({ timeout: 30_000 });
  await page.getByRole("link", { name: "Open document" }).click();
  await expect(
    page.getByText("MUTUAL NON-DISCLOSURE AGREEMENT", { exact: false }).first(),
  ).toBeVisible({ timeout: 30_000 });
  await page.keyboard.press("ArrowRight");
  // 15 s, not the 5 s default: this exact expect failed in the
  // M3-B-R1 full run (expected "2", got "1" within 5 s) when the
  // viewer re-render ran slow under VM contention. Value unchanged.
  await expect(page.getByLabel(/Page number/)).toHaveValue("2", {
    timeout: 15_000,
  });
  await page.keyboard.press("ArrowLeft");
  // Same 15 s navigation wait as the ArrowRight step above.
  await expect(page.getByLabel(/Page number/)).toHaveValue("1", {
    timeout: 15_000,
  });
});

test("scanned PDF shows the OCR banner in the viewer", async ({ page }) => {
  await signIn(page, EMAILS[2]);
  await createContract(page);
  await uploadFixture(page, "scanned.pdf");
  await expect(page.getByText("Upload accepted.")).toBeVisible();
  await expect(
    page.getByText(/Extraction finished with warnings/),
  ).toBeVisible({ timeout: 30_000 });
  await page.getByRole("link", { name: "Open document" }).click();
  await expect(page).toHaveURL(/\/documents\/[0-9a-f-]+/, { timeout: 15_000 });
  await expect(
    page.getByText(/appears to be scanned. Text extraction found no readable text/),
  ).toBeVisible({ timeout: 30_000 });
});

test("aborted upload leaves no version row", async ({ page }) => {
  await signIn(page, EMAILS[1]);
  await createContract(page);
  // Abort the upload request before it reaches the server: the
  // dropzone must show a plain-language error and no version row
  // may be created (AC-29; the server also creates no row until the
  // full body validates — see the API tests).
  await page.route("**/api/v1/contracts/*/documents", (route) =>
    route.abort("failed"),
  );
  await page
    .getByLabel("Choose a contract file")
    .setInputFiles(path.join(FIXTURES, "gold-nda.pdf"));
  await page.getByRole("button", { name: /^Upload$/ }).click();
  await expect(
    page.getByText(/Could not reach the local API/),
  ).toBeVisible({ timeout: 15_000 });
  await page.unroute("**/api/v1/contracts/*/documents");
  await expect(page.getByText("No documents uploaded yet.")).toBeVisible();
});

test("no horizontal overflow at 360, 768, 1024, 1280 px", async ({
  page,
}) => {
  await signIn(page, EMAILS[0]);
  await createContract(page);
  await uploadFixture(page, "gold-nda.pdf");
  await expect(
    page.getByText(/Extraction complete — 3 pages ready/),
  ).toBeVisible({ timeout: 30_000 });
  await page.getByRole("link", { name: "Open document" }).click();
  await expect(page).toHaveURL(/\/documents\/[0-9a-f-]+/, { timeout: 15_000 });
  const viewerUrl = page.url();
  for (const width of [360, 768, 1024, 1280]) {
    await page.setViewportSize({ width, height: 800 });
    await page.waitForTimeout(300);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow, `horizontal overflow at ${width}px on viewer`).toBe(0);
    await page.goto("/contracts");
    await page.waitForLoadState("networkidle");
    const libOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(libOverflow, `horizontal overflow at ${width}px on library`).toBe(0);
    await page.goto(viewerUrl);
    await page.waitForLoadState("networkidle");
  }
});
