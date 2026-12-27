"""Connection-scoped SQL operations for the run lifecycle.

Every function takes an explicit sqlite3 connection so callers compose them
inside a single transaction.  `transition` preserves the CAS discipline:
UPDATE ... WHERE status = <source> with a rowcount check, plus the
STATE_TRANSITION audit event, in the same transaction scope.
"""
from __future__ import annotations

import sqlite3

from app.domain.models import ExecutionOutcome, GatePass
from app.domain.state import assert_transition
from app.errors import not_found, state_conflict
from app.services.audit import AuditLog
from app.services.run_records import (
    row_to_approval,
    row_to_evidence,
    row_to_execution,
    row_to_plan,
    row_to_run,
)
from app.textutil import canonical_json


def append_event(
    audit: AuditLog,
    connection: sqlite3.Connection,
    run_id: str,
    event_type: str,
    payload: dict,
    occurred_at: str,
):
    return audit.append(
        connection,
        run_id=run_id,
        event_type=event_type,
        payload=payload,
        occurred_at=occurred_at,
    )


def transition(
    audit: AuditLog,
    connection: sqlite3.Connection,
    run_id: str,
    source: str,
    target: str,
    occurred_at: str,
    *,
    reason: str,
) -> None:
    assert_transition(source, target)
    cursor = connection.execute(
        "UPDATE runs SET status = ?, updated_at = ? WHERE run_id = ? AND status = ?",
        (target, occurred_at, run_id, source),
    )
    if cursor.rowcount != 1:
        row = connection.execute("SELECT status FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        current = str(row["status"]) if row else "MISSING"
        raise state_conflict(run_id, current, "동시 상태 변경이 감지되었습니다. 다시 시도해주세요.")
    append_event(
        audit,
        connection,
        run_id,
        "STATE_TRANSITION",
        {"from": source, "to": target, "reason": reason},
        occurred_at,
    )


def insert_evidence(
    connection: sqlite3.Connection,
    run_id: str,
    checks,
    created_at: str,
) -> None:
    for check in checks:
        connection.execute(
            """
            INSERT INTO evidence (
                run_id, document_id, title, section, excerpt, source_url, source_tier,
                retrieval_score, coverage, bm25, matched_terms_json, citation_valid,
                invalid_reason, invalid_detail, policy_key, policy_scope, policy_value,
                effective_from, effective_to, snapshot_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                check.document_id,
                check.title,
                check.section,
                check.excerpt,
                check.source_url,
                check.source_tier,
                check.score,
                check.coverage,
                check.bm25,
                canonical_json(list(check.matched_terms)),
                1 if check.citation_valid else 0,
                check.invalid_reason,
                check.invalid_detail,
                check.policy_key,
                check.policy_scope,
                check.policy_value,
                check.effective_from,
                check.effective_to,
                canonical_json(check.snapshot),
                created_at,
            ),
        )


def insert_plan(
    connection: sqlite3.Connection,
    run_id: str,
    payload: dict,
    plan_hash: str,
    gate_pass: GatePass,
    created_at: str,
) -> None:
    connection.execute(
        """
        INSERT INTO plans (
            run_id, plan_version, plan_json, plan_hash, evidence_fingerprint,
            config_hash, corpus_sha256, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            run_id,
            str(payload["plan_version"]),
            canonical_json(payload),
            plan_hash,
            gate_pass.evidence_fingerprint,
            gate_pass.config_hash,
            gate_pass.corpus_sha256,
            created_at,
        ),
    )


def insert_approval(
    connection: sqlite3.Connection,
    *,
    run_id: str,
    approved_by: str,
    decision: str,
    plan_hash: str,
    reason: str,
    decided_at: str,
) -> None:
    connection.execute(
        """
        INSERT INTO approvals (run_id, approved_by, decision, plan_hash, reason, decided_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (run_id, approved_by, decision, plan_hash, reason, decided_at),
    )


def insert_execution(
    connection: sqlite3.Connection,
    run_id: str,
    key: str,
    outcome: ExecutionOutcome,
    executed_at: str,
) -> None:
    connection.execute(
        """
        INSERT INTO executions (
            run_id, idempotency_key, attempt, status, result_json, error_reason, executed_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            run_id,
            key,
            outcome.attempt,
            outcome.status,
            canonical_json(outcome.result) if outcome.result is not None else None,
            outcome.error_reason,
            executed_at,
        ),
    )


def load_run(connection: sqlite3.Connection, run_id: str):
    row = connection.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    if row is None:
        raise not_found(run_id)
    return row_to_run(row)


def load_plan(connection: sqlite3.Connection, run_id: str):
    row = connection.execute("SELECT * FROM plans WHERE run_id = ?", (run_id,)).fetchone()
    return row_to_plan(row) if row else None


def load_approval(connection: sqlite3.Connection, run_id: str):
    row = connection.execute("SELECT * FROM approvals WHERE run_id = ?", (run_id,)).fetchone()
    return row_to_approval(row) if row else None


def load_evidence(connection: sqlite3.Connection, run_id: str):
    rows = connection.execute(
        "SELECT * FROM evidence WHERE run_id = ? ORDER BY retrieval_score DESC, document_id ASC",
        (run_id,),
    ).fetchall()
    return [row_to_evidence(row) for row in rows]


def load_executions(connection: sqlite3.Connection, run_id: str):
    rows = connection.execute(
        "SELECT * FROM executions WHERE run_id = ? ORDER BY attempt ASC",
        (run_id,),
    ).fetchall()
    return [row_to_execution(row) for row in rows]
