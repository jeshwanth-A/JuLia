"use client";

import { ConsoleShell } from "@/components/common/ConsoleShell";

const ADMIN_NAV_LINKS = [
  { href: "/admin", label: "Dashboard", note: "Platform health, queue pressure, and trust posture." },
  { href: "/admin/monitor", label: "Monitor", note: "Infrastructure, runtime, and persistence readiness." },
  { href: "/admin/submissions", label: "Submissions", note: "Approve, reject, and request seller changes." },
  { href: "/admin/sellers", label: "Sellers", note: "Approve, suspend, and reinstate creators." },
  { href: "/admin/finance", label: "Finance", note: "Refunds, disputes, and reconciliation runs." },
  { href: "/admin/moderation", label: "Moderation", note: "Review abuse reports and action outcomes." },
  { href: "/admin/support", label: "Support", note: "Lookup accounts, orders, and repair operations." },
];

export function AdminAppShell({ children }: { children: React.ReactNode }) {
  return (
    <ConsoleShell
      description="Run moderation, marketplace finance, seller trust, and operational support from one controlled surface."
      eyebrow="Admin Backoffice"
      footerLink={{ href: "/workspace", label: "Open Workspace" }}
      navLinks={ADMIN_NAV_LINKS}
      title="Dev Admin"
      utilityLinks={[
        { href: "/plugins", label: "Store" },
        { href: "/settings", label: "Settings" },
      ]}
    >
      {children}
    </ConsoleShell>
  );
}
