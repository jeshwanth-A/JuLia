import type { NextRequest } from "next/server";
import { NextResponse } from "next/server";

import { isDesktopMode } from "./src/lib/desktopMode";
import { FORGE_RUNTIME_MODE_COOKIE_NAME, normalizeRuntimeMode } from "./src/lib/forgeRuntimeMode";

const AUTH_ROUTES = new Set([
  "/login",
  "/signup",
  "/forgot-password",
  "/reset-password",
  "/auth/callback",
  "/auth/verify-email-code",
]);
const PUBLIC_ROUTES = new Set(["/", "/welcome", "/fora"]);
const DEV_BYPASS_COOKIE_NAME = "julia_dev_bypass";
const TOKEN_VALIDATED_COOKIE_NAME = "julia_token_validated_at";
const TOKEN_VALIDATION_CACHE_SECONDS = 45;
const API_BASE_URL = (
  process.env.JULIA_INTERNAL_API_BASE_URL ??
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  process.env.NEXT_PUBLIC_API_URL ??
  "http://localhost:8000"
).replace(/\/$/, "");

type TokenValidationResult =
  | {
      status: "valid";
      user?: {
        roles: string[];
        is_admin: boolean;
        is_seller: boolean;
      };
    }
  | { status: "invalid" }
  | { status: "unavailable" };

function isTruthyFlag(value: string | null | undefined): boolean {
  const token = String(value ?? "").trim().toLowerCase();
  return token === "1" || token === "true" || token === "yes" || token === "on";
}

