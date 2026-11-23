import path from "node:path";

import { expect, test, type Browser, type Page } from "@playwright/test";

/**
 * M2-C workstream C E2E: the read-only clause panel in the document
 * viewer. Uses the seeded dev database and the gold fixtures; never
 * uploads a real contract. The API must be running on :8001 (the
 * Playwright config starts the web dev server on :3001).
 *
 * Clauses come from the real segmenter: each test segments its
 * document via POST /documents/{id}/segment as the owning user —
 * clause rows are never hand-crafted. Grounded expectations
 * (verified live 2026-11-19): gold-nda.pdf segments to 15 clauses,
 * including 7.1 REMEDIES (type `other`, low confidence) and the
 * multi-page clause 5.1 NO LICENCE (Pages 2–3); gold-msa.docx
 * segments to 27 clauses on its single flowing page.
 */

// One seeded user per upload test: the API allows 10 uploads/hour
// per user, and repeated gate runs share the dev database, so the
// tests rotate through the corpus users instead of burning one
// account's quota (M1 pattern).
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

async function signIn(page: Page, email: string) {
  await page.goto("/sign-in");
  await page.waitForLoadState("networkidle");
  await page.getByLabel("Email").fill(email);
  await page
    .getByRole("button", { name: "Sign in (local development)" })
    .click();
  // 30 s, not 15 s: in the M3-B-R2 trial full run the dev-token POST
  // returned 200 but the dashboard navigation still had not landed
  // within 15 s under VM contention (upload-viewer overflow test).
  // Same URL pattern; the wait is for the frontend navigation.
  await expect(page).toHaveURL(/\/dashboard/, { timeout: 30_000 });
}

async function createContract(page: Page) {
  const title = `E2E Clause Panel ${Date.now()}`;
  await page.goto("/contracts/new");
  await page.getByLabel("Title").fill(title);
  await page.getByLabel(/Contract type/).fill("nda");
  await page.getByRole("button", { name: "Create contract" }).click();
  await expect(page).toHaveURL(/\/contracts\/[0-9a-f-]+/, { timeout: 15_000 });
  await expect(page.getByRole("heading", { name: title })).toBeVisible();
  return title;
}

async function uploadFixture(page: Page, filename: string) {
  await page
    .getByLabel("Choose a contract file")
    .setInputFiles(path.join(FIXTURES, filename));
  await expect(page.getByText(filename)).toBeVisible();
  await page.getByRole("button", { name: /^Upload$/ }).click();
}

async function waitReady(page: Page, pattern: RegExp) {
  await expect(page.getByText("Upload accepted.")).toBeVisible();
  await expect(page.getByText(pattern)).toBeVisible({ timeout: 30_000 });
}

function versionIdFromUrl(url: string): string {
  const match = /\/documents\/([0-9a-f-]+)/.exec(url);
  if (!match) throw new Error(`no version id in ${url}`);
  return match[1];
}

