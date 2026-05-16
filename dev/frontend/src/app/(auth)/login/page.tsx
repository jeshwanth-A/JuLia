"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState, type FormEvent } from "react";

import { useAuth } from "@/hooks/useAuth";
import { enableDevBypassMode, isDevModeEnabled } from "@/lib/api";
import {
  buildPendingEmailChallenge,
  hasAuthenticatedSession,
  storePendingEmailChallenge,
} from "@/lib/authChallenge";
import { FORGE_GOOGLE_OAUTH_ENABLED } from "@/lib/forgeConfig";
import { getErrorMessage } from "@/lib/utils";

export default function LoginPage() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const nextPath = useMemo(() => {
    const raw = searchParams.get("next");
    if (!raw || !raw.startsWith("/") || raw.startsWith("//")) {
      return "/workspace";
    }
    try {
      const resolved = new URL(raw, window.location.origin);
      if (resolved.origin !== window.location.origin) {
        return "/workspace";
      }
      return `${resolved.pathname}${resolved.search}${resolved.hash}`;
    } catch {
      return "/workspace";
    }
  }, [searchParams]);
  const { hasServerSession, isLoading, signIn, signInWithGoogle, user } = useAuth();


  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busyAction, setBusyAction] = useState<"login" | "google" | null>(null);

  useEffect(() => {
    if (isLoading || hasServerSession || user || typeof window === "undefined") {
      return;
    }
    const hostname = window.location.hostname.trim().toLowerCase();
    if (!isDevModeEnabled() || (hostname !== "localhost" && hostname !== "127.0.0.1")) {
      return;
    }
    enableDevBypassMode("developer");
    router.replace(nextPath);
  }, [hasServerSession, isLoading, nextPath, router, user]);

  useEffect(() => {
    if (!isLoading && hasServerSession && user) {
      router.replace(user.needs_forge_setup ? "/forge/setup" : nextPath);
    }
  }, [hasServerSession, isLoading, nextPath, router, user]);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setBusyAction("login");
    setError(null);
    try {
      const response = await signIn(email, password);
      const pendingChallenge = buildPendingEmailChallenge(response, {
        nextPath,
      });
      if (pendingChallenge) {
        storePendingEmailChallenge(pendingChallenge);
        router.replace(`/auth/verify-email-code?mode=login&next=${encodeURIComponent(nextPath)}`);
        return;
      }
      if (!hasAuthenticatedSession(response)) {
        throw new Error("Email verification did not start correctly.");
      }
      router.replace(response.user.needs_forge_setup ? "/forge/setup" : nextPath);
    } catch (cause) {
      setError(getErrorMessage(cause, "Unable to sign in."));
    } finally {
      setBusyAction(null);
    }
  };

  const handleGoogle = async () => {
    setBusyAction("google");
    setError(null);
    try {
      await signInWithGoogle(nextPath);
    } catch (cause) {
      setError(getErrorMessage(cause, "Unable to sign in."));
    } finally {
      if (typeof document !== "undefined" && document.visibilityState !== "hidden") {
        setBusyAction(null);
      }
    }
  };

  return (
    <div className="auth-stack" suppressHydrationWarning>
      <header className="auth-header">
        <Link className="auth-brand" href="/">
          <span aria-hidden className="auth-brand-mark">
            F
          </span>
          <span className="auth-brand-name">Forge</span>
        </Link>
        <h1 className="route-card-title" style={{ marginBottom: 4 }}>
          Welcome back
        </h1>
        <p className="route-empty">
          {FORGE_GOOGLE_OAUTH_ENABLED
            ? "Sign in with your account or continue with Google."
            : "Sign in with your account."}
        </p>
      </header>

      {error && <p className="route-error">{error}</p>}

      <form className="auth-stack" onSubmit={handleSubmit} suppressHydrationWarning>
        <div className="auth-floating-field" suppressHydrationWarning>
          <input
            autoComplete="email"
            className="route-input auth-input"
            id="login-email"
            onChange={(event) => setEmail(event.target.value)}
            placeholder=" "
            required
            type="email"
            value={email}
          />
          <label htmlFor="login-email">Email</label>
        </div>
        <div className="auth-floating-field" suppressHydrationWarning>
          <input
            autoComplete="current-password"
            className="route-input auth-input"
            id="login-password"
            minLength={8}
            onChange={(event) => setPassword(event.target.value)}
            placeholder=" "
            required
            type="password"
            value={password}
          />
          <label htmlFor="login-password">Password</label>
        </div>
        <div className="auth-inline-links" suppressHydrationWarning>
          <Link className="route-text-link" href="/forgot-password">
            Forgot password?
          </Link>
        </div>
        <button
          className="route-btn route-btn--primary auth-submit-btn"
          disabled={Boolean(busyAction)}
          type="submit"
        >
          {busyAction === "login" ? "Signing in..." : "Sign in"}
        </button>
      </form>

      {FORGE_GOOGLE_OAUTH_ENABLED ? (
        <button
          className="route-btn route-btn--secondary auth-social-btn"
          disabled={Boolean(busyAction)}
          onClick={() => void handleGoogle()}
          type="button"
        >
          {busyAction === "google" ? "Signing in..." : "Continue with Google"}
        </button>
      ) : null}


      <p className="route-empty">
        Need an account?{" "}
        <Link className="route-text-link" href="/signup">
          Create one
        </Link>
      </p>
    </div>
  );
}
