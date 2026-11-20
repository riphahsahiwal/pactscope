import path from "node:path";

import { expect, test, type Browser, type Page } from "@playwright/test";

/**
 * M3-B workstream E E2E: the read-only risk-candidate inspection
 * surface in the document viewer. Uses the seeded dev database and
 * the gold fixtures; never uploads a real contract. The API must be
 * running on :8001 (the Playwright config starts the web dev server
 * on :3001).
 *
 * Warm-up: same pattern as segment-action.spec.ts — cold Turbopack
 * compiles are slow on this VM, so `beforeAll` signs in once and
 * visits an existing viewer's URL before any test's clock runs.
 *
 * Grounded expectations (verified live 2026-11-20 via the API):
 * gold-nda.pdf segments to 15 clauses with classifier
 * `m2c-rules-1` (M3-B-R2: the active classifier is now
 * `m2c-rules-2`, and the expects below assert it); analyzing
 * it returns a completed run with 11
 * candidates (all `confidentiality_survival`, medium/low), 15
 * abstentions, 0 rejected verification. Re-analysis returns the
 * SAME run id (idempotent). Re-segmentation stales the old
 * candidates (default findings list → 0, stale list → 11) and a
 * re-analysis produces a NEW run id with NEW finding ids.
 * Unsegmented analyze is refused with 409 NOT_SEGMENTED and the
 * message "The document version has not been segmented."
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
const DISCLAIMER_LINE = "Automated review suggestion; not legal advice.";
const DISCLAIMER_FULL =
  "PactScope extracts and organises contract text. " +
  "It does not provide legal advice. " +
  "The risk candidates in this report are automated review prompts " +
  "based on patterns in the contract text. They are not findings of " +
  "illegality, invalidity, unenforceability, or non-compliance, and " +
  "they do not assess whether any term is adequate, fair, or " +
  "enforceable. Each candidate should be reviewed by a qualified " +
  "person with the source text cited. " +
  "PactScope does not replace legal advice.";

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
  const title = `E2E Risk Candidates ${Date.now()}`;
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

function idsFromUrl(url: string): { contractId: string; versionId: string } {
  const match = /\/contracts\/([0-9a-f-]+)\/documents\/([0-9a-f-]+)/.exec(url);
  if (!match) throw new Error(`no contract/version ids in ${url}`);
  return { contractId: match[1], versionId: match[2] };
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

/** Current finding ids of a contract, via the authorized API. */
async function findingIds(page: Page, contractId: string): Promise<string[]> {
  const token = await tokenOf(page);
  const res = await page.request.get(
    `${API_BASE}/api/v1/contracts/${contractId}/findings?limit=100&offset=0`,
    { headers: { Authorization: `Bearer ${token}` } },
  );
  expect(res.ok()).toBeTruthy();
  const body = (await res.json()) as { items: { id: string }[] };
  return body.items.map((f) => f.id);
}

function segmentSection(page: Page) {
  return page.getByRole("region", { name: "Segmentation" });
}

function candidatesSection(page: Page) {
  return page.getByRole("region", { name: "Potential issues" });
}

async function segmentDocument(page: Page) {
  const action = segmentSection(page);
  await action.getByRole("button", { name: "Segment clauses" }).click();
  await expect(
    action.getByText(/Segmented 15 clauses using m2c-rules-2/),
  ).toBeVisible({ timeout: 15_000 });
}

async function analyzeDocument(page: Page) {
  const section = candidatesSection(page);
  const button = section.getByRole("button", {
    name: "Analyze for potential issues",
  });
  await expect(button).toBeEnabled({ timeout: 15_000 });
  await button.click();
  const dialog = section.getByRole("alertdialog");
  await expect(dialog).toBeVisible();
  await dialog.getByRole("button", { name: "Run analysis" }).click();
}

/** The run id shown in the diagnostics block. */
async function diagnosticsRunId(page: Page): Promise<string> {
  const section = candidatesSection(page);
  // Diagnostics load after the success message (findings first,
  // then run + outcomes), so wait for the run-metadata line before
  // reading the id — otherwise this races the async load.
  await expect(
    section.getByText(/Rule set m3b-rules-3 · Classifier/),
  ).toBeVisible({ timeout: 15_000 });
  const text = (await section.textContent()) ?? "";
  const match = /Run ([0-9a-f-]{36})/.exec(text);
  if (!match) throw new Error(`no run id in diagnostics: ${text.slice(0, 200)}`);
  return match[1];
}

