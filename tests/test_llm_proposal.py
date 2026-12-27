from __future__ import annotations

from dataclasses import dataclass

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.services.llm_proposal import (
    OpenAICompatibleProposalProvider,
    ProposalResult,
    verify_proposal,
)
from tests.conftest import (
    CORPUS_PATH,
    INSUFFICIENT_REQUEST,
    SUFFICIENT_REQUEST,
    run_id_of,
)


@dataclass
class FakeProvider:
    result: ProposalResult
    calls: int = 0

    def propose(self, request, evidence):
        self.calls += 1
        return self.result


def _client(tmp_path):
    placeholder_secret = "test-key-never-sent"
    settings = Settings(
        db_path=tmp_path / "llm.db",
        corpus_path=CORPUS_PATH,
        rate_limit_per_minute=0,
        llm_mode="openai_compatible",
        llm_api_key=placeholder_secret,
    )
    app = create_app(settings)
    return app, TestClient(app)


def test_llm_proposal_is_non_authoritative_and_audited(tmp_path) -> None:
    app, client = _client(tmp_path)
    with client:
        run_id = run_id_of(client.post("/api/runs", json={"request": SUFFICIENT_REQUEST, "demo_mode": "none"}))
        evidence = app.state.service._load_evidence  # provider verifies no server-owned state can be supplied
        with app.state.db.read() as connection:
            records = evidence(connection, run_id)
        selected = [item for item in records if item.citation_valid and item.source_tier == "public_summary"][:2]
        claim_text = " ".join(selected[0].excerpt.split()[:3])
        fake = FakeProvider(
            ProposalResult(
                "fake", "test-model", "ACCEPTED", None,
                {"summary": "공개 근거에 한정한 검토 초안입니다.", "claims": [{"text": claim_text, "evidence_ids": [selected[0].document_id]}], "caveats": ["사람 검토가 필요합니다."]},
                "input-hash", "output-hash",
            )
        )
        app.state.service.llm_provider = fake

        response = client.post(f"/api/runs/{run_id}/llm-proposal")
        assert response.status_code == 200
        body = response.json()
        assert fake.calls == 1
        assert body["run"]["status"] == "PENDING_APPROVAL"
        assert body["plan"] is not None
        assert body["approval"] is None
        assert body["executions"] == []
        assert body["llm"]["proposal"]["decision"] == "ACCEPTED"
        event = next(item for item in body["audit"] if item["event_type"] == "LLM_PROPOSAL_ACCEPTED")
        assert event["payload"]["provider"] == "fake"
        assert "test-key-never-sent" not in str(event)


def test_llm_proposal_is_never_called_when_gate_fails(tmp_path) -> None:
    app, client = _client(tmp_path)
    fake = FakeProvider(ProposalResult("fake", "test", "ACCEPTED", None, None, None, None))
    app.state.service.llm_provider = fake
    with client:
        run_id = run_id_of(client.post("/api/runs", json={"request": INSUFFICIENT_REQUEST, "demo_mode": "none"}))
        response = client.post(f"/api/runs/{run_id}/llm-proposal")
        assert response.status_code == 409
        assert fake.calls == 0


def test_unknown_citation_is_held_by_deterministic_verifier(client, service) -> None:
    run_id = run_id_of(client.post("/api/runs", json={"request": SUFFICIENT_REQUEST, "demo_mode": "none"}))
    with service.db.read() as connection:
        evidence = service._load_evidence(connection, run_id)
    decision, reason = verify_proposal(
        {"summary": "초안", "claims": [{"text": "계약 보증금", "evidence_ids": ["not-in-gate"]}], "caveats": []},
        evidence,
    )
    assert (decision, reason) == ("HOLD", "unknown_evidence_id")


def test_disabled_default_never_makes_network_call(client) -> None:
    run_id = run_id_of(client.post("/api/runs", json={"request": SUFFICIENT_REQUEST, "demo_mode": "none"}))
    response = client.post(f"/api/runs/{run_id}/llm-proposal")
    assert response.status_code == 200
    proposal = response.json()["llm"]["proposal"]
    assert proposal["decision"] == "UNAVAILABLE"
    assert proposal["hold_reason"] == "llm_disabled"


