import { expect, test as base, type APIRequestContext, type BrowserContext, type Page } from "@playwright/test";

export const APP_URL = `http://127.0.0.1:${process.env.E2E_APP_PORT ?? 3100}`;
export const API_URL = `http://127.0.0.1:${process.env.E2E_MOCK_PORT ?? 4100}`;

interface MockState {
  counters: Record<string, number>;
  project_loads: Array<{ project_id: string; loaded_at: string }>;
  opencode_sessions: Array<{ id: string; title: string; project_id: string | null }>;
  agent_queries: Array<{
    text: string;
    request_id: string;
    project_id: string | null;
    session_id: string | null;
    memory_scope: string | null;
    access_scope: string | null;
    taskation_mode: string | null;
    continuation_mode: string | null;
    received_at: string;
  }>;
  agent_cancels: Array<{ request_id: string; received_at: string }>;
  project_sensitive_requests: {
    tools: Array<{ project_id: string | null; path: string }>;
    work_items: Array<{ project_id: string | null; path: string }>;
  };
  users: Record<
    string,
    {
      forge_name: string;
      roles: string[];
      is_admin: boolean;
      is_seller: boolean;
    }
  >;
}

interface SessionSeed {
  access_token: string;
  refresh_token: string;
  expires_at: number;
  user: {
    email: string;
  };
}

type Fixtures = {
  issueSession: (email: string) => Promise<SessionSeed>;
  seedAuth: (email: string, targetPage?: Page) => Promise<SessionSeed>;
  readMockState: () => Promise<MockState>;
  waitForWorkspaceChrome: (targetPage?: Page) => Promise<void>;
};

async function resetMock(request: APIRequestContext) {
  const response = await request.post(`${API_URL}/__mock/reset`);
  expect(response.ok()).toBeTruthy();
}

async function readState(request: APIRequestContext): Promise<MockState> {
  const response = await request.get(`${API_URL}/__mock/state`);
  expect(response.ok()).toBeTruthy();
  return (await response.json()) as MockState;
}

async function installAuthCookies(context: BrowserContext, session: SessionSeed) {
  await context.addCookies([
    {
      name: "julia_access_token",
      value: session.access_token,
      url: APP_URL,
      sameSite: "Lax",
    },
    {
      name: "julia_refresh_token",
      value: session.refresh_token,
      url: APP_URL,
      sameSite: "Lax",
    },
  ]);
}

export const test = base.extend<Fixtures>({
  issueSession: async ({ request }, use) => {
    await use(async (email: string) => {
      const response = await request.post(`${API_URL}/__mock/session`, {
        data: { email },
      });
      expect(response.ok()).toBeTruthy();
      return (await response.json()) as SessionSeed;
    });
  },
  seedAuth: async ({ page, issueSession }, use) => {
    await use(async (email: string, targetPage = page) => {
      const session = await issueSession(email);
      await installAuthCookies(targetPage.context(), session);
      return session;
    });
  },
  readMockState: async ({ request }, use) => {
    await use(async () => readState(request));
  },
  waitForWorkspaceChrome: async ({ page }, use) => {
    await use(async (targetPage = page) => {
      // Left rail: a Projects region (project picker) above the Sessions list (not tab nav).
      await expect(targetPage.getByRole("region", { name: "Projects" })).toBeVisible();
      await expect(targetPage.getByRole("heading", { name: "Sessions" })).toBeVisible();
      await expect(targetPage.getByRole("tab", { name: "Items" })).toHaveCount(0);
      await expect(targetPage.getByLabel("Projects and sessions")).toBeVisible();
    });
  },
});

test.beforeEach(async ({ page, request }) => {
  await resetMock(request);
  await page.addInitScript(() => {
    window.localStorage.clear();
    window.sessionStorage.clear();
  });
});

export { expect };
