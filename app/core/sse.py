"""
Server-Sent Events (SSE) formatting and streaming helpers.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Callable, Coroutine
from typing import Any

from fastapi import Request

SSE_HEADERS: dict[str, str] = {
    "Cache-Control": "no-cache",
    "X-Accel-Buffering": "no",
    "Connection": "keep-alive",
}


def format_sse_event(event_type: str, data: dict[str, Any] | None = None) -> str:
    """Format a structured JSON SSE envelope with `event:` and `data:` lines."""
    payload: dict[str, Any] = {"type": event_type, **(data or {})}
    return f"event: {event_type}\ndata: {json.dumps(payload)}\n\n"


async def run_cancellable_with_disconnect(
    coro_fn: Callable[[], Coroutine[Any, Any, Any]],
    request: Request,
    poll_interval: float = 0.05,
) -> tuple[bool, Any]:
    """
    Execute an async operation inside a Task while polling for client disconnect.

    Returns (disconnected, result). If the client disconnects mid-flight, cancels
    the pending LLM task immediately to avoid wasting local GPU/CPU cycles.
    """
    task: asyncio.Task[Any] = asyncio.create_task(coro_fn())
    try:
        while not task.done():
            if await request.is_disconnected():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
                return True, None
            done, _ = await asyncio.wait({task}, timeout=poll_interval)
            if done:
                break
        return False, await task
    except asyncio.CancelledError:
        task.cancel()
        raise


async def stream_llm_chunks(
    chunk_iter: AsyncIterator[str],
    request: Request,
) -> AsyncIterator[str]:
    """Yield chunks from an AsyncIterator while aborting cleanly on client disconnect."""
    try:
        async for chunk in chunk_iter:
            if await request.is_disconnected():
                break
            yield chunk
    finally:
        aclose = getattr(chunk_iter, "aclose", None)
        if callable(aclose):
            await aclose()
