import { test, expect } from "./fixtures";

test("buyer users are redirected away from seller and admin routes", async ({ page, seedAuth }) => {
  await seedAuth("buyer@example.com");

  await page.goto("/seller");
  await expect(page).toHaveURL(/\/seller$/);
  await expect(page.getByRole("heading", { name: "Seller Console coming soon" })).toBeVisible();

  await page.goto("/admin");
  await expect(page).toHaveURL(/\/admin$/);
  await expect(page.getByRole("heading", { name: "Admin Backoffice coming soon" })).toBeVisible();
});

test("seller users can open seller routes but not admin routes", async ({ page, seedAuth }) => {
  await seedAuth("seller@example.com");

  await page.goto("/seller");
  await expect(page).toHaveURL(/\/seller$/);
  await expect(page.getByRole("heading", { name: "Seller Console coming soon" })).toBeVisible();

  await page.goto("/admin");
  await expect(page).toHaveURL(/\/admin$/);
  await expect(page.getByRole("heading", { name: "Admin Backoffice coming soon" })).toBeVisible();
});

test("admin users can open admin and seller routes", async ({ page, seedAuth }) => {
  await seedAuth("admin@example.com");

  await page.goto("/admin");
  await expect(page).toHaveURL(/\/admin$/);
  await expect(page.getByRole("heading", { name: "Platform health" })).toBeVisible();

  await page.goto("/seller");
  await expect(page).toHaveURL(/\/seller$/);
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
});
