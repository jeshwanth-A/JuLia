from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "dev" / "backend").exists():
    ROOT = ROOT.parent
MIDDLEWARE_PATH = ROOT / "dev" / "frontend" / "middleware.ts"


def test_middleware_validates_token_server_side() -> None:
    text = MIDDLEWARE_PATH.read_text(encoding="utf-8")
    assert "validateTokenServerSide" in text
    assert "fetch(`${API_BASE_URL}/api/auth/me`" in text
    assert "Authorization: `Bearer ${token}`" in text
    assert "process.env.JULIA_INTERNAL_API_BASE_URL" in text


def test_middleware_clears_invalid_auth_cookie() -> None:
    text = MIDDLEWARE_PATH.read_text(encoding="utf-8")
    assert (
        'response.cookies.set("julia_access_token", "", { path: "/", expires: new Date(0) });'
        in text
    )
    assert (
        "return buildLoginRedirect(request, pathname, search);" in text
        or "const response = buildLoginRedirect(request, pathname, search);" in text
    )


def test_middleware_fails_closed_without_force_logout_on_auth_service_unavailable() -> None:
    text = MIDDLEWARE_PATH.read_text(encoding="utf-8")
    assert 'status: "unavailable"' in text
    assert 'if (tokenValidation.status === "unavailable")' in text
    assert "function buildUnavailableValidationResponse" in text
    unavailable_branch = text.split(
        'if (tokenValidation.status === "unavailable")', 1
    )[1].split('if (tokenValidation.status === "invalid")', 1)[0]
    unavailable_helper = text.split(
        "function buildUnavailableValidationResponse", 1
    )[1].split("function buildValidationCookieValue", 1)[0]
    assert "buildUnavailableValidationResponse" in unavailable_branch
    assert "NextResponse.next()" in unavailable_helper
    assert "buildLoginRedirect" in unavailable_helper
    assert "clearValidationCache(response)" in unavailable_helper
    assert "clearAuthCookies" not in unavailable_branch
    assert "clearAuthCookies" not in unavailable_helper


def test_middleware_gates_dev_bypass_with_frontend_flag() -> None:
    text = MIDDLEWARE_PATH.read_text(encoding="utf-8")
    assert "NEXT_PUBLIC_JULIA_DEV_MODE" in text
    assert "function isDevModeEnabled(request: NextRequest)" in text
    assert "devModeEnabled && isTruthyFlag" in text


def test_middleware_allows_seller_onboarding_before_seller_role_exists() -> None:
    text = MIDDLEWARE_PATH.read_text(encoding="utf-8")
    assert 'const isSellerOnboardingRoute = pathname === "/seller/onboarding"' in text
    assert "pathname.startsWith(\"/seller/onboarding/\")" in text
    assert (
        "if (isSellerRoute && !isSellerOnboardingRoute && !user?.is_seller && !user?.is_admin)"
        in text
    )
