"use client";

import { useEffect, useState } from "react";
import {
  createSellerOnboarding,
  getSellerOnboarding,
  getTaxReadiness,
} from "@/lib/api";
import { toast } from "@/lib/toast";
import { getErrorMessage } from "@/lib/utils";

export default function SellerOnboardingPage() {
  const [onboarding, setOnboarding] = useState<Record<string, unknown> | null>(null);
  const [tax, setTax] = useState<Record<string, unknown> | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [isStartingRefresh, setIsStartingRefresh] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;

    async function loadData() {
      setIsLoading(true);
      setError(null);
      try {
        const [onboardingData, taxData] = await Promise.all([
          getSellerOnboarding(controller.signal),
          getTaxReadiness(controller.signal)
        ]);
        if (mounted) {
          setOnboarding(onboardingData);
          setTax(taxData);
        }
      } catch (err) {
        if (!controller.signal.aborted && mounted) {
          const msg = getErrorMessage(err, "Failed to load onboarding status");
          setError(msg);
          toast.error(msg);
        }
      } finally {
        if (mounted) setIsLoading(false);
      }
    }

    void loadData();

    return () => {
      mounted = false;
      controller.abort();
    };
  }, []);

  const handleStripeConnect = async () => {
    setIsStartingRefresh(true);
    try {
      const payload = await createSellerOnboarding();
      setOnboarding((current) => ({ ...(current ?? {}), ...payload }));
      if (payload.onboarding_url && typeof window !== "undefined") {
        window.open(String(payload.onboarding_url), "_blank", "noopener,noreferrer");
      }
      toast.success("Redirecting to Stripe Connect...");
    } catch(err) {
      toast.error(getErrorMessage(err, "Action failed"));
    } finally {
      setIsStartingRefresh(false);
    }
  };

  if (isLoading) {
    return (
      <div className="p-8 max-w-4xl mx-auto space-y-6">
        <h1 className="text-3xl font-display font-medium text-[var(--color-primary)] mb-8">Onboarding & Tax</h1>
        <div className="route-skeleton-grid" aria-busy="true">
          <div className="route-skeleton route-skeleton--card" />
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-8 max-w-4xl mx-auto space-y-6">
        <h1 className="text-3xl font-display font-medium text-[var(--color-primary)] mb-6">Onboarding & Tax</h1>
        <div className="p-4 bg-red-500/10 border border-red-500/20 text-red-500 rounded-md">
          {error}
        </div>
      </div>
    );
  }

  const stripeAccount = onboarding?.stripe_account && typeof onboarding.stripe_account === "object"
    ? onboarding.stripe_account as Record<string, unknown>
    : null;
  const stripeAccountId = String(
    onboarding?.stripe_account_id
    ?? stripeAccount?.stripe_account_id
    ?? "",
  ).trim();
  const onboardingStatus = String(
    onboarding?.onboarding_status
    ?? stripeAccount?.onboarding_status
    ?? "",
  ).trim().toLowerCase();
  const isStripeConnected = onboardingStatus === "active" || Boolean(stripeAccountId);
  const isTaxReady = tax?.ready ? true : false;

  return (
    <div className="p-8 max-w-4xl mx-auto space-y-8">
      <header>
        <h1 className="text-3xl font-display font-medium text-[var(--color-primary)] mb-2">Onboarding & Tax</h1>
        <p className="text-[var(--color-foreground-muted)] text-sm">
          Manage your Stripe Connect onboarding and verify tax compliance for payouts.
        </p>
      </header>

      <section className="route-card space-y-4">
        <div className="flex items-center justify-between border-b border-[var(--color-border)] pb-4">
          <div>
            <h2 className="text-xl font-medium mb-1">Stripe Connect</h2>
            <p className="text-sm text-[var(--color-foreground-muted)]">
              Your Stripe account is required to collect payouts for paid package sales.
            </p>
          </div>
          <div>
             <span className={`px-2 py-1 text-xs font-medium rounded-full ${isStripeConnected ? 'bg-emerald-500/10 text-emerald-600' : 'bg-amber-500/10 text-amber-600'}`}>
               {isStripeConnected ? 'Connected' : 'Not Connected'}
             </span>
          </div>
        </div>

        {!isStripeConnected ? (
           <div className="pt-4 flex flex-col items-start gap-4">
             <p className="text-sm">You need to set up a Stripe account or link an existing one. You will be redirected to Stripe to securely enter your details.</p>
             <button 
               onClick={handleStripeConnect} 
               disabled={isStartingRefresh}
               className="route-btn route-btn--primary"
             >
               {isStartingRefresh ? "Connecting..." : "Set up Stripe payouts"}
             </button>
           </div>
        ) : (
          <div className="pt-4 text-sm text-[var(--color-foreground-muted)]">
             <p>Stripe Account ID: <code className="px-1 py-0.5 bg-[var(--color-surface-hover)] rounded">{stripeAccountId}</code></p>
             <p className="mt-2 text-emerald-600">Your account is active and ready to receive payouts.</p>
          </div>
        )}
      </section>

      <section className="route-card space-y-4">
        <div className="flex items-center justify-between border-b border-[var(--color-border)] pb-4">
          <div>
            <h2 className="text-xl font-medium mb-1">Tax Readiness</h2>
            <p className="text-sm text-[var(--color-foreground-muted)]">
              Ensure you meet jurisdictional tax requirements before listing paid packages.
            </p>
          </div>
          <div>
             <span className={`px-2 py-1 text-xs font-medium rounded-full ${isTaxReady ? 'bg-emerald-500/10 text-emerald-600' : 'bg-amber-500/10 text-amber-600'}`}>
               {isTaxReady ? 'Ready' : 'Incomplete'}
             </span>
          </div>
        </div>
        {!isTaxReady ? (
          <div className="pt-4 text-sm text-[var(--color-foreground-muted)]">
             <p>You have pending tax requirements. Please complete your Stripe onboarding fully, including tax details for your jurisdiction.</p>
             {tax?.missing_fields && Array.isArray(tax.missing_fields) ? (
               <ul className="list-disc ml-5 mt-2">
                 {(tax.missing_fields as string[]).map((field: string, i: number) => (
                   <li key={i}>{String(field)}</li>
                 ))}
               </ul>
             ) : null}
          </div>
        ) : (
          <div className="pt-4 text-sm text-emerald-600">
             <p>You meet all current platform tax requirements.</p>
          </div>
        )}
      </section>
    </div>
  );
}