test.describe("risk candidates", () => {
  test.describe.configure({ timeout: 120_000 });

  // Warm the dev server: compile the sign-in, contract-create,
  // and viewer routes once, before any test's clock runs.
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

test("happy path: analyze gold NDA → 11 candidates with evidence + diagnostics, no decision controls", async ({
  page,
}) => {
  await signIn(page, EMAILS[0]);
  await createContract(page);
  await uploadFixture(page, "gold-nda.pdf");
  await waitReady(page, /Extraction complete — 3 pages ready/);
  await openViewer(page);
  await segmentDocument(page);

  const section = candidatesSection(page);
  // Provisional banner + disclaimer line are visible before any run.
  await expect(
    section.getByText(/Provisional and unreviewed — these are potential issues, not legal findings/),
  ).toBeVisible();
  await expect(section.getByText(DISCLAIMER_LINE)).toBeVisible();
  // Empty state first: no candidates yet.
  await expect(
    section.getByText(
      "No potential issues identified by the current experimental rules",
    ),
  ).toBeVisible();
  await expect(section.getByText(/No risks found/)).toHaveCount(0);

  // Confirm step, then the run completes and the list refreshes.
  await analyzeDocument(page);
  await expect(
    section.getByText(/Analysis complete — 11 potential issues identified in run /),
  ).toBeVisible({ timeout: 30_000 });
  const items = section.locator("[data-finding-item]");
  await expect(items).toHaveCount(11, { timeout: 30_000 });
  // Every candidate shows its review priority as text, its rule,
  // and verified evidence.
  await expect(items.first()).toContainText("Review priority: medium");
  await expect(
    section.getByText("Review priority: low").first(),
  ).toBeVisible();
  await expect(
    section.getByText(/Rule m3b-confidentiality_survival-01/).first(),
  ).toBeVisible();
  await expect(
    section.getByText(/Evidence verification: verified/).first(),
  ).toBeVisible();
  // Diagnostics: counts with abstentions visible, run metadata.
  await expect(
    section.getByText(/Candidates: 11 · Abstentions: 15 · Rejected verification: 0/),
  ).toBeVisible();
  await expect(
    section.getByText(/Rule set m3b-rules-3 · Classifier m2c-rules-2 · Purpose evaluation/),
  ).toBeVisible();
  // Full disclaimer behind the toggle, marked PROVISIONAL, verbatim.
  await section
    .getByRole("button", { name: "Read the full limitation statement" })
    .click();
  const full = section.getByText(/PactScope extracts and organises/);
  await expect(full).toBeVisible();
  expect(await full.textContent()).toBe(DISCLAIMER_FULL);
  await expect(
    section.getByText(/PROVISIONAL — draft wording, not approved/),
  ).toBeVisible();
  // No approve/reject/export/graph controls anywhere on the page.
  await expect(
    page.getByRole("button", { name: /approve|reject|export|graph/i }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("link", { name: /export|graph/i }),
  ).toHaveCount(0);
});

test("idempotent re-run: analyzing again returns the same run, still 11 candidates", async ({
  page,
}) => {
  await signIn(page, EMAILS[1]);
  await createContract(page);
  await uploadFixture(page, "gold-nda.pdf");
  await waitReady(page, /Extraction complete — 3 pages ready/);
  await openViewer(page);
  await segmentDocument(page);

  const section = candidatesSection(page);
  await analyzeDocument(page);
  await expect(
    section.getByText(/Analysis complete — 11 potential issues identified in run /),
  ).toBeVisible({ timeout: 30_000 });
  const firstRunId = await diagnosticsRunId(page);
  const firstIds = await findingIds(page, idsFromUrl(page.url()).contractId);

  await analyzeDocument(page);
  await expect(
    section.getByText(/the existing run for these inputs — no duplicate candidates were created/),
  ).toBeVisible({ timeout: 30_000 });
  expect(await diagnosticsRunId(page)).toBe(firstRunId);
  expect(await findingIds(page, idsFromUrl(page.url()).contractId)).toEqual(
    firstIds,
  );
  await expect(section.locator("[data-finding-item]")).toHaveCount(11);
});

test("re-segmentation stales old candidates; re-analysis shows the new run's candidates", async ({
  page,
}) => {
  await signIn(page, EMAILS[1]);
  await createContract(page);
  await uploadFixture(page, "gold-nda.pdf");
  await waitReady(page, /Extraction complete — 3 pages ready/);
  await openViewer(page);
  await segmentDocument(page);

  const section = candidatesSection(page);
  await analyzeDocument(page);
  await expect(
    section.getByText(/Analysis complete — 11 potential issues identified in run /),
  ).toBeVisible({ timeout: 30_000 });
  const { contractId } = idsFromUrl(page.url());
  const oldRunId = await diagnosticsRunId(page);
  const oldIds = await findingIds(page, contractId);
  expect(oldIds).toHaveLength(11);

  // Re-segment (confirm the replacement): the panel remounts and
  // the current list is empty — the old candidates never reappear.
  const action = segmentSection(page);
  await action.getByRole("button", { name: "Segment clauses" }).click();
  const dialog = action.getByRole("alertdialog");
  await expect(dialog).toBeVisible();
  await dialog.getByRole("button", { name: "Replace clauses" }).click();
  await expect(
    action.getByText(/Segmented 15 clauses using m2c-rules-2/),
  ).toBeVisible({ timeout: 15_000 });
  await expect(
    section.getByText(
      "No potential issues identified by the current experimental rules",
    ),
  ).toBeVisible({ timeout: 30_000 });
  await expect(section.locator("[data-finding-item]")).toHaveCount(0);
  expect(await findingIds(page, contractId)).toHaveLength(0);

  // Re-analysis produces a new run with new candidate ids.
  await analyzeDocument(page);
  await expect(
    section.getByText(/Analysis complete — 11 potential issues identified in run /),
  ).toBeVisible({ timeout: 30_000 });
  expect(await diagnosticsRunId(page)).not.toBe(oldRunId);
  const newIds = await findingIds(page, contractId);
  expect(newIds).toHaveLength(11);
  expect(newIds.filter((id) => oldIds.includes(id))).toHaveLength(0);
  await expect(section.locator("[data-finding-item]")).toHaveCount(11);
});

test("NOT_SEGMENTED: button disabled before segmentation; a 409 surfaces its code, retry succeeds", async ({
  page,
}) => {
  await signIn(page, EMAILS[2]);
  await createContract(page);
  await uploadFixture(page, "gold-nda.pdf");
  await waitReady(page, /Extraction complete — 3 pages ready/);
  await openViewer(page);

  const section = candidatesSection(page);
  const button = section.getByRole("button", {
    name: "Analyze for potential issues",
  });
  await expect(button).toBeDisabled({ timeout: 15_000 });
  await expect(
    section.getByText(/Segment the document first/),
  ).toBeVisible();
  await segmentDocument(page);

  // First analyze attempt fails with the server's exact 409
  // envelope; later attempts pass through to the real API.
  let attempts = 0;
  await page.route("**/api/v1/contracts/*/analyze", async (route) => {
    attempts += 1;
    if (attempts === 1) {
      await route.fulfill({
        status: 409,
        contentType: "application/json",
        body: JSON.stringify({
          error: {
            code: "NOT_SEGMENTED",
            message: "The document version has not been segmented.",
          },
        }),
      });
    } else {
      await route.continue();
    }
  });

  await analyzeDocument(page);
  const alert = section.getByRole("alert");
  await expect(alert).toBeVisible({ timeout: 15_000 });
  await expect(alert).toContainText("NOT_SEGMENTED");
  await expect(alert).toContainText(
    "The document version has not been segmented.",
  );
  await expect(alert).not.toContainText("409");
  // Retry re-issues the request and succeeds against the real API.
  await section.getByRole("button", { name: "Retry analysis" }).click();
  await expect(
    section.getByText(/Analysis complete — 11 potential issues identified in run /),
  ).toBeVisible({ timeout: 30_000 });
  expect(attempts).toBe(2);
  await expect(section.locator("[data-finding-item]")).toHaveCount(11);
  await page.unroute("**/api/v1/contracts/*/analyze");
});

test("empty state: a segmented version with no current candidates shows the exact wording", async ({
  page,
}) => {
  await signIn(page, EMAILS[0]);
  await createContract(page);
  await uploadFixture(page, "gold-nda.pdf");
  await waitReady(page, /Extraction complete — 3 pages ready/);

  // The findings list is intercepted to return zero current
  // candidates (no fixture produces a natural zero-candidate run):
  // this renders the panel's empty state on a real segmented
  // version. The analyze POST itself is NOT intercepted.
  await page.route("**/api/v1/contracts/*/findings*", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        items: [],
        total: 0,
        disclaimer: DISCLAIMER_LINE,
        disclaimer_full: DISCLAIMER_FULL,
        disclaimer_provisional: true,
      }),
    });
  });

  await openViewer(page);
  await segmentDocument(page);
  const section = candidatesSection(page);
  await expect(
    section.getByText(
      "No potential issues identified by the current experimental rules",
    ),
  ).toBeVisible({ timeout: 30_000 });
  await expect(
    section.getByText(/The experimental rules cover only the listed categories/),
  ).toBeVisible();
  await expect(
    section.getByText(/Absence of a candidate is not a finding of safety/),
  ).toBeVisible();
  await expect(
    section.getByText(/missing_provision category is dormant/),
  ).toBeVisible();
  await expect(section.getByText(/No risks found/)).toHaveCount(0);
  await expect(section.locator("[data-finding-item]")).toHaveCount(0);
  await page.unroute("**/api/v1/contracts/*/findings*");
});

