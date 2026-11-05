import { API_URL, expect, test } from "./fixtures";

test("workspace boot opens runtime scope, SSE, and agent websocket without a hidden session", async ({
  page,
  readMockState,
  seedAuth,
  waitForWorkspaceChrome,
}) => {
  await seedAuth("buyer@example.com");

  await page.goto("/workspace");
  await waitForWorkspaceChrome();

  // Sessions section is always visible in the stacked left rail.
  await expect(page.getByText("No sessions for this project yet")).toBeVisible();

  await page.getByRole("button", { name: "New session" }).click();
  // The mock numbers sessions across the run, so match any number; exactly one session must exist (no hidden one).
  await expect(page.getByRole("button", { name: /^Session Workspace Session \d+$/ })).toHaveCount(1);

  await expect
    .poll(async () => (await readMockState()).counters.opencode_session_create)
    .toBeGreaterThan(0);
  await expect
    .poll(async () => (await readMockState()).counters.opencode_event_subscribe)
    .toBeGreaterThan(0);
  const browserSocketConnected = await page.evaluate(async (wsBase) => {
    return await new Promise<boolean>((resolve) => {
      const socket = new WebSocket(`${wsBase}/ws/agent?protocol=1.1`);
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
  }, API_URL.replace(/^http/, "ws"));
  expect(browserSocketConnected).toBeTruthy();
  await expect
    .poll(async () => (await readMockState()).counters.agent_ws_connect)
    .toBeGreaterThan(0);
  await expect
    .poll(async () => (await readMockState()).counters.project_load)
    .toBeGreaterThan(0);
  await expect
    .poll(async () =>
      (await readMockState()).project_sensitive_requests.tools.some(
        (entry) => entry.project_id === "project-space",
      ),
    )
    .toBeTruthy();
  await expect
    .poll(async () =>
      (await readMockState()).project_sensitive_requests.work_items.some(
        (entry) => entry.project_id === "project-space",
      ),
    )
    .toBeTruthy();
  const projectSensitiveRequests = (await readMockState()).project_sensitive_requests;
  expect(projectSensitiveRequests.tools.every((entry) => Boolean(entry.project_id))).toBeTruthy();
  expect(projectSensitiveRequests.work_items.every((entry) => Boolean(entry.project_id))).toBeTruthy();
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

  // The project picker is a dropdown now: the current project is the trigger, the others are its options.
  const projectsRegion = page.getByRole("region", { name: "Projects" });
  const alphaProject = projectsRegion.getByRole("button", { name: "Project Alpha Launch" });
  const projectTrigger = projectsRegion.getByRole("button", { name: /^Project (?!Alpha)/ }).first();
  await expect(async () => {
    if (!(await alphaProject.isVisible())) await projectTrigger.click();
    await expect(alphaProject).toBeVisible({ timeout: 1_500 });
  }).toPass({ timeout: 15_000 });
  await alphaProject.click();

  await expect(page.getByRole("heading", { name: "Sessions" })).toBeVisible();
  await expect
    .poll(async () => (await readMockState()).project_loads.some((entry) => entry.project_id === "project-alpha"))
    .toBeTruthy();
});

test("workspace resources expose Files, runnable Run panel, and Options controls", async ({
  page,
  seedAuth,
  waitForWorkspaceChrome,
}) => {
  await seedAuth("buyer@example.com");

  await page.goto("/workspace");
  await waitForWorkspaceChrome();

  await page.getByRole("tab", { name: "Files" }).click();
  const filesPanel = page.getByRole("tabpanel", { name: "Files" });
  await filesPanel.getByRole("button", { name: /^src 1$/ }).click();
  await expect(filesPanel.getByText("main.py", { exact: true })).toBeVisible();
  await filesPanel.getByText("main.py", { exact: true }).click();
  const fileOverview = page.getByRole("dialog", { name: "File overview" });
  await expect(fileOverview.getByLabel("File title")).toHaveValue("main.py");
  await expect(filesPanel.locator("textarea.files-panel__content-editor")).toHaveValue(/hello from Forge/);
  await fileOverview.getByRole("button", { name: "Close" }).click();
  await expect(fileOverview).toBeHidden();

  // The Run panel is now a registry of saved terminal commands (it replaced the runnable-files list).
  await page.getByRole("tab", { name: "Run" }).click();
  const runPanel = page.getByRole("tabpanel", { name: "Run" });
  await expect(runPanel.getByRole("button", { name: "Add run" })).toBeVisible();
  await expect(runPanel.getByRole("searchbox", { name: "Filter runs" })).toBeVisible();
  await expect(runPanel.getByText("Hello run", { exact: true }).first()).toBeVisible();
  await expect(runPanel.getByText("python src/main.py").first()).toBeVisible();

  await page.getByRole("button", { name: "Options" }).click();
  const optionsDialog = page.getByRole("dialog", { name: "Options" });
  await expect(optionsDialog.getByRole("tab", { name: "Toggles" })).toHaveAttribute("aria-selected", "true");
  await expect(optionsDialog.getByText("Permitted Capabilities")).toBeVisible();
  await expect(optionsDialog.getByLabel("Use Existing Tools")).toBeChecked();
  await expect(optionsDialog.getByLabel("Create Tools")).toBeChecked();
  await expect(optionsDialog.getByText("Auto summarize old context")).toBeVisible();
});

test("Super Multi Agent phase 26 gate renders recursive governance and controls", async ({
  page,
  seedAuth,
  waitForWorkspaceChrome,
}) => {
  await seedAuth("buyer@example.com");

  await page.goto("/workspace");
  await waitForWorkspaceChrome();

  await page.getByRole("button", { name: "Options" }).click();
  const optionsDialog = page.getByRole("dialog", { name: "Options" });
  await optionsDialog.getByRole("button", { name: "workspace-query-input-taskation-mode" }).click();
  await page.getByRole("option", { name: "Super Multi Agent" }).click();
  await expect(optionsDialog.getByRole("button", { name: "workspace-query-input-taskation-mode" })).toContainText("Super Multi Agent");

  await optionsDialog.getByRole("button", { name: "workspace-query-input-continuation-mode" }).click();
  await page.getByRole("option", { name: "Nonstop" }).click();
  await expect(optionsDialog.getByRole("button", { name: "workspace-query-input-continuation-mode" })).toContainText("Nonstop");
  await page.keyboard.press("Escape");

  await page.getByLabel("Agent query input").fill("Phase 26 Super Multi Agent gate proof.");
  await page.getByLabel("Start Nonstop").click();

  const graph = page.getByLabel("Super Multi Agent run graph");
  await expect(graph).toBeVisible();
  await expect(graph.getByRole("heading", { name: "Run smar-phase-26-browser" })).toBeVisible();
  await expect(graph.getByText("Phase 26 Root Owner")).toBeVisible();
  await expect(graph.getByText("Phase 26 Delivery Owner")).toBeVisible();
  await expect(graph.getByText("Phase 26 Review Owner")).toBeVisible();
  await expect(graph.getByText("Phase 26 Evidence Worker")).toBeVisible();
  await expect(graph.getByText("Phase 26 Verification Reviewer")).toBeVisible();
  await expect(graph.getByRole("heading", { name: "Command Ledger" })).toBeVisible();
  await expect(graph.getByRole("heading", { name: "Command Conflicts" })).toBeVisible();
  await expect(graph.getByRole("heading", { name: "Command Leases" })).toBeVisible();
  await expect(graph.getByRole("heading", { name: "Authority Scopes" })).toBeVisible();
  await expect(graph.getByText("Capability Not Selected: Command requires unselected capability: create_tools.")).toBeVisible();
  await expect(graph.getByText("Super graph is tied to Nonstop run nsr-phase-26.")).toBeVisible();
  await expect(graph.getByText("Graph proof")).toBeVisible();

  await graph.getByLabel("Pause Super Multi Agent graph").click();
  await expect(graph.getByText("Super graph paused.")).toBeVisible();

  await graph.getByLabel("Retry Super command cmd-phase26-conflict").click();
  await expect(graph.getByText("Retry candidate is safe to replay.")).toBeVisible();
});

test("Phase 27 memory scope choices reach the agent request", async ({
  page,
  readMockState,
  seedAuth,
  waitForWorkspaceChrome,
}) => {
  await seedAuth("buyer@example.com");

  await page.goto("/workspace");
  await waitForWorkspaceChrome();

  const cases = [
    { label: "Current Session", value: "conversation" },
    { label: "Current Project", value: "project" },
    { label: "All Projects", value: "workspace" },
  ];

  for (const item of cases) {
    await page.getByRole("button", { name: "Options" }).click();
    const optionsDialog = page.getByRole("dialog", { name: "Options" });
    const memoryControl = optionsDialog.getByRole("button", {
      name: "workspace-query-input-memory-scope",
    });
    await memoryControl.click();
    await page.getByRole("option", { name: item.label }).click();
    await expect(memoryControl).toContainText(item.label);

    const prompt = `Phase 27 ${item.label} memory proof.`;
    await page.getByLabel("Agent query input").fill(prompt);
    await page.getByLabel("Send query").click();

    await expect
      .poll(async () => {
        const state = await readMockState();
        return state.agent_queries.some(
          (entry) =>
            entry.memory_scope === item.value &&
            entry.text === prompt &&
            /^agent-request-/.test(entry.request_id),
        );
      })
      .toBeTruthy();
  }

  const state = await readMockState();
  const requestIds = cases.map((item) => {
    const prompt = `Phase 27 ${item.label} memory proof.`;
    const entry = state.agent_queries.find(
      (candidate) => candidate.text === prompt && candidate.memory_scope === item.value,
    );
    expect(entry?.request_id).toMatch(/^agent-request-/);
    return entry?.request_id;
  });
  expect(new Set(requestIds).size).toBe(cases.length);
});
