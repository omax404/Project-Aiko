"""Bounded asyncio.Queue write-behind worker for non-blocking persistence."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable

logger = logging.getLogger("aiko_hub.write_queue")

WriteOp = Callable[[], Awaitable[None]]


class WriteQueue:
    """Serialized non-blocking write-behind worker drained cleanly on shutdown."""

    def __init__(self, maxsize: int = 1024) -> None:
        self._queue: asyncio.Queue[tuple[WriteOp, asyncio.Future[None] | None]] = asyncio.Queue(
            maxsize=maxsize
        )
        self._worker_task: asyncio.Task[None] | None = None
        self._stopped = False

    @property
    def pending_count(self) -> int:
        return self._queue.qsize()

    @property
    def is_running(self) -> bool:
        return not self._stopped and self._worker_task is not None and not self._worker_task.done()

    def start(self) -> None:
        """Start background queue consumer task if not running."""
        if self._worker_task is not None and not self._worker_task.done():
            return
        self._stopped = False
        self._worker_task = asyncio.create_task(self._run(), name="aiko:write_queue")

    async def enqueue(self, op: WriteOp, *, wait: bool = False) -> None:
        """Enqueue a persistence coroutine without blocking active request handlers."""
        if self._stopped:
            raise RuntimeError("WriteQueue has been stopped")
        self.start()
        fut: asyncio.Future[None] | None = None
        if wait:
            fut = asyncio.get_running_loop().create_future()
        await self._queue.put((op, fut))
        if fut is not None:
            await fut

    async def flush(self) -> None:
        """Wait until all currently queued write operations complete."""
        await self._queue.join()

    async def stop(self) -> None:
        """Flush queued writes and cancel the worker cleanly."""
        self._stopped = True
        if self._worker_task is None:
            return
        await self._queue.join()
        self._worker_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self._worker_task
        self._worker_task = None

    async def _run(self) -> None:
        while True:
            op, fut = await self._queue.get()
            try:
                await op()
                if fut is not None and not fut.done():
                    fut.set_result(None)
            except Exception as exc:
                logger.exception("WriteQueue operation failed: %s", type(exc).__name__)
                if fut is not None and not fut.done():
                    fut.set_exception(exc)
            finally:
                self._queue.task_done()
