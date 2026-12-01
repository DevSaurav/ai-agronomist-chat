"""FastAPI app: farmer chat, agronomist review queue, knowledge-base ingest."""
import hmac
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .agent import Agent
from .config import Settings, get_settings
from .db import Database
from .kb import KnowledgeBase
from .llm import get_llm

MAX_MESSAGES_PER_HOUR = 30


class NewConversation(BaseModel):
    farmer_name: str = Field(min_length=1, max_length=80)
    crop: str = Field(min_length=1, max_length=40)


class NewMessage(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


class Approval(BaseModel):
    reply: str = Field(min_length=1, max_length=4000)
    agronomist: str = Field(min_length=1, max_length=80)


class Rejection(BaseModel):
    agronomist: str = Field(min_length=1, max_length=80)


def create_app(settings: Settings | None = None, agent: Agent | None = None) -> FastAPI:
    settings = settings or get_settings()
    db = Database(settings.db_path)
    kb = KnowledgeBase(settings)
    agent = agent or Agent(settings, kb, get_llm(settings))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if not kb.store.get(limit=1).get("ids"):
            kb.ingest()
        yield

    app = FastAPI(title="Agronomist Chat Assist", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-Reviewer-Key"],
    )

    def require_reviewer(x_reviewer_key: str = Header(default="")):
        if not hmac.compare_digest(x_reviewer_key, settings.reviewer_key):
            raise HTTPException(status_code=401, detail="Reviewer key required")

    @app.get("/api/health")
    def health():
        return {"status": "ok", "provider": settings.provider}

    # ---- farmer side ---------------------------------------------------
    @app.post("/api/conversations")
    def start_conversation(body: NewConversation):
        return {"id": db.create_conversation(body.farmer_name.strip(), body.crop.strip())}

    @app.get("/api/conversations/{conv_id}/messages")
    def farmer_messages(conv_id: int):
        if not db.get_conversation(conv_id):
            raise HTTPException(404, "Conversation not found")
        return db.farmer_view(conv_id)

    @app.post("/api/conversations/{conv_id}/messages")
    def send_message(conv_id: int, body: NewMessage):
        conv = db.get_conversation(conv_id)
        if not conv:
            raise HTTPException(404, "Conversation not found")
        since = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(timespec="seconds")
        if db.count_recent_farmer_messages(conv_id, since) >= MAX_MESSAGES_PER_HOUR:
            raise HTTPException(429, "Too many messages. Please try again later.")
        db.add_farmer_message(conv_id, body.body.strip())
        result = agent.run(body.body.strip(), conv["crop"])
        db.add_ai_message(conv_id, result)  # saved as a draft: the farmer cannot see it yet
        return db.farmer_view(conv_id)

    # ---- agronomist side -------------------------------------------------
    @app.get("/api/reviews", dependencies=[Depends(require_reviewer)])
    def reviews():
        return db.review_queue()

    @app.post("/api/reviews/{msg_id}/approve", dependencies=[Depends(require_reviewer)])
    def approve(msg_id: int, body: Approval):
        msg = db.get_message(msg_id)
        if not msg or msg["status"] not in ("draft", "needs_agronomist"):
            raise HTTPException(404, "No pending draft with that id")
        edited = body.reply.strip() != msg["body"].strip()
        db.decide(msg_id, "approved", body.reply.strip(), body.agronomist.strip(), edited)
        return {"status": "approved"}

    @app.post("/api/reviews/{msg_id}/reject", dependencies=[Depends(require_reviewer)])
    def reject(msg_id: int, body: Rejection):
        msg = db.get_message(msg_id)
        if not msg or msg["status"] not in ("draft", "needs_agronomist"):
            raise HTTPException(404, "No pending draft with that id")
        db.decide(msg_id, "rejected", None, body.agronomist.strip(), False)
        return {"status": "rejected"}

    @app.post("/api/kb/ingest", dependencies=[Depends(require_reviewer)])
    def ingest():
        return {"chunks": kb.ingest()}

    return app
