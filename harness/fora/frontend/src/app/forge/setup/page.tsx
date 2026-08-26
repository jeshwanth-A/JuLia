"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState, type FormEvent } from "react";

import { setAccountForgeName } from "@/lib/api";
import { toast } from "@/lib/toast";
import { getErrorMessage } from "@/lib/utils";
import { useAuth } from "@/hooks/useAuth";
import { useForgeAccountProfile } from "@/hooks/useForgeAccountProfile";

function resolveNextPath(raw: string | null): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//")) {
    return "/workspace";
  }
  return raw;
}

export default function ForgeSetupPage() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const nextPath = useMemo(
    () => resolveNextPath(searchParams.get("next")),
    [searchParams],
  );
  const { user } = useAuth();
  const { profile, loading } = useForgeAccountProfile();
  const [forgeName, setForgeName] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const displayUsername = profile?.username || user?.username || "Loading";
  const displayUserNumber = profile?.member_number ?? user?.member_number;

  useEffect(() => {
    if (!loading && profile?.forge_name) {
      router.replace(nextPath);
    }
  }, [loading, nextPath, profile?.forge_name, router]);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmed = forgeName.trim();
    if (!trimmed) {
      setError("Forge name is required.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      await setAccountForgeName(trimmed);
      toast.success("Forge name locked.");
      router.replace(nextPath);
    } catch (cause) {
      setError(getErrorMessage(cause, "Unable to lock your Forge name."));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="route-shell app-bg">
      <section className="route-content route-content--scrollable">
        <section className="route-card route-stack" style={{ maxWidth: 720, margin: "0 auto" }}>
          <span className="route-label">Forge Setup</span>
          <h1 className="route-title">Claim your Forge name</h1>
          <p className="route-subtitle">
            This is the permanent name shown across Forge as <strong>Forge for your-name</strong>.
            It must be globally unique and cannot be changed later.
          </p>

          {error ? <p className="route-error">{error}</p> : null}

          <div className="route-inline" style={{ gap: 10, flexWrap: "wrap" }}>
            <span className="route-chip">Username: {displayUsername}</span>
            <span className="route-chip">User {displayUserNumber ?? "?"}</span>
          </div>

          <form className="auth-stack" onSubmit={handleSubmit}>
            <div className="auth-floating-field">
              <input
                autoComplete="off"
                className="route-input auth-input"
                disabled={submitting}
                id="forge-setup-name"
                maxLength={48}
                minLength={1}
                onChange={(event) => setForgeName(event.target.value)}
                placeholder=" "
                required
                type="text"
                value={forgeName}
              />
              <label htmlFor="forge-setup-name">Forge Name</label>
            </div>
            <p className="route-empty">
              Allowed: letters, numbers, spaces, hyphens, and underscores. You can use 1 to 48 characters.
            </p>
            <button
              className="route-btn route-btn--primary auth-submit-btn"
              disabled={submitting}
              type="submit"
            >
              {submitting ? "Locking Forge name..." : "Lock Forge name"}
            </button>
          </form>
        </section>
      </section>
    </main>
  );
}
