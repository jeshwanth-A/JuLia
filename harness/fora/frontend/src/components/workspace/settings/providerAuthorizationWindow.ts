"use client";

function safeAuthUrl(raw: string): string | null {
  let parsed: URL;
  try {
    parsed = new URL(raw);
  } catch {
    return null;
  }
  return parsed.protocol === "https:" || parsed.protocol === "http:" ? parsed.href : null;
}

export function preopenProviderAuthorizationWindow(): Window | null {
  if (typeof window === "undefined") {
    return null;
  }
  let authWindow: Window | null = null;
  try {
    authWindow = window.open("about:blank", "_blank");
    if (authWindow) {
      authWindow.opener = null;
      authWindow.document.title = "Opening provider sign-in";
    }
    return authWindow;
  } catch {
    try {
      authWindow?.close();
    } catch {
      // Ignore cleanup failures; the dialog still exposes fallback links.
    }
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
  const target = safeAuthUrl(url.trim());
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
      try {
        authWindow.close();
      } catch {
        // Ignore cleanup failures before the fallback popup attempt.
      }
    }
  }

  try {
    const popup = window.open(target, "_blank");
    if (!popup) {
      return false;
    }
    try {
      popup.opener = null;
    } catch {
      // Opener cleanup is best-effort; the popup is already open.
    }
    return true;
  } catch {
    return false;
  }
}

export function openProviderAuthorizationInCurrentTab(url: string): void {
  const target = safeAuthUrl(url.trim());
  if (!target || typeof window === "undefined") {
    return;
  }
  window.location.assign(target);
}
