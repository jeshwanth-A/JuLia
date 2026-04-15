import { expect, test } from "./fixtures";

test("workspace boot creates a runtime session, opens SSE, and connects the agent websocket", async ({
  page,
  readMockState,
  seedAuth,
  waitForWorkspaceChrome,
}) => {
  await seedAuth("buyer@example.com");

  await page.goto("/workspace");
  await waitForWorkspaceChrome();

  await page.getByRole("tab", { name: "Sessions" }).click();
  await expect(page.getByRole("button", { name: /Session / })).toBeVisible();

  await expect
    .poll(async () => (await readMockState()).counters.opencode_session_create)
    .toBeGreaterThan(0);
  await expect
    .poll(async () => (await readMockState()).counters.opencode_event_subscribe)
    .toBeGreaterThan(0);
  const browserSocketConnected = await page.evaluate(async () => {
    return await new Promise<boolean>((resolve) => {
      const socket = new WebSocket("ws://127.0.0.1:4100/ws/agent?protocol=1.1");
      const timer = window.setTimeout(() => {
        socket.close();
        resolve(false);
      }, 5_000);

      socket.addEventListener("open", () => {
        window.clearTimeout(timer);
        socket.send(JSON.stringify({ type: "ping" }));
        socket.close();
        resolve(true);
      });

      socket.addEventListener("error", () => {
        window.clearTimeout(timer);
        resolve(false);
      });
    });
  });
  expect(browserSocketConnected).toBeTruthy();
  await expect
    .poll(async () => (await readMockState()).counters.agent_ws_connect)
    .toBeGreaterThan(0);
  await expect
    .poll(async () => (await readMockState()).counters.project_load)
    .toBeGreaterThan(0);
});

test("switching projects loads the selected workspace project", async ({
  page,
  readMockState,
  seedAuth,
  waitForWorkspaceChrome,
}) => {
  await seedAuth("buyer@example.com");

  await page.goto("/workspace");
  await waitForWorkspaceChrome();

  const alphaProject = page.getByRole("button", { name: "Project Alpha Launch" });
  await expect(alphaProject).toBeVisible();
  await alphaProject.click();

  await expect(page.getByRole("tab", { name: "Sessions" })).toHaveAttribute("aria-selected", "true");
  await expect
    .poll(async () => (await readMockState()).project_loads.some((entry) => entry.project_id === "project-alpha"))
    .toBeTruthy();
});