def test_openai_compatible_provider_sends_only_selected_evidence(client, service, monkeypatch) -> None:
    import json

    run_id = run_id_of(client.post("/api/runs", json={"request": SUFFICIENT_REQUEST, "demo_mode": "none"}))
    with service.db.read() as connection:
        evidence = [item for item in service._load_evidence(connection, run_id) if item.citation_valid][:1]
    claim_text = evidence[0].excerpt
    captured = {}

    class Response:
        def read(self, size=-1):
            return json.dumps({"choices": [{"message": {"content": json.dumps({"summary": "검토 초안", "claims": [{"text": claim_text, "evidence_ids": [evidence[0].document_id]}], "caveats": []})}}]}).encode()

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_open(opener, request, timeout=None):
        captured["body"] = json.loads(request.data.decode())
        captured["headers"] = dict(request.header_items())
        captured["timeout"] = timeout
        return Response()

    monkeypatch.setattr("urllib.request.OpenerDirector.open", fake_open)
    placeholder_secret = "test-key-never-sent"
    provider = OpenAICompatibleProposalProvider(
        Settings(
            db_path=service.db.path,
            corpus_path=CORPUS_PATH,
            llm_mode="openai_compatible",
            llm_api_key=placeholder_secret,
        )
    )
    result = provider.propose(SUFFICIENT_REQUEST, evidence)
    sent = json.loads(captured["body"]["messages"][1]["content"])
    assert result.decision == "ACCEPTED"
    assert result.proposal["summary"] != "검토 초안"
    assert "사람" in result.proposal["summary"]
    assert sent["request"] == SUFFICIENT_REQUEST
    assert sent["evidence"] == [{"id": evidence[0].document_id, "title": evidence[0].title, "excerpt": evidence[0].excerpt}]
    assert "authorization" in {key.lower() for key in captured["headers"]}
    assert placeholder_secret not in json.dumps(captured["body"])


def test_modified_quote_cannot_pass_by_token_overlap(client, service) -> None:
    run_id = run_id_of(client.post("/api/runs", json={"request": SUFFICIENT_REQUEST, "demo_mode": "none"}))
    with service.db.read() as connection:
        evidence = [item for item in service._load_evidence(connection, run_id) if item.citation_valid][:1]
    quote = " ".join(evidence[0].excerpt.split()[:3])
    result = verify_proposal(
        {"summary": "요약", "claims": [{"text": quote + " 허용되지 않습니다 999999", "evidence_ids": [evidence[0].document_id]}], "caveats": []},
        evidence,
    )
    assert result == ("HOLD", "claim_not_supported_by_excerpt")


def test_provider_network_failure_returns_unavailable(client, service, monkeypatch) -> None:
    import urllib.error

    def fail(opener, request, timeout=None):
        raise urllib.error.URLError("offline")

    monkeypatch.setattr("urllib.request.OpenerDirector.open", fail)
    placeholder_secret = "test-key-never-sent"
    provider = OpenAICompatibleProposalProvider(Settings(
        db_path=service.db.path, corpus_path=CORPUS_PATH,
        llm_mode="openai_compatible", llm_api_key=placeholder_secret,
    ))
    result = provider.propose("테스트 요청", [])
    assert (result.decision, result.hold_reason, result.proposal) == (
        "UNAVAILABLE", "provider_unavailable", None,
    )


def test_each_citation_must_contain_quote(client, service) -> None:
    from dataclasses import replace

    run_id = run_id_of(client.post("/api/runs", json={"request": SUFFICIENT_REQUEST, "demo_mode": "none"}))
    with service.db.read() as connection:
        original = next(item for item in service._load_evidence(connection, run_id) if item.citation_valid)
    other = replace(original, document_id="other", excerpt="관계없는 별도 출처의 문장입니다.")
    quote = " ".join(original.excerpt.split()[:3])
    proposal = {"summary": "초안", "claims": [{"text": quote, "evidence_ids": [original.document_id, other.document_id]}], "caveats": []}
    assert verify_proposal(proposal, [original, other]) == ("HOLD", "claim_not_supported_by_excerpt")


def test_oversized_provider_response_is_held(service, monkeypatch) -> None:

    class Response:
        def read(self, size):
            return b"x" * size
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False

    monkeypatch.setattr("urllib.request.OpenerDirector.open", lambda opener, request, timeout=None: Response())
    placeholder_secret = "test-key-never-sent"
    provider = OpenAICompatibleProposalProvider(Settings(db_path=service.db.path, corpus_path=CORPUS_PATH,
        llm_mode="openai_compatible", llm_api_key=placeholder_secret))
    result = provider.propose("테스트", [])
    assert (result.decision, result.hold_reason) == ("HOLD", "provider_response_too_large")
