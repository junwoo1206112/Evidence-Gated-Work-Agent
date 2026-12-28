"""Optional, non-authoritative LLM proposal adapter.

This module deliberately has no access to plans, approvals, executions, or the
database.  It can propose text only after the deterministic EvidenceGate has
already selected public evidence.  A deterministic verifier decides whether the
proposal may be displayed as grounded or must be held for review.
"""
from __future__ import annotations

import http.client
import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from hashlib import sha256
from typing import Any, Protocol

from app.config import Settings
from app.domain.models import EvidenceRecord
from app.textutil import normalize_text

MAX_PROVIDER_RESPONSE_BYTES = 1_048_576


@dataclass(frozen=True)
class ProposalResult:
    provider: str
    model: str
    decision: str
    hold_reason: str | None
    proposal: dict[str, Any] | None
    input_sha256: str | None
    output_sha256: str | None


class ProposalProvider(Protocol):
    provider_name: str
    model: str

    def propose(self, request: str, evidence: list[EvidenceRecord]) -> ProposalResult: ...


class DisabledProposalProvider:
    provider_name = "disabled"
    model = "none"

    def propose(self, request: str, evidence: list[EvidenceRecord]) -> ProposalResult:
        return ProposalResult(self.provider_name, self.model, "UNAVAILABLE", "llm_disabled", None, None, None)


class _DenyRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Following a redirect would forward the Authorization header to an
        # arbitrary origin, so redirects fail closed instead.
        raise urllib.error.HTTPError(req.full_url, code, "redirect blocked", headers, fp)


def _hardened_opener() -> urllib.request.OpenerDirector:
    """No environment proxies, no redirects; the configured endpoint only."""
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), _DenyRedirect())


class OpenAICompatibleProposalProvider:
    """Small stdlib client; the API key is never persisted or returned."""

    provider_name = "openai_compatible"

    def __init__(self, settings: Settings) -> None:
        self.model = settings.llm_model
        self._api_key = settings.llm_api_key
        self._base_url = settings.llm_base_url
        self._timeout = max(1.0, min(float(settings.llm_timeout_seconds), 30.0))
        self._opener = _hardened_opener()

    def _available(self) -> bool:
        return bool(self._api_key)

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}

    def _open(self, request_obj):
        return self._opener.open(request_obj, timeout=self._timeout)  # nosec B310 - configured provider

    def propose(self, request: str, evidence: list[EvidenceRecord]) -> ProposalResult:
        if not self._available():
            return ProposalResult(self.provider_name, self.model, "UNAVAILABLE", "api_key_missing", None, None, None)
        payload = self._payload(request, evidence)
        input_hash = _hash_json(payload)
        raw: str | None = None
        try:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            request_obj = urllib.request.Request(
                f"{self._base_url}/chat/completions",
                data=body,
                headers=self._headers(),
                method="POST",
            )
            with self._open(request_obj) as response:
                response_bytes = response.read(MAX_PROVIDER_RESPONSE_BYTES + 1)
            if len(response_bytes) > MAX_PROVIDER_RESPONSE_BYTES:
                return ProposalResult(self.provider_name, self.model, "HOLD", "provider_response_too_large", None, input_hash, None)
            response_body = json.loads(response_bytes.decode("utf-8"))
            raw = response_body["choices"][0]["message"]["content"]
            proposal = json.loads(raw)
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException):
            return ProposalResult(self.provider_name, self.model, "UNAVAILABLE", "provider_unavailable", None, input_hash, _hash_text(raw))
        except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError):
            return ProposalResult(self.provider_name, self.model, "HOLD", "malformed_provider_response", None, input_hash, _hash_text(raw))

        # Some local models emit a single string instead of an array. Caveats
        # are never displayed or used for authorization; retain strict limits.
        if isinstance(proposal, dict) and isinstance(proposal.get("caveats"), str):
            proposal = {**proposal, "caveats": [proposal["caveats"]]}
        decision, reason = verify_proposal(proposal, evidence)
        # Free-form summary/caveats are not grounded by citation checks. Never
        # expose them as verified content; display only literal checked excerpts.
        safe_proposal = None
        if decision == "ACCEPTED":
            safe_proposal = {
                "summary": "인용문 일치만 확인했습니다. 질문 전체에 답했는지 사람이 확인해야 합니다.",
                "claims": proposal["claims"],
                "caveats": ["질문의 일부가 빠졌을 수 있습니다. 사실성, 원문 전체의 맥락과 충돌 여부는 별도 검토가 필요합니다."],
            }
        return ProposalResult(self.provider_name, self.model, decision, reason, safe_proposal, input_hash, _hash_text(raw))

    def _payload(self, request: str, evidence: list[EvidenceRecord]) -> dict[str, Any]:
        return {
            "model": self.model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You produce a non-authoritative Korean work draft. Return JSON only with "
                        "summary (string), claims (array), caveats (array of strings). "
                        "Each claim must have text (string) and evidence_ids (array of strings). "
                        'Example schema: {"summary":"draft","claims":[{"text":"FULL EXACT EXCERPT",'
                        '"evidence_ids":["EXACT ID"]}],"caveats":[]}. Never omit evidence_ids. '
                        "Each claim text must reproduce the entire cited excerpt exactly, without changes. "
                        "Use only the supplied evidence IDs. Do not propose execution, approval, or policy beyond evidence."
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "request": request,
                            "evidence": [
                                {"id": item.document_id, "title": item.title, "excerpt": item.excerpt}
                                for item in evidence
                            ],
                        },
                        ensure_ascii=False,
                    ),
                },
            ],
        }


