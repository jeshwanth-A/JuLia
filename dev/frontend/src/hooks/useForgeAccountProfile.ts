"use client";

import {
  usePathname,
  useRouter,
  useSearchParams,
  type ReadonlyURLSearchParams,
} from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import { getAccountProfile, type AccountProfile } from "@/lib/api";
import { isPublicOrAuthPathname } from "@/lib/authRoutes";
import { getErrorMessage } from "@/lib/utils";

interface UseForgeAccountProfileOptions {
  redirectIfMissing?: boolean;
}

function buildNextPath(pathname: string, searchParams: URLSearchParams | ReadonlyURLSearchParams): string {
  const search = searchParams.toString();
  return `${pathname}${search ? `?${search}` : ""}`;
}

function buildLoginPath(nextPath: string): string {
  if (!nextPath || isPublicOrAuthPathname(nextPath)) {
    return "/login";
  }
  return `/login?next=${encodeURIComponent(nextPath)}`;
}

function isUnauthenticatedMessage(message: string): boolean {
  const token = message.toLowerCase();
  return (
    token.includes("missing authorization") ||
    token.includes("invalid or expired token") ||
    token.includes("not authenticated") ||
    token.includes("unauthorized") ||
    token.includes("forbidden") ||
    token.includes("401") ||
    token.includes("403")
  );
}

export function useForgeAccountProfile(
  options: UseForgeAccountProfileOptions = {},
) {
  const { redirectIfMissing = false } = options;
  const router = useRouter();
  const pathname = usePathname() ?? "/";
  const searchParams = useSearchParams();

  const [profile, setProfile] = useState<AccountProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [redirecting, setRedirecting] = useState(false);

  const nextPath = useMemo(
    () => buildNextPath(pathname, searchParams),
    [pathname, searchParams],
  );

  const refresh = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      setRedirecting(false);
      try {
        const payload = await getAccountProfile(signal);
        setProfile(payload);
        setError(null);
        if (redirectIfMissing && !String(payload.forge_name ?? "").trim()) {
          setRedirecting(true);
          const setupPath = nextPath && nextPath !== "/forge/setup"
            ? `/forge/setup?next=${encodeURIComponent(nextPath)}`
            : "/forge/setup";
          router.replace(setupPath);
          return null;
        }
        return payload;
      } catch (cause) {
        if (cause instanceof Error && cause.name === "AbortError") {
          return null;
        }
        const message = getErrorMessage(cause, "Failed to load Forge account details.");
        setProfile(null);
        if (redirectIfMissing && isUnauthenticatedMessage(message)) {
          setError(null);
          setRedirecting(true);
          router.replace(buildLoginPath(nextPath));
          return null;
        }
        setError(message);
        return null;
      } finally {
        if (!signal?.aborted) {
          setLoading(false);
        }
      }
    },
    [nextPath, redirectIfMissing, router],
  );

  useEffect(() => {
    const controller = new AbortController();
    void refresh(controller.signal);
    return () => controller.abort();
  }, [refresh]);

  return {
    profile,
    loading,
    error,
    redirecting,
    refresh,
  };
}
