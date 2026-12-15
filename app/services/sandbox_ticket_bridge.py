"""Optional local-only HTTP ticket evidence path.

This is deliberately separate from WorkflowService.execute: its approved plan
promises zero network calls. A second approval binds the exact sandbox payload.
The registry is process-local and is not suitable for a public deployment.
"""

from __future__ import annotations

import ipaddress
import json
import re
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from urllib.parse import urlsplit

from app.textutil import canonical_json, sha256_text

KEY_PATTERN = re.compile(r"[A-Za-z0-9._:-]{8,64}\Z")


class SandboxTicketError(ValueError):
    pass


@dataclass
class TicketIntent:
    payload: dict
    bound_hash: str
    approved: bool = False
    key: str | None = None
    ticket_id: str | None = None
    uncertain: bool = False


def _loopback_origin(origin: str) -> str:
    parsed = urlsplit(origin)
    if parsed.scheme != "http" or parsed.username or parsed.password or parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
        raise SandboxTicketError("sandbox origin must be a plain loopback HTTP origin")
    try:
        address = ipaddress.ip_address(parsed.hostname or "")
    except ValueError as exc:
        raise SandboxTicketError("sandbox origin must use a numeric loopback address") from exc
    if not address.is_loopback or parsed.port is None:
        raise SandboxTicketError("sandbox origin must use a numeric loopback address and fixed port")
    return origin.rstrip("/")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        raise SandboxTicketError("sandbox redirect refused")


class SandboxTicketBridge:
    """Explicit second approval for a local synthetic ticket side effect."""

    def __init__(self, workflow, origin: str, *, opener=None) -> None:
        self.workflow = workflow
        self.origin = _loopback_origin(origin)
        self.opener = opener or urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
        self._intents: dict[str, TicketIntent] = {}
        self._lock = threading.RLock()

    def _eligible(self, run_id: str) -> dict:
        # Run the same policy/corpus/manifest checks used by the real mock
        # execution path. A display-only get_run snapshot is insufficient.
        with self.workflow.db.read() as connection:
            run = self.workflow._load_run(connection, run_id)
            plan_record = self.workflow._load_plan(connection, run_id)
            approval_record = self.workflow._load_approval(connection, run_id)
            if run.status != "APPROVED" or plan_record is None or approval_record is None or approval_record.decision != "approve":
                raise SandboxTicketError("original run must have a current approval")
            self.workflow._revalidate_for_action(run, plan_record, self.workflow._load_evidence(connection, run_id))
            self.workflow._require_conflict_review(connection, run)
        detail = self.workflow.get_run(run_id)
        if detail["run"]["status"] != "APPROVED" or detail["approval"] is None:
            raise SandboxTicketError("original run must have a current approval")
        plan = detail.get("plan")
        proposal = detail.get("llm", {}).get("proposal")
        if not plan or detail["approval"]["plan_hash"] != plan["plan_hash"]:
            raise SandboxTicketError("original plan approval mismatch")
        if (not proposal or proposal["decision"] != "ACCEPTED"
                or proposal.get("provider") != "local_openai_compatible"
                or detail["llm"]["mode"] != "local_openai_compatible"):
            raise SandboxTicketError("accepted local-model proposal required")
        if detail.get("integrity_warning") or not detail["audit_chain"]["valid"]:
            raise SandboxTicketError("run integrity check failed")
        if detail["conflict_scope"]["status"] != "REVIEWED":
            raise SandboxTicketError("conflict review is incomplete")
        return detail

    @staticmethod
    def _payload(detail: dict) -> dict:
        claims = detail["llm"]["proposal"]["proposal"]["claims"]
        return {
            "source_run_id": detail["run"]["run_id"],
            "approved_plan_hash": detail["plan"]["plan_hash"],
            "model": detail["llm"]["proposal"]["model"],
            "title": "[합성·로컬 샌드박스] 근거 검토 티켓",
            "claims": claims,
        }

    def prepare(self, run_id: str) -> dict:
        with self._lock:
            detail = self._eligible(run_id)
            payload = self._payload(detail)
            bound_hash = sha256_text(canonical_json(payload))
            current = self._intents.get(run_id)
            if current is None or current.bound_hash != bound_hash:
                current = TicketIntent(payload, bound_hash)
                self._intents[run_id] = current
            return {"payload": current.payload, "bound_hash": current.bound_hash, "approved": current.approved}

    def approve(self, run_id: str, bound_hash: str) -> None:
        with self._lock:
            current = self._intents.get(run_id)
            if current is None or current.bound_hash != bound_hash:
                raise SandboxTicketError("ticket payload changed; prepare and review again")
            detail = self._eligible(run_id)
            if sha256_text(canonical_json(self._payload(detail))) != bound_hash:
                raise SandboxTicketError("ticket source changed; prepare and review again")
            current.approved = True

    def _request(self, method: str, path: str, payload: dict | None = None) -> dict:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(self.origin + path, data=data, method=method, headers={"Content-Type": "application/json"})
        try:
            with self.opener.open(req, timeout=5) as response:
                if response.status not in {200, 201}:
                    raise SandboxTicketError("sandbox returned an unexpected status")
                raw = response.read(65537)
            if len(raw) > 65536:
                raise SandboxTicketError("sandbox response too large")
            return json.loads(raw)
        except urllib.error.HTTPError as exc:
            raise SandboxTicketError(f"sandbox HTTP {exc.code}") from exc

    def execute(self, run_id: str, key: str) -> dict:
        if not KEY_PATTERN.fullmatch(key):
            raise SandboxTicketError("invalid idempotency key")
        with self._lock:
            current = self._intents.get(run_id)
            if current is None or not current.approved:
                raise SandboxTicketError("separate ticket approval required")
            detail = self._eligible(run_id)
            if sha256_text(canonical_json(self._payload(detail))) != current.bound_hash:
                raise SandboxTicketError("ticket source changed; reapproval required")
            if current.key is not None and current.key != key:
                raise SandboxTicketError("different idempotency key refused")
            current.key = key
            if current.ticket_id:
                return {"ticket_id": current.ticket_id, "replayed": True}
            if current.uncertain:
                try:
                    result = self._request("GET", "/tickets/by-key/" + key)
                except (OSError, ValueError):
                    raise SandboxTicketError("outcome uncertain; check sandbox before retry") from None
                current.ticket_id = result["ticket_id"]
                current.uncertain = False
                return {"ticket_id": current.ticket_id, "reconciled": True}
            try:
                result = self._request("POST", "/tickets", {**current.payload, "idempotency_key": key})
            except (OSError, ValueError):
                current.uncertain = True
                raise SandboxTicketError("outcome uncertain; no automatic re-POST") from None
            current.ticket_id = result["ticket_id"]
            return {"ticket_id": current.ticket_id, "replayed": False}
