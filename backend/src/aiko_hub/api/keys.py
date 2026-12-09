"""Typed aiohttp AppKeys avoiding untyped string keys or module globals."""

from __future__ import annotations

from typing import TYPE_CHECKING

from aiohttp import web

if TYPE_CHECKING:
    from aiko_hub.container import AppContainer

CONTAINER_KEY: web.AppKey[AppContainer] = web.AppKey("container")
