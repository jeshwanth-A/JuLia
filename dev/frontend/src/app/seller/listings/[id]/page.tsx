"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { 
  listSellerListings,
  updateSellerListing,
  createSellerListingVersion,
  submitSellerListing,
  getModerationFeedback,
  type SellerListingUpdateRequest,
  type SellerVersionCreateRequest
} from "@/lib/api";
import { toast } from "@/lib/toast";
import { getErrorMessage } from "@/lib/utils";

function StatusBadge({ status }: { status?: string }) {
  if (status === "draft") return <span className="px-2 py-1 text-xs font-medium rounded-full bg-slate-500/10 text-slate-500">Draft</span>;
  if (status === "under_review") return <span className="px-2 py-1 text-xs font-medium rounded-full bg-amber-500/10 text-amber-500">Under Review</span>;
  if (status === "published") return <span className="px-2 py-1 text-xs font-medium rounded-full bg-emerald-500/10 text-emerald-600">Published</span>;
  if (status === "rejected") return <span className="px-2 py-1 text-xs font-medium rounded-full bg-red-500/10 text-red-500">Rejected</span>;
  return <span className="px-2 py-1 text-xs font-medium rounded-full bg-slate-500/10 text-slate-500">{status || "Unknown"}</span>;
}

export default function ListingDetailsPage() {
  const params = useParams();
  const listingId = typeof params?.id === "string" ? decodeURIComponent(params.id) : "";

  const [listing, setListing] = useState<Record<string, unknown> | null>(null);
  const [feedback, setFeedback] = useState<Record<string, unknown> | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [isUpdating, setIsUpdating] = useState(false);
  const [isSubmittingReview, setIsSubmittingReview] = useState(false);
  
  // Edit Form State
  const [editData, setEditData] = useState<SellerListingUpdateRequest>({});
  const [priceInput, setPriceInput] = useState("0.00");

  // Version Upload State
  const [isUploadingVersion, setIsUploadingVersion] = useState(false);
  const [versionData, setVersionData] = useState<SellerVersionCreateRequest>({
    version: "",
    changelog: "",
    package_hash: "",
    download_url: "",
    compatibility: {},
    file_size_bytes: 0,
  });

  const loadListing = async (signal?: AbortSignal) => {
    try {
      const payload = await listSellerListings(null, signal);
      const items = Array.isArray((payload as Record<string, unknown>)?.items) ? (payload as Record<string, unknown>).items as Record<string, unknown>[] : [];
      const found = items.find((p: Record<string, unknown>) => p.id === listingId);
      if (found) {
        setListing(found);
        setEditData({
          name: String(found.name),
          description: String(found.description),
          icon: found.icon ? String(found.icon) : "",
        });
        setPriceInput(typeof found.price_cents === "number" && found.price_cents > 0 ? (found.price_cents / 100).toFixed(2) : "0.00");
  
        if (found.status === "rejected" || found.status === "under_review") {
          const fb = await getModerationFeedback(typeof found.id === "string" ? found.id : "", signal).catch(() => null);
          setFeedback(fb as Record<string, unknown> | null);
        }
      } else {
        setError("Listing not found.");
      }
    } catch (err: unknown) {
      if (err instanceof Error && err.name !== "AbortError") {
        const msg = getErrorMessage(err, "Failed to load listing");
        setError(msg);
        toast.error(msg);
      } else if (!(err instanceof Error)) {
        const msg = getErrorMessage(err, "Failed to load listing");
        setError(msg);
        toast.error(msg);
      }
    }
  };

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;

    async function init() {
      setIsLoading(true);
      if (listingId) {
        await loadListing(controller.signal);
      }
      if (mounted) setIsLoading(false);
    }

    void init();

    return () => {
      mounted = false;
      controller.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [listingId]);

  const handleUpdateDetails = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsUpdating(true);
    try {
      const parsedPrice = parseFloat(priceInput);
      const updatePayload: SellerListingUpdateRequest = {
        ...editData,
        price_cents: !isNaN(parsedPrice) ? Math.floor(parsedPrice * 100) : 0,
      };
      await updateSellerListing(listingId, updatePayload);
      toast.success("Listing details updated");
      await loadListing();
    } catch (err) {
      toast.error(getErrorMessage(err, "Failed to update listing"));
    } finally {
      setIsUpdating(false);
    }
  };

  const handleVersionSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!versionData.version || !versionData.download_url) {
      toast.error("Version and Download URL are required.");
      return;
    }
    setIsUploadingVersion(true);
    try {
      await createSellerListingVersion(listingId, versionData);
      toast.success(`Version ${versionData.version} uploaded successfully`);
      setVersionData({
        version: "",
        changelog: "",
        package_hash: "",
        download_url: "",
        compatibility: {},
        file_size_bytes: 0,
      });
      await loadListing();
    } catch (err) {
      toast.error(getErrorMessage(err, "Failed to upload version"));
    } finally {
      setIsUploadingVersion(false);
    }
  };

  const handleSubmitForReview = async () => {
    setIsSubmittingReview(true);
    try {
      await submitSellerListing(listingId);
      toast.success("Listing submitted for review!");
      await loadListing();
    } catch (err) {
      toast.error(getErrorMessage(err, "Submission failed"));
    } finally {
      setIsSubmittingReview(false);
    }
  };

  if (isLoading) {
    return (
      <div className="p-8 max-w-5xl mx-auto">
        <div className="route-skeleton route-skeleton--title mb-8" />
        <div className="route-skeleton-grid">
          <div className="route-skeleton route-skeleton--card" />
        </div>
      </div>
    );
  }

  if (error || !listing) {
    return (
      <div className="p-8 max-w-5xl mx-auto">
        <Link href="/seller/listings" className="text-[var(--color-primary)] hover:underline mb-4 block">&larr; Back to Listings</Link>
        <div className="p-4 bg-red-500/10 text-red-500 rounded-md">{error || "Listing not found."}</div>
      </div>
    );
  }

  const isEditable = listing.status !== "under_review";
  const canSubmit = listing.status === "draft" || listing.status === "rejected";

  return (
    <div className="p-8 max-w-5xl mx-auto space-y-8">
      <header>
        <Link href="/seller/listings" className="text-sm text-[var(--color-primary)] hover:underline mb-4 inline-block">&larr; Back to Listings</Link>
        <div className="flex flex-col md:flex-row md:items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-3 mb-2">
              <h1 className="text-3xl font-display font-medium text-[var(--color-primary)]">{String(listing.name)}</h1>
              <StatusBadge status={typeof listing.status === "string" ? listing.status : undefined} />
            </div>
            <p className="text-[var(--color-foreground-muted)] text-sm">
              ID: <code className="bg-[var(--color-surface-hover)] px-1 py-0.5 rounded">{String(listing.id)}</code>
            </p>
          </div>
          {canSubmit && (
            <button
              onClick={handleSubmitForReview}
              disabled={isSubmittingReview}
              className="route-btn route-btn--primary"
            >
              {isSubmittingReview ? "Submitting..." : "Submit for Moderation"}
            </button>
          )}
        </div>
      </header>

      {typeof listing.status === "string" && listing.status === "rejected" && feedback !== null && (
        <section className="bg-red-500/10 border border-red-500/20 p-4 rounded-md text-red-400">
          <h3 className="font-medium mb-1">Moderation Feedback</h3>
          <p className="text-sm mb-2">{feedback.reason ? String(feedback.reason) : "Reviewer found issues regarding policy compliance."}</p>
          {feedback.notes ? <p className="text-sm text-red-500/80 italic">{String(feedback.notes)}</p> : null}
          <p className="text-xs mt-2 text-red-500/60">Resolve these issues and submit a new version to apply for approval.</p>
        </section>
      )}

      {listing.status === "under_review" && (
        <section className="bg-amber-500/10 border border-amber-500/20 p-4 rounded-md text-amber-500">
          <h3 className="font-medium mb-1">Listing is Under Review</h3>
          <p className="text-sm text-amber-500/80">
            A Forge admin is currently reviewing your submission. You cannot edit details or upload versions until a decision is made.
          </p>
        </section>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        <div className="lg:col-span-2 space-y-8">
          <section className="route-card">
             <h2 className="route-card-title mb-4">Listing Details</h2>
             <form onSubmit={handleUpdateDetails} className="space-y-4">
               <label className="route-field">
                 <span className="route-label">Display Name</span>
                 <input
                   className="route-input"
                   value={editData.name || ""}
                   onChange={(e) => setEditData({ ...editData, name: e.target.value })}
                   disabled={!isEditable}
                   required
                 />
               </label>
               <label className="route-field">
                 <span className="route-label">Description (Markdown Supported)</span>
                 <textarea
                   className="route-input font-mono text-sm"
                   rows={8}
                   value={editData.description || ""}
                   onChange={(e) => setEditData({ ...editData, description: e.target.value })}
                   disabled={!isEditable}
                   required
                 />
               </label>
               <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                 <label className="route-field">
                   <span className="route-label">Price (USD)</span>
                   <input
                     className="route-input"
                     type="number"
                     step="0.01"
                     min="0"
                     value={priceInput}
                     onChange={(e) => setPriceInput(e.target.value)}
                     disabled={!isEditable}
                   />
                 </label>
                 <label className="route-field">
                   <span className="route-label">Icon (Emoji or URL)</span>
                   <input
                     className="route-input"
                     value={editData.icon || ""}
                     onChange={(e) => setEditData({ ...editData, icon: e.target.value })}
                     disabled={!isEditable}
                   />
                 </label>
               </div>
               {isEditable && (
                 <div className="pt-2">
                   <button type="submit" disabled={isUpdating} className="route-btn route-btn--secondary">
                     {isUpdating ? "Saving..." : "Save Details"}
                   </button>
                 </div>
               )}
             </form>
          </section>

          <section className="route-card">
            <h2 className="route-card-title mb-4">Upload New Version</h2>
            {isEditable ? (
              <form onSubmit={handleVersionSubmit} className="space-y-4">
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <label className="route-field">
                    <span className="route-label">Version Number</span>
                    <input
                      className="route-input"
                      value={versionData.version}
                      onChange={(e) => setVersionData({ ...versionData, version: e.target.value })}
                      placeholder="1.0.0"
                      pattern="^v?\d+\.\d+\.\d+(?:[-+][a-zA-Z0-9.\-]+)?$"
                      required
                    />
                  </label>
                  <label className="route-field">
                    <span className="route-label">Download URL</span>
                    <input
                      className="route-input"
                      value={versionData.download_url}
                      onChange={(e) => setVersionData({ ...versionData, download_url: e.target.value })}
                      type="url"
                      placeholder="https://..."
                      required
                    />
                  </label>
                </div>
                <label className="route-field">
                  <span className="route-label">Changelog</span>
                  <textarea
                    className="route-input text-sm"
                    rows={3}
                    value={versionData.changelog}
                    onChange={(e) => setVersionData({ ...versionData, changelog: e.target.value })}
                    placeholder="Briefly describe what changed in this version."
                  />
                </label>
                <div className="flex justify-end pt-2">
                  <button type="submit" disabled={isUploadingVersion} className="route-btn route-btn--secondary">
                    {isUploadingVersion ? "Uploading..." : "Publish Version"}
                  </button>
                </div>
              </form>
            ) : (
              <p className="text-sm text-[var(--color-foreground-muted)]">Versioning disabled while the listing is under review.</p>
            )}
          </section>
        </div>

        {/* Sidebar Info */}
        <div className="space-y-8">
          <section className="route-card">
             <h3 className="text-sm font-medium mb-3 text-[var(--color-foreground-muted)] uppercase tracking-wider">Marketplace Visibility</h3>
             <ul className="space-y-3 text-sm">
               <li className="flex justify-between items-center">
                 <span>Current Source</span>
                 <span className="font-medium text-[var(--color-foreground)]">{listing.status === "published" ? "Public Store" : "Private Draft"}</span>
               </li>
               <li className="flex justify-between items-center">
                 <span>Sales</span>
                 <span className="font-medium text-[var(--color-foreground)]">0</span>
               </li>
               <li className="flex justify-between items-center">
                 <span>Active Version</span>
                 <span className="font-medium text-[var(--color-foreground)]">{listing.version ? String(listing.version) : "None"}</span>
               </li>
             </ul>
          </section>
        </div>
      </div>
    </div>
  );
}
