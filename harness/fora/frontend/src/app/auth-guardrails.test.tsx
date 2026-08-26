import type { ReactNode } from "react";
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const useAuthMock = vi.hoisted(() =>
  vi.fn(() => ({
    isLoading: false,
    signIn: vi.fn(async () => {}),
    signInWithGoogle: vi.fn(async () => {}),
    signUp: vi.fn(async () => {}),
    sendPasswordReset: vi.fn(async () => ({ sent: true, reset_token: "dev-reset-token" })),
    user: null,
  })),
);

const routerMock = vi.hoisted(() => ({
  replace: vi.fn(),
}));

const searchParamsMock = vi.hoisted(() => new URLSearchParams());

vi.mock("next/link", () => ({
  default: ({ children, href, ...props }: { children: ReactNode; href?: string }) => {
    return (
      <a href={typeof href === "string" ? href : ""} {...props}>
        {children}
      </a>
    );
  },
}));

vi.mock("next/navigation", () => ({
  useRouter: () => routerMock,
  useSearchParams: () => searchParamsMock,
}));

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => useAuthMock(),
}));

vi.mock("@/lib/utils", () => ({
  getErrorMessage: (cause: unknown, fallback: string) =>
    cause instanceof Error && cause.message ? cause.message : fallback,
}));

describe("frontend auth guardrails", () => {
  beforeEach(() => {
    vi.resetModules();
    routerMock.replace.mockReset();
    window.localStorage.clear();
    document.cookie = "julia_dev_bypass=; Max-Age=0; Path=/";
    Object.defineProperty(window, "location", {
      value: {
        ...window.location,
        hostname: "localhost",
      },
      writable: true,
    });
    delete process.env.NEXT_PUBLIC_JULIA_DEV_MODE;
  });

  it("hides dev mode button when explicitly disabled", async () => {
    process.env.NEXT_PUBLIC_JULIA_DEV_MODE = "false";
    const loginPageModule = await import("./(auth)/login/page");
    const LoginPage = loginPageModule.default;

    render(<LoginPage />);

    expect(screen.queryByRole("button", { name: /Login as Dev/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Login as User/i })).not.toBeInTheDocument();
  });

  it("does not expose local quick access buttons when explicitly enabled", async () => {
    process.env.NEXT_PUBLIC_JULIA_DEV_MODE = "true";
    const loginPageModule = await import("./(auth)/login/page");
    const LoginPage = loginPageModule.default;

    render(<LoginPage />);

    expect(screen.queryByRole("button", { name: /Login as Dev/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Login as User/i })).not.toBeInTheDocument();
  });

  it("does not expose local quick access buttons by default on localhost", async () => {
    delete process.env.NEXT_PUBLIC_JULIA_DEV_MODE;
    const loginPageModule = await import("./(auth)/login/page");
    const LoginPage = loginPageModule.default;

    render(<LoginPage />);

    expect(screen.queryByRole("button", { name: /Login as Dev/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Login as User/i })).not.toBeInTheDocument();
  });

  it("does not expose reset token preview when dev mode is disabled", async () => {
    const forgotPasswordPageModule = await import("./(auth)/forgot-password/page");
    const ForgotPasswordPage = forgotPasswordPageModule.default;

    render(<ForgotPasswordPage />);

    expect(screen.queryByText(/Dev token:/i)).not.toBeInTheDocument();
  });

  it("root page checks the Forge auth cookie", async () => {
    const rootPageModule = await import("./page");

    expect(rootPageModule.default.toString()).toContain('cookieStore.get("julia_access_token")');
  });
});
