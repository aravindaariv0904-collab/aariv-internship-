"""Phase 6B + Phase 9 Hardened Playwright Browser Manager.

Strict network & host isolation guarantees:
1. Localhost-only mock portal enforcement (`127.0.0.1` and `localhost` ONLY).
2. Blocks userinfo spoofing (`http://localhost@evil.com`), alternate IP encodings
   (`0x7f000001`, `2130706433`, `0.0.0.0`), IPv4-mapped IPv6 (`[::ffff:127.0.0.1]`),
   and DNS rebinding (verifies resolved addresses are strictly loopback).
3. Attaches a Playwright `context.route("**/*", ...)` interceptor blocking ALL external
   navigations, HTTP redirects, scripts, images, beacons, and subresources.
4. Enforces `accept_downloads=False` and ephemeral isolated `BrowserContext` per run.
"""

from __future__ import annotations

import ipaddress
import shutil
import socket
from contextlib import contextmanager
from urllib.parse import urlparse

from playwright.sync_api import BrowserContext, Page, Route, sync_playwright

ALLOWED_MOCK_HOSTS = {"127.0.0.1", "localhost"}


class RealPortalBlockedError(PermissionError):
    """Raised when automation attempts to access any non-localhost external portal or resource."""


def assert_local_mock_url(url: str) -> None:
    """Hard safety barrier preventing Playwright from touching real employer portals or bypassing via alternate IPs."""
    raw = (url or "").strip()
    if not raw or any(ch in raw for ch in ("\r", "\n", "\t")):
        raise RealPortalBlockedError("Blocked malformed URL in browser automation.")

    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"}:
        raise RealPortalBlockedError(
            f"Blocked non-HTTP(S) scheme in browser automation: '{parsed.scheme}'."
        )

    # Reject userinfo spoofing such as http://localhost@evil.com or http://127.0.0.1:pass@evil.com
    if parsed.username is not None or parsed.password is not None or "@" in (parsed.netloc or ""):
        raise RealPortalBlockedError("Blocked URL containing userinfo credentials or '@' host spoof.")

    # Inspect raw host segment (before port) to reject decimal/hex/octal IP tricks
    netloc_host = (parsed.netloc or "").split(":")[0].lower()
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_MOCK_HOSTS or netloc_host not in ALLOWED_MOCK_HOSTS:
        raise RealPortalBlockedError(
            f"Real employer portal access is disabled. Blocked host: '{host or raw}'."
        )

    # DNS rebinding defense: ensure hostname resolves strictly to loopback IP(s)
    try:
        infos = socket.getaddrinfo(host, parsed.port or 80, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise RealPortalBlockedError(f"Unable to verify loopback resolution for '{host}'.") from exc

    for info in infos:
        resolved_ip = ipaddress.ip_address(info[4][0])
        if not resolved_ip.is_loopback:
            raise RealPortalBlockedError(
                f"DNS rebinding blocked: '{host}' resolved to non-loopback address '{resolved_ip}'."
            )


def _enforce_local_only_route(route: Route) -> None:
    """Abort any navigation, redirect, or subresource request targeting a non-localhost host."""
    req_url = route.request.url
    if req_url.startswith(("data:", "about:")):
        route.continue_()
        return
    try:
        assert_local_mock_url(req_url)
    except RealPortalBlockedError:
        route.abort("blockedbyclient")
        return
    route.continue_()


def _find_chromium_executable() -> str | None:
    for candidate in ("/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser"):
        if shutil.which(candidate):
            return candidate
    return None


@contextmanager
def open_isolated_browser_page(*, timeout_ms: int = 15000):
    """Launch an isolated headless Chromium context with network-level localhost-only routing."""
    executable = _find_chromium_executable()
    with sync_playwright() as pw:
        launch_kwargs: dict = {
            "headless": True,
            "args": ["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
        }
        if executable:
            launch_kwargs["executable_path"] = executable

        browser = pw.chromium.launch(**launch_kwargs)
        context: BrowserContext = browser.new_context(
            accept_downloads=False,
            ignore_https_errors=False,
        )
        context.set_default_timeout(timeout_ms)
        # Network-level isolation: block external redirects, scripts, images, beacons, and XHRs
        context.route("**/*", _enforce_local_only_route)
        page: Page = context.new_page()
        try:
            yield page
        finally:
            context.close()
            browser.close()