test("cross-tenant: another user's contract shows no candidates section", async ({
  page,
}) => {
  await signIn(page, EMAILS[1]);
  await createContract(page);
  await uploadFixture(page, "gold-nda.pdf");
  await waitReady(page, /Extraction complete — 3 pages ready/);
  await openViewer(page);
  await segmentDocument(page);
  const section = candidatesSection(page);
  await analyzeDocument(page);
  await expect(
    section.getByText(/Analysis complete — 11 potential issues identified in run /),
  ).toBeVisible({ timeout: 30_000 });
  const viewerUrl = page.url();

  // Sign in as a different seeded user (different tenant).
  await page.evaluate(() => sessionStorage.clear());
  await signIn(page, EMAILS[2]);
  await page.goto(viewerUrl);
  await page.waitForLoadState("networkidle");
  await expect(page.getByText("Document not found")).toBeVisible({
    timeout: 15_000,
  });
  await expect(
    page.getByRole("region", { name: "Potential issues" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("region", { name: "Segmentation" }),
  ).toHaveCount(0);
});

test("no horizontal overflow at 390, 768, 1024, 1280 px, including with the confirm dialog open", async ({
  page,
}) => {
  await signIn(page, EMAILS[2]);
  await createContract(page);
  await uploadFixture(page, "gold-nda.pdf");
  await waitReady(page, /Extraction complete — 3 pages ready/);
  await openViewer(page);
  await segmentDocument(page);

  const section = candidatesSection(page);
  await analyzeDocument(page);
  await expect(
    section.getByText(/Analysis complete — 11 potential issues identified in run /),
  ).toBeVisible({ timeout: 30_000 });
  await expect(section.locator("[data-finding-item]")).toHaveCount(11);

  const viewerUrl = page.url();
  for (const width of [390, 768, 1024, 1280]) {
    await page.setViewportSize({ width, height: 844 });
    await page.waitForTimeout(300);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow, `horizontal overflow at ${width}px`).toBe(0);
  }

  // The confirm dialog itself must not overflow or clip at 390 px.
  await page.setViewportSize({ width: 390, height: 844 });
  await section
    .getByRole("button", { name: "Analyze for potential issues" })
    .click();
  const dialog = section.getByRole("alertdialog");
  await expect(dialog).toBeVisible();
  const dialogOverflow = await page.evaluate(() => {
    const el = document.querySelector('[role="alertdialog"]');
    if (!el) return -1;
    const rect = el.getBoundingClientRect();
    return rect.right > document.documentElement.clientWidth ? 1 : 0;
  });
  expect(dialogOverflow, "confirm dialog overflows at 390px").toBe(0);
  const overflow390 = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow390, "horizontal overflow at 390px with dialog open").toBe(0);
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await page.goto(viewerUrl);
  await page.waitForLoadState("networkidle");
});

});
