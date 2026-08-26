"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState, type FormEvent } from "react";

import { useAuth } from "@/hooks/useAuth";
import {
  buildPendingEmailChallenge,
  clearPendingEmailChallenge,
  hasAuthenticatedSession,
  readPendingEmailChallenge,
  storePendingEmailChallenge,
} from "@/lib/authChallenge";
import {
  resendAuthEmailCode,
  verifyLoginEmailCode,
  verifySignupEmailCode,
} from "@/lib/api";
import { getErrorMessage } from "@/lib/utils";

function resolveNextPath(raw: string | null | undefined): string {
  const value = String(raw ?? "").trim();
  if (!value || !value.startsWith("/") || value.startsWith("//")) {
    return "/workspace";
  }
  return value;
}

export default function VerifyEmailCodePage() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { hasServerSession, isLoading, user } = useAuth();
  const mode = searchParams.get("mode") === "signup" ? "signup" : "login";
  const nextPath = useMemo(
    () => resolveNextPath(searchParams.get("next")),
    [searchParams],
  );

  const [code, setCode] = useState("");
  const [busyAction, setBusyAction] = useState<"verify" | "resend" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [challengeState, setChallengeState] = useState(() => readPendingEmailChallenge());

  useEffect(() => {
    setChallengeState(readPendingEmailChallenge());
  }, []);

  useEffect(() => {
    if (!isLoading && hasServerSession && user) {
      router.replace(user.needs_forge_setup ? "/forge/setup" : nextPath);
    }
  }, [hasServerSession, isLoading, nextPath, router, user]);

  const challengeId = challengeState?.challengeId ?? "";
  const challengeEmailHint = challengeState?.challengeEmailHint ?? challengeState?.challengeEmail ?? "";
  const debugEmailCode = challengeState?.debugEmailCode ?? "";
  const challengeMode = challengeState?.challengeMode ?? mode;
  const signupPayload = challengeState?.signup;
  const missingSignupPayload = challengeMode === "signup" && (!signupPayload || !signupPayload.email || !signupPayload.password);

  const persistChallengeState = (responseChallenge: ReturnType<typeof buildPendingEmailChallenge> | null) => {
    if (!responseChallenge) {
      return;
    }
    const merged = {
      ...responseChallenge,
      nextPath: responseChallenge.nextPath || challengeState?.nextPath || nextPath,
      signup: responseChallenge.challengeMode === "signup" ? responseChallenge.signup ?? challengeState?.signup : undefined,
    };
    storePendingEmailChallenge(merged);
    setChallengeState(merged);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!challengeId) {
      setError("Verification session is missing. Start again from signup or login.");
      return;
    }
    if (challengeMode === "signup" && missingSignupPayload) {
      setError("Signup details are missing. Start the signup flow again.");
      return;
    }
    setBusyAction("verify");
    setError(null);
    try {
      const response =
        challengeMode === "signup"
          ? await verifySignupEmailCode(
              challengeId,
              code,
              signupPayload?.email ?? "",
              signupPayload?.password ?? "",
              signupPayload?.name ?? "",
              signupPayload?.username ?? "",
            )
          : await verifyLoginEmailCode(challengeId, code);
      if (!hasAuthenticatedSession(response)) {
        throw new Error("Verification did not complete the session.");
      }
      clearPendingEmailChallenge();
      router.replace(
        response.user.needs_forge_setup
          ? "/forge/setup"
          : challengeState?.nextPath || nextPath,
      );
    } catch (cause) {
      setError(getErrorMessage(cause, "Unable to verify the email code."));
    } finally {
      setBusyAction(null);
    }
  };

  const handleResend = async () => {
    if (!challengeId) {
      setError("Verification session is missing. Start again from signup or login.");
      return;
    }
    setBusyAction("resend");
    setError(null);
    try {
      const response = await resendAuthEmailCode(challengeId);
      const rebuilt = buildPendingEmailChallenge(response, {
        nextPath: challengeState?.nextPath || nextPath,
        signup: challengeState?.signup,
      });
      persistChallengeState(rebuilt);
    } catch (cause) {
      setError(getErrorMessage(cause, "Unable to resend the email code."));
    } finally {
      setBusyAction(null);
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
          Verify your email
        </h1>
        <p className="route-empty">
          Enter the code sent to {challengeEmailHint || "your email"} to finish your{" "}
          {challengeMode === "signup" ? "signup" : "sign-in"}.
        </p>
      </header>

      {missingSignupPayload ? (
        <div className="route-card">
          <p className="route-error" style={{ marginBottom: 12 }}>
            Signup details were lost in this browser session. Start signup again to get a new code.
          </p>
          <Link className="route-btn route-btn--primary" href="/signup">
            Back to signup
          </Link>
        </div>
      ) : (
        <>
          {debugEmailCode ? (
            <p className="route-empty">Debug code: {debugEmailCode}</p>
          ) : null}
          {error ? <p className="route-error">{error}</p> : null}

          <form className="auth-stack" onSubmit={handleSubmit}>
            <div className="auth-floating-field">
              <input
                autoComplete="one-time-code"
                className="route-input auth-input"
                id="verify-email-code"
                inputMode="numeric"
                maxLength={6}
                onChange={(event) => setCode(event.target.value.replace(/\s+/g, ""))}
                placeholder=" "
                required
                type="text"
                value={code}
              />
              <label htmlFor="verify-email-code">Verification code</label>
            </div>

            <button
              className="route-btn route-btn--primary auth-submit-btn"
              disabled={Boolean(busyAction)}
              type="submit"
            >
              {busyAction === "verify" ? "Verifying..." : "Verify code"}
            </button>
          </form>

          <button
            className="route-btn route-btn--secondary auth-social-btn"
            disabled={Boolean(busyAction)}
            onClick={() => void handleResend()}
            type="button"
          >
            {busyAction === "resend" ? "Sending..." : "Resend code"}
          </button>

          <p className="route-empty">
            Need to start over?{" "}
            <Link className="route-text-link" href={challengeMode === "signup" ? "/signup" : "/login"}>
              {challengeMode === "signup" ? "Back to signup" : "Back to login"}
            </Link>
          </p>
        </>
      )}
    </div>
  );
}
