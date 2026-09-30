"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";

import { useAuth } from "@/hooks/useAuth";
import {
  buildPendingEmailChallenge,
  hasAuthenticatedSession,
  storePendingEmailChallenge,
} from "@/lib/authChallenge";
import { disableDevBypassMode, getSettings, updateSettings } from "@/lib/api";
import { FORGE_GOOGLE_OAUTH_ENABLED } from "@/lib/forgeConfig";
import { toast } from "@/lib/toast";
import { getErrorMessage } from "@/lib/utils";

export type SettingsSectionId = "account" | "fora-plus" | "about";

interface UnifiedSettingsSurfaceProps {
  mode: "page" | "overlay";
  initialSection?: SettingsSectionId;
  onClose?: () => void;
  signOutNextPath: string;
}

interface SettingsSectionMeta {
  id: SettingsSectionId;
  label: string;
  note: string;
}

const SETTINGS_SECTION_STORAGE_KEY = "julia-unified-settings-section-v1";

function readStoredSection(): SettingsSectionId | null {
  if (typeof window === "undefined") {
    return null;
  }
  const value = window.localStorage.getItem(SETTINGS_SECTION_STORAGE_KEY);
  if (value === "account" || value === "fora-plus" || value === "about") {
    return value;
  }
  // Old section ids → Account
  if (
    value === "billing-usage" ||
    value === "security-sessions" ||
    value === "seller" ||
    value === "admin"
  ) {
    return "account";
  }
  return null;
}

function storeSection(section: SettingsSectionId): void {
  if (typeof window === "undefined") {
    return;
  }
  window.localStorage.setItem(SETTINGS_SECTION_STORAGE_KEY, section);
}

function buildSections(): SettingsSectionMeta[] {
  return [
    {
      id: "account",
      label: "Account",
      note: "Google sign-in and email one-time codes.",
    },
    {
      id: "fora-plus",
      label: "Fora Plus",
      note: "Paid shelf for tools, apps, and works.",
    },
    {
      id: "about",
      label: "About",
      note: "Fora identity and licensing.",
    },
  ];
}

function SectionIntro({ title, copy, actions }: { title: string; copy: string; actions?: ReactNode }) {
  return (
    <header className="flex flex-col gap-3 pb-1">
      <div className="flex flex-col gap-1">
        <h2 className="m-0 text-lg font-semibold leading-7 text-[var(--app-text)]">{title}</h2>
        <p className="route-copy" style={{ margin: 0 }}>
          {copy}
        </p>
      </div>
      {actions ? <div className="route-inline-actions">{actions}</div> : null}
    </header>
  );
}

export function UnifiedSettingsSurface({
  mode,
  initialSection,
  onClose,
  signOutNextPath,
}: UnifiedSettingsSurfaceProps) {
  const router = useRouter();
  const { isAuthenticated, isLoading, signIn, signInWithGoogle, signOut, user } = useAuth();
  const sections = useMemo(() => buildSections(), []);
  const [activeSection, setActiveSection] = useState<SettingsSectionId>(
    initialSection ?? (mode === "overlay" ? readStoredSection() : null) ?? "account",
  );

  useEffect(() => {
    if (initialSection && sections.some((section) => section.id === initialSection)) {
      setActiveSection(initialSection);
      return;
    }
    if (!sections.some((section) => section.id === activeSection)) {
      setActiveSection(sections[0]?.id ?? "account");
    }
  }, [activeSection, initialSection, sections]);

  useEffect(() => {
    storeSection(activeSection);
    if (typeof window === "undefined" || mode !== "page") {
      return;
    }
    const url = new URL(window.location.href);
    if (activeSection === "account") {
      url.searchParams.delete("section");
    } else {
      url.searchParams.set("section", activeSection);
    }
    window.history.replaceState({}, "", `${url.pathname}${url.search}${url.hash}`);
  }, [activeSection, mode]);

  const activeMeta = sections.find((section) => section.id === activeSection) ?? sections[0];

  const handleSignOut = useCallback(async () => {
    try {
      disableDevBypassMode();
      await signOut();
      toast.success("Signed out.");
      if (mode === "overlay") {
        onClose?.();
      }
      router.replace(signOutNextPath.startsWith("/") ? signOutNextPath : "/settings");
    } catch (cause) {
      toast.error(getErrorMessage(cause, "Unable to sign out."));
    }
  }, [mode, onClose, router, signOut, signOutNextPath]);

  return (
    <div className={`settings-layout${mode === "overlay" ? " settings-layout--overlay" : ""}`}>
      <aside className="settings-sidebar">
        <section className="settings-sidebar__card app-border app-bg">
          <span className="route-label">Settings</span>
          <p className="settings-sidebar__copy">Account, Fora Plus, and About.</p>
          {onClose ? (
            <button
              className="route-btn route-btn--secondary route-btn--small focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]"
              onClick={onClose}
              title="Close settings"
              type="button"
            >
              Close
            </button>
          ) : null}
        </section>

        <section className="settings-sidebar__card app-border app-bg">
          <nav aria-label="Settings sections" className="settings-section-rail">
            {sections.map((section) => {
              const active = section.id === activeSection;
              return (
                <button
                  key={section.id}
                  aria-current={active ? "page" : undefined}
                  className={`settings-section-rail__item focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]${active ? " settings-section-rail__item--active" : ""}`}
                  onClick={() => setActiveSection(section.id)}
                  type="button"
                >
                  <span className="settings-section-rail__label">{section.label}</span>
                  <span className="settings-section-rail__note">{section.note}</span>
                </button>
              );
            })}
          </nav>
        </section>
      </aside>

      <div className="settings-main route-stack">
        {isLoading ? (
          <section aria-live="polite" className="route-card" role="status">
            <p className="route-empty" style={{ margin: 0 }}>
              Loading…
            </p>
          </section>
        ) : null}

        {activeSection === "account" ? (
          <AccountSection
            isAuthenticated={isAuthenticated}
            isLoading={isLoading}
            onSignOut={() => void handleSignOut()}
            signIn={signIn}
            signInWithGoogle={signInWithGoogle}
            userEmail={user?.email ?? null}
          />
        ) : null}
        {activeSection === "fora-plus" ? <ForaPlusSection /> : null}
        {activeSection === "about" ? <AboutSection /> : null}

        {activeMeta ? (
          <p className="route-empty" style={{ margin: 0 }}>
            {activeMeta.label}
          </p>
        ) : null}
      </div>
    </div>
  );
}

