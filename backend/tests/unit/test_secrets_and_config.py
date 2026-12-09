"""Unit tests for secret masking, SecretCipher failure handling, and SettingsStore."""

from __future__ import annotations

import base64
import json

import pytest

from aiko_hub.config.store import ConfigValidationError, SettingsStore
from aiko_hub.contracts.settings import AppSettings, AppSettingsPatch, LlmSettingsPatch
from aiko_hub.paths import AppPaths
from aiko_hub.security.secrets import (
    SecretCipher,
    SecretStoreError,
    is_masked_secret,
    mask_secret,
)


class _DeterministicTestCipher:
    """In-memory reversible test cipher used where OS DLLs are unavailable."""

    PREFIX = "testenc:"

    def encrypt(self, plaintext: str) -> str:
        encoded = base64.b64encode(plaintext.encode("utf-8")).decode("ascii")
        return f"{self.PREFIX}{encoded}"

    def decrypt(self, ciphertext: str) -> str:
        if not ciphertext.startswith(self.PREFIX):
            raise SecretStoreError("Invalid ciphertext prefix")
        raw = ciphertext[len(self.PREFIX) :]
        return base64.b64decode(raw.encode("ascii")).decode("utf-8")


def test_mask_regex_strictly_matches_mask_format_only() -> None:
    assert mask_secret("") == ""
    assert mask_secret("abcd") == "...***"
    assert mask_secret("sk-1234567890") == "sk-1...***"

    assert is_masked_secret("...***") is True
    assert is_masked_secret("sk-1...***") is True
    assert is_masked_secret("aaaa...***") is True

    # Real keys containing '...' MUST NOT be falsely treated as masks!
    assert is_masked_secret("sk-my...real-secret-key") is False
    assert is_masked_secret("12345...***") is False
    assert is_masked_secret("abc...**x") is False


async def test_settings_store_initializes_defaults_and_preserves_masked_secret(
    tmp_paths: AppPaths,
) -> None:
    cipher: SecretCipher = _DeterministicTestCipher()
    store = SettingsStore(paths=tmp_paths, cipher=cipher)

    initial = await store.load()
    assert initial == AppSettings()
    assert tmp_paths.settings_file.exists()

    # Save a real secret + HTTPS remote endpoint
    await store.patch(
        AppSettingsPatch(
            llm=LlmSettingsPatch(
                provider="openai",
                url="https://api.openai.com/v1/chat/completions",
                api_key="sk-real-secret-9999",
            )
        )
    )

    # Disk settings.json MUST NOT contain plaintext API key
    disk_settings = json.loads(tmp_paths.settings_file.read_text(encoding="utf-8"))
    assert disk_settings["llm"]["api_key"] == ""
    assert "sk-real-secret-9999" not in tmp_paths.settings_file.read_text(encoding="utf-8")
    assert "sk-real-secret-9999" not in tmp_paths.secrets_file.read_text(encoding="utf-8")

    # Redacted read masks API key cleanly
    redacted = store.get_redacted()
    assert redacted.llm.api_key == "sk-r...***"
    assert store.get_runtime_settings().llm.api_key == "sk-real-secret-9999"

    # Submitting the masked placeholder back preserves the real secret
    await store.patch(
        AppSettingsPatch(
            llm=LlmSettingsPatch(
                api_key=redacted.llm.api_key,
                model="gpt-4.1",
            )
        )
    )
    assert store.get_runtime_settings().llm.api_key == "sk-real-secret-9999"
    assert store.get_runtime_settings().llm.model == "gpt-4.1"

    # Submitting a genuine key that happens to contain '...' updates the secret instead of ignoring it
    await store.patch(AppSettingsPatch(llm=LlmSettingsPatch(api_key="sk-my...actual-key")))
    assert store.get_runtime_settings().llm.api_key == "sk-my...actual-key"


async def test_settings_store_enforces_https_for_remote_urls(tmp_paths: AppPaths) -> None:
    store = SettingsStore(paths=tmp_paths, cipher=_DeterministicTestCipher())
    await store.load()

    with pytest.raises(ConfigValidationError):
        await store.patch(
            AppSettingsPatch(llm=LlmSettingsPatch(url="http://api.example.com/v1/chat"))
        )

    # Loopback HTTP remains allowed
    updated = await store.patch(
        AppSettingsPatch(llm=LlmSettingsPatch(url="http://127.0.0.1:11434/api/chat"))
    )
    assert updated.llm.url == "http://127.0.0.1:11434/api/chat"


async def test_settings_store_recovers_corrupt_json_by_backing_up(tmp_paths: AppPaths) -> None:
    tmp_paths.ensure_directories()
    tmp_paths.settings_file.write_text("{corrupt json", encoding="utf-8")
    store = SettingsStore(paths=tmp_paths, cipher=_DeterministicTestCipher())

    loaded = await store.load()
    assert loaded == AppSettings()
    backups = list(tmp_paths.data_dir.glob("settings.json.corrupt.*"))
    assert len(backups) == 1
