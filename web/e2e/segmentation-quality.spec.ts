import path from "node:path";

import { expect, test, type Browser, type Page } from "@playwright/test";

/**
 * M3-C workstream D E2E: the segmentation-quality limitation warning
 * in the document viewer. Uses the seeded dev database and the gold
 * fixtures; ONE upload for the whole file (the serial describe shares
 * a single signed-in page), so the 10-uploads/hour/user quota is
 * barely touched. The API must be running on :8001 (the Playwright
 * config starts the web dev server on :3001).
 *
 * Warm-up: same pattern as segment-action.spec.ts — cold Turbopack
 * compiles are slow on this VM, so `beforeAll` signs in once and
 * visits `/contracts/new` before any test's clock runs.
 *
 * Grounded expectations (verified live 2026-11-21, endpoint + offline
 * probe over the same stored rows with classifier `m2c-rules-3`):
 * gold-nda.pdf segments to 15 clauses and the diagnostic band is
 * `uncertain` (U2 ×2, U5 ×2, U9 ×2, U10 ×2). The live test reads the
 * band from the real endpoint and asserts the warning matches it,
 * rather than hard-coding the band — if the segmenter changes, the
 * test follows the endpoint. The U9/U10 findings are the fixture
 * PDFs' own footer lines ("SYNTHETIC FIXTURE — …", "MUTUAL
 * NON-DISCLOSURE AGREEMENT — PAGE N OF 3"), which the text-only
 * diagnostic cannot recognise as footers — recorded as a known
 * limitation in docs/m3/29 §7, not hidden.
 *
 * The zero-candidate + uncertain case has no natural fixture (no
 * fixture produces a zero-candidate run), so — as in
 * risk-candidates.spec.ts — it intercepts the findings-list GET to
 * return zero current candidates on the real segmented version,
 * with the quality GET intercepted to the uncertain payload. The
 * analyze POST itself is never intercepted.
 */

test.describe.configure({ mode: "serial" });

const EMAIL = "synthetic-operator-a@example.invalid";
const FIXTURES = path.resolve(__dirname, "../../backend/tests/fixtures/m1");
const API_BASE = "http://127.0.0.1:8001";
const WARNING_NAME = "Document structure warning";

const UNCERTAIN_PAYLOAD = {
  document_version_id: "v1",
  classifier_version: "m2c-rules-7",
  clause_count: 15,
  quality_band: "uncertain",
  limitation_statement:
    "The structure of this document could not be fully resolved. " +
    "Some provisions may not have been identified, so the absence " +
    "of a potential issue is not evidence that the contract is safe. " +
    "This is a structural check only, not a legal assessment. " +
    "Review the document text directly.",
  heading_line_count: 9,
  signals: [
    {
      signal: "U2",
      title: "Long unbroken sections",
      detail: "2 clause(s) at least 3x the document's median clause.",
      count: 2,
      evidence: [
        { clause_ordinal: 10, page: 2, start_char: 1200, detail: "292 chars, ratio 3.0x" },
      ],
      note: null,
    },
    {
      signal: "U5",
      title: "Page breaks inside a clause",
      detail: "2 clause(s) span a page break.",
      count: 2,
      evidence: [
        { clause_ordinal: 5, page: 1, start_char: 1075, detail: "Clause spans pages 1–2" },
      ],
      note: null,
    },
    {
      signal: "U1",
      title: "Possible merged provisions (sentence joints inside a clause)",
      detail: "No clean-sentence single-newline joints inside any clause.",
      count: 0,
      evidence: [],
      note: null,
    },
  ],
};

const OK_PAYLOAD = {
  ...UNCERTAIN_PAYLOAD,
  quality_band: "ok",
  clause_count: 15,
  limitation_statement:
    "No structural uncertainty signals were found in this segmentation. " +
    "This is a structural check only — it does not assess whether " +
    "every provision was found, and it is not a legal assessment.",
  signals: UNCERTAIN_PAYLOAD.signals.map((s) => ({ ...s, count: 0, evidence: [] })),
};

let page: Page;
let contractId: string;
let versionId: string;

async function signIn(p: Page, email: string) {
  await p.goto("/sign-in");
  await p.waitForLoadState("networkidle");
  await p.getByLabel("Email").fill(email);
  await p.getByRole("button", { name: "Sign in (local development)" }).click();
  await expect(p).toHaveURL(/\/dashboard/, { timeout: 30_000 });
}

