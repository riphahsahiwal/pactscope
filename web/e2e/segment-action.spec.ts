import path from "node:path";

import { expect, test, type Browser, type Page } from "@playwright/test";

/**
 * M3-A workstream E E2E: the controlled "Segment clauses" action in
 * the document viewer. Uses the seeded dev database and the gold
 * fixtures; never uploads a real contract. The API must be running
 * on :8001 (the Playwright config starts the web dev server on
 * :3001).
 *
 * Warm-up (M2-B/M2-C lesson): cold Turbopack compiles are slow on
 * this VM — the first /sign-in compile is ~19 s under contention,
 * and the viewer route (react-pdf) is heavier still. `beforeAll`
 * signs in once and visits /contracts/new plus an existing
 * viewer's URL, so every route the tests touch is already compiled
 * before the first test's 30 s clock would otherwise eat the
 * compile. The suite timeout is 120 s per test for the same
 * reason; the per-step expects keep their own tighter timeouts.
 *
 * Grounded expectations (verified live 2026-11-19, M2-C):
 * gold-nda.pdf segments to 15 clauses with classifier
 * `m2c-rules-1` (M3-B-R2, 2026-11-20: the active classifier
 * is now `m2c-rules-2`, and the expects below assert it).
 * Clause rows are never hand-crafted: every
 * segmentation here goes through the real endpoint, except the
 * error test, which replays the server's exact 409 envelope via
 * route interception so the failure is deterministic.
 */

// One seeded user per upload test: the API allows 10 uploads/hour
// per user, and repeated gate runs share the dev database, so the
// tests rotate through the corpus users instead of burning one
// account's quota (M1 pattern, found 2026-11-18: 429 mid-run).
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
  await expect(page).toHaveURL(/\/dashboard/, { timeout: 30_000 });
}

async function createContract(page: Page) {
  const title = `E2E Segment Action ${Date.now()}`;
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

async function openViewer(page: Page) {
  await page.getByRole("link", { name: "Open document" }).click();
  await expect(page).toHaveURL(/\/documents\/[0-9a-f-]+/, { timeout: 30_000 });
  await expect(
    page.getByText("MUTUAL NON-DISCLOSURE AGREEMENT", { exact: false }).first(),
  ).toBeVisible({ timeout: 30_000 });
}

async function tokenOf(page: Page): Promise<string> {
  const token = await page.evaluate(() =>
    sessionStorage.getItem("pactscope_token"),
  );
  if (!token) throw new Error("no session token");
  return token;
}

/** Clause ids of a version, via the authorized API (for replace checks). */
async function clauseIds(page: Page, versionId: string): Promise<string[]> {
  const token = await tokenOf(page);
  const res = await page.request.get(
    `${API_BASE}/api/v1/documents/${versionId}/clauses?limit=100&offset=0`,
    { headers: { Authorization: `Bearer ${token}` } },
  );
  expect(res.ok()).toBeTruthy();
  const body = (await res.json()) as { items: { id: string }[] };
  return body.items.map((c) => c.id);
}

function segmentSection(page: Page) {
  return page.getByRole("region", { name: "Segmentation" });
}

function panel(page: Page) {
  return page.getByRole("region", { name: "Clauses" });
}

test.describe("segment action", () => {
  test.describe.configure({ timeout: 120_000 });

  // Warm the dev server: compile the sign-in, contract-create,
  // and viewer routes once, before any test's clock runs. The
  // viewer warm-up reuses an existing version from the dev DB
  // (seeded runs leave plenty); if none exists yet it is skipped
  // — the tests still pass, just slower on the first viewer open.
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
      // Warm-up is best-effort: a failure here must not fail the
      // suite, it only means the first test compiles cold.
    } finally {
      await ctx.close();
    }
  });

test("happy path: Segment clauses on gold NDA → 15 clauses, version shown, panel lists them", async ({
  page,
}) => {
  await signIn(page, EMAILS[0]);
  await createContract(page);
  await uploadFixture(page, "gold-nda.pdf");
  await waitReady(page, /Extraction complete — 3 pages ready/);
  await openViewer(page);

  const action = segmentSection(page);
  await expect(action.getByRole("heading", { name: "Segmentation" })).toBeVisible();
  // Empty state first: the version is not segmented yet.
  await expect(
    panel(page).getByText(/No clauses yet for this document version/),
  ).toBeVisible();
  // No confirm step for a first segmentation.
  await action.getByRole("button", { name: "Segment clauses" }).click();
  await expect(
    action.getByText(/Segmented 15 clauses using m2c-rules-2/),
  ).toBeVisible({ timeout: 15_000 });
  // The panel refreshed in place: 15 clauses, first and last in order.
  const items = panel(page).locator("button[data-clause-item]");
  await expect(items).toHaveCount(15, { timeout: 30_000 });
  await expect(items.first()).toContainText("1.1 DEFINITIONS");
  await expect(items.last()).toContainText("9.1 GENERAL");
});

