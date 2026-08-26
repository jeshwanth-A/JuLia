"use client";

import { isDesktopMode } from "@/lib/desktopMode";
import { useForgeAccountProfile } from "@/hooks/useForgeAccountProfile";

export function RequireForgeName({
  children,
}: {
  children: React.ReactNode;
}) {
  // Desktop mode: no account profile check, no forge name setup flow.
  // The local owner has no forge name requirement.
  if (isDesktopMode()) {
    return <>{children}</>;
  }

  return <RequireForgeNameInner>{children}</RequireForgeNameInner>;
}

/** Inner component that uses hooks (hooks cannot be called conditionally). */
function RequireForgeNameInner({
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