function AccountSection({
  isAuthenticated,
  isLoading,
  onSignOut,
  signIn,
  signInWithGoogle,
  userEmail,
}: {
  isAuthenticated: boolean;
  isLoading: boolean;
  onSignOut: () => void;
  signIn: (email: string, password: string) => Promise<import("@/lib/api").AuthResponse>;
  signInWithGoogle: (nextPath?: string) => Promise<void>;
  userEmail: string | null;
}) {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busyAction, setBusyAction] = useState<"google" | "email" | null>(null);
  const [otpReady, setOtpReady] = useState(false);

  // Email sign-in always requires OTP. Keep the setting forced on.
  useEffect(() => {
    if (!isAuthenticated) {
      return;
    }
    let cancelled = false;
    void (async () => {
      try {
        const current = await getSettings();
        const security =
          current && typeof current === "object" && current.security && typeof current.security === "object"
            ? (current.security as Record<string, unknown>)
            : {};
        if (security.email_otp_on_login === true && security.signup_email_otp_required === true) {
          if (!cancelled) setOtpReady(true);
          return;
        }
        await updateSettings({
          security: {
            email_otp_on_login: true,
            signup_email_otp_required: true,
          },
        });
        if (!cancelled) setOtpReady(true);
      } catch {
        if (!cancelled) setOtpReady(true);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [isAuthenticated]);

  const handleGoogle = async () => {
    setBusyAction("google");
    setError(null);
    try {
      await signInWithGoogle("/settings?section=account");
    } catch (cause) {
      setError(getErrorMessage(cause, "Unable to sign in with Google."));
    } finally {
      if (typeof document !== "undefined" && document.visibilityState !== "hidden") {
        setBusyAction(null);
      }
    }
  };

  const handleEmailOtp = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setBusyAction("email");
    setError(null);
    try {
      // Ensure OTP is required before password login starts the challenge.
      try {
        await updateSettings({
          security: {
            email_otp_on_login: true,
            signup_email_otp_required: true,
          },
        });
      } catch {
        // Guest users may not have settings; backend may still require OTP.
      }
      const response = await signIn(email.trim(), password);
      const pendingChallenge = buildPendingEmailChallenge(response, {
        nextPath: "/settings?section=account",
      });
      if (pendingChallenge) {
        storePendingEmailChallenge(pendingChallenge);
        router.replace(
          `/auth/verify-email-code?mode=login&next=${encodeURIComponent("/settings?section=account")}`,
        );
        return;
      }
      if (!hasAuthenticatedSession(response)) {
        throw new Error("Email verification did not start. Check email and password.");
      }
      toast.success("Signed in.");
      setPassword("");
    } catch (cause) {
      setError(getErrorMessage(cause, "Unable to sign in."));
    } finally {
      setBusyAction(null);
    }
  };

  if (isLoading) {
    return (
      <SectionIntro title="Account" copy="Checking sign-in state…" />
    );
  }

  if (isAuthenticated) {
    return (
      <div className="route-stack">
        <SectionIntro
          title="Account"
          copy="Signed in. Email one-time codes stay on for password logins."
        />
        <section className="route-card route-stack" style={{ gap: 12 }}>
          <div className="route-stack" style={{ gap: 4 }}>
            <span className="route-label">Signed in as</span>
            <div className="route-card-title" style={{ marginBottom: 0, fontSize: "1.1rem" }}>
              {userEmail || "Signed in"}
            </div>
          </div>
          <p className="route-copy" style={{ margin: 0 }}>
            Google sign-in and email OTP are the only account paths. Profile, seller, billing, and admin controls are gone.
          </p>
          <div className="route-inline-actions">
            <span className="route-chip">{otpReady ? "Email OTP on" : "Email OTP"}</span>
            <button className="route-btn route-btn--secondary focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)]" onClick={onSignOut} type="button">
              Sign out
            </button>
          </div>
        </section>
      </div>
    );
  }

  return (
    <div className="route-stack">
      <SectionIntro
        title="Account"
        copy="Sign in with Google, or email + one-time code. Nothing else."
      />

      {error ? (
        <p className="route-error" role="alert">
          {error}
        </p>
      ) : null}

      {FORGE_GOOGLE_OAUTH_ENABLED ? (
        <section className="route-card route-stack" style={{ gap: 12 }}>
          <h3 className="route-card-title" style={{ marginBottom: 0 }}>
            Google
          </h3>
          <p className="route-copy" style={{ margin: 0 }}>
            Continue with your Gmail account.
          </p>
          <button
            className="route-btn route-btn--primary focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:cursor-not-allowed disabled:opacity-50"
            disabled={Boolean(busyAction)}
            onClick={() => void handleGoogle()}
            type="button"
          >
            {busyAction === "google" ? "Signing in…" : "Continue with Google"}
          </button>
        </section>
      ) : null}

      <section className="route-card route-stack" style={{ gap: 12 }}>
        <h3 className="route-card-title" style={{ marginBottom: 0 }}>
          Email + OTP
        </h3>
        <p className="route-copy" style={{ margin: 0 }}>
          Enter email and password. You will get a one-time code next.
        </p>
        <form className="route-stack" onSubmit={(event) => void handleEmailOtp(event)} style={{ gap: 10 }}>
          <label className="route-stack" style={{ gap: 4 }}>
            <span className="route-label">Email</span>
            <input
              autoComplete="email"
              className="route-input"
              onChange={(event) => setEmail(event.target.value)}
              required
              type="email"
              value={email}
            />
          </label>
          <label className="route-stack" style={{ gap: 4 }}>
            <span className="route-label">Password</span>
            <input
              autoComplete="current-password"
              className="route-input"
              minLength={8}
              onChange={(event) => setPassword(event.target.value)}
              required
              type="password"
              value={password}
            />
          </label>
          <button
            className="route-btn route-btn--secondary focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--primary)] disabled:cursor-not-allowed disabled:opacity-50"
            disabled={Boolean(busyAction)}
            type="submit"
          >
            {busyAction === "email" ? "Sending code…" : "Continue with email OTP"}
          </button>
        </form>
        <p className="route-empty" style={{ margin: 0 }}>
          No account yet?{" "}
          <Link className="route-text-link" href="/signup">
            Create one
          </Link>
        </p>
      </section>
    </div>
  );
}

function ForaPlusSection() {
  return (
    <div className="route-stack">
      <SectionIntro
        title="Fora Plus"
        copy="Free core stays free. Plus unlocks tools, apps, and works inside Fora."
      />
      <section className="route-card route-stack" style={{ gap: 10 }}>
        <div className="route-inline-actions">
          <span className="route-chip">Plan: Free</span>
          <span className="route-chip">Plus: soon</span>
        </div>
        <p className="route-copy" style={{ margin: 0 }}>
          Starting door is about <strong>$5/mo</strong> when Plus ships. Raise later with real power — not a multi-seller store.
        </p>
        <ul className="route-copy" style={{ margin: 0, paddingLeft: 18 }}>
          <li>Free — local Fora core and Forge chat</li>
          <li>Plus — in-app tools / apps / works shelf</li>
          <li>Store multi-seller — later, not here</li>
        </ul>
        <p className="route-empty" style={{ margin: 0 }}>
          Checkout is not live yet. This tab is the only paid shelf entry for now.
        </p>
      </section>
    </div>
  );
}

function AboutSection() {
  return (
    <div className="route-stack">
      <SectionIntro
        title="About Fora"
        copy="Fora is the app. Forge is the agent and engine inside Fora. Forgefora is the house brand."
      />
      <section className="route-card route-stack">
        <h3 className="route-card-title">Naming</h3>
        <p className="route-copy" style={{ margin: 0 }}>
          <strong>Fora</strong> — the user app. <strong>Forge</strong> — agent/engine (“Who are you?” → “I’m Forge”).
          <strong> Forgefora</strong> — company / forgefora.com.
        </p>
      </section>
      <section className="route-card route-stack">
        <h3 className="route-card-title">Licensing</h3>
        <p className="route-copy" style={{ margin: 0 }}>
          Fora includes an embedded engine surface under <code>dev/engine</code> derived from OpenCode, an MIT-licensed open-source project.
        </p>
        <p className="route-copy" style={{ margin: 0 }}>
          See the root LICENSE file for repository license text and <code>dev/engine/LICENSE</code> for embedded engine attribution.
        </p>
      </section>
    </div>
  );
}
