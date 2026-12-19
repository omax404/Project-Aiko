"""aiohttp application assembly, deterministic port binding, and graceful runtime."""

from __future__ import annotations

import asyncio
import json
import os
import socket
import tempfile
from pathlib import Path

from aiohttp import web

from aiko_hub.api.keys import CONTAINER_KEY
from aiko_hub.api.middleware import (
    create_auth_middleware,
    create_cors_middleware,
    create_error_middleware,
)
from aiko_hub.api.routes_actions import register_action_routes
from aiko_hub.api.routes_media import register_media_routes
from aiko_hub.api.routes_memories import register_memory_routes
from aiko_hub.api.routes_sessions import register_session_routes
from aiko_hub.api.routes_settings import register_settings_routes
from aiko_hub.api.routes_system import register_system_routes
from aiko_hub.api.routes_voice import register_voice_routes
from aiko_hub.api.websocket import WsSessionHub
from aiko_hub.container import AppContainer
from aiko_hub.logging import configure_logging
from aiko_hub.paths import AppPaths


def find_available_port(
    *, host: str = "127.0.0.1", start_port: int = 8000, end_port: int = 8049
) -> int:
    """Scan [start_port, end_port] and return the first free local TCP port."""
    for port in range(start_port, end_port + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            try:
                probe.bind((host, port))
            except OSError:
                continue
            return port
    raise RuntimeError(f"No available TCP ports in range {start_port}..{end_port}")


def write_port_file(port_file: Path, *, host: str, port: int) -> None:
    """Atomically publish the bound port metadata file for local Tauri IPC discovery."""
    port_file.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(
        {"host": host, "port": port, "pid": os.getpid(), "version": "3.0.0"},
        indent=2,
    )
    fd, tmp_name = tempfile.mkstemp(prefix=f".{port_file.name}.", dir=port_file.parent)
    try:
        os.chmod(tmp_name, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, port_file)
    except Exception:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def create_app(
    container: AppContainer,
    *,
    ws_auth_timeout: float = 5.0,
) -> web.Application:
    """Assemble aiohttp Application with ordered middleware and explicit container wiring."""
    app = web.Application(
        middlewares=[
            create_error_middleware(),
            create_cors_middleware(),
            create_auth_middleware(container.auth),
        ]
    )
    app[CONTAINER_KEY] = container
    ws_hub = WsSessionHub(auth_timeout_seconds=ws_auth_timeout)
    container.proactive.set_broadcast(ws_hub.broadcast_envelope)
    container.add_shutdown_hook(ws_hub.shutdown_all)

    register_system_routes(app)
    register_settings_routes(app)
    register_media_routes(app)
    register_action_routes(app)
    register_session_routes(app)
    register_memory_routes(app)
    register_voice_routes(app)
    app.router.add_get("/ws", ws_hub.handle_ws)
    return app


async def serve_hub(
    *,
    data_dir: Path | str | None = None,
    host: str = "127.0.0.1",
    port: int | None = None,
) -> None:
    """Boot AppContainer, bind HTTP/WS server on 127.0.0.1, and block until stopped."""
    configure_logging()
    paths = AppPaths.resolve(data_dir)
    chosen_port = port if port is not None else find_available_port(host=host)
    container = AppContainer.create(paths=paths, hub_port=chosen_port)
    await container.startup()
    app = create_app(container)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host=host, port=chosen_port)
    await site.start()
    write_port_file(paths.port_file, host=host, port=chosen_port)

    stop_event = asyncio.Event()
    try:
        await stop_event.wait()
    except asyncio.CancelledError:
        raise
    finally:
        await runner.cleanup()
        await container.shutdown()
