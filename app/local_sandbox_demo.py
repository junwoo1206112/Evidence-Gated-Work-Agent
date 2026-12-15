"""Opt-in local-only ticket evidence API.

Run with `uvicorn app.local_sandbox_demo:create_app --factory --host 127.0.0.1`.
This factory is never imported by the default Render application.
"""

from __future__ import annotations

import os

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field

from app.main import create_app as create_base_app
from app.services.sandbox_ticket_bridge import SandboxTicketBridge, SandboxTicketError


class TicketApproval(BaseModel):
    bound_hash: str = Field(min_length=64, max_length=64)


class TicketExecution(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=64)


def create_app(settings=None):
    app = create_base_app(settings)
    # Fixed origin: never accept a URL from a model or caller. This is only a
    # local synthetic evidence workflow and has process-local approvals.
    origin = os.getenv("EGWA_LOCAL_TICKET_ORIGIN", "http://127.0.0.1:9009")
    bridge = SandboxTicketBridge(app.state.service, origin)
    app.state.ticket_bridge = bridge

    def local(request: Request):
        if request.client is None or request.client.host not in {"127.0.0.1", "::1", "testclient"}:
            raise HTTPException(403, "local demo only")

    @app.post("/local-sandbox/{run_id}/prepare")
    def prepare(run_id: str, request: Request):
        local(request)
        try:
            return bridge.prepare(run_id)
        except SandboxTicketError as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.post("/local-sandbox/{run_id}/approve")
    def approve(run_id: str, body: TicketApproval, request: Request):
        local(request)
        try:
            bridge.approve(run_id, body.bound_hash)
        except SandboxTicketError as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"approved": True, "bound_hash": body.bound_hash}

    @app.post("/local-sandbox/{run_id}/execute")
    def execute(run_id: str, body: TicketExecution, request: Request):
        local(request)
        try:
            return bridge.execute(run_id, body.idempotency_key)
        except SandboxTicketError as exc:
            raise HTTPException(409, str(exc)) from exc

    return app