test("confirm-replace: second segmentation requires confirmation and replaces the clause IDs", async ({
  page,
}) => {
  await signIn(page, EMAILS[1]);
  await createContract(page);
  await uploadFixture(page, "gold-nda.pdf");
  await waitReady(page, /Extraction complete — 3 pages ready/);
  await openViewer(page);
  const versionId = versionIdFromUrl(page.url());

  // Count segment POSTs: cancel must send none, confirm exactly one.
  let segmentPosts = 0;
  await page.route("**/api/v1/documents/*/segment", async (route) => {
    segmentPosts += 1;
    await route.continue();
  });

  const action = segmentSection(page);
  await action.getByRole("button", { name: "Segment clauses" }).click();
  await expect(
    action.getByText(/Segmented 15 clauses using m2c-rules-2/),
  ).toBeVisible({ timeout: 15_000 });
  expect(segmentPosts).toBe(1);
  const idsBefore = await clauseIds(page, versionId);
  expect(idsBefore).toHaveLength(15);

  // Second click: a confirm dialog explains the replacement.
  await action.getByRole("button", { name: "Segment clauses" }).click();
  const dialog = action.getByRole("alertdialog");
  await expect(dialog).toBeVisible();
  await expect(dialog).toContainText(/Replace the existing segmentation/);
  await expect(dialog).toContainText(/including new clause IDs/);
  await expect(dialog).toContainText(
    /previously verified evidence that refers to the old clause IDs will become stale/,
  );
  // Cancel sends no request and leaves the clauses untouched.
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toHaveCount(0);
  expect(segmentPosts).toBe(1);
  expect(await clauseIds(page, versionId)).toEqual(idsBefore);

  // Confirming replaces: one more request, same count, new IDs.
  await action.getByRole("button", { name: "Segment clauses" }).click();
  await action
    .getByRole("button", { name: "Replace clauses" })
    .click();
  await expect(
    action.getByText(/Segmented 15 clauses using m2c-rules-2/),
  ).toBeVisible({ timeout: 15_000 });
  expect(segmentPosts).toBe(2);
  const idsAfter = await clauseIds(page, versionId);
  expect(idsAfter).toHaveLength(15);
  expect(idsAfter).not.toEqual(idsBefore);
  await expect(
    panel(page).locator("button[data-clause-item]"),
  ).toHaveCount(15);
  await page.unroute("**/api/v1/documents/*/segment");
});

test("error + retry: a 409 surfaces in plain words, retry then succeeds", async ({
  page,
}) => {
  await signIn(page, EMAILS[2]);
  await createContract(page);
  await uploadFixture(page, "gold-nda.pdf");
  await waitReady(page, /Extraction complete — 3 pages ready/);
  await openViewer(page);

  // First segment attempt fails with the server's exact 409
  // envelope; later attempts pass through to the real API.
  let attempts = 0;
  await page.route("**/api/v1/documents/*/segment", async (route) => {
    attempts += 1;
    if (attempts === 1) {
      await route.fulfill({
        status: 409,
        contentType: "application/json",
        body: JSON.stringify({
          error: {
            code: "CONFLICT",
            message:
              "Only a ready or partially extracted document version can be segmented.",
          },
        }),
      });
    } else {
      await route.continue();
    }
  });

  const action = segmentSection(page);
  await action.getByRole("button", { name: "Segment clauses" }).click();
  const alert = action.getByRole("alert");
  await expect(alert).toBeVisible({ timeout: 15_000 });
  await expect(alert).toContainText(
    /Only a ready or partially extracted document version can be segmented/,
  );
  // No raw code or status leaks into the message.
  await expect(alert).not.toContainText("CONFLICT");
  await expect(alert).not.toContainText("409");
  // Retry re-issues the request and succeeds against the real API.
  await action.getByRole("button", { name: "Retry segmentation" }).click();
  await expect(
    action.getByText(/Segmented 15 clauses using m2c-rules-2/),
  ).toBeVisible({ timeout: 15_000 });
  expect(attempts).toBe(2);
  await expect(
    panel(page).locator("button[data-clause-item]"),
  ).toHaveCount(15, { timeout: 30_000 });
  await page.unroute("**/api/v1/documents/*/segment");
});

