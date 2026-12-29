"""Web server: the demo website, the chat widget and the chat API."""
import asyncio
import logging
import os
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from .ai import ai_from_settings
from .answer import Answerer
from .knowledge import Knowledge
from .store import Store

ROOT = Path(__file__).resolve().parent.parent
RETRY_SECONDS = 60
log = logging.getLogger("chatbot")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


class ChatIn(BaseModel):
    session_id: UUID
    message: str = Field(max_length=1000)

    @field_validator("message")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message is empty")
        return value.strip()


class EnquiryIn(BaseModel):
    enquiry_id: UUID
    session_id: UUID
    name: str = Field(max_length=100, pattern=r"\S")
    contact: str = Field(max_length=200, pattern=r"\S@\S|(\d\D*){7}")
    details: str = Field(default="", max_length=1000)


class RateLimit:
    """Protects the owner's AI bill: a set number of requests per visitor per window."""

    def __init__(self, allowed: int, seconds: int):
        self.allowed, self.seconds = allowed, seconds
        self._seen: dict[str, deque] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def check(self, key: str) -> None:
        async with self._lock:
            oldest = time.monotonic() - self.seconds
            for name in [n for n, times in self._seen.items() if times[-1] < oldest]:
                del self._seen[name]
            times = self._seen[key]
            while times and times[0] < oldest:
                times.popleft()
            if len(times) >= self.allowed:
                raise HTTPException(429, "Too many messages. Please wait a few minutes, or call 555-0142.")
            times.append(time.monotonic())


def create_app(answerer: Answerer | None = None, store: Store | None = None, webhook: str | None = None,
               http: httpx.AsyncClient | None = None) -> FastAPI:
    load_dotenv(ROOT / ".env")
    answerer = answerer or Answerer(Knowledge(ROOT / "docs"), ai_from_settings())
    store = store or Store(ROOT / "data" / "chatbot.db")
    webhook = os.getenv("ENQUIRY_WEBHOOK_URL", "") if webhook is None else webhook
    secret = os.getenv("ENQUIRY_WEBHOOK_SECRET", "")
    http = http or httpx.AsyncClient(timeout=10)
    chat_limit, enquiry_limit = RateLimit(30, 300), RateLimit(5, 300)
    delivering = asyncio.Lock()

    async def deliver() -> None:
        """Send saved enquiries to n8n. Failed ones stay saved and are tried again."""
        if not webhook:
            return
        async with delivering:
            for row in await run_in_threadpool(store.undelivered):
                body = {k: row[k] for k in ("id", "session_id", "name", "contact", "details", "created_at")}
                error = ""
                try:
                    response = await http.post(webhook, json=body, headers={"X-Webhook-Secret": secret})
                    response.raise_for_status()
                except httpx.HTTPError as problem:
                    error = f"{type(problem).__name__}: {problem}"[:300]
                    log.warning("Enquiry %s was not delivered: %s", row["id"], error)
                await run_in_threadpool(store.mark, row["id"], error)

    async def keep_delivering() -> None:
        while True:
            try:
                await deliver()
            except Exception:
                log.exception("Delivery check failed")
            await asyncio.sleep(RETRY_SECONDS)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        log.info("Answers from: %s", answerer.ai.model if answerer.ai else "quotes only, no AI key set")
        app.state.retry = asyncio.create_task(keep_delivering())
        yield
        app.state.retry.cancel()
        await http.aclose()
        store.close()

    app = FastAPI(title="Support chatbot demo", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.deliver = deliver
    origins = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()]
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"],
                           allow_headers=["Content-Type"])

    def visitor(request: Request) -> str:
        return request.client.host if request.client else "unknown"

    @app.post("/api/chat")
    async def chat(body: ChatIn, request: Request):
        await chat_limit.check(visitor(request))

        def work():
            session = str(body.session_id)
            reply = answerer.reply(body.message, store.history(session))
            store.add_turn(session, body.message, reply)
            return reply

        reply = await run_in_threadpool(work)
        return {
            "reply": reply.text,
            "handoff": reply.handoff,
            "sources": [{"id": s.id, "label": f"{s.document}: {s.title}"} for s in reply.sources],
        }

    @app.post("/api/enquiry")
    async def enquiry(body: EnquiryIn, request: Request):
        await enquiry_limit.check(visitor(request))
        added = await run_in_threadpool(
            store.add_enquiry, str(body.enquiry_id), str(body.session_id),
            body.name.strip(), body.contact.strip(), body.details.strip(),
        )
        if added:
            app.state.delivery = asyncio.create_task(deliver())  # the customer does not wait for n8n
        return {"saved": True}

    @app.get("/api/info")
    def info():
        answerer.knowledge.refresh()
        return {"mode": answerer.mode, "sections": [vars(s) for s in answerer.knowledge.sections]}

    @app.get("/")
    def home():
        return FileResponse(ROOT / "static" / "index.html")

    app.mount("/", StaticFiles(directory=ROOT / "static"))
    return app
