"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import { disableDevBypassMode, type AuthUser } from "@/lib/api";
import { toast } from "@/lib/toast";
import { useAuth } from "@/hooks/useAuth";
import { getErrorMessage } from "@/lib/utils";

import { useWorkspaceState } from "./WorkspaceStateContext";
import {
  AccountPreferencesSection,
  AdminBackofficeSection,
  BecomeSellerSection,
  SellerConsoleSection,
  SellerSettingsSection,
} from "./SettingsOverlaySections";

type OverlaySectionId = "account" | "admin-backoffice" | "seller-console" | "seller-settings" | "become-seller";

interface OverlaySection {
  id: OverlaySectionId;
  label: string;
  note: string;
}

const OVERLAY_SECTION_STORAGE_KEY = "julia-settings-overlay-section-v1";
const MOBILE_BREAKPOINT = 960;

const ACCOUNT_SECTION: OverlaySection = {
  id: "account",
  label: "Account",
  note: "Profile, billing, sessions, and marketplace access.",
};

function readStoredSection(): OverlaySectionId {
  if (typeof window === "undefined") {
    return "account";
  }
  const value = window.localStorage.getItem(OVERLAY_SECTION_STORAGE_KEY);
  if (
    value === "account" ||
    value === "admin-backoffice" ||
    value === "seller-console" ||
    value === "seller-settings" ||
    value === "become-seller"
  ) {
    return value;
  }
  return "account";
}

function storeSection(section: OverlaySectionId) {
  if (typeof window === "undefined") {
    return;
  }
  window.localStorage.setItem(OVERLAY_SECTION_STORAGE_KEY, section);
}

function buildSections(user: AuthUser | null): OverlaySection[] {
  const sections: OverlaySection[] = [ACCOUNT_SECTION];
  if (user?.is_admin) {
    sections.push({
      id: "admin-backoffice",
      label: "Admin Backoffice",
      note: "Marketplace operations, moderation, finance, and support.",
    });
  }
  if (user?.is_seller) {
    sections.push(
      {
        id: "seller-console",
        label: "Seller Console",
        note: "Sales, listings, payouts, and seller activity.",
      },
      {
        id: "seller-settings",
        label: "Seller Settings",
        note: "Public seller profile, compliance, and onboarding readiness.",
      },
    );
  } else {
    sections.push({
      id: "become-seller",
      label: "Become Seller",
      note: "Start onboarding, payouts, and tax setup before selling.",
    });
  }
  return sections;
}

function SectionNavButton({
  active,
  section,
  onSelect,
}: {
  active: boolean;
  section: OverlaySection;
  onSelect: (sectionId: OverlaySectionId) => void;
}) {
  return (
    <button
      className="app-border"
      onClick={() => onSelect(section.id)}
      type="button"
      style={{
        width: "100%",
        textAlign: "left",
        padding: "0.95rem 1rem",
        borderRadius: 0,
        background: active
          ? "color-mix(in srgb, var(--app-accent) 12%, var(--app-surface-panel) 88%)"
          : "var(--app-surface-raised)",
        borderColor: active
          ? "color-mix(in srgb, var(--app-accent) 34%, var(--app-border) 66%)"
          : "var(--app-border)",
        display: "flex",
        flexDirection: "column",
        gap: 4,
      }}
    >
      <span style={{ fontWeight: 700, color: "var(--app-text)" }}>{section.label}</span>
      <span style={{ fontSize: "0.82rem", color: "var(--app-text-dim)" }}>{section.note}</span>
    </button>
  );
}

function renderSection(
  sectionId: OverlaySectionId,
  props: {
    user: AuthUser | null;
    isAuthenticated: boolean;
    currentProjectId?: string | null;
    onSignOut: () => void;
  },
) {
  switch (sectionId) {
    case "admin-backoffice":
      return <AdminBackofficeSection />;
    case "seller-console":
      return <SellerConsoleSection />;
    case "seller-settings":
      return <SellerSettingsSection />;
    case "become-seller":
      return <BecomeSellerSection isAuthenticated={props.isAuthenticated} />;
    case "account":
    default:
      return (
        <AccountPreferencesSection
          currentProjectId={props.currentProjectId}
          isAuthenticated={props.isAuthenticated}
          onSignOut={props.onSignOut}
          user={props.user}
        />
      );
  }
}

