"""CLI entrypoint (`python -m aiko_hub`) for Project Aiko v3 Neural Hub."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
from collections.abc import Sequence


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse CWD-independent CLI launch options."""
    parser = argparse.ArgumentParser(prog="aiko_hub", description="Project Aiko v3 Neural Hub")
    parser.add_argument("--data-dir", default=None, help="Override runtime data directory")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=None, help="Explicit port (auto 8000-8049)")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the Aiko Neural Hub event loop cleanly until interrupted."""
    from aiko_hub.api.server import serve_hub

    args = parse_args(argv)
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(serve_hub(data_dir=args.data_dir, host=args.host, port=args.port))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
