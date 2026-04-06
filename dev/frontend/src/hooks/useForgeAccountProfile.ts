"use client";

import {
  usePathname,
  useRouter,
  useSearchParams,
  type ReadonlyURLSearchParams,
} from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import { getAccountProfile, type AccountProfile } from "@/lib/api";
import { getErrorMessage } from "@/lib/utils";

interface UseForgeAccountProfileOptions {
  redirectIfMissing?: boolean;
}

function buildNextPath(pathname: string, searchParams: URLSearchParams | ReadonlyURLSearchParams): string {
  const search = searchParams.toString();
  return `${pathname}${search ? `?${search}` : ""}`;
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

  const nextPath = useMemo(
    () => buildNextPath(pathname, searchParams),
    [pathname, searchParams],
  );

  const refresh = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      try {
        const payload = await getAccountProfile(signal);
        setProfile(payload);
        setError(null);
        if (redirectIfMissing && !String(payload.forge_name ?? "").trim()) {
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
        setError(getErrorMessage(cause, "Failed to load Forge account details."));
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
    refresh,
  };
}
