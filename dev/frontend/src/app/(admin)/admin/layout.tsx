import { AdminAppShell } from "@/components/admin/AdminAppShell";
import { BetaGuard } from "@/components/common/BetaGuard";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Forge Admin Backoffice",
  description: "Marketplace administration and operations",
};

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return (
    <BetaGuard title="Admin Backoffice coming soon">
      <AdminAppShell>{children}</AdminAppShell>
    </BetaGuard>
  );
}