def local_endpoint_valid(base_url: str) -> bool:
    """Only literal loopback addresses and the fixed API prefix are allowed."""
    try:
        url = urllib.parse.urlsplit(base_url)
        return bool(
            url.scheme == "http" and url.hostname in {"127.0.0.1", "::1"}
            and url.port is not None and 1 <= url.port <= 65535
            and url.username is None and url.password is None
            and url.path == "/v1" and not url.query and not url.fragment
        )
    except (ValueError, TypeError):
        return False


class LocalOpenAICompatibleProposalProvider(OpenAICompatibleProposalProvider):
    """Loopback-only client, with no environment proxies, redirects or API key."""
    provider_name = "local_openai_compatible"

    def __init__(self, settings: Settings) -> None:
        super().__init__(settings)
        self._api_key = None
        self._timeout = max(1.0, min(float(settings.llm_timeout_seconds), 180.0))
        self._valid_endpoint = local_endpoint_valid(self._base_url)

    def propose(self, request: str, evidence: list[EvidenceRecord]) -> ProposalResult:
        if not self._valid_endpoint:
            return ProposalResult(self.provider_name, self.model, "UNAVAILABLE", "invalid_local_endpoint", None, None, None)
        return super().propose(request, evidence)

    def _available(self) -> bool:
        return True

    def _headers(self) -> dict[str, str]:
        return {"Content-Type": "application/json"}

    def _open(self, request_obj):
        return self._opener.open(request_obj, timeout=self._timeout)


def build_provider(settings: Settings) -> ProposalProvider:
    if settings.llm_mode == "local_openai_compatible":
        return LocalOpenAICompatibleProposalProvider(settings)
    if settings.llm_mode == "openai_compatible":
        return OpenAICompatibleProposalProvider(settings)
    return DisabledProposalProvider()


def verify_proposal(proposal: Any, evidence: list[EvidenceRecord]) -> tuple[str, str | None]:
    """Validate structure and citation ownership without trusting model claims."""
    if not isinstance(proposal, dict) or set(proposal) - {"summary", "claims", "caveats"}:
        return "HOLD", "invalid_proposal_schema"
    summary = proposal.get("summary")
    claims = proposal.get("claims")
    caveats = proposal.get("caveats", [])
    if not isinstance(summary, str) or not summary.strip() or len(summary) > 600:
        return "HOLD", "invalid_summary"
    if not isinstance(claims, list) or not claims or len(claims) > 5:
        return "HOLD", "invalid_claims"
    if not isinstance(caveats, list) or any(not isinstance(value, str) or len(value) > 200 for value in caveats):
        return "HOLD", "invalid_caveats"
    excerpts = {item.document_id: normalize_text(item.excerpt) for item in evidence}
    for claim in claims:
        if not isinstance(claim, dict) or set(claim) != {"text", "evidence_ids"}:
            return "HOLD", "invalid_claim_schema"
        text, ids = claim.get("text"), claim.get("evidence_ids")
        if not isinstance(text, str) or not text.strip() or len(text) > 2000:
            return "HOLD", "invalid_claim_text"
        if not isinstance(ids, list) or not ids or len(ids) > 3 or any(not isinstance(item, str) for item in ids):
            return "HOLD", "invalid_claim_evidence_ids"
        if not set(ids).issubset(excerpts):
            return "HOLD", "unknown_evidence_id"
        # Full excerpt equality avoids accepting a truncated number or negation.
        # It cannot establish that the source itself is true or up to date.
        normalized_claim = normalize_text(text)
        if len(normalized_claim) < 4 or not all(normalized_claim == excerpts[item] for item in ids):
            return "HOLD", "claim_not_supported_by_excerpt"
    return "ACCEPTED", None


def _hash_text(value: str | None) -> str | None:
    return sha256(value.encode("utf-8")).hexdigest() if value is not None else None


def _hash_json(value: dict[str, Any]) -> str:
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
