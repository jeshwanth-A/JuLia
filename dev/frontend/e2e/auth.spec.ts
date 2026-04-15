import { expect, test } from "./fixtures";

function extractDebugCode(text: string | null): string {
  const match = String(text ?? "").match(/(\d{6})/);
  if (!match) {
    throw new Error(`Unable to find a 6-digit verification code in: ${text}`);
  }
  return match[1];
}

test("signup, verify email, and finish forge setup", async ({ page, waitForWorkspaceChrome }) => {
  await page.goto("/signup");

  await page.getByLabel("Username").fill("newbuilder");
  await page.getByLabel("Email").fill("newbuilder@example.com");
  await page.getByLabel(/^Password$/).fill("Password123!");
  await page.getByLabel(/^Confirm Password$/).fill("Password123!");
  await page.getByRole("button", { name: "Create account" }).click();

  await expect(page).toHaveURL(/\/auth\/verify-email-code\?mode=signup/);
  const debugCode = extractDebugCode(await page.getByText(/Debug code:/).textContent());
  await page.getByLabel("Verification code").fill(debugCode);
  await page.getByRole("button", { name: "Verify code" }).click();

  await expect(page).toHaveURL(/\/forge\/setup/);
  await page.getByLabel("Forge Name").fill("newbuilder-space");
  await page.getByRole("button", { name: "Lock Forge name" }).click();

  await expect(page).toHaveURL(/\/workspace/);
  await waitForWorkspaceChrome();
});

test("login and logout through settings", async ({ page }) => {
  await page.goto("/login?next=%2Fsettings");

  await page.getByLabel("Email").fill("buyer@example.com");
  await page.getByLabel("Password").fill("Password123!");
  await page.getByRole("button", { name: "Sign in" }).click();

  await expect(page).toHaveURL(/\/settings$/);
  await expect(page.getByRole("button", { name: "Log out" })).toBeVisible();
  await page.getByRole("button", { name: "Log out" }).click();

  await expect(page).toHaveURL(/\/login\?next=%2Fsettings$/);
});

test("refreshes the session and survives a browser reload", async ({
  page,
  readMockState,
  waitForWorkspaceChrome,
}) => {
  await page.goto("/login");

  await page.getByLabel("Email").fill("refresh@example.com");
  await page.getByLabel("Password").fill("Password123!");
  await page.getByRole("button", { name: "Sign in" }).click();

  await expect(page).toHaveURL(/\/workspace/);
  await waitForWorkspaceChrome();

  await page.reload();
  await waitForWorkspaceChrome();

  await expect
    .poll(async () => (await readMockState()).counters.auth_refresh)
    .toBeGreaterThan(0);
});

test("password reset issues a token, updates the password, and logs in with it", async ({
  page,
  waitForWorkspaceChrome,
}) => {
  await page.goto("/forgot-password");

  await page.getByLabel("Email").fill("buyer@example.com");
  await page.getByRole("button", { name: "Send reset link" }).click();
  await expect(page.getByText("If the account exists, a reset email has been sent.")).toBeVisible();

  await page.getByRole("link", { name: "Continue reset" }).click();
  await expect(page).toHaveURL(/\/reset-password\?token=/);

  await page.getByLabel("New password").fill("UpdatedPassword123!");
  await page.getByLabel("Confirm password").fill("UpdatedPassword123!");
  await page.getByRole("button", { name: "Update password" }).click();

  await expect(page).toHaveURL(/\/login$/);
  await page.getByLabel("Email").fill("buyer@example.com");
  await page.getByLabel("Password").fill("UpdatedPassword123!");
  await page.getByRole("button", { name: "Sign in" }).click();

  await expect(page).toHaveURL(/\/workspace/);
  await waitForWorkspaceChrome();
});

test("completes the Google OAuth callback flow", async ({ page, waitForWorkspaceChrome }) => {
  await page.goto("/login");

  await Promise.all([
    page.waitForURL(/\/auth\/callback/),
    page.getByRole("button", { name: "Continue with Google" }).click(),
  ]);

  await page.waitForURL(/\/workspace/);
  await waitForWorkspaceChrome();
});
