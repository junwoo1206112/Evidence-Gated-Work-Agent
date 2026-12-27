"""Ephemeral synthetic ticket sink. Run only on 127.0.0.1, never publicly."""

from __future__ import annotations

import threading
import uuid

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from app.services.sandbox_ticket_bridge import KEY_PATTERN
from app.textutil import canonical_json


class TicketRequest(BaseModel):
    source_run_id: str = Field(min_length=8, max_length=100)
    approved_plan_hash: str = Field(min_length=64, max_length=64)
    model: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=120)
    claims: list[dict] = Field(min_length=1, max_length=5)
    idempotency_key: str = Field(min_length=8, max_length=64)


def create_app(allowed_hosts: frozenset[str] = frozenset()) -> FastAPI:
    """Ephemeral synthetic ticket sink. Run only on 127.0.0.1, never publicly.

    ``allowed_hosts`` exists so tests using ASGI test clients can inject
    their synthetic host; shipped code never adds test hosts on its own.
    """
    app = FastAPI(title="Local synthetic ticket sink", docs_url=None, redoc_url=None)
    by_key: dict[str, dict] = {}
    by_id: dict[str, dict] = {}
    lock = threading.Lock()
    loopback = {"127.0.0.1", "::1"} | set(allowed_hosts)

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        if request.client is None or request.client.host not in loopback:
            raise HTTPException(403, "loopback only")
        return await call_next(request)

    @app.post("/tickets", status_code=201)
    def create_ticket(body: TicketRequest):
        if not KEY_PATTERN.fullmatch(body.idempotency_key):
            raise HTTPException(422, "invalid idempotency key")
        with lock:
            old = by_key.get(body.idempotency_key)
            if old:
                if canonical_json({k: v for k, v in old.items() if k != "ticket_id"}) != canonical_json(body.model_dump()):
                    raise HTTPException(409, "idempotency key conflict")
                return old
            ticket = {"ticket_id": str(uuid.uuid4()), **body.model_dump()}
            by_key[body.idempotency_key] = ticket
            by_id[ticket["ticket_id"]] = ticket
            return ticket

    @app.get("/tickets/by-key/{key}")
    def get_by_key(key: str):
        if key not in by_key:
            raise HTTPException(404, "ticket not found")
        return by_key[key]

    @app.get("/tickets/{ticket_id}")
    def get_ticket(ticket_id: str):
        if ticket_id not in by_id:
            raise HTTPException(404, "ticket not found")
        return by_id[ticket_id]

    return app
