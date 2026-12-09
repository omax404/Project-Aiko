"""OS-backed secret encryption (Windows DPAPI / POSIX Fernet) and strict masking."""

from __future__ import annotations

import base64
import os
import re
import sys
from pathlib import Path
from typing import Any, Protocol

MASK_PATTERN = re.compile(r"^.{0,4}\.\.\.\*\*\*$")
_DPAPI_PREFIX = "dpapi:"
_FERNET_PREFIX = "fernet:"
_DPAPI_ENTROPY = b"ProjectAiko-v3-LocalVault"


class SecretStoreError(RuntimeError):
    """Raised when encrypting or decrypting a persisted secret fails."""


class SecretCipher(Protocol):
    """Interface for encrypting and decrypting persisted secret values."""

    def encrypt(self, plaintext: str) -> str: ...
    def decrypt(self, ciphertext: str) -> str: ...


def is_masked_secret(value: str) -> bool:
    """Return True strictly for <0..4 chars>...*** mask placeholders."""
    return bool(MASK_PATTERN.fullmatch(value))


def mask_secret(secret: str) -> str:
    """Mask an API key for read responses using the exact <0..4 chars>...*** contract."""
    if not secret:
        return ""
    if len(secret) <= 4:
        prefix = ""
    elif len(secret) <= 8:
        prefix = secret[:2]
    else:
        prefix = secret[:4]
    return f"{prefix}...***"


class OsSecretCipher:
    """Encrypt secrets via Windows DPAPI on Win32 or Fernet with 0o600 key on POSIX."""

    def __init__(self, key_file: Path) -> None:
        self._key_file = key_file

    def encrypt(self, plaintext: str) -> str:
        """Encrypt plaintext with OS vault protection."""
        if not plaintext:
            return ""
        raw = plaintext.encode("utf-8")
        if sys.platform == "win32":
            blob = self._dpapi_protect(raw)
            return f"{_DPAPI_PREFIX}{base64.b64encode(blob).decode('ascii')}"
        fernet = self._get_fernet()
        token: bytes = fernet.encrypt(raw)
        return f"{_FERNET_PREFIX}{token.decode('ascii')}"

    def decrypt(self, ciphertext: str) -> str:
        """Decrypt an encrypted secret; fail closed if invalid or mismatched."""
        if not ciphertext:
            return ""
        if ciphertext.startswith(_DPAPI_PREFIX):
            if sys.platform != "win32":
                raise SecretStoreError("DPAPI ciphertext cannot be decrypted on non-Windows host")
            try:
                raw_blob = base64.b64decode(ciphertext[len(_DPAPI_PREFIX) :].encode("ascii"))
                return self._dpapi_unprotect(raw_blob).decode("utf-8")
            except Exception as exc:
                raise SecretStoreError("DPAPI secret decryption failed") from exc
        if ciphertext.startswith(_FERNET_PREFIX):
            try:
                fernet = self._get_fernet()
                decrypted: bytes = fernet.decrypt(ciphertext[len(_FERNET_PREFIX) :].encode("ascii"))
                return decrypted.decode("utf-8")
            except Exception as exc:
                raise SecretStoreError("Fernet secret decryption failed") from exc
        raise SecretStoreError("Unrecognized ciphertext envelope format")

    def _get_fernet(self) -> Any:
        try:
            from cryptography.fernet import Fernet
        except Exception as exc:
            raise SecretStoreError("Fernet cryptography backend unavailable") from exc

        if self._key_file.exists():
            key_bytes = self._key_file.read_bytes().strip()
        else:
            key_bytes = Fernet.generate_key()
            self._key_file.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(self._key_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            try:
                os.write(fd, key_bytes)
            finally:
                os.close(fd)
        return Fernet(key_bytes)

    def _dpapi_protect(self, data: bytes) -> bytes:
        try:
            import ctypes
            from ctypes import wintypes
        except Exception as exc:
            raise SecretStoreError("Windows DPAPI ctypes backend unavailable") from exc

        windll = getattr(ctypes, "windll", None)
        if windll is None:
            raise SecretStoreError("Windows DPAPI windll unavailable")

        class _DataBlob(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

        in_buf = ctypes.create_string_buffer(data)
        ent_buf = ctypes.create_string_buffer(_DPAPI_ENTROPY)
        in_blob = _DataBlob(len(data), ctypes.cast(in_buf, ctypes.POINTER(ctypes.c_char)))
        ent_blob = _DataBlob(
            len(_DPAPI_ENTROPY), ctypes.cast(ent_buf, ctypes.POINTER(ctypes.c_char))
        )
        out_blob = _DataBlob()

        ok = windll.crypt32.CryptProtectData(
            ctypes.byref(in_blob),
            "ProjectAiko",
            ctypes.byref(ent_blob),
            None,
            None,
            0x01,  # CRYPTPROTECT_UI_FORBIDDEN
            ctypes.byref(out_blob),
        )
        if not ok:
            raise SecretStoreError("CryptProtectData returned failure")
        try:
            return ctypes.string_at(out_blob.pbData, out_blob.cbData)
        finally:
            windll.kernel32.LocalFree(out_blob.pbData)

    def _dpapi_unprotect(self, blob: bytes) -> bytes:
        try:
            import ctypes
            from ctypes import wintypes
        except Exception as exc:
            raise SecretStoreError("Windows DPAPI ctypes backend unavailable") from exc

        windll = getattr(ctypes, "windll", None)
        if windll is None:
            raise SecretStoreError("Windows DPAPI windll unavailable")

        class _DataBlob(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

        in_buf = ctypes.create_string_buffer(blob)
        ent_buf = ctypes.create_string_buffer(_DPAPI_ENTROPY)
        in_blob = _DataBlob(len(blob), ctypes.cast(in_buf, ctypes.POINTER(ctypes.c_char)))
        ent_blob = _DataBlob(
            len(_DPAPI_ENTROPY), ctypes.cast(ent_buf, ctypes.POINTER(ctypes.c_char))
        )
        out_blob = _DataBlob()

        ok = windll.crypt32.CryptUnprotectData(
            ctypes.byref(in_blob),
            None,
            ctypes.byref(ent_blob),
            None,
            None,
            0x01,
            ctypes.byref(out_blob),
        )
        if not ok:
            raise SecretStoreError("CryptUnprotectData returned failure")
        try:
            return ctypes.string_at(out_blob.pbData, out_blob.cbData)
        finally:
            windll.kernel32.LocalFree(out_blob.pbData)
