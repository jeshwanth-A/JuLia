import { cookies, headers } from "next/headers";
import { redirect } from "next/navigation";

import { isDesktopMode } from "@/lib/desktopMode";

function isTruthyFlag(value: string | undefined): boolean {
  const token = String(value ?? "").trim().toLowerCase();
  return token === "1" || token === "true" || token === "yes" || token === "on";
}

function normalizeDevBypassPersona(value: string | undefined): "developer" | "buyer" | null {
  const token = String(value ?? "").trim().toLowerCase();
  if (!token) {
    return null;
  }
  if (token === "buyer" || token === "user" || token === "customer") {
    return "buyer";
  }
  if (token === "developer" || token === "dev" || token === "admin" || token === "seller" || isTruthyFlag(token)) {
    return "developer";
  }
  return null;
}

function extractHostname(host: string | undefined): string {
  return String(host ?? "")
    .trim()
    .toLowerCase()
    .split(":", 1)[0];
}

function isDevModeEnabled(host: string | undefined): boolean {
  const explicit = String(process.env.NEXT_PUBLIC_JULIA_DEV_MODE ?? "").trim().toLowerCase();
  if (explicit === "0" || explicit === "false" || explicit === "no" || explicit === "off") {
    return false;
  }
  if (explicit === "1" || explicit === "true" || explicit === "yes" || explicit === "on") {
    return true;
  }
  const hostname = extractHostname(host);
  return hostname === "localhost" || hostname === "127.0.0.1";
}

// Start onboarding now routes through auth redirects.
export default async function RootPage() {
  // Desktop mode: go straight to workspace, no auth.
  if (isDesktopMode()) {
    redirect("/workspace");
  }

  const cookieStore = await cookies();
  const headerStore = await headers();
  const token = cookieStore.get("julia_access_token");
  const devBypass = cookieStore.get("julia_dev_bypass");
  const host = headerStore.get("host") ?? undefined;
  if (token || (isDevModeEnabled(host) && normalizeDevBypassPersona(devBypass?.value) !== null)) {
    redirect("/workspace");
  }
  redirect("/login");
}
