from contextlib import asynccontextmanager
from typing import Annotated
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from app.agent import Agent
from app.auth import Principal
from app.config import Settings
from app.limiting import InMemoryRateLimiter
from app.logging_config import configure_logging
from app.tools import ToolError, Tools

logger = configure_logging()


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4_000)


class ChatResponse(BaseModel):
    reply: str
    tool_calls: list[dict[str, object]]


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings.from_env()
    limiter = InMemoryRateLimiter(config.rate_limit_requests, config.rate_limit_window_seconds)
    agent = Agent(Tools(config.sandbox_dir))

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        try:
            config.validate()
        except ValueError as exc:
            logger.error("invalid_configuration")
            raise RuntimeError("JWT_SECRET must be configured with at least 32 bytes") from exc
        config.sandbox_dir.mkdir(parents=True, exist_ok=True)
        yield

    app = FastAPI(title="Adish AI Secure Tool-Calling Agent", lifespan=lifespan)
    app.state.settings = config

    async def authenticated_principal(request: Request) -> Principal:
        try:
            from app.auth import decode_token

            auth = request.headers.get("authorization", "")
            scheme, _, token = auth.partition(" ")
            if scheme.lower() != "bearer" or not token:
                raise HTTPException(status_code=401, detail="Bearer token required")
            return decode_token(token, config)
        except ValueError:
            raise HTTPException(status_code=503, detail="Authentication is not configured") from None

    @app.post("/chat", response_model=ChatResponse)
    async def chat(
        body: ChatRequest,
        principal: Annotated[Principal, Depends(authenticated_principal)],
    ) -> ChatResponse:
        await limiter.check(principal.user_id)
        request_id = str(uuid4())
        try:
            reply, tool_calls = agent.run(body.message, principal.role)
        except ToolError as exc:
            logger.info(
                "chat_rejected",
                extra={
                    "request_id": request_id,
                    "user_id": principal.user_id,
                    "status_code": exc.status_code,
                },
            )
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from None
        except HTTPException as exc:
            logger.info(
                "chat_rejected",
                extra={
                    "request_id": request_id,
                    "user_id": principal.user_id,
                    "status_code": exc.status_code,
                },
            )
            raise

        logger.info(
            "chat_completed",
            extra={
                "request_id": request_id,
                "user_id": principal.user_id,
                "status_code": 200,
                "tool_name": tool_calls[0]["name"] if tool_calls else "none",
            },
        )
        return ChatResponse(reply=reply, tool_calls=tool_calls)

    return app


app = create_app()