async function tokenOf(p: Page): Promise<string> {
  const token = await p.evaluate(() => sessionStorage.getItem("pactscope_token"));
  if (!token) throw new Error("no session token");
  return token;
}

function idsFromUrl(url: string): { contractId: string; versionId: string } {
  const match = /\/contracts\/([0-9a-f-]+)\/documents\/([0-9a-f-]+)/.exec(url);
  if (!match) throw new Error(`no contract/version ids in ${url}`);
  return { contractId: match[1], versionId: match[2] };
}

async function qualityBand(p: Page): Promise<string> {
  const token = await tokenOf(p);
  const res = await p.request.get(
    `${API_BASE}/api/v1/documents/${versionId}/segmentation-quality`,
    { headers: { Authorization: `Bearer ${token}` } },
  );
  expect(res.ok()).toBeTruthy();
  const body = (await res.json()) as { quality_band: string };
  return body.quality_band;
}

test.beforeAll(async ({ browser }: { browser: Browser }) => {
  page = await browser.newPage();
  await signIn(page, EMAIL);
  // Warm-up: compile the contract routes before any test's clock runs.
  await page.goto("/contracts/new");
  await page.waitForLoadState("networkidle");

  const title = `E2E Segmentation Quality ${Date.now()}`;
  await page.getByLabel("Title").fill(title);
  await page.getByLabel(/Contract type/).fill("nda");
  await page.getByRole("button", { name: "Create contract" }).click();
  await expect(page).toHaveURL(/\/contracts\/[0-9a-f-]+/, { timeout: 15_000 });

  await page
    .getByLabel("Choose a contract file")
    .setInputFiles(path.join(FIXTURES, "gold-nda.pdf"));
  await expect(page.getByText("gold-nda.pdf")).toBeVisible();
  await page.getByRole("button", { name: /^Upload$/ }).click();
  await expect(page.getByText("Upload accepted.")).toBeVisible();
  await expect(page.getByText(/Extraction complete — 3 pages ready/)).toBeVisible({
    timeout: 30_000,
  });

  await page.getByRole("link", { name: "Open document" }).click();
  await expect(page).toHaveURL(/\/documents\/[0-9a-f-]+/, { timeout: 30_000 });
  ({ contractId, versionId } = idsFromUrl(page.url()));

  // Segment from the viewer: the warning mounts with the clause panel.
  const action = page.getByRole("region", { name: "Segmentation" });
  await expect(action.getByRole("heading", { name: "Segmentation" })).toBeVisible();
  await action.getByRole("button", { name: "Segment clauses" }).click();
  await expect(action.getByText(/Segmented 15 clauses using m2c-rules-7/)).toBeVisible({
    timeout: 30_000,
  });
});

test.afterAll(async () => {
  await page.close();
});

test("live: warning is shown on the uncertain gold NDA, with its signals", async () => {
  const band = await qualityBand(page);
  expect(band).toBe("uncertain");
  const warning = page.getByRole("region", { name: WARNING_NAME });
  await expect(warning).toBeVisible({ timeout: 30_000 });
  await expect(warning).toContainText(
    "The structure of this document could not be fully resolved",
  );
  await expect(warning).toContainText("Some provisions may not have been identified");
  // Grounded live signals (endpoint + offline probe, same segmenter + version).
  await expect(warning).toContainText("2 long unbroken sections");
  await expect(warning).toContainText("2 clauses spanning a page break");
  // Never a completeness percentage.
  await expect(warning).not.toContainText("%");
});

test("intercepted ok: no warning on a clean diagnostic", async () => {
  await page.route(
    `**/documents/${versionId}/segmentation-quality`,
    (route) => route.fulfill({ json: OK_PAYLOAD }),
  );
  try {
    await page.reload();
    await page.waitForLoadState("networkidle");
    // The viewer itself loaded (clauses still listed) — only the
    // warning is gone.
    await expect(
      page.getByRole("region", { name: "Clauses" }),
    ).toBeVisible({ timeout: 30_000 });
    await expect(
      page.getByRole("region", { name: WARNING_NAME }),
    ).toHaveCount(0);
  } finally {
    await page.unrouteAll({ behavior: "wait" });
  }
});

