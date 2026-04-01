"use client";

import { useEffect, useState } from "react";
import { getSellerProfile, updateSellerProfile, type SellerProfilePatchRequest } from "@/lib/api";
import { toast } from "@/lib/toast";
import { getErrorMessage } from "@/lib/utils";

function extractSellerProfile(payload: Record<string, unknown>): Record<string, unknown> {
  const nested = payload.seller_profile;
  if (nested && typeof nested === "object" && !Array.isArray(nested)) {
    return nested as Record<string, unknown>;
  }
  return payload;
}

export default function SellerSettingsPage() {
  const [profile, setProfile] = useState<Record<string, unknown> | null>(null);
  const [formData, setFormData] = useState<SellerProfilePatchRequest>({
    display_name: "",
    bio: "",
    website: "",
  });

  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;

    async function loadProfile() {
      setIsLoading(true);
      setError(null);
      try {
        const data = await getSellerProfile(controller.signal);
        const sellerProfile = extractSellerProfile(data);
        if (mounted) {
          setProfile(sellerProfile);
          setFormData({
            display_name:
              typeof sellerProfile.display_name === "string" ? sellerProfile.display_name : "",
            bio: typeof sellerProfile.bio === "string" ? sellerProfile.bio : "",
            website: typeof sellerProfile.website === "string" ? sellerProfile.website : "",
          });
        }
      } catch (err: unknown) {
        if (!controller.signal.aborted && mounted) {
          const msg = getErrorMessage(err instanceof Error ? err : new Error(String(err)), "Failed to load seller profile");
          setError(msg);
          toast.error(msg);
        }
      } finally {
        if (mounted) setIsLoading(false);
      }
    }

    void loadProfile();

    return () => {
      mounted = false;
      controller.abort();
    };
  }, []);

  const handleChange = (field: keyof SellerProfilePatchRequest, value: string) => {
    setFormData((prev) => ({ ...prev, [field]: value }));
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSaving(true);
    try {
      const updated = await updateSellerProfile(formData);
      setProfile(extractSellerProfile(updated));
      toast.success("Profile saved");
    } catch (err) {
      toast.error(getErrorMessage(err, "Failed to update profile"));
    } finally {
      setIsSaving(false);
    }
  };

  if (isLoading) {
    return (
      <div className="p-8 max-w-3xl mx-auto space-y-6">
        <h1 className="text-3xl font-display font-medium text-[var(--color-primary)] mb-8">Settings</h1>
        <div className="route-skeleton-grid" aria-busy="true">
          <div className="route-skeleton route-skeleton--card" />
        </div>
      </div>
    );
  }

  if (error || !profile) {
    return (
      <div className="p-8 max-w-3xl mx-auto space-y-6">
        <h1 className="text-3xl font-display font-medium text-[var(--color-primary)] mb-6">Settings</h1>
         <div className="p-4 bg-red-500/10 border border-red-500/20 text-red-500 rounded-md">
          {error || "Failed to load settings."}
        </div>
      </div>
    );
  }

  return (
    <div className="p-8 max-w-3xl mx-auto space-y-8">
      <header>
        <h1 className="text-3xl font-display font-medium text-[var(--color-primary)] mb-2">Seller Settings</h1>
        <p className="text-[var(--color-foreground-muted)] text-sm">
          Manage your public seller identity. This information will appear on your listing pages.
        </p>
      </header>

      <section className="route-card">
         <h2 className="route-card-title mb-6">Public Profile</h2>
         <form onSubmit={handleSave} className="space-y-6">
           <label className="route-field">
             <span className="route-label">Seller Display Name</span>
             <input
               className="route-input"
               value={formData.display_name || ""}
               onChange={(e) => handleChange("display_name", e.target.value)}
               placeholder="Your name or company"
             />
             <span className="mt-1 text-xs text-[var(--color-foreground-muted)]">
               This will be shown as the seller on all your packages.
             </span>
           </label>

           <label className="route-field">
             <span className="route-label">Website</span>
             <input
               className="route-input"
               value={formData.website || ""}
               onChange={(e) => handleChange("website", e.target.value)}
               placeholder="https://..."
               type="url"
             />
             <span className="mt-1 text-xs text-[var(--color-foreground-muted)]">
               Link to your portfolio or company site.
             </span>
           </label>

           <label className="route-field">
             <span className="route-label">Bio</span>
             <textarea
               className="route-input text-sm"
               rows={4}
               value={formData.bio || ""}
               onChange={(e) => handleChange("bio", e.target.value)}
               maxLength={4000}
               placeholder="Tell buyers a little about you or your tools..."
             />
           </label>

           <div className="pt-2 flex justify-end">
             <button type="submit" disabled={isSaving} className="route-btn route-btn--primary">
               {isSaving ? "Saving..." : "Save Settings"}
             </button>
           </div>
         </form>
      </section>

      <section className="route-card space-y-4 border-amber-500/30">
        <h2 className="font-medium text-amber-500">Compliance & Account Standing</h2>
        <p className="text-sm text-[var(--color-foreground-muted)]">
          Your seller account is in good standing. No active warnings or compliance notices have been issued.
        </p>
      </section>
    </div>
  );
}
