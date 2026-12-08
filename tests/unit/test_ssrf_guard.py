"""Unit tests for DNS-pinned SSRF guard."""

from __future__ import annotations

import socket

import httpx
import pytest

from app.ssrf_guard import (
    SSRFError,
    fetch_url_safe,
    resolve_and_validate_host,
    validate_ip_address,
    validate_url_structure,
)


@pytest.mark.parametrize(
    "ip_str",
    [
        "127.0.0.1",
        "169.254.169.254",
        "::ffff:127.0.0.1",
        "100.64.0.1",
        "10.0.0.1",
        "192.168.1.1",
        "::1",
        "fe80::1",
        "fc00::1",
    ],
)
def test_blocks_private_and_special_ips(ip_str: str) -> None:
    with pytest.raises(SSRFError):
        validate_ip_address(ip_str)


def test_blocks_userinfo_and_disallowed_ports() -> None:
    with pytest.raises(SSRFError) as exc_user:
        validate_url_structure("http://user:pass@example.com/image.png")
    assert exc_user.value.code == "SSRF_USERINFO"

    with pytest.raises(SSRFError) as exc_port:
        validate_url_structure("http://example.com:8080/image.png")
    assert exc_port.value.code == "SSRF_INVALID_PORT"

    with pytest.raises(SSRFError) as exc_scheme:
        validate_url_structure("file:///etc/passwd")
    assert exc_scheme.value.code == "SSRF_INVALID_SCHEME"


def test_dns_resolution_blocks_mixed_private_ip() -> None:
    def fake_resolver(host, port, type=None):
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port)),
        ]

    with pytest.raises(SSRFError):
        resolve_and_validate_host("example.com", 80, resolver=fake_resolver)


async def test_blocks_oversized_stream_and_redirect_to_private_ip() -> None:
    def public_then_private_resolver(host, port, type=None):
        if host == "public.example.com":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", port))]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/big":
            return httpx.Response(200, content=b"x" * 2048)
        if request.url.path == "/redir":
            return httpx.Response(302, headers={"Location": "http://internal.local/latest/meta-data"})
        return httpx.Response(200, content=b"ok")

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport, follow_redirects=False) as client:
        with pytest.raises(SSRFError) as exc_size:
            await fetch_url_safe(
                "http://public.example.com/big",
                client=client,
                resolver=public_then_private_resolver,
                max_bytes=1024,
            )
        assert exc_size.value.code == "SSRF_SIZE_LIMIT"

        with pytest.raises(SSRFError) as exc_redir:
            await fetch_url_safe(
                "http://public.example.com/redir",
                client=client,
                resolver=public_then_private_resolver,
            )
        assert exc_redir.value.code == "SSRF_BLOCKED_IP"
