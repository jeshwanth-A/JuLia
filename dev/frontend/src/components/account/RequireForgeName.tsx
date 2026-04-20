"use client";

import { useForgeAccountProfile } from "@/hooks/useForgeAccountProfile";

export function RequireForgeName({
  children,
}: {
  children: React.ReactNode;
}) {
  const { loading, redirecting } = useForgeAccountProfile({ redirectIfMissing: true });

  if (loading || redirecting) {
    return <div className="app-shell" suppressHydrationWarning aria-busy="true" />;
  }

  return <>{children}</>;
}
