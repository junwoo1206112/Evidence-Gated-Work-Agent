from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event

from fastapi.testclient import TestClient

from app.services.llm_proposal import ProposalResult
from tests.conftest import approve, create_run, review_all_clear, run_id_of


def result(decision):
    return ProposalResult("fake", "test", decision, "temporary" if decision == "UNAVAILABLE" else None,
                          None, None, None)


class BlockingProvider:
    def __init__(self):
        self.started = Event()
        self.release = Event()
        self.calls = 0

    def propose(self, request, evidence):
        self.calls += 1
        self.started.set()
        assert self.release.wait(5)
        return result("ACCEPTED")


def send(app, run_id):
    with TestClient(app) as client:
        return client.post(f"/api/runs/{run_id}/llm-proposal")


def test_concurrent_proposals_call_provider_once(app, client, service):
    run_id = run_id_of(create_run(client))
    provider = BlockingProvider()
    service.llm_provider = provider
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(send, app, run_id)
        assert provider.started.wait(5)
        second = pool.submit(send, app, run_id).result(timeout=5)
        assert second.status_code == 409
        assert second.json()["error"]["code"] == "E_LLM_IN_FLIGHT"
        provider.release.set()
        assert first.result(timeout=5).status_code == 200
    assert provider.calls == 1
    assert service.audit.verify_chain(run_id).valid


def test_unavailable_can_retry_same_run_and_preserves_audit(app, client, service):
    run_id = run_id_of(create_run(client))
    class Provider:
        calls = 0
        def propose(self, request, evidence):
            self.calls += 1
            return result("UNAVAILABLE" if self.calls == 1 else "ACCEPTED")
    provider = Provider()
    service.llm_provider = provider
    assert send(app, run_id).json()["llm"]["proposal"]["decision"] == "UNAVAILABLE"
    assert send(app, run_id).json()["llm"]["proposal"]["decision"] == "ACCEPTED"
    detail = service.get_run(run_id)
    assert [e["event_type"] for e in detail["audit"] if e["event_type"].startswith("LLM_PROPOSAL_")] == ["LLM_PROPOSAL_UNAVAILABLE", "LLM_PROPOSAL_ACCEPTED"]
    assert provider.calls == 2
    assert service.audit.verify_chain(run_id).valid


def test_approval_during_provider_call_discards_result(app, client, service):
    run_id = run_id_of(create_run(client))
    review_all_clear(client, run_id)
    provider = BlockingProvider()
    service.llm_provider = provider
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(send, app, run_id)
        assert provider.started.wait(5)
        assert approve(client, run_id).status_code == 200
        provider.release.set()
        assert future.result(timeout=5).status_code == 409
    assert service.db.count_rows(run_id)["llm_proposals"] == 0
    with service.db.read() as connection:
        assert connection.execute("SELECT COUNT(*) FROM llm_proposal_inflight WHERE run_id = ?", (run_id,)).fetchone()[0] == 0
    assert service.audit.verify_chain(run_id).valid


def test_stale_evidence_blocks_provider_before_send(app, client, service):
    run_id = run_id_of(create_run(client))
    provider = BlockingProvider()
    service.llm_provider = provider
    with service.db.transaction() as connection:
        connection.execute("UPDATE evidence SET retrieval_score = 0.99 WHERE run_id = ? AND document_id = ?",
                           (run_id, "pps-facility-contract-delay"))
    response = send(app, run_id)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "E_EVIDENCE_STALE"
    assert provider.calls == 0


def test_changed_config_blocks_provider_before_send(app, client, service):
    run_id = run_id_of(create_run(client))
    provider = BlockingProvider()
    service.llm_provider = provider
    with service.db.transaction() as connection:
        connection.execute("UPDATE runs SET config_hash = 'changed' WHERE run_id = ?", (run_id,))
    response = send(app, run_id)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "E_CONFIG_CHANGED"
    assert provider.calls == 0


def test_changed_request_blocks_provider_before_send(app, client, service):
    run_id = run_id_of(create_run(client))
    provider = BlockingProvider()
    service.llm_provider = provider
    with service.db.transaction() as connection:
        connection.execute("UPDATE runs SET user_request = ? WHERE run_id = ?", ("변조된 요청", run_id))
    response = send(app, run_id)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "E_REQUEST_MISMATCH"
    assert provider.calls == 0


def test_evidence_tampered_during_provider_call_discards_result(app, client, service):
    run_id = run_id_of(create_run(client))
    provider = BlockingProvider()
    service.llm_provider = provider
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(send, app, run_id)
        assert provider.started.wait(5)
        with service.db.transaction() as connection:
            connection.execute("UPDATE evidence SET retrieval_score = 0.99 WHERE run_id = ? AND document_id = ?",
                               (run_id, "pps-facility-contract-delay"))
        provider.release.set()
        response = future.result(timeout=5)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "E_EVIDENCE_STALE"
    assert service.db.count_rows(run_id)["llm_proposals"] == 0
    with service.db.read() as connection:
        assert connection.execute("SELECT COUNT(*) FROM llm_proposal_inflight WHERE run_id = ?", (run_id,)).fetchone()[0] == 0


def test_request_tampered_during_provider_call_discards_result(app, client, service):
    run_id = run_id_of(create_run(client))
    provider = BlockingProvider()
    service.llm_provider = provider
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(send, app, run_id)
        assert provider.started.wait(5)
        with service.db.transaction() as connection:
            connection.execute("UPDATE runs SET user_request = ? WHERE run_id = ?", ("변조된 요청", run_id))
        provider.release.set()
        response = future.result(timeout=5)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "E_REQUEST_MISMATCH"
    assert service.db.count_rows(run_id)["llm_proposals"] == 0


def test_provider_exception_releases_claim(app, client, service):
    run_id = run_id_of(create_run(client))
    class Provider:
        calls = 0
        def propose(self, request, evidence):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("simulated provider bug")
            return result("ACCEPTED")
    provider = Provider()
    service.llm_provider = provider
    # Call service directly so the unexpected exception can be asserted.
    import pytest
    with pytest.raises(RuntimeError):
        service.request_llm_proposal(run_id)
    assert service.request_llm_proposal(run_id)["llm"]["proposal"]["decision"] == "ACCEPTED"
    assert provider.calls == 2


def test_fresh_inflight_claim_survives_restart_and_blocks_duplicate(app, client, service):
    run_id = run_id_of(create_run(client))
    fresh_iso = service._iso(service.settings.now())
    with service.db.transaction() as connection:
        connection.execute("INSERT INTO llm_proposal_inflight (run_id, claim_token, started_at) VALUES (?, ?, ?)",
                           (run_id, "previous-process", fresh_iso))
    response = send(app, run_id)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "E_LLM_IN_FLIGHT"


def test_stale_inflight_claim_is_reclaimed_on_restart(app, client, service):
    run_id = run_id_of(create_run(client))
    stale_iso = service._iso(service.settings.now() - timedelta(seconds=60))
    with service.db.transaction() as connection:
        connection.execute("INSERT INTO llm_proposal_inflight (run_id, claim_token, started_at) VALUES (?, ?, ?)",
                           (run_id, "previous-process", stale_iso))
    # Opening a new app instance runs startup reconciliation, which reclaims an
    # orphaned claim instead of leaving the run blocked forever.
    response = send(app, run_id)
    assert response.status_code == 200
    assert response.json()["llm"]["proposal"] is not None
