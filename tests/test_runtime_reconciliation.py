from __future__ import annotations

from datetime import timedelta

import pytest

from app.errors import AppError
from app.services.llm_proposal import ProposalResult
from tests.conftest import create_run, run_id_of


def accepted_result() -> ProposalResult:
    return ProposalResult("fake", "test", "ACCEPTED", None, None, None, None)


class AcceptingProvider:
    def __init__(self) -> None:
        self.calls = 0

    def propose(self, request, evidence):
        self.calls += 1
        return accepted_result()


def insert_claim(service, run_id: str, token: str, started_at_iso: str) -> None:
    with service.db.transaction() as connection:
        connection.execute(
            "INSERT INTO llm_proposal_inflight (run_id, claim_token, started_at) VALUES (?, ?, ?)",
            (run_id, token, started_at_iso),
        )


def test_stale_llm_claim_is_reclaimed_and_retry_succeeds(client, service) -> None:
    run_id = run_id_of(create_run(client))
    stale_iso = service._iso(service.settings.now() - timedelta(seconds=60))
    insert_claim(service, run_id, "dead-process-token", stale_iso)

    # The dead process's claim blocks new proposals with E_LLM_IN_FLIGHT...
    blocked = client.post(f"/api/runs/{run_id}/llm-proposal")
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "E_LLM_IN_FLIGHT"

    # ...until periodic reconciliation reclaims the expired claim.
    assert service.reconcile_stale_llm_claims() == 1

    provider = AcceptingProvider()
    service.llm_provider = provider
    retried = client.post(f"/api/runs/{run_id}/llm-proposal")
    assert retried.status_code == 200
    assert retried.json()["llm"]["proposal"]["decision"] == "ACCEPTED"
    assert provider.calls == 1
    assert service.audit.verify_chain(run_id).valid


def test_fresh_llm_claim_is_not_reclaimed(client, service) -> None:
    run_id = run_id_of(create_run(client))
    fresh_iso = service._iso(service.settings.now())
    insert_claim(service, run_id, "active-token", fresh_iso)

    assert service.reconcile_stale_llm_claims() == 0

    blocked = client.post(f"/api/runs/{run_id}/llm-proposal")
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "E_LLM_IN_FLIGHT"


def test_reclaimed_claim_owner_cannot_store_a_result(client, service) -> None:
    run_id = run_id_of(create_run(client))
    stale_iso = service._iso(service.settings.now() - timedelta(seconds=60))
    insert_claim(service, run_id, "dead-process-token", stale_iso)
    assert service.reconcile_stale_llm_claims() == 1

    # A late writer still holding the reclaimed token must fail the
    # claim-token ownership check and store nothing.
    now_iso = service._iso(service.settings.now())
    with pytest.raises(AppError) as excinfo:
        service._save_llm_proposal(run_id, "dead-process-token", accepted_result(), [], now_iso)
    assert excinfo.value.code == "E_LLM_CLAIM_LOST"

    assert service.db.count_rows(run_id)["llm_proposals"] == 0
