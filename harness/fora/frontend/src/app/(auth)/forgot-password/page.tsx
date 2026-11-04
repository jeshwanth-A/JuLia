"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

import { useAuth } from "@/hooks/useAuth";
import { isDevModeEnabled } from "@/lib/api";
import { getErrorMessage } from "@/lib/utils";

export default function ForgotPasswordPage() {
  const { sendPasswordReset } = useAuth();
  const devModeEnabled = isDevModeEnabled();
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tokenPreview, setTokenPreview] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setSuccess(null);
    setTokenPreview(null);
    try {
      const payload = await sendPasswordReset(email);
      setSuccess("If the account exists, a reset email has been sent.");
      if (devModeEnabled && payload.reset_token) {
        setTokenPreview(payload.reset_token);
      }
    } catch (cause) {
      setError(getErrorMessage(cause, "Unable to request password reset."));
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
          Forgot password
        </h1>
        <p className="route-empty">Request a secure reset link.</p>
      </header>

      {error && <p className="route-error">{error}</p>}
      {success && <p className="route-empty">{success}</p>}

      <form className="auth-stack" onSubmit={handleSubmit}>
        <div className="auth-floating-field">
          <input
            autoComplete="email"
            className="route-input auth-input"
            id="forgot-email"
            onChange={(event) => setEmail(event.target.value)}
            placeholder=" "
            required
            type="email"
            value={email}
          />
          <label htmlFor="forgot-email">Email</label>
        </div>
        <button className="route-btn route-btn--primary auth-submit-btn" disabled={busy} type="submit">
          {busy ? "Sending..." : "Send reset link"}
        </button>
      </form>

      {devModeEnabled && tokenPreview && (
        <p className="route-empty">
          Dev token:{" "}
          <Link className="route-text-link" href={`/reset-password?token=${encodeURIComponent(tokenPreview)}`}>
            Continue reset
          </Link>
        </p>
      )}

      <p className="route-empty auth-footer">
        Back to{" "}
        <Link className="route-text-link" href="/login">
          Sign in
        </Link>
      </p>
    </div>
  );
}

