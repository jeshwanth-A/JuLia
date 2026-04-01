"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { createSellerListing, type SellerListingCreateRequest } from "@/lib/api";
import { toast } from "@/lib/toast";
import { getErrorMessage } from "@/lib/utils";

export default function NewSellerListingPage() {
  const router = useRouter();
  const [formData, setFormData] = useState<SellerListingCreateRequest>({
    id: "",
    name: "",
    description: "",
    type: "tool",
    version: "0.1.0",
    entry: "main.py",
    requires: [],
    python_requires: [],
    settings: {},
    hooks: {},
    overrides: {},
    icon: "",
    price_cents: 0,
    currency: "usd",
    download_url: "",
    compatibility: {},
  });

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [priceInput, setPriceInput] = useState("0.00");

  const handleChange = (field: keyof SellerListingCreateRequest, value: unknown) => {
    setFormData((prev) => ({ ...prev, [field]: value }));
  };

  const handlePriceChange = (val: string) => {
    setPriceInput(val);
    const parsed = parseFloat(val);
    if (!isNaN(parsed)) {
      handleChange("price_cents", Math.floor(parsed * 100));
    } else {
      handleChange("price_cents", 0);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    if (!formData.id || !formData.name || !formData.description) {
      toast.error("ID, Name, and Description are required");
      return;
    }

    setIsSubmitting(true);
    try {
      await createSellerListing(formData);
      toast.success("Listing draft created");
      router.push(`/seller/listings/${encodeURIComponent(formData.id)}`);
    } catch (err) {
      toast.error(getErrorMessage(err, "Failed to create listing"));
      setIsSubmitting(false);
    }
  };

  return (
    <div className="p-8 max-w-3xl mx-auto space-y-8">
      <header>
        <Link href="/seller/listings" className="text-sm text-[var(--color-primary)] hover:underline mb-4 inline-block">&larr; Back to Listings</Link>
        <h1 className="text-3xl font-display font-medium text-[var(--color-primary)] mb-2">Create New Listing</h1>
        <p className="text-[var(--color-foreground-muted)] text-sm">
          Start by defining the core properties of your package. You can edit these details later before submitting for review.
        </p>
      </header>

      <form onSubmit={handleSubmit} className="route-card space-y-6">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <label className="route-field">
            <span className="route-label">Package ID</span>
            <input
              className="route-input"
              value={formData.id}
              onChange={(e) => handleChange("id", e.target.value)}
              placeholder="e.g. text-tools"
              pattern="^[a-z0-9]+(?:-[a-z0-9]+)*$"
              title="Lowercase alphanumeric with hyphens"
              required
            />
            <span className="mt-1 text-xs text-[var(--color-foreground-muted)]">Must be unique and url-safe.</span>
          </label>

          <label className="route-field">
            <span className="route-label">Display Name</span>
            <input
              className="route-input"
              value={formData.name}
              onChange={(e) => handleChange("name", e.target.value)}
              placeholder="e.g. Text Tools Pro"
              required
            />
          </label>
        </div>

        <label className="route-field">
          <span className="route-label">Short Description</span>
          <textarea
            className="route-input"
            rows={3}
            value={formData.description}
            onChange={(e) => handleChange("description", e.target.value)}
            placeholder="A single paragraph explaining what this package does."
            required
          />
        </label>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <label className="route-field border-t border-[var(--color-border)] pt-6 md:border-t-0 md:pt-0">
            <span className="route-label">Type</span>
            <select
              className="route-select"
              value={formData.type}
              onChange={(e) => handleChange("type", e.target.value)}
            >
              <option value="tool">Tool</option>
              <option value="model">Model</option>
              <option value="memory">Memory</option>
              <option value="router">Router</option>
              <option value="card">Card</option>
              <option value="loop">Loop</option>
              <option value="preset">Preset</option>
              <option value="provider">Provider</option>
            </select>
          </label>

          <label className="route-field border-t border-[var(--color-border)] pt-6 md:border-t-0 md:pt-0">
            <span className="route-label">Price (USD)</span>
            <input
              className="route-input"
              type="number"
              step="0.01"
              min="0"
              value={priceInput}
              onChange={(e) => handlePriceChange(e.target.value)}
            />
            <span className="mt-1 text-xs text-[var(--color-foreground-muted)]">Set 0 for a free package.</span>
          </label>

          <label className="route-field border-t border-[var(--color-border)] pt-6 md:border-t-0 md:pt-0">
            <span className="route-label">Initial Version</span>
            <input
              className="route-input"
              value={formData.version}
              onChange={(e) => handleChange("version", e.target.value)}
              placeholder="0.1.0"
              pattern="^v?\d+\.\d+\.\d+(?:[-+][a-zA-Z0-9.\-]+)?$"
              required
            />
          </label>
        </div>

        <div className="pt-6 border-t border-[var(--color-border)] flex justify-end gap-3">
          <Link href="/seller/listings" className="route-btn route-btn--secondary">
            Cancel
          </Link>
          <button type="submit" disabled={isSubmitting} className="route-btn route-btn--primary">
            {isSubmitting ? "Creating..." : "Create Draft"}
          </button>
        </div>
      </form>
    </div>
  );
}
