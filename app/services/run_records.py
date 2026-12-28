"""Pure sqlite3.Row <-> domain record mapping and presentation-safe dict views.

This module owns no authority: it never validates, decides, or writes.  It
only converts rows and records so the workflow service can stay focused on
the gate/approval/execution contract.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from app.domain.models import (
    ApprovalRecord,
    AuditEventRecord,
    EvidenceRecord,
    ExecutionRecord,
    PlanRecord,
    RunRecord,
)
from app.services.audit import AuditLog
from app.services.serialization import safe_json


def row_to_run(row: sqlite3.Row) -> RunRecord:
    return RunRecord(
        run_id=str(row["run_id"]),
        user_request=str(row["user_request"]),
        status=str(row["status"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
        as_of=str(row["as_of"]),
        demo_mode=str(row["demo_mode"]),
        corpus_sha256=str(row["corpus_sha256"]),
        config_hash=str(row["config_hash"]),
        gate_category=row["gate_category"],
        gate_reason=row["gate_reason"],
        gate_json=row["gate_json"],
        evidence_fingerprint=row["evidence_fingerprint"],
    )


def row_to_evidence(row: sqlite3.Row) -> EvidenceRecord:
    return EvidenceRecord(
        evidence_id=int(row["evidence_id"]),
        run_id=str(row["run_id"]),
        document_id=str(row["document_id"]),
        title=str(row["title"]),
        section=str(row["section"]),
        excerpt=str(row["excerpt"]),
        source_url=str(row["source_url"]),
        source_tier=str(row["source_tier"]),
        retrieval_score=float(row["retrieval_score"]),
        coverage=float(row["coverage"]),
        bm25=float(row["bm25"]),
        matched_terms=tuple(safe_json(row["matched_terms_json"], []) or []),
        citation_valid=bool(row["citation_valid"]),
        invalid_reason=row["invalid_reason"],
        invalid_detail=row["invalid_detail"],
        policy_key=row["policy_key"],
        policy_scope=row["policy_scope"],
        policy_value=row["policy_value"],
        effective_from=row["effective_from"],
        effective_to=row["effective_to"],
        snapshot_json=str(row["snapshot_json"]),
        created_at=str(row["created_at"]),
    )


def row_to_plan(row: sqlite3.Row) -> PlanRecord:
    return PlanRecord(
        run_id=str(row["run_id"]),
        plan_version=str(row["plan_version"]),
        plan_json=str(row["plan_json"]),
        plan_hash=str(row["plan_hash"]),
        evidence_fingerprint=str(row["evidence_fingerprint"]),
        config_hash=str(row["config_hash"]),
        corpus_sha256=str(row["corpus_sha256"]),
        created_at=str(row["created_at"]),
    )


def row_to_approval(row: sqlite3.Row) -> ApprovalRecord:
    return ApprovalRecord(
        approval_id=int(row["approval_id"]),
        run_id=str(row["run_id"]),
        approved_by=str(row["approved_by"]),
        decision=str(row["decision"]),
        plan_hash=str(row["plan_hash"]),
        reason=str(row["reason"]),
        decided_at=str(row["decided_at"]),
    )


def row_to_execution(row: sqlite3.Row) -> ExecutionRecord:
    return ExecutionRecord(
        execution_id=int(row["execution_id"]),
        run_id=str(row["run_id"]),
        idempotency_key=str(row["idempotency_key"]),
        attempt=int(row["attempt"]),
        status=str(row["status"]),
        result_json=row["result_json"],
        error_reason=row["error_reason"],
        executed_at=str(row["executed_at"]),
    )


def proposal_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "provider": str(row["provider"]),
        "model": str(row["model"]),
        "decision": str(row["decision"]),
        "hold_reason": row["hold_reason"],
        "proposal": safe_json(row["result_json"], None),
        "created_at": str(row["created_at"]),
    }


def evidence_dict(record: EvidenceRecord) -> dict[str, Any]:
    return {
        "evidence_id": record.evidence_id,
        "document_id": record.document_id,
        "title": record.title,
        "section": record.section,
        "excerpt": record.excerpt,
        "source_url": record.source_url,
        "source_tier": record.source_tier,
        "retrieval_score": record.retrieval_score,
        "coverage": record.coverage,
        "bm25": record.bm25,
        "matched_terms": list(record.matched_terms),
        "citation_valid": record.citation_valid,
        "invalid_reason": record.invalid_reason,
        "invalid_detail": record.invalid_detail,
        "policy_key": record.policy_key,
        "policy_scope": record.policy_scope,
        "policy_value": record.policy_value,
        "effective_from": record.effective_from,
        "effective_to": record.effective_to,
    }


def execution_dict(record: ExecutionRecord) -> dict[str, Any]:
    return {
        "execution_id": record.execution_id,
        "idempotency_key": record.idempotency_key,
        "attempt": record.attempt,
        "status": record.status,
        "result": safe_json(record.result_json, None),
        "error_reason": record.error_reason,
        "executed_at": record.executed_at,
    }


def audit_dict(record: AuditEventRecord) -> dict[str, Any]:
    return {
        "seq": record.seq,
        "event_type": record.event_type,
        "payload": AuditLog.payload(record),
        "occurred_at": record.occurred_at,
        "prev_hash": record.prev_hash,
        "event_hash": record.event_hash,
    }
