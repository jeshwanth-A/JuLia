import type { Metadata } from "next";
import { ConsoleShell } from "@/components/common/ConsoleShell";
import { BetaGuard } from "@/components/common/BetaGuard";

export const metadata: Metadata = {
  title: "Seller Console - Forge Marketplace",
};

export default function SellerLayout({ children }: { children: React.ReactNode }) {
  return (
    <BetaGuard title="Seller Console coming soon">
      <ConsoleShell
        description="Manage listings, payouts, onboarding, and seller-facing trust work without leaving the marketplace context."
        eyebrow="Seller Console"
        footerLink={{ href: "/workspace", label: "Open Workspace" }}
        navLinks={[
          { href: "/seller", label: "Overview", note: "Sales, payouts, and recent marketplace activity." },
          { href: "/seller/listings", label: "Listings", note: "Create, edit, and submit packages for review." },
          { href: "/seller/onboarding", label: "Payouts & Tax", note: "Stripe onboarding and readiness checks." },
          { href: "/settings?section=seller", label: "Profile", note: "Public identity, links, and seller copy." },
        ]}
        title="Forge Seller"
        utilityLinks={[
          { href: "/plugins", label: "Store" },
          { href: "/settings", label: "Settings" },
        ]}
      >
        {children}
      </ConsoleShell>
    </BetaGuard>
  );
}
