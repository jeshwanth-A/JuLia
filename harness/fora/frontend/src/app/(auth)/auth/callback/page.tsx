"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { useAuth } from "@/hooks/useAuth";
import {
  buildPendingEmailChallenge,
  hasAuthenticatedSession,
  storePendingEmailChallenge,
} from "@/lib/authChallenge";
import { createBrowserSupabaseClient } from "@/lib/supabase";
import { getErrorMessage } from "@/lib/utils";

function readHashTokens(): { accessToken: string; refreshToken: string } | null {
  if (typeof window === "undefined") {
    return null;
  }
  const hash = window.location.hash.replace(/^#/, "");
  if (!hash) {
    return null;
  }
  const params = new URLSearchParams(hash);
  const accessToken = String(params.get("access_token") ?? "").trim();
  const refreshToken = String(params.get("refresh_token") ?? "").trim();
  if (!accessToken || !refreshToken) {
    return null;
  }
  return { accessToken, refreshToken };
}

function safeNextPath(path: string): string {
  if (!path.startsWith("/") || path.startsWith("//")) {
    return "/workspace";
  }
  try {
    const resolved = new URL(path, window.location.origin);
    if (resolved.origin !== window.location.origin) {
      return "/workspace";
    }
    return `${resolved.pathname}${resolved.search}${resolved.hash}`;
  } catch {
    return "/workspace";
  }
}

export default function OAuthCallbackPage() {
  const router = useRouter();
  const { completeOAuthSession, consumeStoredOAuthNextPath } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const flowRef = useRef<Promise<{
    response: Awaited<ReturnType<typeof completeOAuthSession>>;
    nextPath: string;
  }> | null>(null);

  useEffect(() => {
    let cancelled = false;
    setError(null);
    if (!flowRef.current) {
      let accessToken = "";
      let refreshToken = "";
      let code = "";
      if (typeof window !== "undefined") {
        const params = new URLSearchParams(window.location.search);
        accessToken = String(params.get("access_token") ?? "").trim();
        refreshToken = String(params.get("refresh_token") ?? "").trim();
        code = String(params.get("code") ?? "").trim();

        const hashTokens = readHashTokens();
        if ((!accessToken || !refreshToken) && hashTokens) {
          accessToken = hashTokens.accessToken;
          refreshToken = hashTokens.refreshToken;
        }
        window.history.replaceState({}, "", "/auth/callback");
      }

      flowRef.current = (async () => {
        if ((!accessToken || !refreshToken) && code) {
          const supabase = createBrowserSupabaseClient();
          if (!supabase) {
            throw new Error("Google sign-in is not available right now.");
          }
          const { data, error: exchangeError } = await supabase.auth.exchangeCodeForSession(code);
          if (exchangeError) {
            throw exchangeError;
          }
          accessToken = String(data.session?.access_token ?? "").trim();
          refreshToken = String(data.session?.refresh_token ?? "").trim();
        }

        if (!accessToken || !refreshToken) {
          throw new Error("Google sign-in did not return a valid session.");
        }

        const nextPath = safeNextPath(consumeStoredOAuthNextPath());
        const response = await completeOAuthSession(accessToken, refreshToken);
        return { response, nextPath };
      })();
    }

    void flowRef.current.then(
      ({ response, nextPath }) => {
        if (cancelled) {
          return;
        }
        const pendingChallenge = buildPendingEmailChallenge(response, {
          nextPath,
        });
        if (pendingChallenge) {
          storePendingEmailChallenge(pendingChallenge);
          router.replace(`/auth/verify-email-code?mode=login&next=${encodeURIComponent(nextPath)}`);
          return;
        }
        if (!hasAuthenticatedSession(response)) {
          setError("Email verification did not start correctly.");
          return;
        }
        router.replace(
          response.user.needs_forge_setup
            ? "/forge/setup"
            : nextPath,
        );
      },
      (cause) => {
        if (!cancelled) {
          setError(getErrorMessage(cause, "Unable to complete Google sign-in."));
        }
      },
    );
    return () => {
      cancelled = true;
    };
  }, [completeOAuthSession, consumeStoredOAuthNextPath, router]);

  return (
    <div className="auth-stack">
      <header className="auth-header">
        <div className="auth-brand" aria-label="Fora">
          <span aria-hidden className="auth-brand-mark">
            F
          </span>
          <span className="auth-brand-name">Forge</span>
        </div>
        <h1 className="route-card-title" style={{ marginBottom: 4 }}>
          Completing sign-in
        </h1>
        <p className="route-empty">
          {error ?? "Finalizing your Google session and taking you into Forge."}
        </p>
      </header>
    </div>
  );
}
