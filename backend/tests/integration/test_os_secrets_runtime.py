"""Integration test for real OS secret cipher (Windows DPAPI / POSIX Fernet)."""

from __future__ import annotations

import pytest

from aiko_hub.paths import AppPaths
from aiko_hub.security.secrets import OsSecretCipher, SecretStoreError


def test_os_secret_cipher_roundtrip_and_tamper_failure(tmp_paths: AppPaths) -> None:
    tmp_paths.ensure_directories()
    cipher = OsSecretCipher(tmp_paths.fernet_key_file)

    assert cipher.encrypt("") == ""
    assert cipher.decrypt("") == ""

    encrypted = cipher.encrypt("sk-live-secret-token-value")
    assert "sk-live-secret-token-value" not in encrypted
    assert cipher.decrypt(encrypted) == "sk-live-secret-token-value"

    with pytest.raises(SecretStoreError):
        cipher.decrypt("invalid-prefix:abc")

    tampered = encrypted[:-4] + ("AAAA" if not encrypted.endswith("AAAA") else "BBBB")
    with pytest.raises(SecretStoreError):
        cipher.decrypt(tampered)
