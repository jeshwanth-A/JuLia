"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { useAuth } from "@/hooks/useAuth";
import {
  buildPendingEmailChallenge,
  hasAuthenticatedSession,
  storePendingEmailChallenge,
} from "@/lib/authChallenge";
import { FORGE_GOOGLE_OAUTH_ENABLED } from "@/lib/forgeConfig";
import { getErrorMessage } from "@/lib/utils";

export default function SignupPage() {
  const router = useRouter();
  const { hasServerSession, isLoading, signInWithGoogle, signUp, user } = useAuth();

  const [name, setName] = useState("");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busyAction, setBusyAction] = useState<"signup" | "google" | null>(null);

  useEffect(() => {
    if (!isLoading && hasServerSession && user) {
      router.replace(user.needs_forge_setup ? "/forge/setup" : "/workspace");
    }
  }, [hasServerSession, isLoading, router, user]);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    setBusyAction("signup");
    setError(null);
    try {
      const response = await signUp(email, password, name, username);
      const pendingChallenge = buildPendingEmailChallenge(response, {
        signup: {
          email,
          password,
          name,
          username,
        },
      });
      if (pendingChallenge) {
        storePendingEmailChallenge(pendingChallenge);
        router.replace("/auth/verify-email-code?mode=signup");
        return;
      }
      if (!hasAuthenticatedSession(response)) {
        throw new Error("Email verification did not start correctly.");
      }
      router.replace(response.user.needs_forge_setup ? "/forge/setup" : "/workspace");
    } catch (cause) {
      setError(getErrorMessage(cause, "Unable to create account."));
    } finally {
      setBusyAction(null);
    }
  };

  const handleGoogle = async () => {
    setBusyAction("google");
    setError(null);
    try {
      await signInWithGoogle("/workspace");
    } catch (cause) {
      setError(getErrorMessage(cause, "Unable to create account."));
    } finally {
      if (typeof document !== "undefined" && document.visibilityState !== "hidden") {
        setBusyAction(null);
      }
    }
  };

  return (
    <div className="auth-stack">
      <header className="auth-header">
        <Link className="auth-brand" href="/">
          <span aria-hidden className="auth-brand-mark">
            F
          </span>
          <span className="auth-brand-name">Forge</span>
        </Link>
        <h1 className="route-card-title" style={{ marginBottom: 4 }}>
          Create your account
        </h1>
        <p className="route-empty">
          {FORGE_GOOGLE_OAUTH_ENABLED
            ? "Create an account or continue with Google. Email signup sends a verification code before activation."
            : "Create an account. Email signup sends a verification code before activation."}
        </p>
      </header>

      {error && <p className="route-error">{error}</p>}

      <form className="auth-stack" onSubmit={handleSubmit}>
        <div className="auth-floating-field">
          <input
            autoComplete="name"
            className="route-input auth-input"
            id="signup-name"
            onChange={(event) => setName(event.target.value)}
            placeholder=" "
            type="text"
            value={name}
          />
          <label htmlFor="signup-name">Name</label>
        </div>
        <div className="auth-floating-field">
          <input
            autoComplete="username"
            className="route-input auth-input"
            id="signup-username"
            onChange={(event) => setUsername(event.target.value)}
            placeholder=" "
            required
            type="text"
            value={username}
          />
          <label htmlFor="signup-username">Username</label>
        </div>
        <p className="route-empty">
          Username is public and unique. Your Forge name comes next and becomes permanent.
        </p>
        <div className="auth-floating-field">
          <input
            autoComplete="email"
            className="route-input auth-input"
            id="signup-email"
            onChange={(event) => setEmail(event.target.value)}
            placeholder=" "
            required
            type="email"
            value={email}
          />
          <label htmlFor="signup-email">Email</label>
        </div>
        <div className="auth-floating-field">
          <input
            autoComplete="new-password"
            className="route-input auth-input"
            id="signup-password"
            minLength={8}
            onChange={(event) => setPassword(event.target.value)}
            placeholder=" "
            required
            type="password"
            value={password}
          />
          <label htmlFor="signup-password">Password</label>
        </div>
        <div className="auth-floating-field">
          <input
            autoComplete="new-password"
            className="route-input auth-input"
            id="signup-confirm-password"
            minLength={8}
            onChange={(event) => setConfirmPassword(event.target.value)}
            placeholder=" "
            required
            type="password"
            value={confirmPassword}
          />
          <label htmlFor="signup-confirm-password">Confirm Password</label>
        </div>
        <button
          className="route-btn route-btn--primary auth-submit-btn"
          disabled={Boolean(busyAction)}
          type="submit"
        >
          {busyAction === "signup" ? "Creating account..." : "Create account"}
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
        Already have an account?{" "}
        <Link className="route-text-link" href="/login">
          Sign in
        </Link>
      </p>
    </div>
  );
}
