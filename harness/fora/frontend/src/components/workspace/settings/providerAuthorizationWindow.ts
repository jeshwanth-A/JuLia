"use client";

export function preopenProviderAuthorizationWindow(): Window | null {
  if (typeof window === "undefined") {
    return null;
  }
  try {
    const authWindow = window.open("about:blank", "_blank");
    if (authWindow) {
      authWindow.opener = null;
      authWindow.document.title = "Opening provider sign-in";
    }
    return authWindow;
  } catch {
    return null;
  }
}

export function closeProviderAuthorizationWindow(authWindow: Window | null): void {
  if (!authWindow) {
    return;
  }
  try {
    if (!authWindow.closed) {
      authWindow.close();
    }
  } catch {
    // Ignore browser cleanup failures; the dialog still exposes fallback links.
  }
}

export function openProviderAuthorizationUrl(
  url: string,
  authWindow?: Window | null,
): boolean {
  const target = url.trim();
  if (!target || typeof window === "undefined") {
    return false;
  }

  if (authWindow) {
    try {
      if (!authWindow.closed) {
        authWindow.location.href = target;
        return true;
      }
    } catch {
      // Fall through to a normal popup attempt.
    }
  }

  try {
    return window.open(target, "_blank", "noopener,noreferrer") !== null;
  } catch {
    return false;
  }
}

export function openProviderAuthorizationInCurrentTab(url: string): void {
  const target = url.trim();
  if (!target || typeof window === "undefined") {
    return;
  }
  window.location.assign(target);
}
