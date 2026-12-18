from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.core.logging import get_logger
from app.core.security import get_current_user_id
from app.core.sse import SSE_HEADERS, format_sse_event, stream_llm_chunks
from app.schemas.schemas import ChatRequest, ChatResponse
from app.services.chat_service import chat_service

logger = get_logger(__name__)

router = APIRouter()

AuthUserId = Annotated[str | None, Depends(get_current_user_id)]


@router.post("/", tags=["Chat"], response_model=ChatResponse)
async def chat(
    req: ChatRequest,
    auth_user_id: AuthUserId,  # noqa: ARG001
) -> ChatResponse:
    logger.info(f"Chat request → model={req.model}")
    try:
        response = await chat_service.chat(
            message=req.message,
            model=req.model,
            system_prompt=req.system_prompt,
            temperature=req.temperature,
        )
        return ChatResponse(response=response)
    except Exception as e:
        logger.error(f"Error in chat endpoint: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.post("/stream", tags=["Chat"])
async def stream_chat(
    req: ChatRequest,
    request: Request,
    auth_user_id: AuthUserId,  # noqa: ARG001
) -> StreamingResponse:
    """Stream Loom AI assistant responses token-by-token via Server-Sent Events."""
    logger.info(f"Chat stream request → model={req.model}")

    async def _event_stream() -> AsyncIterator[str]:
        yield format_sse_event("started", {"chat_id": req.chat_id})
        chunks: list[str] = []
        try:
            async for delta in stream_llm_chunks(
                chat_service.stream_chat(
                    message=req.message,
                    model=req.model,
                    system_prompt=req.system_prompt,
                    temperature=req.temperature,
                ),
                request,
            ):
                chunks.append(delta)
                yield format_sse_event("chunk", {"delta": delta})

            if await request.is_disconnected():
                return

            full_text = "".join(chunks)
            yield format_sse_event("complete", {"response": full_text})
            yield format_sse_event("done", {"response": full_text})
        except Exception as e:
            logger.error(f"Error in chat stream endpoint: {e}")
            yield format_sse_event("error", {"error": str(e)})

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )
