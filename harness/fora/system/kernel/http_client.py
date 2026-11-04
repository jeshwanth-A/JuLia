"""Minimal HTTP(S) client helpers with strict scheme validation."""

from __future__ import annotations

from dataclasses import dataclass
import http.client
from pathlib import Path
from typing import Mapping
from urllib.parse import ParseResult, urljoin, urlparse

_ALLOWED_HTTP_SCHEMES = {"http", "https"}
_REDIRECT_STATUSES = {301, 302, 303, 307, 308}
_SENSITIVE_REDIRECT_HEADERS = {"authorization", "cookie", "proxy-authorization"}


@dataclass(frozen=True)
class HttpResponsePayload:
    url: str
    status: int
    reason: str
    headers: dict[str, str]
    body: bytes


class HttpRequestError(RuntimeError):
    def __init__(self, *, url: str, status: int, reason: str, body: bytes = b""):
        self.url = url
        self.status = status
        self.reason = reason
        self.body = body
        super().__init__(f"HTTP {status}: {reason or 'Request failed'}")


def validate_http_url(url: str) -> ParseResult:
    parsed = urlparse(str(url or "").strip())
    scheme = parsed.scheme.lower()
    if scheme not in _ALLOWED_HTTP_SCHEMES:
        raise ValueError("Only http/https URLs are supported.")
    if not parsed.netloc or not parsed.hostname:
        raise ValueError("HTTP URL must include a hostname.")
    return parsed


def _request_target(parsed: ParseResult) -> str:
    target = parsed.path or "/"
    if parsed.params:
        target = f"{target};{parsed.params}"
    if parsed.query:
        target = f"{target}?{parsed.query}"
    return target


def _normalize_headers(headers: Mapping[str, str] | None) -> dict[str, str]:
    if not headers:
        return {}
    return {str(key): str(value) for key, value in headers.items()}


def _open_connection(parsed: ParseResult, timeout: float) -> http.client.HTTPConnection:
    host = parsed.hostname
    if not host:
        raise ValueError("HTTP URL must include a hostname.")
    connection_cls = (
        http.client.HTTPSConnection
        if parsed.scheme.lower() == "https"
        else http.client.HTTPConnection
    )
    return connection_cls(host, port=parsed.port, timeout=timeout)


def fetch_url_bytes(
    url: str,
    *,
    method: str = "GET",
    headers: Mapping[str, str] | None = None,
    data: bytes | None = None,
    timeout: float = 15,
    raise_for_status: bool = True,
    max_redirects: int = 5,
) -> HttpResponsePayload:
    current_url = str(url or "").strip()
    current_method = str(method or "GET").upper()
    current_data = data
    normalized_headers = _normalize_headers(headers)

    for _ in range(max_redirects + 1):
        parsed = validate_http_url(current_url)
        connection = _open_connection(parsed, timeout)
        try:
            connection.request(
                current_method,
                _request_target(parsed),
                body=current_data,
                headers=normalized_headers,
            )
            response = connection.getresponse()
            status = int(response.status)
            reason = str(response.reason or "")
            response_headers = dict(response.getheaders())
            location = response.getheader("Location")
            if location and status in _REDIRECT_STATUSES:
                response.read()
                next_url = urljoin(current_url, location)
                next_parsed = validate_http_url(next_url)
                if parsed.scheme.lower() == "https" and next_parsed.scheme.lower() != "https":
                    raise ValueError("Refusing HTTPS to HTTP redirect.")
                if (next_parsed.scheme.lower(), next_parsed.hostname, next_parsed.port) != (
                    parsed.scheme.lower(),
                    parsed.hostname,
                    parsed.port,
                ):
                    normalized_headers = {
                        key: value
                        for key, value in normalized_headers.items()
                        if key.lower() not in _SENSITIVE_REDIRECT_HEADERS
                    }
                    current_data = None
                current_url = next_url
                if status == 303 or (status in {301, 302} and current_method == "POST"):
                    current_method = "GET"
                    current_data = None
                continue

            body = response.read()
        except http.client.HTTPException as exc:
            raise OSError(str(exc)) from exc
        finally:
            connection.close()

        payload = HttpResponsePayload(
            url=current_url,
            status=status,
            reason=reason,
            headers=response_headers,
            body=body,
        )
        if raise_for_status and payload.status >= 400:
            raise HttpRequestError(
                url=payload.url,
                status=payload.status,
                reason=payload.reason,
                body=payload.body,
            )
        return payload

    raise ValueError("Too many redirects while requesting HTTP URL.")


def download_url_to_file(
    url: str,
    destination: str | Path,
    *,
    headers: Mapping[str, str] | None = None,
    timeout: float = 30,
    max_redirects: int = 5,
) -> HttpResponsePayload:
    payload = fetch_url_bytes(
        url,
        headers=headers,
        timeout=timeout,
        max_redirects=max_redirects,
    )
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(payload.body)
    return payload
