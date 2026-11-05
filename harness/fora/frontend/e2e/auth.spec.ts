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

test("password login without a challenge, then sign out through settings", async ({ page }) => {
  await page.goto("/login?next=%2Fsettings");

  await page.getByLabel("Email").fill("buyer@example.com");
  await page.getByLabel("Password").fill("Password123!");
  await page.getByRole("button", { name: "Continue with email OTP" }).click();

  await expect(page).toHaveURL(/\/settings$/);
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();

  // Signing out keeps you on Settings, whose Account section turns back into the sign-in form.
  await expect(page).toHaveURL(/\/settings$/);
  await expect(page.getByText(/Signed in as/)).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Email + OTP", level: 3 })).toBeVisible();
  await expect(page.getByRole("button", { name: "Continue with Google" })).toBeVisible();
});

test("login with an email one-time code, then sign out through settings", async ({ page }) => {
  // otp@example.com is answered with an email-code challenge by the mock (the current Fora login path).
  await page.goto("/login?next=%2Fsettings");

  await page.getByLabel("Email").fill("otp@example.com");
  await page.getByLabel("Password").fill("Password123!");
  await page.getByRole("button", { name: "Continue with email OTP" }).click();

  await expect(page).toHaveURL(/\/auth\/verify-email-code\?mode=login/);
  const debugCode = extractDebugCode(await page.getByText(/Debug code:/).textContent());
  await page.getByLabel("Verification code").fill("000000");
  await page.getByRole("button", { name: "Verify code" }).click();
  await expect(page.getByText("Invalid verification code.")).toBeVisible();

  await page.getByLabel("Verification code").fill(debugCode);
  await page.getByRole("button", { name: "Verify code" }).click();

  await expect(page).toHaveURL(/\/settings$/);
  await expect(page.getByText("Signed in as", { exact: true })).toBeVisible();
  await expect(page.getByText("otp@example.com", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  // Signing out keeps you on Settings, whose Account section turns back into the sign-in form.
  await expect(page).toHaveURL(/\/settings$/);
  await expect(page.getByText(/Signed in as/)).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Email + OTP", level: 3 })).toBeVisible();
  await expect(page.getByRole("button", { name: "Continue with Google" })).toBeVisible();
});

test("refreshes the session and survives a browser reload", async ({
  page,
  readMockState,
  waitForWorkspaceChrome,
}) => {
  await page.goto("/login");

  await page.getByLabel("Email").fill("refresh@example.com");
  await page.getByLabel("Password").fill("Password123!");
  await page.getByRole("button", { name: "Continue with email OTP" }).click();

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
  const forgotResponse = page.waitForResponse(
    (response) => response.url().endsWith("/api/auth/forgot-password") && response.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Send reset link" }).click();
  await expect(page.getByText("If the account exists, a reset email has been sent.")).toBeVisible();

  // The page only shows a "Continue reset" dev link when dev mode is on (this suite runs with it off, like production),
  // so follow the link a real reset email would carry: the token comes from the API response.
  const { reset_token: resetToken } = await (await forgotResponse).json();
  expect(resetToken).toBeTruthy();
  await page.goto(`/reset-password?token=${encodeURIComponent(resetToken)}`);
  await expect(page).toHaveURL(/\/reset-password\?token=/);

  await page.getByLabel("New password").fill("UpdatedPassword123!");
  await page.getByLabel("Confirm password").fill("UpdatedPassword123!");
  await page.getByRole("button", { name: "Update password" }).click();

  await expect(page).toHaveURL(/\/login$/);
  await page.getByLabel("Email").fill("buyer@example.com");
  await page.getByLabel("Password").fill("UpdatedPassword123!");
  await page.getByRole("button", { name: "Continue with email OTP" }).click();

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
