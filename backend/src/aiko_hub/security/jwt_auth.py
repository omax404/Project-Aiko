"""HS256 JWT minting/verification, signed media URLs, and loopback/proxy checks."""

from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import json
import secrets
import time
from collections.abc import Mapping
from typing import Literal
from urllib.parse import quote

from pydantic import BaseModel, ConfigDict, Field, ValidationError

TokenType = Literal["desktop_owner", "browser", "satellite", "mobile"]
OWNER_ROLE: TokenType = "desktop_owner"
BROWSER_ROLE: TokenType = "browser"

_PROXY_HEADER_NAMES = frozenset(
    {
        "x-forwarded-for",
        "x-forwarded-host",
        "x-forwarded-proto",
        "x-real-ip",
        "forwarded",
        "cf-connecting-ip",
        "true-client-ip",
    }
)


class AuthError(Exception):
    """Raised on missing, invalid, expired, tampered, or under-privileged tokens."""


class AuthSessionClaim(BaseModel):
    """Verified HS256 claim governing session ownership and HITL eligibility."""

    model_config = ConfigDict(extra="forbid")

    sub: str = Field(min_length=1, max_length=128)
    is_admin: bool
    token_type: TokenType
    iat: float
    exp: float


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    pad_len = (-len(encoded)) % 4
    padded = encoded + ("=" * pad_len)
    return base64.urlsafe_b64decode(padded.encode("ascii"))


def is_loopback_peer(remote: str | None) -> bool:
    """Return True strictly for explicit loopback peer IP addresses."""
    if not remote:
        return False
    cleaned = remote.split("%", 1)[0].strip()
    if cleaned.lower() == "localhost":
        return False
    try:
        addr = ipaddress.ip_address(cleaned)
    except ValueError:
        return False
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        return addr.ipv4_mapped.is_loopback
    return addr.is_loopback


def has_proxy_forwarding_headers(headers: Mapping[str, str]) -> bool:
    """Detect reverse-proxy forwarding headers so proxied /token requests fail closed."""
    lowered = {k.lower() for k in headers}
    return bool(lowered & _PROXY_HEADER_NAMES)


class JwtAuthManager:
    """Constant-time HS256 JWT verifier/minter and signed upload URL helper."""

    def __init__(
        self,
        jwt_secret: bytes | None = None,
        media_secret: bytes | None = None,
    ) -> None:
        self._jwt_secret = jwt_secret or secrets.token_bytes(32)
        self._media_secret = media_secret or secrets.token_bytes(32)
        if len(self._jwt_secret) < 16 or len(self._media_secret) < 16:
            raise ValueError("Signing secrets must be at least 16 bytes")

    def mint_token(
        self,
        *,
        sub: str,
        is_admin: bool,
        token_type: TokenType,
        ttl_seconds: int,
    ) -> str:
        """Mint a canonical HS256 JWT; enforce that only desktop_owner can be admin."""
        if not sub.strip():
            raise AuthError("Token subject cannot be empty")
        if is_admin and token_type != OWNER_ROLE:
            raise AuthError("Only desktop_owner tokens may carry is_admin=True")
        now = time.time()
        claim = AuthSessionClaim(
            sub=sub,
            is_admin=is_admin,
            token_type=token_type,
            iat=now,
            exp=now + float(ttl_seconds),
        )
        header_b64 = _b64url_encode(
            json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8")
        )
        payload_b64 = _b64url_encode(claim.model_dump_json().encode("utf-8"))
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        sig = hmac.new(self._jwt_secret, signing_input, hashlib.sha256).digest()
        return f"{header_b64}.{payload_b64}.{_b64url_encode(sig)}"

    def mint_desktop_owner_token(self) -> str:
        """Mint a 24h admin token for native desktop IPC consumption."""
        return self.mint_token(
            sub="desktop_owner",
            is_admin=True,
            token_type=OWNER_ROLE,
            ttl_seconds=86400,
        )

    def mint_browser_token(self, sub: str = "browser_client") -> str:
        """Mint a 1h non-admin browser token for loopback web clients."""
        return self.mint_token(
            sub=sub,
            is_admin=False,
            token_type=BROWSER_ROLE,
            ttl_seconds=3600,
        )

    def verify_token(self, token: str) -> AuthSessionClaim:
        """Verify HS256 header & HMAC signature BEFORE trusting claims or expiry."""
        parts = token.split(".")
        if len(parts) != 3:
            raise AuthError("Malformed JWT structure")
        header_b64, payload_b64, sig_b64 = parts
        try:
            header_obj = json.loads(_b64url_decode(header_b64).decode("utf-8"))
        except Exception as exc:
            raise AuthError("Invalid JWT header encoding") from exc

        if not isinstance(header_obj, dict) or header_obj.get("alg") != "HS256":
            raise AuthError("Unsupported or missing JWT algorithm; HS256 required")

        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = _b64url_encode(
            hmac.new(self._jwt_secret, signing_input, hashlib.sha256).digest()
        )
        if not hmac.compare_digest(expected_sig, sig_b64):
            raise AuthError("Invalid JWT signature")

        try:
            payload_obj = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
            claim = AuthSessionClaim.model_validate(payload_obj)
        except (ValueError, ValidationError) as exc:
            raise AuthError("Invalid JWT claim structure") from exc

        if claim.is_admin and claim.token_type != OWNER_ROLE:
            raise AuthError("Invalid privilege escalation claim")
        if claim.exp <= time.time():
            raise AuthError("JWT token has expired")
        return claim

    def sign_media_path(self, filename: str, *, ttl_seconds: int = 300) -> str:
        """Sign an uploaded media filename with a short-lived HMAC query token."""
        exp = int(time.time()) + ttl_seconds
        msg = f"{filename}:{exp}".encode()
        sig = hmac.new(self._media_secret, msg, hashlib.sha256).hexdigest()
        return f"/uploads/{quote(filename, safe='')}?exp={exp}&sig={sig}"

    def verify_media_signature(
        self, filename: str, exp_raw: str | None, sig_raw: str | None
    ) -> bool:
        """Validate short-lived HMAC signature for GET /uploads/{filename}."""
        if not filename or not exp_raw or not sig_raw:
            return False
        try:
            exp = int(exp_raw)
        except ValueError:
            return False
        if exp < int(time.time()):
            return False
        msg = f"{filename}:{exp}".encode()
        expected = hmac.new(self._media_secret, msg, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, sig_raw)
