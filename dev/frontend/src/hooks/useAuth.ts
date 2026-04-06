"use client";

import { useCallback, useEffect, useState } from "react";

import {
  exchangeOAuthSession,
  getCurrentUser,
  loginWithPassword,
  logoutAuth,
  requestPasswordReset,
  resetPasswordWithToken,
  signupWithPassword,
  startOAuth,
  type AuthResponse,
  type AuthUser,
} from "@/lib/api";
import { hasAuthenticatedSession } from "@/lib/authChallenge";
import { createBrowserSupabaseClient } from "@/lib/supabase";
import { getErrorMessage } from "@/lib/utils";

const OAUTH_NEXT_STORAGE_KEY = "forge_oauth_next";

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

function isUnauthenticatedMessage(message: string): boolean {
  const token = message.toLowerCase();
  return (
    token.includes("missing authorization") ||
    token.includes("invalid or expired token") ||
    token.includes("401")
  );
}

function toAuthUser(value: {
  id: string;
  email?: string | null;
  name?: string | null;
  username?: string | null;
  forge_name?: string | null;
  card_title?: string | null;
  needs_forge_setup?: unknown;
  member_number?: unknown;
  user_metadata?: unknown;
  app_metadata?: unknown;
  roles?: unknown;
  is_admin?: unknown;
  is_seller?: unknown;
}): AuthUser {
  const metadata = typeof value.user_metadata === "object" && value.user_metadata ? value.user_metadata : {};
  const appMetadata = typeof value.app_metadata === "object" && value.app_metadata ? value.app_metadata : {};
  const explicitName = typeof value.name === "string" ? value.name : "";
  const metadataName = typeof (metadata as Record<string, unknown>).name === "string" ? (metadata as Record<string, string>).name : "";
  const name = explicitName || metadataName;
  const metadataRoles: unknown[] = Array.isArray((metadata as Record<string, unknown>).roles)
    ? ((metadata as Record<string, unknown>).roles as unknown[])
    : [];
  const appRoles: unknown[] = Array.isArray((appMetadata as Record<string, unknown>).roles)
    ? ((appMetadata as Record<string, unknown>).roles as unknown[])
    : [];
  const directRoles: unknown[] = Array.isArray(value.roles) ? (value.roles as unknown[]) : [];
  const roles = Array.from(
    new Set(
      [...directRoles, ...metadataRoles, ...appRoles, "buyer"]
        .map((role) => String(role ?? "").trim().toLowerCase())
        .filter(Boolean),
    ),
  ).sort();
  const isAdmin = typeof value.is_admin === "boolean" ? value.is_admin : roles.includes("admin");
  const isSeller = typeof value.is_seller === "boolean" ? value.is_seller : roles.includes("seller");
  return {
    id: String(value.id),
    email: String(value.email ?? ""),
    name: String(name ?? ""),
    username: String(value.username ?? "").trim() || undefined,
    forge_name: String(value.forge_name ?? "").trim() || undefined,
    card_title: String(value.card_title ?? "").trim() || undefined,
    needs_forge_setup: Boolean(value.needs_forge_setup),
    member_number:
      value.member_number === undefined || value.member_number === null
        ? undefined
        : Number(value.member_number),
    roles,
    is_admin: isAdmin,
    is_seller: isSeller,
  };
}