test("intercepted failure (PQ-02): a failed diagnostic fetch shows a neutral unavailable state — not a warning, not silence", async () => {
  await page.route(
    `**/documents/${versionId}/segmentation-quality`,
    (route) =>
      route.fulfill({
        status: 500,
        json: {
          error: { code: "INTERNAL_ERROR", message: "Something went wrong." },
        },
      }),
  );
  try {
    await page.reload();
    await page.waitForLoadState("networkidle");
    // The viewer itself loaded (clauses still listed).
    await expect(
      page.getByRole("region", { name: "Clauses" }),
    ).toBeVisible({ timeout: 30_000 });
    // Neutral unavailable state, with the exact wording.
    const unavailable = page.getByRole("region", {
      name: "Document structure check unavailable",
    });
    await expect(unavailable).toBeVisible();
    await expect(unavailable).toContainText("Structure check unavailable");
    await expect(unavailable).toContainText(
      "Structure check unavailable. The document's segmentation quality could not be verified.",
    );
    await expect(unavailable).toContainText(
      "the absence of a warning here is not evidence",
    );
    // No structural warning is invented from the failed fetch.
    await expect(
      page.getByRole("region", { name: WARNING_NAME }),
    ).toHaveCount(0);
  } finally {
    await page.unrouteAll({ behavior: "wait" });
  }
});

test("zero candidates + uncertain diagnostic: the warning is shown, never a confident empty result", async () => {
  await page.route(
    `**/documents/${versionId}/segmentation-quality`,
    (route) => route.fulfill({ json: UNCERTAIN_PAYLOAD }),
  );
  await page.route(
    `**/contracts/${contractId}/findings*`,
    (route) => route.fulfill({ json: { items: [], total: 0 } }),
  );
  try {
    await page.reload();
    await page.waitForLoadState("networkidle");
    // The candidates panel shows its exact empty state …
    await expect(
      page.getByText("No potential issues identified by the current experimental rules"),
    ).toBeVisible({ timeout: 30_000 });
    // … and the limitation warning stands alongside it.
    const warning = page.getByRole("region", { name: WARNING_NAME });
    await expect(warning).toBeVisible();
    await expect(warning).toContainText(
      "The structure of this document could not be fully resolved",
    );
    await expect(warning).toContainText("2 long unbroken sections");
    await expect(page.getByText("No risks found")).toHaveCount(0);
    // No positive "contract is safe/clean" claim anywhere on the
    // page: the warning's own "is not evidence that the contract
    // is safe" is a negation, not a claim, so the check below uses
    // a lookbehind-guarded match (same rule as the Vitest sweep).
    const bodyText = (await page.locator("body").textContent()) ?? "";
    expect(bodyText).not.toMatch(
      /(?<!not evidence that the )contract\s+is\s+(clean|safe)\b/i,
    );
  } finally {
    await page.unrouteAll({ behavior: "wait" });
  }
});

test("keyboard: the details toggle is reachable and reveals the evidence", async () => {
  await page.route(
    `**/documents/${versionId}/segmentation-quality`,
    (route) => route.fulfill({ json: UNCERTAIN_PAYLOAD }),
  );
  try {
    await page.reload();
    await page.waitForLoadState("networkidle");
    const warning = page.getByRole("region", { name: WARNING_NAME });
    await expect(warning).toBeVisible({ timeout: 30_000 });
    const toggle = warning.getByRole("button", { name: "Show details" });
    await expect(toggle).toBeVisible();
    await toggle.focus();
    await expect(toggle).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(
      warning.getByRole("button", { name: "Hide details" }),
    ).toBeVisible();
    await expect(warning).toContainText("Clause 11");
    await expect(warning).toContainText("Page 2");
  } finally {
    await page.unrouteAll({ behavior: "wait" });
  }
});

test("viewports: no horizontal overflow with the warning visible", async () => {
  // Back to the live (uncertain) diagnostic for this check.
  await page.reload();
  await page.waitForLoadState("networkidle");
  await expect(
    page.getByRole("region", { name: WARNING_NAME }),
  ).toBeVisible({ timeout: 30_000 });
  for (const width of [360, 768, 1024, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    await expect(
      page.getByRole("region", { name: WARNING_NAME }),
    ).toBeVisible();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow, `horizontal overflow at ${width}px`).toBe(0);
  }
});
