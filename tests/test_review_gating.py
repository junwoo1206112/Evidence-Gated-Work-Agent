from __future__ import annotations

from tests.conftest import (
    INSUFFICIENT_REQUEST,
    RETRY_REQUEST,
    approve,
    create_run,
    execute,
    review_all_clear,
    run_id_of,
)

BLOCK_MESSAGE = "승인 대기 상태에서만 검토를 기록할 수 있습니다."


def post_conflict_review(client, run_id: str):
    # A syntactically valid item is enough: the state gate fires before any
    # scope validation.
    return client.post(
        f"/api/runs/{run_id}/conflict-review",
        json={"items": [{"document_id": "any-doc", "status": "clear", "reason": "사유"}]},
    )


def post_question_review(client, run_id: str):
    return client.post(
        f"/api/runs/{run_id}/question-review",
        json={"items": [{"text": "일부 문구", "status": "supported", "evidence_ids": []}], "confirmed": True},
    )


def assert_blocked(response) -> None:
    assert response.status_code == 409
    body = response.json()["error"]
    assert body["code"] == "E_STATE_CONFLICT"
    assert body["message"] == BLOCK_MESSAGE


def test_conflict_review_blocked_on_insufficient_run(client) -> None:
    run_id = run_id_of(create_run(client, INSUFFICIENT_REQUEST))
    assert_blocked(post_conflict_review(client, run_id))


def test_conflict_review_blocked_on_failed_run(client) -> None:
    run_id = run_id_of(create_run(client, RETRY_REQUEST, "fail_twice"))
    review_all_clear(client, run_id)
    approve(client, run_id)
    execute(client, run_id)
    assert_blocked(post_conflict_review(client, run_id))


def test_conflict_review_blocked_on_executed_run(client) -> None:
    run_id = run_id_of(create_run(client))
    review_all_clear(client, run_id)
    approve(client, run_id)
    execute(client, run_id)
    assert_blocked(post_conflict_review(client, run_id))


def test_conflict_review_blocked_on_approved_run(client) -> None:
    run_id = run_id_of(create_run(client))
    review_all_clear(client, run_id)
    approve(client, run_id)
    assert_blocked(post_conflict_review(client, run_id))


def test_question_review_blocked_on_insufficient_run(client) -> None:
    run_id = run_id_of(create_run(client, INSUFFICIENT_REQUEST))
    assert_blocked(post_question_review(client, run_id))


def test_question_review_blocked_on_approved_run(client) -> None:
    run_id = run_id_of(create_run(client))
    review_all_clear(client, run_id)
    approve(client, run_id)
    assert_blocked(post_question_review(client, run_id))


def test_question_review_blocked_on_executed_run(client) -> None:
    run_id = run_id_of(create_run(client))
    review_all_clear(client, run_id)
    approve(client, run_id)
    execute(client, run_id)
    assert_blocked(post_question_review(client, run_id))


def test_reviews_still_record_on_pending_approval(client) -> None:
    # The happy path must survive the tightened gate.
    run_id = run_id_of(create_run(client))
    response = post_question_review(client, run_id)
    assert response.status_code == 200
    assert response.json()["question_review"]["status"] == "INCOMPLETE"
