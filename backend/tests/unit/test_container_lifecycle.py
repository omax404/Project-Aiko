"""Unit tests for explicit AppContainer startup, shutdown, and isolation."""

from __future__ import annotations

import base64
import logging
from pathlib import Path

from aiko_hub.__main__ import parse_args
from aiko_hub.container import AppContainer
from aiko_hub.logging import configure_logging
from aiko_hub.paths import AppPaths


class _StubCipher:
    def encrypt(self, plaintext: str) -> str:
        return base64.b64encode(plaintext.encode("utf-8")).decode("ascii")

    def decrypt(self, ciphertext: str) -> str:
        return base64.b64decode(ciphertext.encode("ascii")).decode("utf-8")


async def test_app_container_lifecycle_writes_owner_token_and_drains_cleanly(
    tmp_paths: AppPaths,
) -> None:
    container = AppContainer.create(paths=tmp_paths, cipher=_StubCipher(), hub_port=8012)
    await container.startup()
    try:
        assert container.hub_port == 8012
        assert container.db.is_connected is True
        assert container.write_queue.is_running is True
        assert tmp_paths.settings_file.exists()
        assert tmp_paths.local_token_file.exists()

        raw_tok = tmp_paths.local_token_file.read_text(encoding="utf-8")
        claim = container.auth.verify_token(raw_tok)
        assert claim.is_admin is True
        assert claim.token_type == "desktop_owner"

        hook_called = False

        async def _cleanup() -> None:
            nonlocal hook_called
            hook_called = True

        container.add_shutdown_hook(_cleanup)
    finally:
        await container.shutdown()

    assert hook_called is True
    assert container.db.is_connected is False
    assert container.write_queue.is_running is False
    assert not tmp_paths.local_token_file.exists()


def test_cli_parse_args_and_logging_configuration(tmp_path: Path) -> None:
    target = str(tmp_path / "aiko")
    parsed = parse_args(["--data-dir", target, "--host", "127.0.0.1", "--port", "8015"])
    assert parsed.data_dir == target
    assert parsed.host == "127.0.0.1"
    assert parsed.port == 8015

    redactor = configure_logging(level=logging.INFO)
    rec = logging.LogRecord(
        name="aiko_hub.cli",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="token check %(tok)s",
        args=({"tok": "Bearer my-secret"},),
        exc_info=None,
    )
    assert redactor.filter(rec) is True
    assert "my-secret" not in str(rec.args)
