"use client";

import type { AuthResponse } from "@/lib/api";

const PENDING_EMAIL_CHALLENGE_STORAGE_KEY = "forge_pending_email_challenge";

export interface PendingSignupVerification {
  email: string;
  password: string;
  name: string;
  username: string;
}

export interface PendingEmailChallenge {
  challengeId: string;
  challengeMode: "signup" | "login";
  challengeEmail?: string;
  challengeEmailHint?: string;
  challengeExpiresAt?: number;
  debugEmailCode?: string;
  nextPath?: string;
  signup?: PendingSignupVerification;
}

function isBrowser(): boolean {
  return typeof window !== "undefined";
}

export function isEmailOtpChallenge(response: AuthResponse | null | undefined): boolean {
  return Boolean(
    response &&
      response.email_otp_required &&
      response.challenge_id &&
      response.challenge_mode,
  );
}

export function hasAuthenticatedSession(response: AuthResponse | null | undefined): boolean {
  return Boolean(response && String(response.access_token ?? "").trim());
}

export function storePendingEmailChallenge(challenge: PendingEmailChallenge): void {
  if (!isBrowser()) {
    return;
  }
  window.sessionStorage.setItem(
    PENDING_EMAIL_CHALLENGE_STORAGE_KEY,
    JSON.stringify(challenge),
  );
}

export function readPendingEmailChallenge(): PendingEmailChallenge | null {
  if (!isBrowser()) {
    return null;
  }
  const raw = window.sessionStorage.getItem(PENDING_EMAIL_CHALLENGE_STORAGE_KEY);
  if (!raw) {
    return null;
  }
  try {
    const parsed = JSON.parse(raw) as Partial<PendingEmailChallenge>;
    const challengeId = String(parsed.challengeId ?? "").trim();
    const challengeMode =
      parsed.challengeMode === "signup" || parsed.challengeMode === "login"
        ? parsed.challengeMode
        : null;
    if (!challengeId || !challengeMode) {
      return null;
    }
    return {
      challengeId,
      challengeMode,
      challengeEmail: String(parsed.challengeEmail ?? "").trim() || undefined,
      challengeEmailHint:
        String(parsed.challengeEmailHint ?? "").trim() || undefined,
      challengeExpiresAt:
        typeof parsed.challengeExpiresAt === "number"
          ? parsed.challengeExpiresAt
          : undefined,
      debugEmailCode: String(parsed.debugEmailCode ?? "").trim() || undefined,
      nextPath: String(parsed.nextPath ?? "").trim() || undefined,
      signup:
        parsed.signup &&
        typeof parsed.signup === "object" &&
        !Array.isArray(parsed.signup)
          ? {
              email: String(parsed.signup.email ?? "").trim(),
              password: String(parsed.signup.password ?? ""),
              name: String(parsed.signup.name ?? "").trim(),
              username: String(parsed.signup.username ?? "").trim(),
            }
          : undefined,
    };
  } catch {
    return null;
  }
}

export function clearPendingEmailChallenge(): void {
  if (!isBrowser()) {
    return;
  }
  window.sessionStorage.removeItem(PENDING_EMAIL_CHALLENGE_STORAGE_KEY);
}

export function buildPendingEmailChallenge(
  response: AuthResponse,
  options?: {
    nextPath?: string;
    signup?: PendingSignupVerification;
  },
): PendingEmailChallenge | null {
  if (!isEmailOtpChallenge(response)) {
    return null;
  }
  return {
    challengeId: String(response.challenge_id).trim(),
    challengeMode: response.challenge_mode as "signup" | "login",
    challengeEmail: String(response.challenge_email ?? "").trim() || undefined,
    challengeEmailHint:
      String(response.challenge_email_hint ?? "").trim() || undefined,
    challengeExpiresAt:
      typeof response.challenge_expires_at === "number"
        ? response.challenge_expires_at
        : undefined,
    debugEmailCode: String(response.debug_email_code ?? "").trim() || undefined,
    nextPath: String(options?.nextPath ?? "").trim() || undefined,
    signup: options?.signup,
  };
}
