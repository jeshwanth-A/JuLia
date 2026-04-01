"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { getSellerAnalytics, getSellerFinanceSummary, listSellerNotifications } from "@/lib/api";
import { toast } from "@/lib/toast";
import { getErrorMessage } from "@/lib/utils";

export default function SellerDashboardPage() {
  const [analytics, setAnalytics] = useState<Record<string, unknown> | null>(null);
  const [finance, setFinance] = useState<Record<string, unknown> | null>(null);
  const [notifications, setNotifications] = useState<Record<string, unknown>[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;

    async function loadDashboard() {
      setIsLoading(true);
      setError(null);
      try {
        const [analyticsData, financeData, notifsData] = await Promise.all([
          getSellerAnalytics(controller.signal),
          getSellerFinanceSummary(controller.signal),
          listSellerNotifications(5, controller.signal).catch(() => ({ items: [] }))
        ]);
        if (mounted) {
          setAnalytics(analyticsData);
          setFinance(financeData);
          setNotifications(Array.isArray((notifsData as Record<string, unknown>)?.items) ? (notifsData as Record<string, unknown>).items as Record<string, unknown>[] : []);
        }
      } catch (err) {
        if (!controller.signal.aborted && mounted) {
          const msg = getErrorMessage(err, "Failed to load seller dashboard");
          setError(msg);
          toast.error(msg);
        }
      } finally {
        if (mounted) setIsLoading(false);
      }
    }

    void loadDashboard();

    return () => {
      mounted = false;
      controller.abort();
    };
  }, []);

  if (isLoading) {
    return (
      <div className="p-8">
        <h1 className="text-3xl font-display font-medium text-[var(--color-primary)] mb-8">Dashboard</h1>
        <div className="route-skeleton-grid" aria-busy="true">
          <div className="route-skeleton route-skeleton--card" />
          <div className="route-skeleton route-skeleton--card" />
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-8">
        <h1 className="text-3xl font-display font-medium text-[var(--color-primary)] mb-6">Dashboard</h1>
        <div className="p-4 bg-red-500/10 border border-red-500/20 text-red-500 rounded-md">
          {error}
        </div>
      </div>
    );
  }

  const salesTotal = Number(finance?.total_sales_cents ?? finance?.gross_cents ?? 0);
  const earningsTotal = Number(finance?.total_earnings_cents ?? finance?.net_cents ?? 0);
  const availablePayout = Number(finance?.available_payout_cents ?? 0);
  const activeListings = Number(analytics?.active_listings_count ?? analytics?.listing_count ?? 0);
  const pendingReviews = Number(
    analytics?.pending_reviews_count
    ?? analytics?.pending_submission_count
    ?? 0
  );

  return (
    <div className="p-8 max-w-5xl mx-auto space-y-8">
      <header className="flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-display font-medium text-[var(--color-primary)] mb-2">Overview</h1>
          <p className="text-[var(--color-foreground-muted)] text-sm">
            Monitor your sales, payouts, and recent platform activity.
          </p>
        </div>
        <div className="flex gap-3">
          <Link href="/seller/listings/new" className="route-btn route-btn--primary">
            + New Listing
          </Link>
        </div>
      </header>

      {/* Stats Grid */}
      <section className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="route-card flex flex-col justify-center">
          <h3 className="text-sm text-[var(--color-foreground-muted)] mb-1">Total Earnings</h3>
          <p className="text-3xl font-display font-medium">${(earningsTotal / 100).toFixed(2)}</p>
        </div>
        <div className="route-card flex flex-col justify-center">
          <h3 className="text-sm text-[var(--color-foreground-muted)] mb-1">Gross Sales</h3>
          <p className="text-3xl font-display font-medium">${(salesTotal / 100).toFixed(2)}</p>
        </div>
        <div className="route-card flex flex-col justify-center">
          <h3 className="text-sm text-[var(--color-foreground-muted)] mb-1">Active Listings</h3>
          <p className="text-3xl font-display font-medium">{activeListings}</p>
        </div>
        <div className="route-card flex flex-col justify-center">
          <h3 className="text-sm text-[var(--color-foreground-muted)] mb-1">Pending Reviews</h3>
          <p className="text-3xl font-display font-medium">{pendingReviews}</p>
        </div>
      </section>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        {/* Main Column */}
        <div className="lg:col-span-2 space-y-8">
          <section className="route-card">
            <h2 className="route-card-title mb-4">Payout Status</h2>
            <div className="flex items-center justify-between p-4 bg-[var(--color-surface-hover)] rounded-md">
              <div>
                    <p className="font-medium">Available to pay out</p>
                    <p className="text-sm text-[var(--color-foreground-muted)]">Includes pending clearings</p>
              </div>
              <div className="text-right">
                <p className="text-xl font-display font-medium">${(availablePayout / 100).toFixed(2)}</p>
              </div>
            </div>
            <div className="mt-4 text-right">
              <Link href="/seller/onboarding" className="text-sm text-[var(--color-primary)] hover:underline">
                View Onboarding & Tax Settings &rarr;
              </Link>
            </div>
          </section>
        </div>

        {/* Sidebar Column */}
        <div className="space-y-8">
          <section className="route-card min-h-[300px]">
            <h2 className="route-card-title mb-4">Notifications</h2>
            {notifications.length === 0 ? (
              <p className="text-sm text-[var(--color-foreground-muted)]">No recent notifications.</p>
            ) : (
              <ul className="space-y-4">
                {notifications.map((notif: Record<string, unknown>) => (
                  <li key={String(notif.id)} className="border-b last:border-0 border-[var(--color-border)] pb-3 last:pb-0">
                    <p className="text-sm font-medium">{String(notif.title)}</p>
                    <p className="text-xs text-[var(--color-foreground-muted)] mt-1">{String(notif.message ?? notif.body)}</p>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