function normalizeDevBypassPersona(value: string | null | undefined): "developer" | "buyer" | null {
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

function isDevModeEnabled(request: NextRequest): boolean {
  const explicit = String(process.env.NEXT_PUBLIC_JULIA_DEV_MODE ?? "").trim().toLowerCase();
  if (explicit === "0" || explicit === "false" || explicit === "no" || explicit === "off") {
    return false;
  }
  if (explicit === "1" || explicit === "true" || explicit === "yes" || explicit === "on") {
    return true;
  }
  if (process.env.NODE_ENV === "production") {
    return false;
  }
  const host = String(request.nextUrl.hostname ?? "").trim().toLowerCase();
  return host === "localhost" || host === "127.0.0.1";
}

function isStaticPath(pathname: string): boolean {
  if (pathname === "/api" || pathname.startsWith("/api/")) {
    return true;
  }
  if (pathname === "/_next" || pathname.startsWith("/_next/")) {
    return true;
  }
  if (pathname === "/favicon.ico" || pathname === "/robots.txt" || pathname === "/sitemap.xml") {
    return true;
  }
  if (pathname === "/admin" || pathname.startsWith("/admin/") || pathname === "/seller" || pathname.startsWith("/seller/")) {
    return false;
  }
  return /\.(?:png|jpe?g|svg|webp|gif|ico|css|js|map|woff2?|txt|xml)$/i.test(pathname);
}

function buildLoginRedirect(request: NextRequest, pathname: string, search: string): NextResponse {
  const loginUrl = request.nextUrl.clone();
  loginUrl.pathname = "/login";
  const destination = `${pathname}${search}`.trim();
  if (destination && destination !== "/" && /^\/(?![\\/])/.test(destination)) {
    loginUrl.searchParams.set("next", destination);
  } else {
    loginUrl.searchParams.delete("next");
  }
  return NextResponse.redirect(loginUrl);
}

function isPublishRequest(request: NextRequest): boolean {
  if (isDesktopMode()) {
    if (process.env.NODE_ENV !== "production") {
      return true;
    }
    const hostname = String(request.nextUrl.hostname ?? "").trim().toLowerCase();
    if (hostname === "localhost" || hostname === "127.0.0.1" || hostname === "::1") {
      return true;
    }
  }
  return normalizeRuntimeMode(request.cookies.get(FORGE_RUNTIME_MODE_COOKIE_NAME)?.value) === "publish";
}

function setDevBypassCookie(response: NextResponse, persona: "developer" | "buyer" = "developer"): NextResponse {
  response.cookies.set(DEV_BYPASS_COOKIE_NAME, persona, {
    path: "/",
    maxAge: 60 * 60 * 24 * 30,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
  });
  return response;
}

function clearAuthCookies(response: NextResponse): NextResponse {
  response.cookies.set("julia_access_token", "", { path: "/", expires: new Date(0) });
  response.cookies.set("julia_refresh_token", "", { path: "/", expires: new Date(0) });
  response.cookies.set(TOKEN_VALIDATED_COOKIE_NAME, "", { path: "/", expires: new Date(0) });
  return response;
}

function clearValidationCache(response: NextResponse): NextResponse {
  response.cookies.set(TOKEN_VALIDATED_COOKIE_NAME, "", { path: "/", expires: new Date(0) });
  return response;
}

function buildUnavailableValidationResponse(
  request: NextRequest,
  pathname: string,
  search: string,
  isAuthRoute: boolean,
  isPublicRoute: boolean,
): NextResponse {
  const response = isAuthRoute || isPublicRoute
    ? NextResponse.next()
    : buildLoginRedirect(request, pathname, search);
  return clearValidationCache(response);
}

function buildValidationCookieValue(token: string, nowSeconds: number): string {
  return `${token.slice(0, 16)}:${nowSeconds}`;
}

function hasRecentTokenValidation(token: string, raw: string | undefined): boolean {
  const value = String(raw ?? "").trim();
  if (!value) {
    return false;
  }
  const [tokenPrefix, timestampRaw] = value.split(":", 2);
  if (tokenPrefix !== token.slice(0, 16)) {
    return false;
  }
  const timestamp = Number(timestampRaw);
  if (!Number.isFinite(timestamp) || timestamp <= 0) {
    return false;
  }
  const now = Math.floor(Date.now() / 1000);
  const age = now - timestamp;
  return age >= 0 && age <= TOKEN_VALIDATION_CACHE_SECONDS;
}

async function validateTokenServerSide(
  token: string,
  devBypassEnabled: boolean,
): Promise<TokenValidationResult> {
  try {
    const headers: Record<string, string> = {
      Authorization: `Bearer ${token}`,
    };
    if (devBypassEnabled) {
      headers["X-Julia-Dev-Bypass"] = "1";
    }
    const response = await fetch(`${API_BASE_URL}/api/auth/me`, {
      method: "GET",
      headers,
      cache: "no-store",
      signal: AbortSignal.timeout(3000),
    });
    if (response.ok) {
      const payload = await response.json().catch(() => null);
      const user =
        payload &&
        typeof payload === "object" &&
        "user" in payload &&
        payload.user &&
        typeof payload.user === "object"
          ? payload.user as Record<string, unknown>
          : null;
      const roles = Array.isArray(user?.roles)
        ? user.roles.map((role) => String(role).trim()).filter(Boolean)
        : [];
      return {
        status: "valid",
        user: {
          roles,
          is_admin: Boolean(user?.is_admin),
          is_seller: Boolean(user?.is_seller),
        },
      };
    }
    if (response.status === 401 || response.status === 403) {
      return { status: "invalid" };
    }
    return { status: "unavailable" };
  } catch {
    return { status: "unavailable" };
  }
}

export async function middleware(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  if (isStaticPath(pathname)) {
    return NextResponse.next();
  }

  // Publish mode: no auth, no token validation, no dev-bypass cookies.
  // Root and auth routes redirect to /workspace; everything else passes through.
  if (isPublishRequest(request)) {
    if (pathname === "/" || AUTH_ROUTES.has(pathname)) {
      const workspaceUrl = request.nextUrl.clone();
      workspaceUrl.pathname = "/workspace";
      workspaceUrl.search = "";
      return NextResponse.redirect(workspaceUrl);
    }
    return NextResponse.next();
  }

  const token = request.cookies.get("julia_access_token")?.value?.trim();
  const isAuthRoute = AUTH_ROUTES.has(pathname);
  const isPublicRoute = PUBLIC_ROUTES.has(pathname);
  const isSellerOnboardingRoute = pathname === "/seller/onboarding" || pathname.startsWith("/seller/onboarding/");
  const isSellerRoute = pathname === "/seller" || pathname.startsWith("/seller/");
  const isAdminRoute = pathname === "/admin" || pathname.startsWith("/admin/");
  const devModeEnabled = isDevModeEnabled(request);
  // Dev bypass remains gated by the frontend flag (devModeEnabled && isTruthyFlag(...)).
  const devBypassEnabled =
    devModeEnabled && normalizeDevBypassPersona(request.cookies.get(DEV_BYPASS_COOKIE_NAME)?.value) !== null;

  if (devBypassEnabled) {
    if (pathname === "/") {
      const workspaceUrl = request.nextUrl.clone();
      workspaceUrl.pathname = "/workspace";
      workspaceUrl.search = "";
      return NextResponse.redirect(workspaceUrl);
    }
    return NextResponse.next();
  }

  if (!token && !isAuthRoute && !isPublicRoute) {
    if (devModeEnabled) {
      return setDevBypassCookie(NextResponse.next());
    }
    return buildLoginRedirect(request, pathname, search);
  }

  if (!token) {
    return NextResponse.next();
  }

  const validatedCookie = request.cookies.get(TOKEN_VALIDATED_COOKIE_NAME)?.value;
  const hasFreshValidation = hasRecentTokenValidation(token, validatedCookie);
  const needsRoleValidation = isSellerRoute || isAdminRoute;
  const tokenValidation =
    hasFreshValidation && !needsRoleValidation
      ? { status: "valid" as const }
      : await validateTokenServerSide(token, devBypassEnabled);
  if (tokenValidation.status === "unavailable") {
    return buildUnavailableValidationResponse(
      request,
      pathname,
      search,
      isAuthRoute,
      isPublicRoute,
    );
  }
  if (tokenValidation.status === "invalid") {
    if (isAuthRoute || isPublicRoute) {
      return clearAuthCookies(NextResponse.next());
    }
    return clearAuthCookies(buildLoginRedirect(request, pathname, search));
  }

  if (token && isAuthRoute) {
    const homeUrl = request.nextUrl.clone();
    homeUrl.pathname = "/workspace";
    homeUrl.search = "";
    const response = NextResponse.redirect(homeUrl);
    if (!hasFreshValidation) {
      const now = Math.floor(Date.now() / 1000);
      response.cookies.set(
        TOKEN_VALIDATED_COOKIE_NAME,
        buildValidationCookieValue(token, now),
        { path: "/", httpOnly: true, sameSite: "strict", secure: process.env.NODE_ENV === "production" },
      );
    }
    return response;
  }

  if (token && pathname === "/") {
    const workspaceUrl = request.nextUrl.clone();
    workspaceUrl.pathname = "/workspace";
    workspaceUrl.search = "";
    const response = NextResponse.redirect(workspaceUrl);
    if (!hasFreshValidation) {
      const now = Math.floor(Date.now() / 1000);
      response.cookies.set(
        TOKEN_VALIDATED_COOKIE_NAME,
        buildValidationCookieValue(token, now),
        { path: "/", httpOnly: true, sameSite: "strict", secure: process.env.NODE_ENV === "production" },
      );
    }
    return response;
  }

  if (!devBypassEnabled && tokenValidation.status === "valid") {
    const user = tokenValidation.user;
    if (isSellerRoute && !isSellerOnboardingRoute && !user?.is_seller && !user?.is_admin) {
      const destination = request.nextUrl.clone();
      destination.pathname = "/plugins";
      destination.search = "";
      return NextResponse.redirect(destination);
    }
    if (isAdminRoute && !user?.is_admin) {
      const destination = request.nextUrl.clone();
      destination.pathname = "/workspace";
      destination.search = "";
      return NextResponse.redirect(destination);
    }
  }

  const response = NextResponse.next();
  if (!hasFreshValidation) {
    const now = Math.floor(Date.now() / 1000);
    response.cookies.set(
      TOKEN_VALIDATED_COOKIE_NAME,
      buildValidationCookieValue(token, now),
      { path: "/", httpOnly: true, sameSite: "strict", secure: process.env.NODE_ENV === "production" },
    );
  }
  return response;
}

export const config = {
  matcher: "/:path*",
};