export function SettingsOverlay() {
  const {
    state: { currentProjectId, settingsOverlayOpen },
    setSettingsOverlayOpen,
  } = useWorkspaceState();

  const close = useCallback(() => setSettingsOverlayOpen(false), [setSettingsOverlayOpen]);

  useEffect(() => {
    if (!settingsOverlayOpen) {
      return;
    }
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        close();
      }
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [settingsOverlayOpen, close]);

  if (!settingsOverlayOpen) {
    return null;
  }

  return (
    <div className="overlay-backdrop" onClick={close} style={{ display: "flex", alignItems: "center", justifyContent: "center" }}>
      <SettingsOverlayPanel currentProjectId={currentProjectId} onClose={close} />
    </div>
  );
}

function SettingsOverlayPanel({ currentProjectId, onClose }: { currentProjectId?: string | null; onClose: () => void }) {
  const router = useRouter();
  const { user, isAuthenticated, loading: authLoading, signOut } = useAuth();

  const [activeSection, setActiveSection] = useState<OverlaySectionId>(() => readStoredSection());
  const [isCompactLayout, setIsCompactLayout] = useState(false);

  useEffect(() => {
    const media = window.matchMedia(`(max-width: ${MOBILE_BREAKPOINT}px)`);
    const apply = () => setIsCompactLayout(media.matches);
    apply();
    media.addEventListener("change", apply);
    return () => media.removeEventListener("change", apply);
  }, []);

  const sections = useMemo(() => buildSections(user), [user]);

  useEffect(() => {
    if (authLoading) {
      return;
    }
    if (!sections.some((section) => section.id === activeSection)) {
      const fallback = sections[0]?.id ?? "account";
      setActiveSection(fallback);
      storeSection(fallback);
    }
  }, [activeSection, authLoading, sections]);

  useEffect(() => {
    storeSection(activeSection);
  }, [activeSection]);

  const activeMeta = sections.find((section) => section.id === activeSection) ?? ACCOUNT_SECTION;

  const handleSelectSection = useCallback((sectionId: OverlaySectionId) => {
    setActiveSection(sectionId);
    storeSection(sectionId);
  }, []);

  const handleSignOut = useCallback(async () => {
    try {
      await signOut();
      disableDevBypassMode();
      toast.success("Signed out.");
      onClose();
      router.push("/login?next=/workspace");
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Unable to sign out."));
    }
  }, [onClose, router, signOut]);

  return (
    <aside
      aria-label="Settings"
      aria-modal="true"
      onClick={(event) => event.stopPropagation()}
      role="dialog"
      style={{
        width: "min(1180px, 96vw)",
        height: "min(880px, 92vh)",
        background: "var(--app-surface-overlay)",
        borderRadius: 0,
        display: "flex",
        flexDirection: "column",
        boxShadow: "var(--app-shadow-overlay)",
        border: "1px solid var(--app-border-strong, var(--app-border))",
        overflow: "hidden",
      }}
    >
      <div
        style={{
          display: "grid",
          gridTemplateColumns: isCompactLayout ? "minmax(0, 1fr)" : "290px minmax(0, 1fr)",
          flex: 1,
          minHeight: 0,
        }}
      >
        <aside
          style={{
            borderRight: isCompactLayout ? "none" : "1px solid var(--app-border-subtle)",
            borderBottom: isCompactLayout ? "1px solid var(--app-border-subtle)" : "none",
            padding: "1rem",
            overflowY: "auto",
          }}
        >
          <div className="route-stack" style={{ gap: 10 }}>
            {sections.map((section) => (
              <SectionNavButton
                active={activeMeta.id === section.id}
                key={section.id}
                onSelect={handleSelectSection}
                section={section}
              />
            ))}
          </div>
        </aside>

        <div style={{ overflowY: "auto", padding: "1rem 1.1rem 1.2rem" }}>
          {renderSection(activeMeta.id, {
            user,
            isAuthenticated,
            currentProjectId,
            onSignOut: handleSignOut,
          })}
        </div>
      </div>
    </aside>
  );
}