export function useAuth() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [hasServerSession, setHasServerSession] = useState(false);

  const applyAuthResponse = useCallback((response: AuthResponse): AuthUser => {
    const normalized = toAuthUser(response.user);
    setUser(normalized);
    setHasServerSession(true);
    setError(null);
    return normalized;
  }, []);

  const refreshUser = useCallback(async (signal?: AbortSignal): Promise<AuthUser | null> => {
    setIsLoading(true);
    setError(null);
    try {
      const payload = await getCurrentUser(signal);
      setUser(toAuthUser(payload.user));
      setHasServerSession(true);
      setError(null);
      return toAuthUser(payload.user);
    } catch (cause) {
      const unauthenticated = isUnauthenticatedMessage(
        getErrorMessage(cause, "Authentication failed."),
      );
      if (signal?.aborted || isAbortError(cause)) {
        return null;
      }
      let message = getErrorMessage(cause, "Authentication failed.");
      const supabase = createBrowserSupabaseClient();
      if (supabase) {
        try {
          const { data, error: sessionError } = await supabase.auth.getSession();
            if (sessionError) {
              message = sessionError.message || message;
            } else if (unauthenticated && data.session?.access_token && data.session?.refresh_token) {
              try {
                const payload = await exchangeOAuthSession(
                  data.session.access_token,
                  data.session.refresh_token,
                );
                if (hasAuthenticatedSession(payload)) {
                  return applyAuthResponse(payload);
                }
                setUser(null);
                setHasServerSession(false);
                setError(null);
                return null;
              } catch (exchangeCause) {
                await supabase.auth.signOut().catch(() => undefined);
                message = getErrorMessage(exchangeCause, message);
              }
          } else {
            const { data: userData, error: userError } = await supabase.auth.getUser();
            if (userError) {
              message = userError.message || message;
            } else if (data.session && userData.user) {
              const supabaseUser = toAuthUser(userData.user);
              setUser(supabaseUser);
              setHasServerSession(true);
              setError(null);
              return supabaseUser;
            }
          }
        } catch (supabaseCause) {
          message = getErrorMessage(supabaseCause, "Authentication failed.");
        }
      }

      setUser(null);
      setHasServerSession(false);
      setError(isUnauthenticatedMessage(message) ? null : message);
      return null;
    } finally {
      if (!signal?.aborted) {
        setIsLoading(false);
      }
    }
  }, [applyAuthResponse]);

  useEffect(() => {
    const controller = new AbortController();
    void refreshUser(controller.signal);
    return () => controller.abort();
  }, [refreshUser]);

  const signIn = useCallback(
    async (email: string, password: string): Promise<AuthResponse> => {
      const payload = await loginWithPassword(email, password);
      if (hasAuthenticatedSession(payload)) {
        applyAuthResponse(payload);
      } else {
        setHasServerSession(false);
      }
      return payload;
    },
    [applyAuthResponse],
  );

  const signUp = useCallback(
    async (email: string, password: string, name = "", username = ""): Promise<AuthResponse> => {
      const payload = await signupWithPassword(email, password, name, username);
      if (hasAuthenticatedSession(payload)) {
        applyAuthResponse(payload);
      } else {
        setHasServerSession(false);
      }
      return payload;
    },
    [applyAuthResponse],
  );

  const signInWithGoogle = useCallback(async (nextPath = "/workspace"): Promise<void> => {
    const payload = await startOAuth("google");
    const url = String(payload.url ?? "").trim();
    if (!url) {
      throw new Error("Google sign-in is not available right now.");
    }
    if (typeof window !== "undefined") {
      window.sessionStorage.setItem(OAUTH_NEXT_STORAGE_KEY, nextPath);
      window.location.assign(url);
    }
  }, []);

  const completeOAuthSession = useCallback(
    async (accessToken: string, refreshToken: string): Promise<AuthResponse> => {
      const payload = await exchangeOAuthSession(accessToken, refreshToken);
      if (hasAuthenticatedSession(payload)) {
        applyAuthResponse(payload);
      } else {
        setHasServerSession(false);
      }
      return payload;
    },
    [applyAuthResponse],
  );

  const consumeStoredOAuthNextPath = useCallback((): string => {
    if (typeof window === "undefined") {
      return "/workspace";
    }
    const stored = window.sessionStorage.getItem(OAUTH_NEXT_STORAGE_KEY);
    window.sessionStorage.removeItem(OAUTH_NEXT_STORAGE_KEY);
    if (!stored || !stored.startsWith("/") || stored.startsWith("//")) {
      return "/workspace";
    }
    return stored;
  }, []);

  const signOut = useCallback(async (): Promise<void> => {
    let failure: unknown = null;
    try {
      await logoutAuth();
    } catch (cause) {
      failure = cause;
    } finally {
      setUser(null);
      setHasServerSession(false);
      setError(null);
    }
    if (failure) {
      throw failure;
    }
  }, []);

  const sendPasswordReset = useCallback(async (email: string) => {
    return requestPasswordReset(email);
  }, []);

  const applyPasswordReset = useCallback(async (token: string, password: string) => {
    return resetPasswordWithToken(token, password);
  }, []);

  return {
    data: user,
    user,
    isAuthenticated: Boolean(user),
    hasServerSession,
    loading: isLoading,
    isLoading,
    error,
    refreshUser,
    signIn,
    signUp,
    signInWithGoogle,
    completeOAuthSession,
    consumeStoredOAuthNextPath,
    signOut,
    sendPasswordReset,
    applyPasswordReset,
  };
}
