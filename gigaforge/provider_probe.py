"""Credential-free preflight for the configured provider catalog."""
from __future__ import annotations

import ssl
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from certifi import where

from gigaforge.config import Settings


@dataclass(frozen=True)
class ProbeResult:
    stage: str
    outcome: str
    status: int | None = None

    @property
    def ok(self) -> bool:
        return self.outcome == "reachable"


def validate_endpoint(url: str, *, allow_loopback_http: bool = False) -> None:
    """Reject URLs that could attach implicit auth or send secrets in a query."""
    if any(ord(char) < 33 or ord(char) == 127 for char in url) or "\\" in url:
        raise ValueError("use a plain HTTPS endpoint URL without credentials")
    parsed = urlsplit(url)
    local = allow_loopback_http and parsed.scheme == "http" and parsed.hostname in {
        "localhost", "127.0.0.1", "::1",
    }
    if (
        (parsed.scheme != "https" and not local)
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or "?" in url
        or "#" in url
    ):
        raise ValueError("use a plain HTTPS endpoint URL without credentials")
    _ = parsed.port  # Detect malformed ports before doing any IO.


def certificate_failure(error: BaseException) -> bool:
    """Recognize a typed certificate failure through HTTP client wrappers."""
    seen: set[int] = set()
    pending = [error]
    while pending and len(seen) < 16:
        current = pending.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        if isinstance(current, ssl.SSLCertVerificationError):
            return True
        pending.extend(e for e in (current.__cause__, current.__context__) if e is not None)
    return False


def verified_context(bundle: str = "") -> ssl.SSLContext:
    """Load an app-specific PEM file or OpenSSL CA directory; never downgrade."""
    if bundle and Path(bundle).is_dir():
        return ssl.create_default_context(capath=bundle)
    return ssl.create_default_context(cafile=bundle or where())


def probe_provider(settings: Settings) -> tuple[ProbeResult, ...]:
    """Preserve the two-stage GigaChat reachability test."""
    endpoints = (("OAuth", settings.auth_url), ("models", settings.base_url.rstrip("/") + "/models"))
    return _probe(endpoints, bundle=settings.ca_cert)


def probe_catalog(base_url: str, *, bundle: str = "") -> tuple[ProbeResult, ...]:
    """Try a single unauthenticated HEAD on the configured model catalog."""
    return _probe((("models", base_url.rstrip("/") + "/models"),), bundle=bundle,
                  allow_loopback_http=True)


def _probe(
    endpoints: tuple[tuple[str, str], ...], *, bundle: str,
    allow_loopback_http: bool = False,
) -> tuple[ProbeResult, ...]:
    """Probe directly; never follow redirects, authenticate or read bodies."""
    try:
        # Validate both URLs before creating a client or sending either request.
        for _, url in endpoints:
            validate_endpoint(url, allow_loopback_http=allow_loopback_http)
    except ValueError:
        return (ProbeResult("configuration", "invalid HTTPS endpoint"),)
    try:
        # Use the same explicit-bundle precedence as the runtime. Never disable
        # certificate verification, including when a dev override is configured.
        context = verified_context(bundle)
    except (OSError, ValueError):
        return (ProbeResult("configuration", "CA bundle could not be loaded"),)
    results = []
    with httpx.Client(verify=context, trust_env=False, follow_redirects=False, timeout=5.0) as client:
        for stage, url in endpoints:
            try:
                # A cookie sent by one endpoint must not reach the other.
                client.cookies.clear()
                with client.stream("HEAD", url) as response:
                    status = response.status_code
            except httpx.InvalidURL:
                results.append(ProbeResult(stage, "invalid HTTPS endpoint"))
                continue
            except httpx.TimeoutException:
                results.append(ProbeResult(stage, "timeout"))
                continue
            except (httpx.RequestError, OSError) as exc:
                outcome = "certificate verification failed" if certificate_failure(exc) else "connection failed"
                results.append(ProbeResult(stage, outcome))
                continue

            if 200 <= status < 300 or status in {401, 403, 405} or (stage == "OAuth" and status == 400):
                outcome = "reachable"
            elif 300 <= status < 400:
                outcome = "redirect not followed"
            elif status >= 500:
                outcome = "upstream unavailable"
            elif status == 429:
                outcome = "rate limited"
            else:
                outcome = "unexpected HTTP status"
            results.append(ProbeResult(stage, outcome, status))
    return tuple(results)
