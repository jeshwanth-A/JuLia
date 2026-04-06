const AUTH_ROUTE_PATHS = new Set([
  "/login",
  "/signup",
  "/forgot-password",
  "/reset-password",
  "/auth/callback",
  "/auth/verify-email-code",
]);

const PUBLIC_ROUTE_PATHS = new Set(["/", "/welcome"]);

function normalizePathname(pathname: string | null | undefined): string {
  const raw = String(pathname ?? "").trim();
  if (!raw) {
    return "/";
  }

  const hashIndex = raw.indexOf("#");
  const withoutHash = hashIndex >= 0 ? raw.slice(0, hashIndex) : raw;
  const queryIndex = withoutHash.indexOf("?");
  const withoutQuery = queryIndex >= 0 ? withoutHash.slice(0, queryIndex) : withoutHash;
  const withLeadingSlash = withoutQuery.startsWith("/") ? withoutQuery : `/${withoutQuery}`;
  if (withLeadingSlash === "/") {
    return withLeadingSlash;
  }
  return withLeadingSlash.replace(/\/+$/, "");
}

export function isPublicOrAuthPathname(pathname: string | null | undefined): boolean {
  const normalized = normalizePathname(pathname);
  return AUTH_ROUTE_PATHS.has(normalized) || PUBLIC_ROUTE_PATHS.has(normalized);
}
