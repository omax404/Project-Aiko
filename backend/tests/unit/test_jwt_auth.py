"""Unit tests for HS256 JWT mint/verify, privilege checks, and signed media URLs."""

from __future__ import annotations

import base64
import json
import time

import pytest

from aiko_hub.security.jwt_auth import (
    AuthError,
    JwtAuthManager,
    has_proxy_forwarding_headers,
    is_loopback_peer,
)


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def test_jwt_mint_verify_roundtrip_and_ttl() -> None:
    mgr = JwtAuthManager(jwt_secret=b"a" * 32, media_secret=b"b" * 32)

    owner_tok = mgr.mint_desktop_owner_token()
    owner_claim = mgr.verify_token(owner_tok)
    assert owner_claim.sub == "desktop_owner"
    assert owner_claim.is_admin is True
    assert owner_claim.token_type == "desktop_owner"
    assert owner_claim.exp - owner_claim.iat == pytest.approx(86400.0, abs=1.0)

    browser_tok = mgr.mint_browser_token()
    browser_claim = mgr.verify_token(browser_tok)
    assert browser_claim.is_admin is False
    assert browser_claim.token_type == "browser"
    assert browser_claim.exp - browser_claim.iat == pytest.approx(3600.0, abs=1.0)


def test_jwt_rejects_non_hs256_alg_and_tampered_signatures() -> None:
    mgr = JwtAuthManager(jwt_secret=b"a" * 32, media_secret=b"b" * 32)

    # alg=none unsigned token MUST be rejected
    header = _b64url(json.dumps({"alg": "none", "typ": "JWT"}).encode("utf-8"))
    payload = _b64url(
        json.dumps(
            {
                "sub": "attacker",
                "is_admin": True,
                "token_type": "desktop_owner",
                "iat": time.time(),
                "exp": time.time() + 3600,
            }
        ).encode("utf-8")
    )
    with pytest.raises(AuthError):
        mgr.verify_token(f"{header}.{payload}.")

    # Tampered signature verified BEFORE expiry check
    valid_tok = mgr.mint_browser_token()
    h, p, s = valid_tok.split(".")
    bad_sig = ("A" if s[0] != "A" else "B") + s[1:]
    with pytest.raises(AuthError):
        mgr.verify_token(f"{h}.{p}.{bad_sig}")


def test_jwt_prevents_admin_escalation_on_non_owner_token_type() -> None:
    mgr = JwtAuthManager(jwt_secret=b"a" * 32, media_secret=b"b" * 32)
    with pytest.raises(AuthError):
        mgr.mint_token(sub="browser", is_admin=True, token_type="browser", ttl_seconds=60)


def test_signed_media_url_and_proxy_loopback_helpers() -> None:
    mgr = JwtAuthManager(jwt_secret=b"a" * 32, media_secret=b"b" * 32)
    signed = mgr.sign_media_path("avatar.png", ttl_seconds=120)
    assert signed.startswith("/uploads/avatar.png?")
    query = signed.split("?", 1)[1]
    params = dict(part.split("=", 1) for part in query.split("&"))

    assert mgr.verify_media_signature("avatar.png", params["exp"], params["sig"]) is True
    assert mgr.verify_media_signature("other.png", params["exp"], params["sig"]) is False
    assert mgr.verify_media_signature("avatar.png", "100", params["sig"]) is False

    assert is_loopback_peer("127.0.0.1") is True
    assert is_loopback_peer("::1") is True
    assert is_loopback_peer("192.168.1.25") is False
    assert has_proxy_forwarding_headers({"X-Forwarded-For": "1.2.3.4"}) is True
    assert has_proxy_forwarding_headers({"Host": "127.0.0.1:8000"}) is False
