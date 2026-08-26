"use client";

import { useSearchParams } from "next/navigation";

import { RequireForgeName } from "@/components/account/RequireForgeName";
import { AppHeader } from "@/components/layout/AppHeader";
import {
  UnifiedSettingsSurface,
  type SettingsSectionId,
} from "@/components/settings/UnifiedSettingsSurface";
import { useGlobalShortcuts } from "@/hooks/useGlobalShortcuts";
import { useKeyboardScroll } from "@/hooks/useKeyboardScroll";

function resolveSection(value: string | null): SettingsSectionId | undefined {
  if (value === "account" || value === "fora-plus" || value === "about") {
    return value;
  }
  // Retired sections land on Account
  if (
    value === "billing-usage" ||
    value === "security-sessions" ||
    value === "seller" ||
    value === "admin"
  ) {
    return "account";
  }
  return undefined;
}

export default function SettingsPage() {
  useGlobalShortcuts();
  useKeyboardScroll();

  const searchParams = useSearchParams();
  const initialSection = resolveSection(searchParams.get("section"));

  return (
    <RequireForgeName>
      <main className="route-shell app-bg">
        <AppHeader
          title="Settings"
          subtitle="Account, Fora Plus, and About."
          backLink={{ href: "/workspace", label: "Back" }}
        />

        <section className="route-content route-content--scrollable" data-keyboard-scroll="true" tabIndex={0}>
          <UnifiedSettingsSurface
            initialSection={initialSection}
            mode="page"
            signOutNextPath="/settings"
          />
        </section>
      </main>
    </RequireForgeName>
  );
}
