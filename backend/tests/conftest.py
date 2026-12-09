"""Shared pytest fixtures for Core Spine unit, contract, and integration tests."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from aiko_hub.paths import AppPaths

if TYPE_CHECKING:
    from aiko_hub.container import AppContainer


@pytest.fixture
def tmp_paths(tmp_path: Path) -> AppPaths:
    """Isolated runtime directories independent of working directory."""
    return AppPaths.from_root(tmp_path / "aiko_data")


@pytest.fixture
async def app_container(tmp_paths: AppPaths) -> AsyncIterator[AppContainer]:
    """Boot and cleanly tear down a full AppContainer against temp storage."""
    from aiko_hub.container import AppContainer

    container = AppContainer.create(paths=tmp_paths)
    await container.startup()
    try:
        yield container
    finally:
        await container.shutdown()