test("double-click does not double-submit: one segment request only", async ({
  page,
}) => {
  await signIn(page, EMAILS[0]);
  await createContract(page);
  await uploadFixture(page, "gold-nda.pdf");
  await waitReady(page, /Extraction complete — 3 pages ready/);
  await openViewer(page);

  // Slow the segment response down so a second activation could
  // race the first before the button disables.
  let segmentPosts = 0;
  await page.route("**/api/v1/documents/*/segment", async (route) => {
    segmentPosts += 1;
    await new Promise((r) => setTimeout(r, 800));
    await route.continue();
  });

  const action = segmentSection(page);
  const button = action.getByRole("button", { name: "Segment clauses" });
  await button.dblclick().catch(() => undefined);
  await expect(
    action.getByText(/Segmented 15 clauses using m2c-rules-2/),
  ).toBeVisible({ timeout: 15_000 });
  expect(segmentPosts).toBe(1);
  await expect(
    panel(page).locator("button[data-clause-item]"),
  ).toHaveCount(15, { timeout: 30_000 });
  await page.unroute("**/api/v1/documents/*/segment");
});

test("cross-tenant: no action is available for another tenant's document", async ({
  page,
}) => {
  await signIn(page, EMAILS[1]);
  await createContract(page);
  await uploadFixture(page, "gold-nda.pdf");
  await waitReady(page, /Extraction complete — 3 pages ready/);
  await openViewer(page);
  const viewerUrl = page.url();

  // Segment as the owner via the UI, so the version really has clauses.
  const action = segmentSection(page);
  await action.getByRole("button", { name: "Segment clauses" }).click();
  await expect(
    action.getByText(/Segmented 15 clauses using m2c-rules-2/),
  ).toBeVisible({ timeout: 15_000 });

  // Sign in as a different seeded user (different tenant).
  await page.evaluate(() => sessionStorage.clear());
  await signIn(page, EMAILS[2]);
  await page.goto(viewerUrl);
  await page.waitForLoadState("networkidle");
  await expect(page.getByText("Document not found")).toBeVisible({
    timeout: 15_000,
  });
  await expect(
    page.getByRole("region", { name: "Segmentation" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("region", { name: "Clauses" }),
  ).toHaveCount(0);
});

test("no horizontal overflow at 360, 768, 1024, 1280 px, including with the confirm dialog open", async ({
  page,
}) => {
  await signIn(page, EMAILS[2]);
  await createContract(page);
  await uploadFixture(page, "gold-nda.pdf");
  await waitReady(page, /Extraction complete — 3 pages ready/);
  await openViewer(page);

  const action = segmentSection(page);
  await action.getByRole("button", { name: "Segment clauses" }).click();
  await expect(
    action.getByText(/Segmented 15 clauses using m2c-rules-2/),
  ).toBeVisible({ timeout: 15_000 });
  await expect(
    panel(page).locator("button[data-clause-item]"),
  ).toHaveCount(15, { timeout: 30_000 });

  const viewerUrl = page.url();
  for (const width of [360, 768, 1024, 1280]) {
    await page.setViewportSize({ width, height: 800 });
    await page.waitForTimeout(300);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow, `horizontal overflow at ${width}px`).toBe(0);
  }

  // The confirm dialog itself must not overflow or clip at 360 px.
  await page.setViewportSize({ width: 360, height: 800 });
  await action.getByRole("button", { name: "Segment clauses" }).click();
  const dialog = action.getByRole("alertdialog");
  await expect(dialog).toBeVisible();
  const dialogOverflow = await page.evaluate(() => {
    const el = document.querySelector('[role="alertdialog"]');
    if (!el) return -1;
    const rect = el.getBoundingClientRect();
    return rect.right > document.documentElement.clientWidth ? 1 : 0;
  });
  expect(dialogOverflow, "confirm dialog overflows at 360px").toBe(0);
  const overflow360 = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow360, "horizontal overflow at 360px with dialog open").toBe(0);
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await page.goto(viewerUrl);
  await page.waitForLoadState("networkidle");
});

});
