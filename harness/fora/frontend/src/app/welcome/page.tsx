import type { Metadata } from "next";
import Link from "next/link";

import { DiagnosticsPanel } from "@/components/onboarding/DiagnosticsPanel";

export const metadata: Metadata = {
  title: "Welcome | Forge",
  description: "Onboarding, diagnostics, and readiness checks for Forge workspace.",
};

export default function WelcomePage() {
  return (
    <main className="welcome-shell">
      <section className="welcome-panel">
        <header className="welcome-header">
          <h1 className="welcome-title">Welcome to Forge</h1>
          <p className="welcome-subtitle">
            Complete diagnostics, then continue to your authenticated workspace. You can revisit this page anytime.
          </p>
        </header>
        <DiagnosticsPanel />
        <div className="welcome-actions">
          <Link className="route-btn route-btn--primary" href="/workspace">
            Continue to workspace
          </Link>
          <Link className="route-btn route-btn--secondary" href="/login">
            Login
          </Link>
          <Link className="route-btn route-btn--secondary" href="/">
            Back to landing
          </Link>
        </div>
      </section>
    </main>
  );
}

