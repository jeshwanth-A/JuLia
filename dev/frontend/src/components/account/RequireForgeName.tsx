"use client";

import { useForgeAccountProfile } from "@/hooks/useForgeAccountProfile";

export function RequireForgeName({
  children,
}: {
  children: React.ReactNode;
}) {
  const { loading } = useForgeAccountProfile({ redirectIfMissing: true });

  if (loading) {
    return <div className="app-shell" suppressHydrationWarning aria-busy="true" />;
  }

  return <>{children}</>;
}
