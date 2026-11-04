"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const navItems = [
  { label: "Dashboard", href: "/seller" },
  { label: "Listings", href: "/seller/listings" },
  { label: "Onboarding & Tax", href: "/seller/onboarding" },
  { label: "Settings", href: "/settings?section=seller" },
];

export function SellerNavigation() {
  const pathname = usePathname();

  return (
    <nav className="misc3-seller-nav flex flex-col gap-2 w-64 p-4 border-r app-border app-bg min-h-screen">
      <div className="mb-8 px-2 pt-2">
        <h2 className="text-xl font-display font-medium text-[var(--color-primary)]">Seller Console</h2>
      </div>
      <div className="flex flex-col gap-1">
        {navItems.map((item) => {
          // Exact match for /seller, prefix match for others
          const isActive = item.href === "/seller" 
            ? pathname === "/seller"
            : pathname.startsWith(item.href);
            
          return (
            <Link
              key={item.href}
              href={item.href}
              className={`px-3 py-2 rounded-md transition-colors text-sm ${
                isActive 
                  ? "bg-[var(--color-primary)]/10 text-[var(--color-primary)] font-medium" 
                  : "text-[var(--color-foreground-muted)] hover:bg-[var(--color-surface-hover)] text-[var(--color-foreground)]"
              }`}
            >
              {item.label}
            </Link>
          );
        })}
      </div>
      <div className="mt-auto px-2 pb-4">
        <Link href="/workspace" className="text-sm text-[var(--color-foreground-muted)] hover:text-[var(--color-primary)] transition-colors">
          &larr; Back to Workspace
        </Link>
      </div>
    </nav>
  );
}
