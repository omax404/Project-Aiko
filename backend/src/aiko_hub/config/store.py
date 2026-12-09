"""Single atomic AppSettings store pairing JSON settings with OS-encrypted secrets."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import tempfile
import time
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from aiko_hub.contracts.settings import AppSettings, AppSettingsPatch
from aiko_hub.paths import AppPaths
from aiko_hub.security.secrets import (
    SecretCipher,
    SecretStoreError,
    is_masked_secret,
    mask_secret,
)
from aiko_hub.security.ssrf import SsrfBlockedError, validate_llm_endpoint_url

logger = logging.getLogger(__name__)


class ConfigValidationError(ValueError):
    """Raised when a settings update fails contract or URL security validation."""


def _atomic_write_json(target: Path, payload: dict[str, Any], *, mode: int = 0o600) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, indent=2, ensure_ascii=False)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", dir=target.parent)
    try:
        os.chmod(tmp_name, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, target)
    except Exception:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def _deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, val in patch.items():
        if isinstance(val, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], val)
        else:
            merged[key] = val
    return merged


class SettingsStore:
    """Thread/async-safe single source of truth for AppSettings and encrypted API keys."""

    def __init__(self, paths: AppPaths, cipher: SecretCipher) -> None:
        self._paths = paths
        self._cipher = cipher
        self._lock = asyncio.Lock()
        self._settings = AppSettings()
        self._api_key_plain = ""

    async def load(self) -> AppSettings:
        """Load or initialize settings.json + encrypted secrets cleanly."""
        async with self._lock:
            return self._load_sync()

    async def reload(self) -> AppSettings:
        """Reload configuration and encrypted secrets from disk."""
        return await self.load()

    def get_redacted(self) -> AppSettings:
        """Return settings copy safe for UI/API responses with masked secret strings."""
        data = self._settings.model_dump()
        data["llm"]["api_key"] = mask_secret(self._api_key_plain)
        return AppSettings.model_validate(data)

    def get_runtime_settings(self) -> AppSettings:
        """Return internal settings including plaintext API key (never log or expose)."""
        data = self._settings.model_dump()
        data["llm"]["api_key"] = self._api_key_plain
        return AppSettings.model_validate(data)

    async def patch(self, patch_model: AppSettingsPatch) -> AppSettings:
        """Validate, merge, encrypt secrets, and atomically persist updated settings."""
        async with self._lock:
            patch_dict = patch_model.model_dump(exclude_unset=True, exclude_none=True)
            llm_patch = patch_dict.get("llm")
            next_api_key = self._api_key_plain
            if isinstance(llm_patch, dict) and "api_key" in llm_patch:
                submitted = str(llm_patch["api_key"])
                if submitted == "":
                    next_api_key = ""
                elif not is_masked_secret(submitted):
                    next_api_key = submitted
                # Never write raw or masked key inside settings.json
                llm_patch["api_key"] = ""

            merged = _deep_merge(self._settings.model_dump(), patch_dict)
            merged["llm"]["api_key"] = ""
            try:
                candidate = AppSettings.model_validate(merged)
                validate_llm_endpoint_url(candidate.llm.url)
            except (ValidationError, SsrfBlockedError) as exc:
                raise ConfigValidationError(str(exc)) from exc

            # Encrypt secret before committing settings.json
            if next_api_key:
                encrypted = self._cipher.encrypt(next_api_key)
                _atomic_write_json(self._paths.secrets_file, {"llm.api_key": encrypted})
            elif self._paths.secrets_file.exists():
                _atomic_write_json(self._paths.secrets_file, {})

            _atomic_write_json(self._paths.settings_file, candidate.model_dump(), mode=0o644)
            self._settings = candidate
            self._api_key_plain = next_api_key
            return self.get_redacted()

    def _load_sync(self) -> AppSettings:
        self._paths.ensure_directories()
        loaded = AppSettings()
        if self._paths.settings_file.exists():
            try:
                raw_obj = json.loads(self._paths.settings_file.read_text(encoding="utf-8"))
                if isinstance(raw_obj, dict) and isinstance(raw_obj.get("llm"), dict):
                    raw_obj["llm"]["api_key"] = ""
                loaded = AppSettings.model_validate(raw_obj)
                validate_llm_endpoint_url(loaded.llm.url)
            except (json.JSONDecodeError, ValidationError, SsrfBlockedError) as exc:
                backup = self._paths.data_dir / f"settings.json.corrupt.{int(time.time())}"
                with contextlib.suppress(OSError):
                    os.replace(self._paths.settings_file, backup)
                logger.warning(
                    "Corrupt or invalid settings.json backed up to %s (%s); restoring defaults",
                    backup.name,
                    type(exc).__name__,
                )
                loaded = AppSettings()
                _atomic_write_json(self._paths.settings_file, loaded.model_dump(), mode=0o644)
        else:
            _atomic_write_json(self._paths.settings_file, loaded.model_dump(), mode=0o644)

        plain_key = ""
        if self._paths.secrets_file.exists():
            try:
                sec_obj = json.loads(self._paths.secrets_file.read_text(encoding="utf-8"))
                enc_val = sec_obj.get("llm.api_key", "") if isinstance(sec_obj, dict) else ""
                if isinstance(enc_val, str) and enc_val:
                    plain_key = self._cipher.decrypt(enc_val)
            except (json.JSONDecodeError, SecretStoreError) as exc:
                logger.warning("Encrypted secret store unreadable (%s); secret cleared", exc)
                plain_key = ""

        self._settings = loaded
        self._api_key_plain = plain_key
        return self.get_redacted()