async function tokenOf(page: Page): Promise<string> {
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

/** Segment the open version via the API as the signed-in user. */
async function segmentVersion(page: Page, versionId: string) {
  const token = await page.evaluate(() =>
    sessionStorage.getItem("pactscope_token"),
  );
  const res = await page.request.post(
    `${API_BASE}/api/v1/documents/${versionId}/segment`,
    { headers: { Authorization: `Bearer ${token}` } },
  );
  expect(res.ok(), `segment failed: ${res.status()}`).toBeTruthy();
  const body = (await res.json()) as { clause_count: number };
  return body.clause_count;
}

async function openViewer(page: Page) {
  await page.getByRole("link", { name: "Open document" }).click();
  await expect(page).toHaveURL(/\/documents\/[0-9a-f-]+/, { timeout: 15_000 });
  // Warm the viewer route (first Turbopack compile is slow) and wait
  // for the extracted text before asserting on the panel.
  await expect(
    page.getByText("MUTUAL NON-DISCLOSURE AGREEMENT", { exact: false }).first(),
  ).toBeVisible({ timeout: 30_000 });
}

test("PDF: panel lists 15 clauses in order; clicking a multi-page clause navigates to its first page", async ({
  page,
}) => {
  await signIn(page, EMAILS[0]);
  await createContract(page);
  await uploadFixture(page, "gold-nda.pdf");
  await waitReady(page, /Extraction complete — 3 pages ready/);
  await openViewer(page);
  const versionId = versionIdFromUrl(page.url());
  expect(await segmentVersion(page, versionId)).toBe(15);
  await page.reload();
  await page.waitForLoadState("networkidle");

  const panel = page.getByRole("region", { name: "Clauses" });
  await expect(panel.getByRole("heading", { name: "Clauses" })).toBeVisible({ timeout: 30_000 });
  const items = panel.locator("button[data-clause-item]");
  await expect(items).toHaveCount(15);
  // Document order: first clause is 1.1 DEFINITIONS, last is 9.1 GENERAL.
  await expect(items.first()).toContainText("1.1 DEFINITIONS");
  await expect(items.last()).toContainText("9.1 GENERAL");
  // Confidence is words, never probabilities.
  await expect(panel.getByText("High confidence").first()).toBeVisible();
  await expect(panel.locator("text=/\\d+%/")).toHaveCount(0);

  // The uncertain clause is surfaced in plain words, not colour alone.
  const remedies = panel.getByRole("button", { name: /REMEDIES/ });
  await expect(remedies).toContainText("Uncertain");
  await expect(remedies).toContainText(/fits no label in the provisional taxonomy/);
  await expect(remedies).toContainText(/the boundary or label for this clause is unclear/);

  // Multi-page clause: Pages 2–3, navigation lands on page 2, and
  // the exact span is marked in the extracted text.
  const licence = panel.getByRole("button", { name: /NO LICENCE/ });
  await expect(licence).toContainText("Pages 2–3");
  await licence.click();
  // 15 s, not the 5 s default: the viewer re-render after navigation
  // exceeded 5 s under VM contention once (upload-viewer keyboard-nav
  // in the M3-B-R1 full run); the expected value is unchanged.
  await expect(page.getByLabel(/Page number/)).toHaveValue("2", {
    timeout: 15_000,
  });
  const sourceText = page.locator("#clause-source-text");
  await expect(
    sourceText.locator("mark", {
      hasText: "Nothing in this Agreement grants any licence",
    }),
  ).toBeVisible();
  // The panel shows the clause's full stored text, marked.
  await expect(
    panel.locator("mark", {
      hasText: "Nothing in this Agreement grants any licence",
    }),
  ).toBeVisible();
  await expect(
    panel.getByText(/Showing 5\.1 NO LICENCE/),
  ).toBeAttached();

  // Both warning lines are visible on the panel.
  await expect(
    panel.getByText(
      /PactScope extracts and organises contract text\. It does not provide legal advice\./,
    ),
  ).toBeVisible();
  await expect(
    panel.getByText(
      /Clause labels use a provisional taxonomy that has not been reviewed by a legal expert\./,
    ),
  ).toBeVisible();
});

test("PQ-06: a clause whose API row carries a secondary candidate shows it as an alternative label only", async ({
  page,
}) => {
  await signIn(page, EMAILS[2]);
  await createContract(page);
  await uploadFixture(page, "gold-nda.pdf");
  await waitReady(page, /Extraction complete — 3 pages ready/);
  await openViewer(page);
  const versionId = versionIdFromUrl(page.url());
  expect(await segmentVersion(page, versionId)).toBe(15);

  // The real segmenter may or may not record a rival on this
  // fixture, so the test demonstrates the UI branch directly: take
  // the real clauses response, carry a rival on the first clause
  // row, and fulfil the patched payload. The rival value itself is
  // a real taxonomy label; the test asserts only how the UI
  // presents a rival the API returned.
  await page.route(
    `**/documents/${versionId}/clauses*`,
    async (route) => {
      const response = await route.fetch();
      const body = (await response.json()) as {
        items: Record<string, unknown>[];
        total: number;
      };
      if (body.items.length > 0) {
        body.items[0] = { ...body.items[0], secondary_candidate: "indemnity" };
      }
      await route.fulfill({ json: body });
    },
  );
  try {
    await page.reload();
    await page.waitForLoadState("networkidle");
    const panel = page.getByRole("region", { name: "Clauses" });
    const first = panel.locator("button[data-clause-item]").first();
    await expect(first).toBeVisible({ timeout: 30_000 });
    await expect(first).toContainText(
      "Also considered: Indemnity (indemnity)",
    );
    await expect(first).toContainText(
      "Alternative classifier label only; not a finding or verified evidence",
    );
    await expect(first).toContainText("Classifier m2c-rules-7");
    // The rival is not presented as a finding or a second candidate.
    await expect(first).not.toContainText(/potential issue/i);
  } finally {
    // No { behavior: "wait" }: it waits for every in-flight route
    // handler to finish, and under VM contention a second clauses
    // fetch can still be in flight when the test ends — the cleanup
    // then hangs past the test timeout (observed 2026-11-23, run 2:
    // all assertions already satisfied per the failure snapshot, the
    // 120 s timeout was hit inside unrouteAll). The route is
    // test-scoped and the page is discarded after the test, so
    // dropping the wait loses nothing.
    await page.unrouteAll();
  }
});

test("DOCX: panel shows 27 clauses with no invented page numbers", async ({
  page,
}) => {
  await signIn(page, EMAILS[1]);
  await createContract(page);
  await uploadFixture(page, "gold-msa.docx");
  await waitReady(page, /Extraction complete — 1 page ready/);
  await page.getByRole("link", { name: "Open document" }).click();
  await expect(page).toHaveURL(/\/documents\/[0-9a-f-]+/, { timeout: 15_000 });
  await expect(
    page.getByText(/DOCX files have no pages, so the text is shown as one flowing document/),
  ).toBeVisible({ timeout: 30_000 });
  const versionId = versionIdFromUrl(page.url());
  expect(await segmentVersion(page, versionId)).toBe(27);
  await page.reload();
  await page.waitForLoadState("networkidle");

  const panel = page.getByRole("region", { name: "Clauses" });
  await expect(panel.getByRole("heading", { name: "Clauses" })).toBeVisible({ timeout: 30_000 });
  await expect(panel.locator("button[data-clause-item]")).toHaveCount(27);
  // No invented pagination: every clause says "Flowing text" and
  // the panel contains no "Page N" anywhere.
  await expect(panel.getByText("Flowing text").first()).toBeVisible();
  await expect(panel.locator("text=/Page \\d/")).toHaveCount(0);
  // Selecting a clause marks its exact span in the flowing text.
  await panel.getByRole("button", { name: /SERVICES/ }).first().click();
  await expect(
    panel.locator("mark", {
      hasText: "The Supplier shall provide the freight forwarding",
    }),
  ).toBeVisible();
  const documentPane = page.getByRole("region", { name: "Document" });
  await expect(
    documentPane.locator("mark", {
      hasText: "The Supplier shall provide the freight forwarding",
    }),
  ).toBeVisible();
});

test("keyboard: arrow keys move between clauses, Enter navigates to the clause's page", async ({
  page,
}) => {
  await signIn(page, EMAILS[2]);
  await createContract(page);
  await uploadFixture(page, "gold-nda.pdf");
  await waitReady(page, /Extraction complete — 3 pages ready/);
  await openViewer(page);
  const versionId = versionIdFromUrl(page.url());
  await segmentVersion(page, versionId);
  await page.reload();
  await page.waitForLoadState("networkidle");

  const panel = page.getByRole("region", { name: "Clauses" });
  const items = panel.locator("button[data-clause-item]");
  await expect(items).toHaveCount(15);
  await items.first().focus();
  await expect(items.first()).toBeFocused();
  await page.keyboard.press("ArrowDown");
  await expect(items.nth(1)).toBeFocused();
  // End jumps to the last clause (9.1 GENERAL, page 3); Enter
  // navigates the viewer there.
  await page.keyboard.press("End");
  await expect(items.last()).toBeFocused();
  await page.keyboard.press("Enter");
  // Same 15 s navigation wait as the PDF test above.
  await expect(page.getByLabel(/Page number/)).toHaveValue("3", {
    timeout: 15_000,
  });
});

test("cross-tenant: clause list 404s and the viewer shows no foreign clauses", async ({
  page,
}) => {
  await signIn(page, EMAILS[0]);
  await createContract(page);
  await uploadFixture(page, "gold-nda.pdf");
  await waitReady(page, /Extraction complete — 3 pages ready/);
  await openViewer(page);
  const versionId = versionIdFromUrl(page.url());
  const clauseCount = await segmentVersion(page, versionId);
  expect(clauseCount).toBe(15);
  const viewerUrl = page.url();

  // Sign in as a different seeded user (different tenant).
  await page.evaluate(() => sessionStorage.clear());
  await signIn(page, EMAILS[1]);
  const otherToken = await page.evaluate(() =>
    sessionStorage.getItem("pactscope_token"),
  );
  const res = await page.request.get(
    `${API_BASE}/api/v1/documents/${versionId}/clauses`,
    { headers: { Authorization: `Bearer ${otherToken}` } },
  );
  expect(res.status()).toBe(404);
  // The viewer itself shows the generic not-found state — no
  // foreign clauses, and no clause panel at all.
  await page.goto(viewerUrl);
  await page.waitForLoadState("networkidle");
  await expect(page.getByText("Document not found")).toBeVisible({
    timeout: 15_000,
  });
  await expect(
    page.getByRole("region", { name: "Clauses" }),
  ).toHaveCount(0);
});

test("viewer with clause panel has no horizontal overflow at 360, 768, 1024, 1280 px", async ({
  page,
}) => {
  await signIn(page, EMAILS[2]);
  await createContract(page);
  await uploadFixture(page, "gold-nda.pdf");
  await waitReady(page, /Extraction complete — 3 pages ready/);
  await openViewer(page);
  // Empty state first: the version is not segmented yet.
  const panel = page.getByRole("region", { name: "Clauses" });
  await expect(panel.getByRole("heading", { name: "Clauses" })).toBeVisible({ timeout: 30_000 });
  await expect(
    panel.getByText(/No clauses yet for this document version/),
  ).toBeVisible();
  const versionId = versionIdFromUrl(page.url());
  await segmentVersion(page, versionId);
  await page.reload();
  await page.waitForLoadState("networkidle");
  await expect(panel.locator("button[data-clause-item]")).toHaveCount(15, {
    timeout: 30_000,
  });
  const viewerUrl = page.url();
  for (const width of [360, 768, 1024, 1280]) {
    await page.setViewportSize({ width, height: 800 });
    await page.waitForTimeout(300);
    const overflow = await page.evaluate(
      () =>
        document.documentElement.scrollWidth -
        document.documentElement.clientWidth,
    );
    expect(overflow, `horizontal overflow at ${width}px on viewer`).toBe(0);
    await page.goto(viewerUrl);
    await page.waitForLoadState("networkidle");
    await expect(panel.locator("button[data-clause-item]")).toHaveCount(15, {
      timeout: 30_000,
    });
  }
});
