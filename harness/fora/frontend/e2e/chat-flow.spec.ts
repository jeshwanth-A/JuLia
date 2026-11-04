import { expect, test } from "./fixtures";

// Core chat flow against the mock server: new session -> send -> live status while the agent works ->
// reply lands -> a long turn is stopped and the agent is told to cancel it.
// The mock plays "[chat] ..." as a normal turn and holds "[slow] ..." for 60 s (e2e/mock-server.mjs).
test("chat: new session, send, live status, reply, then Stop a long turn", async ({
  page,
  readMockState,
  seedAuth,
  waitForWorkspaceChrome,
}) => {
  await seedAuth("buyer@example.com");
  await page.goto("/workspace");
  await waitForWorkspaceChrome();

  await page.getByRole("button", { name: "New session" }).click();
  await expect(page.getByRole("button", { name: "Session Workspace Session 1" })).toBeVisible();

  const input = page.getByLabel("Agent query input");
  const send = page.getByLabel("Send query");

  // 1. A normal turn: the live line shows the agent's status, then the reply replaces it.
  await input.fill("[chat] hello from e2e");
  await send.click();
  await expect(page.locator(".workspace-chat-live")).toBeVisible();
  await expect(page.locator(".workspace-message-card").filter({ hasText: "Mock reply to: hello from e2e" })).toBeVisible();
  await expect(page.locator(".workspace-chat-live")).toHaveCount(0);
  await expect
    .poll(async () => (await readMockState()).agent_queries.map((entry) => entry.text))
    .toContain("[chat] hello from e2e");

  // 2. A long turn: Stop ends it in the UI and sends `cancel` for that request.
  await input.fill("[slow] a long task");
  await send.click();
  const live = page.locator(".workspace-chat-live");
  await expect(live).toBeVisible();
  await live.getByRole("button", { name: /stop/i }).click();
  await expect(live).toHaveCount(0);
  // The stopped turn keeps its question with Redo, and never gets a reply.
  await expect(page.locator(".workspace-message-card").filter({ hasText: "[slow] a long task" })).toBeVisible();

  const state = await readMockState();
  const slow = state.agent_queries.find((entry) => entry.text === "[slow] a long task");
  expect(slow?.request_id).toMatch(/^agent-request-/);
  await expect
    .poll(async () => (await readMockState()).agent_cancels.map((entry) => entry.request_id))
    .toContain(slow?.request_id);

  // 3. The composer is usable again right away.
  await input.fill("[chat] after stop");
  await send.click();
  await expect(page.locator(".workspace-message-card").filter({ hasText: "Mock reply to: after stop" })).toBeVisible();
  await expect(page.getByText("Mock reply to: a long task")).toHaveCount(0);
});
