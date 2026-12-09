"""Working-directory-independent runtime path resolution for Project Aiko."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from platformdirs import user_data_dir

_APP_NAME = "AikoDesktop"
_APP_AUTHOR = "ProjectAiko"


@dataclass(frozen=True, slots=True)
class AppPaths:
    """Resolved absolute directories and files for a single hub instance."""

    data_dir: Path
    settings_file: Path
    secrets_file: Path
    fernet_key_file: Path
    local_token_file: Path
    port_file: Path
    database_file: Path
    uploads_dir: Path
    sandbox_dir: Path
    logs_dir: Path

    @classmethod
    def resolve(cls, explicit_data_dir: Path | str | None = None) -> AppPaths:
        """Resolve runtime paths from explicit arg, AIKO_DATA_DIR, or platformdirs."""
        raw = explicit_data_dir or os.environ.get("AIKO_DATA_DIR")
        root = (
            Path(raw).expanduser().resolve()
            if raw
            else Path(user_data_dir(_APP_NAME, _APP_AUTHOR)).resolve()
        )
        return cls.from_root(root)

    @classmethod
    def from_root(cls, root: Path) -> AppPaths:
        """Build paths anchored at an explicit resolved root directory."""
        resolved = root.resolve()
        return cls(
            data_dir=resolved,
            settings_file=resolved / "settings.json",
            secrets_file=resolved / ".aiko_secrets.json",
            fernet_key_file=resolved / ".aiko_config_key",
            local_token_file=resolved / "local_token.txt",
            port_file=resolved / "port.json",
            database_file=resolved / "aiko.db",
            uploads_dir=resolved / "uploads",
            sandbox_dir=resolved / "sandbox",
            logs_dir=resolved / "logs",
        )

    def ensure_directories(self) -> None:
        """Create required runtime directories safely."""
        for directory in (self.data_dir, self.uploads_dir, self.sandbox_dir, self.logs_dir):
            directory.mkdir(parents=True, exist_ok=True)
