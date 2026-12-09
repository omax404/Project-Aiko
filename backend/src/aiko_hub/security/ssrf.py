"""Async SSRF URL filtering and canonical upload/sandbox path containment."""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from collections.abc import Awaitable, Callable
from pathlib import Path
from urllib.parse import urlsplit

MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024
DOWNLOAD_TIMEOUT_SECONDS = 30.0

_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_WINDOWS_RESERVED_NAMES = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
)

AsyncResolver = Callable[[str, int], Awaitable[list[str]]]


class SsrfBlockedError(ValueError):
    """Raised when a URL violates protocol, TLS, or network range policies."""


class PathContainmentError(ValueError):
    """Raised when a file path attempts directory escape or uses an unsafe name."""


def _is_unsafe_ip(raw_ip: str) -> bool:
    addr = ipaddress.ip_address(raw_ip.split("%", 1)[0])
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    return bool(
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
        or not addr.is_global
    )


async def _default_getaddrinfo(host: str, port: int) -> list[str]:
    loop = asyncio.get_running_loop()
    infos = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    ips: list[str] = []
    for info in infos:
        sockaddr = info[4]
        if sockaddr:
            ips.append(str(sockaddr[0]))
    return ips


def validate_llm_endpoint_url(url: str) -> str:
    """Validate LLM endpoint URLs: allow empty, https:// remote, or http:// loopback."""
    stripped = url.strip()
    if not stripped:
        return ""
    parsed = urlsplit(stripped)
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower()
    if scheme not in {"http", "https"} or not host:
        raise SsrfBlockedError("Model endpoint URL must use http(s) with a valid host")
    if parsed.username or parsed.password:
        raise SsrfBlockedError("Model endpoint URL must not embed credentials")
    if scheme == "http" and host not in _LOOPBACK_HOSTS:
        raise SsrfBlockedError("Remote model endpoints must use https://")
    return stripped


async def validate_remote_fetch_url(
    url: str, *, resolver: AsyncResolver | None = None
) -> tuple[str, list[str]]:
    """Resolve remote URL host asynchronously off the event loop and block internal IPs."""
    stripped = url.strip()
    parsed = urlsplit(stripped)
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower()
    if scheme not in {"http", "https"} or not host:
        raise SsrfBlockedError("Remote fetch URL must use http:// or https:// with a valid host")
    if parsed.username or parsed.password:
        raise SsrfBlockedError("Remote fetch URL must not embed credentials")
    if host in _LOOPBACK_HOSTS:
        raise SsrfBlockedError("Loopback host blocked for remote URL fetch")

    # Reject literal internal IPs before resolution
    try:
        ipaddress.ip_address(host.split("%", 1)[0])
        is_literal_ip = True
    except ValueError:
        is_literal_ip = False
    if is_literal_ip:
        if _is_unsafe_ip(host):
            raise SsrfBlockedError(f"Blocked internal IP target: {host}")
        return stripped, [host]

    port = parsed.port or (443 if scheme == "https" else 80)
    resolve_fn = resolver or _default_getaddrinfo
    try:
        resolved_ips = await resolve_fn(host, port)
    except OSError as exc:
        raise SsrfBlockedError(f"DNS resolution failed for host: {host}") from exc

    if not resolved_ips:
        raise SsrfBlockedError(f"No IP addresses resolved for host: {host}")

    for ip in resolved_ips:
        if _is_unsafe_ip(ip):
            raise SsrfBlockedError(f"Host {host} resolves to restricted IP {ip}")
    return stripped, resolved_ips


def contain_path(base_dir: Path, unsafe_filename: str) -> Path:
    """Enforce single-segment filename containment strictly inside base_dir."""
    if not unsafe_filename or "\x00" in unsafe_filename:
        raise PathContainmentError("Filename must be non-empty without null bytes")
    if "/" in unsafe_filename or "\\" in unsafe_filename or ":" in unsafe_filename:
        raise PathContainmentError("Filename must not contain path separators or drive letters")
    if unsafe_filename in {".", ".."} or ".." in unsafe_filename:
        raise PathContainmentError("Relative traversal tokens are forbidden")

    stem_upper = unsafe_filename.split(".", 1)[0].upper()
    if stem_upper in _WINDOWS_RESERVED_NAMES:
        raise PathContainmentError("Reserved OS device filenames are forbidden")

    resolved_base = base_dir.resolve()
    candidate = (resolved_base / unsafe_filename).resolve(strict=False)
    if candidate == resolved_base or candidate.parent != resolved_base:
        raise PathContainmentError("Resolved path escapes base directory")
    return candidate
