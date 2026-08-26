import { redirect } from "next/navigation";
import type { ReactNode } from "react";

import { isDesktopMode } from "@/lib/desktopMode";

export default function AuthLayout({ children }: { children: ReactNode }) {
  // Desktop mode: auth routes are not available, redirect to workspace.
  if (isDesktopMode()) {
    redirect("/workspace");
  }

  return (
    <main className="auth-shell">
      <section className="auth-card">{children}</section>
    </main>
  );
}
