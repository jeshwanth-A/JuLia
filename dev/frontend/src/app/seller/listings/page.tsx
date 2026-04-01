"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { listSellerListings } from "@/lib/api";
import { toast } from "@/lib/toast";
import { getErrorMessage } from "@/lib/utils";

function StatusBadge({ status }: { status: string }) {
  if (status === "draft") return <span className="px-2 py-1 text-xs font-medium rounded-full bg-slate-500/10 text-slate-500">Draft</span>;
  if (status === "under_review") return <span className="px-2 py-1 text-xs font-medium rounded-full bg-amber-500/10 text-amber-500">Under Review</span>;
  if (status === "published") return <span className="px-2 py-1 text-xs font-medium rounded-full bg-emerald-500/10 text-emerald-600">Published</span>;
  if (status === "rejected") return <span className="px-2 py-1 text-xs font-medium rounded-full bg-red-500/10 text-red-500">Rejected</span>;
  return <span className="px-2 py-1 text-xs font-medium rounded-full bg-slate-500/10 text-slate-500">{status}</span>;
}

export default function SellerListingsPage() {
  const [listings, setListings] = useState<Record<string, unknown>[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;

    async function loadListings() {
      setIsLoading(true);
      setError(null);
      try {
        const payload = await listSellerListings(null, controller.signal);
        if (mounted) {
          const items = (payload as Record<string, unknown>)?.items;
          setListings(Array.isArray(items) ? (items as Record<string, unknown>[]) : []);
        }
      } catch (err) {
        if (!controller.signal.aborted && mounted) {
          const msg = getErrorMessage(err, "Failed to load listings");
          setError(msg);
          toast.error(msg);
        }
      } finally {
        if (mounted) setIsLoading(false);
      }
    }

    void loadListings();

    return () => {
      mounted = false;
      controller.abort();
    };
  }, []);

  return (
    <div className="p-8 max-w-6xl mx-auto space-y-8">
      <header className="flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-display font-medium text-[var(--color-primary)] mb-2">My Listings</h1>
          <p className="text-[var(--color-foreground-muted)] text-sm">
            Manage your packages, drafts, and submissions to the marketplace.
          </p>
        </div>
        <div className="flex gap-3">
          <Link href="/seller/listings/new" className="route-btn route-btn--primary">
            + Create Listing
          </Link>
        </div>
      </header>

      {error ? (
        <div className="p-4 bg-red-500/10 border border-red-500/20 text-red-500 rounded-md">
          {error}
        </div>
      ) : isLoading ? (
        <div className="route-skeleton-grid" aria-busy="true">
          <div className="route-skeleton route-skeleton--card" />
          <div className="route-skeleton route-skeleton--card" />
        </div>
      ) : listings.length === 0 ? (
        <div className="route-card flex flex-col items-center justify-center p-12 text-center text-[var(--color-foreground-muted)] border-dashed">
          <p className="mb-4">You have not created any listings yet.</p>
          <Link href="/seller/listings/new" className="route-btn route-btn--primary">
            Start your first listing
          </Link>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {listings.map((listing) => (
            <Link
              key={String(listing.id)}
              href={`/seller/listings/${encodeURIComponent(String(listing.id))}`}
              className="route-card hover:border-[var(--color-primary)] transition-colors cursor-pointer group flex flex-col h-full"
            >
              <div className="flex justify-between items-start mb-4">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded bg-[var(--color-surface-hover)] flex items-center justify-center text-[var(--color-primary)] font-bold text-lg">
                     {listing.icon && typeof listing.icon === "string" && listing.icon.length <= 2 ? listing.icon : typeof listing.name === "string" ? listing.name.charAt(0).toUpperCase() : "?"}
                  </div>
                  <div>
                    <h3 className="font-medium text-[var(--color-foreground)] leading-tight group-hover:text-[var(--color-primary)] transition-colors">{String(listing.name)}</h3>
                    <p className="text-xs text-[var(--color-foreground-muted)]">{String(listing.id)}</p>
                  </div>
                </div>
              </div>
              
              <div className="mb-4 flex-1">
                <p className="text-sm text-[var(--color-foreground-muted)] line-clamp-2">
                  {listing.description ? String(listing.description) : "No description provided."}
                </p>
              </div>

              <div className="flex items-center justify-between mt-auto pt-4 border-t border-[var(--color-border)]">
                  <div className="flex items-center gap-2">
                    <StatusBadge status={String(listing.approval_state || (listing.trust_signals as Record<string, unknown>)?.latest_submission_status || listing.status || "draft")} />
                    <span className="text-xs text-[var(--color-foreground-muted)]">{String(listing.version || "v?")}</span>
                 </div>
                 <div className="text-sm font-medium">
                    {typeof listing.price_cents === "number" && listing.price_cents > 0 ? `$${(listing.price_cents / 100).toFixed(2)}` : "Free"}
                 </div>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
