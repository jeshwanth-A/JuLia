import { test } from "./fixtures";

const OUT = process.env.SHOTS_DIR ?? "test-results/shots";
const shot = async (page: import("@playwright/test").Page, name: string) => {
  await page.waitForTimeout(700);
  await page.screenshot({ path: `${OUT}/${name}.png` });
};
const tryStep = async (name: string, fn: () => Promise<void>) => {
  try { await fn(); } catch (e) { console.log(`SKIP ${name}: ${String(e).slice(0, 120)}`); }
};

test.use({ viewport: { width: 1440, height: 900 } });
test.setTimeout(240_000);

test("shots: public pages", async ({ page }) => {
  for (const p of ["login", "signup", "forgot-password", "welcome"]) {
    await tryStep(p, async () => { await page.goto(`/${p}`); await shot(page, `auth-${p}`); });
  }
});

test("shots: workspace", async ({ page, seedAuth, waitForWorkspaceChrome }) => {
  await seedAuth("buyer@example.com");
  await page.goto("/workspace");
  await page.getByText("Sessions").first().waitFor({ timeout: 60000 }); await page.waitForTimeout(2500);
  await shot(page, "workspace-empty");
  await tryStep("session", async () => {
    await page.getByRole("button", { name: /New session|Start session/ }).first().click({ timeout: 5000 });
    await shot(page, "workspace-session");
  });
  await tryStep("query", async () => {
    const box = page.getByRole("textbox").first();
    await box.fill("Summarise the repo and list the next three tasks", { timeout: 5000 });
    await shot(page, "querybar-typed");
    await box.press("Enter");
    await page.waitForTimeout(4000);
    await shot(page, "chat-reply");
  });
  for (const tab of ["Files", "Run", "Runs", "Monitor", "Context", "Memory", "Programs"]) {
    await tryStep(`tab ${tab}`, async () => {
      await page.getByRole("tab", { name: tab, exact: true }).click({ timeout: 2500 });
      await shot(page, `panel-${tab.toLowerCase()}`);
    });
  }
  await tryStep("options", async () => {
    await page.getByRole("button", { name: "Options" }).click({ timeout: 3000 });
    await shot(page, "querybar-options");
    await page.keyboard.press("Escape");
  });
  for (const name of ["Settings", "Tools", "Skills", "Store", "Plugins", "Views", "Memory", "Projects", "Agents", "Activity", "Sessions", "Work"]) {
    await tryStep(`btn ${name}`, async () => {
      await page.getByRole("button", { name, exact: true }).first().click({ timeout: 2000 });
      await shot(page, `open-${name.toLowerCase()}`);
      await page.keyboard.press("Escape");
    });
  }
});

test("shots: app pages", async ({ page, seedAuth }) => {
  await seedAuth("buyer@example.com");
  for (const p of ["projects", "account", "settings", "plugins", "packages", "fora"]) {
    await tryStep(p, async () => { await page.goto(`/${p}`); await page.waitForTimeout(1500); await shot(page, `page-${p}`); });
  }
});
