"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { useAuth } from "@/hooks/useAuth";
import { getErrorMessage } from "@/lib/utils";

export default function ResetPasswordPage() {
  const router = useRouter();
  const params = useSearchParams();
  const { applyPasswordReset } = useAuth();

  const [token, setToken] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fromQuery = params.get("token");
    if (fromQuery) {
      setToken(fromQuery);
      return;
    }
    const accessToken = params.get("access_token");
    const refreshToken = params.get("refresh_token");
    if (accessToken && refreshToken) {
      setToken(`${accessToken}:${refreshToken}`);
      return;
    }
    if (typeof window === "undefined") {
      return;
    }
    const hash = window.location.hash.replace(/^#/, "");
    if (!hash) {
      return;
    }
    const hashParams = new URLSearchParams(hash);
    const hashAccessToken = hashParams.get("access_token");
    const hashRefreshToken = hashParams.get("refresh_token");
    if (hashAccessToken && hashRefreshToken) {
      setToken(`${hashAccessToken}:${hashRefreshToken}`);
    }
  }, [params]);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await applyPasswordReset(token, password);
      router.replace("/login");
    } catch (cause) {
      setError(getErrorMessage(cause, "Unable to reset password."));
    } finally {
      setBusy(false);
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
          Reset password
        </h1>
        <p className="route-empty">Use your token and set a new password.</p>
      </header>

      {error && <p className="route-error">{error}</p>}

      <form className="auth-stack" onSubmit={handleSubmit}>
        <div className="auth-floating-field">
          <input
            className="route-input auth-input"
            id="reset-token"
            onChange={(event) => setToken(event.target.value)}
            placeholder=" "
            required
            type="text"
            value={token}
          />
          <label htmlFor="reset-token">Reset token</label>
        </div>
        <div className="auth-floating-field">
          <input
            autoComplete="new-password"
            className="route-input auth-input"
            id="reset-password"
            minLength={8}
            onChange={(event) => setPassword(event.target.value)}
            placeholder=" "
            required
            type="password"
            value={password}
          />
          <label htmlFor="reset-password">New password</label>
        </div>
        <div className="auth-floating-field">
          <input
            autoComplete="new-password"
            className="route-input auth-input"
            id="reset-confirm-password"
            minLength={8}
            onChange={(event) => setConfirmPassword(event.target.value)}
            placeholder=" "
            required
            type="password"
            value={confirmPassword}
          />
          <label htmlFor="reset-confirm-password">Confirm password</label>
        </div>
        <button className="route-btn route-btn--primary auth-submit-btn" disabled={busy} type="submit">
          {busy ? "Updating..." : "Update password"}
        </button>
      </form>

      <p className="route-empty">
        Back to{" "}
        <Link className="route-text-link" href="/login">
          Sign in
        </Link>
      </p>
    </div>
  );
}
