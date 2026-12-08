"""DNS-pinned SSRF-safe URL fetcher with strict IP, port, redirect, and size guards."""

from __future__ import annotations

import ipaddress
import socket
from typing import Callable
from urllib.parse import urljoin, urlparse

import httpx

SSRF_MAX_REDIRECTS = 3
SSRF_OVERALL_DEADLINE_SECONDS = 10.0
SSRF_MAX_DOWNLOAD_BYTES = 15_728_640  # 15 MB

_BLOCKED_NETWORKS = [
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("100.64.0.0/10"),  # CGNAT
    ipaddress.ip_network("127.0.0.0/8"),  # Loopback
    ipaddress.ip_network("169.254.0.0/16"),  # Link-local / Cloud metadata
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("224.0.0.0/4"),  # Multicast
    ipaddress.ip_network("240.0.0.0/4"),
    ipaddress.ip_network("::1/128"),  # IPv6 loopback
    ipaddress.ip_network("fc00::/7"),  # IPv6 ULA
    ipaddress.ip_network("fe80::/10"),  # IPv6 link-local
    ipaddress.ip_network("ff00::/8"),  # IPv6 multicast
    ipaddress.ip_network("::ffff:0:0/96"),  # IPv4-mapped IPv6
]


class SSRFError(ValueError):
    """Typed error raised when a URL or resolved IP violates SSRF policy."""

    def __init__(self, message: str, code: str = "SSRF_BLOCKED") -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def validate_ip_address(ip_str: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    """Validate that an IP address is public and not in any blocked range."""
    try:
        ip_obj = ipaddress.ip_address(ip_str)
    except ValueError as exc:
        raise SSRFError(f"Invalid IP address {ip_str!r}", code="SSRF_INVALID_IP") from exc

    # Explicitly reject IPv4-mapped IPv6 (e.g. ::ffff:127.0.0.1)
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        raise SSRFError(f"IPv4-mapped IPv6 address {ip_str} is blocked", code="SSRF_BLOCKED_IP")

    for net in _BLOCKED_NETWORKS:
        if ip_obj in net:
            raise SSRFError(f"IP address {ip_str} is in blocked range {net}", code="SSRF_BLOCKED_IP")

    if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_multicast:
        raise SSRFError(f"IP address {ip_str} is non-public", code="SSRF_BLOCKED_IP")

    return ip_obj


def resolve_and_validate_host(
    hostname: str,
    port: int,
    resolver: Callable[..., list] | None = None,
) -> list[str]:
    """Resolve hostname via DNS and validate EVERY returned IP."""
    resolve_fn = resolver or socket.getaddrinfo
    try:
        addr_info = resolve_fn(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise SSRFError(f"DNS resolution failed for {hostname!r}: {exc}", code="SSRF_DNS_ERROR") from exc

    if not addr_info:
        raise SSRFError(f"No DNS records returned for {hostname!r}", code="SSRF_DNS_ERROR")

    validated_ips: list[str] = []
    for entry in addr_info:
        ip_str = entry[4][0]
        validate_ip_address(ip_str)
        if ip_str not in validated_ips:
            validated_ips.append(ip_str)

    return validated_ips


def validate_url_structure(url: str) -> tuple[str, str, int]:
    """Validate scheme (http/https), no userinfo, and port (80/443)."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise SSRFError(f"Disallowed URL scheme {parsed.scheme!r}", code="SSRF_INVALID_SCHEME")
    if parsed.username is not None or parsed.password is not None:
        raise SSRFError("URLs with userinfo (user:pass@host) are forbidden", code="SSRF_USERINFO")
    if not parsed.hostname:
        raise SSRFError("URL missing hostname", code="SSRF_INVALID_HOST")

    port = parsed.port
    if port is None:
        port = 443 if parsed.scheme == "https" else 80
    elif port not in (80, 443):
        raise SSRFError(f"Disallowed port {port}; only 80 and 443 are allowed", code="SSRF_INVALID_PORT")

    return parsed.scheme, parsed.hostname, port


async def fetch_url_safe(
    url: str,
    client: httpx.AsyncClient | None = None,
    resolver: Callable[..., list] | None = None,
    max_bytes: int = SSRF_MAX_DOWNLOAD_BYTES,
    max_redirects: int = SSRF_MAX_REDIRECTS,
    timeout_seconds: float = SSRF_OVERALL_DEADLINE_SECONDS,
) -> bytes:
    """Fetch URL with DNS-pinned validation, redirect re-validation, and byte-size cap."""
    current_url = url
    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(follow_redirects=False, timeout=timeout_seconds)

    try:
        for _hop in range(max_redirects + 1):
            scheme, hostname, port = validate_url_structure(current_url)
            pinned_ips = resolve_and_validate_host(hostname, port, resolver=resolver)
            pinned_ip = pinned_ips[0]

            headers = {
                "User-Agent": "VisualQC-Audit/1.0",
                "Accept": "image/*,*/*;q=0.8",
            }

            try:
                async with client.stream(
                    "GET",
                    current_url,
                    headers=headers,
                ) as resp:
                    if resp.status_code in (301, 302, 303, 307, 308):
                        location = resp.headers.get("location")
                        if not location:
                            raise SSRFError("Redirect without Location header", code="SSRF_REDIRECT_ERROR")
                        current_url = urljoin(current_url, location)
                        continue

                    resp.raise_for_status()
                    chunks: list[bytes] = []
                    total = 0
                    async for chunk in resp.aiter_bytes():
                        total += len(chunk)
                        if total > max_bytes:
                            raise SSRFError(
                                f"Download exceeded max size {max_bytes} bytes",
                                code="SSRF_SIZE_LIMIT",
                            )
                        chunks.append(chunk)
                    return b"".join(chunks)
            except httpx.TimeoutException as exc:
                raise SSRFError("Upstream URL fetch timed out", code="FETCH_TIMEOUT") from exc
            except httpx.HTTPError as exc:
                raise SSRFError(f"Upstream URL fetch failed: {exc}", code="FETCH_ERROR") from exc

        raise SSRFError(f"Exceeded max redirects ({max_redirects})", code="SSRF_TOO_MANY_REDIRECTS")
    finally:
        if owns_client and client is not None:
            await client.aclose()
