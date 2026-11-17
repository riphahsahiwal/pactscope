import { expect, test } from "@playwright/test";

/**
 * Smoke test for the M0 shells: sign-in page and dashboard.
 *
 * Preconditions (Step 10 gate): local API running on port 8001 and the
 * dev database seeded with scripts/seed.py, which creates the synthetic
 * user synthetic-reviewer@example.invalid and one synthetic contract.
 */

const SEEDED_EMAIL = "synthetic-reviewer@example.invalid";
const SEEDED_CONTRACT = "Synthetic Service Agreement (seed)";

test("sign-in page renders", async ({ page }) => {
  await page.goto("/sign-in");
  await expect(
    page.getByRole("heading", { name: "Sign in to PactScope" }),
  ).toBeVisible();
  await expect(page.getByLabel("Email")).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Sign in (local development)" }),
  ).toBeVisible();
});

test("dashboard without a token asks for sign-in", async ({ page }) => {
  await page.goto("/dashboard");
  await expect(
    page.getByRole("heading", { name: "Sign in required" }),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Go to sign-in" }),
  ).toBeVisible();
});

test("unknown email shows an error and stays on sign-in", async ({
  page,
}) => {
  await page.goto("/sign-in");
  await page.getByLabel("Email").fill("nobody@example.invalid");
  await page
    .getByRole("button", { name: "Sign in (local development)" })
    .click();
  // getByRole("alert") also matches Next.js's own route-announcer div,
  // so target the error text directly.
  await expect(
    page.getByText("No local account matches that email"),
  ).toBeVisible();
  await expect(page).toHaveURL(/\/sign-in/);
});

test("seeded user signs in and sees the seeded contract", async ({
  page,
}) => {
  await page.goto("/sign-in");
  await page.getByLabel("Email").fill(SEEDED_EMAIL);
  await page
    .getByRole("button", { name: "Sign in (local development)" })
    .click();
  await expect(page).toHaveURL(/\/dashboard/);
  await expect(page.getByText(SEEDED_CONTRACT)).toBeVisible();
});
