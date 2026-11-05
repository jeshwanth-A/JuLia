import { test, expect } from "./fixtures";

// The seller console and the admin backoffice were removed from Fora. /seller now forwards to the Account section
// of Settings and /admin forwards to the workspace, for every role. These specs pin that: no role gets a console
// page, and signed-out visitors still have to log in first.

for (const email of ["buyer@example.com", "seller@example.com", "admin@example.com"]) {
  const role = email.split("@")[0];

  test(`${role}: /seller forwards to the Account settings (no seller console)`, async ({ page, seedAuth }) => {
    await seedAuth(email);

    await page.goto("/seller");
    await expect(page).toHaveURL(/\/settings(\?section=account)?$/);
    await expect(page.getByRole("heading", { name: "Settings", level: 1 })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Account", level: 2 })).toBeVisible();
    await expect(page.getByRole("heading", { name: /Seller Console/i })).toHaveCount(0);
  });

  test(`${role}: /admin forwards to the workspace (no admin backoffice)`, async ({
    page,
    seedAuth,
    waitForWorkspaceChrome,
  }) => {
    await seedAuth(email);

    await page.goto("/admin");
    await expect(page).toHaveURL(/\/workspace$/);
    await waitForWorkspaceChrome();
    await expect(page.getByRole("heading", { name: /Admin Backoffice|Platform health/i })).toHaveCount(0);
  });
}

test("signed-out visitors are sent to login before /seller and /admin", async ({ page }) => {
  await page.goto("/seller");
  await expect(page).toHaveURL(/\/login\?next=%2Fseller$/);
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();

  await page.goto("/admin");
  await expect(page).toHaveURL(/\/login\?next=%2Fadmin$/);
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
});
