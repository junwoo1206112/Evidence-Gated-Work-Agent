import json
from tests.conftest import create_run, run_id_of


def save(client, run_id, items, confirmed=True):
    return client.post(f"/api/runs/{run_id}/question-review", json={"items": items, "confirmed": confirmed})


def test_review_requires_all_text_and_supported_evidence(client):
    body = create_run(client).json()
    run_id = body["run"]["run_id"]
    req = body["run"]["user_request"]
    evidence = next(e["document_id"] for e in body["evidence"] if e["citation_valid"] and e["source_tier"] == "public_summary")
    part = len(req) // 2
    items = [{"text": req[:part], "status": "supported", "evidence_ids": [evidence]},
             {"text": req[part:], "status": "uncertain", "evidence_ids": []}]
    assert save(client, run_id, items).json()["question_review"]["status"] == "INCOMPLETE"
    items[1] = {"text": req[part:], "status": "supported", "evidence_ids": [evidence]}
    assert save(client, run_id, items, False).json()["question_review"]["status"] == "INCOMPLETE"
    assert save(client, run_id, items).json()["question_review"]["status"] == "REVIEWED"
    items.pop()
    assert save(client, run_id, items).json()["question_review"]["status"] == "INCOMPLETE"


def test_invalid_evidence_rejected_and_review_never_approves(client):
    body = create_run(client).json()
    run_id = body["run"]["run_id"]
    items = [{"text": body["run"]["user_request"], "status": "supported", "evidence_ids": ["unknown"]}]
    assert save(client, run_id, items).status_code == 422
    items[0]["evidence_ids"] = [next(e["document_id"] for e in body["evidence"] if e["citation_valid"] and e["source_tier"] == "public_summary")]
    data = save(client, run_id, items).json()
    assert data["question_review"]["status"] == "REVIEWED"
    assert data["run"]["status"] == "PENDING_APPROVAL" and data["approval"] is None and not data["executions"]


def test_evidence_request_and_policy_changes_make_review_stale(client, service):
    for change in ("evidence", "request", "policy"):
        body = create_run(client).json()
        run_id = body["run"]["run_id"]
        doc_id = next(e["document_id"] for e in body["evidence"] if e["citation_valid"] and e["source_tier"] == "public_summary")
        assert save(client, run_id, [{"text": body["run"]["user_request"], "status": "supported", "evidence_ids": [doc_id]}]).json()["question_review"]["status"] == "REVIEWED"
        with service.db.transaction() as db:
            if change == "evidence":
                db.execute("UPDATE evidence SET excerpt=? WHERE run_id=? AND document_id=?", ("modified", run_id, doc_id))
            elif change == "request":
                db.execute("UPDATE runs SET user_request=? WHERE run_id=?", ("changed", run_id))
            else:
                db.execute("UPDATE runs SET config_hash=? WHERE run_id=?", ("old", run_id))
        assert client.get(f"/api/runs/{run_id}").json()["question_review"]["status"] == "STALE"
