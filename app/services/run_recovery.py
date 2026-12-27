"""Crash recovery policies for runs and LLM proposal claims.

Both functions are idempotent and safe to call repeatedly from the startup
hook and the periodic reconcile loop.
"""
from __future__ import annotations

import logging
from datetime import timedelta

from app.db import Database
from app.services.audit import AuditLog
from app.services.run_store import append_event, load_run, transition
from app.services.serialization import iso

logger = logging.getLogger(__name__)


def reconcile_stale_runs(settings, db: Database, audit: AuditLog, older_than_seconds: int = 300) -> int:
    cutoff = settings.now() - timedelta(seconds=older_than_seconds)
    cutoff_iso = iso(cutoff)
    with db.read() as connection:
        rows = connection.execute(
            "SELECT run_id FROM runs WHERE status IN ('EXECUTING','RETRYING') AND updated_at < ?",
            (cutoff_iso,),
        ).fetchall()
    reconciled = 0
    for row in rows:
        run_id = str(row["run_id"])
        now_iso = iso(settings.now())
        try:
            with db.transaction() as connection:
                run = load_run(connection, run_id)
                if run.status not in {"EXECUTING", "RETRYING"}:
                    continue
                transition(
                    audit,
                    connection,
                    run_id,
                    run.status,
                    "FAILED",
                    now_iso,
                    reason="interrupted_execution_reconciled",
                )
                append_event(
                    audit,
                    connection,
                    run_id,
                    "RECONCILED_INTERRUPTED",
                    {
                        "previous_status": run.status,
                        "error_reason": "INTERRUPTED_EXECUTION",
                        "policy": "프로세스가 실행 중 종료되어 실패로 종결했습니다.",
                    },
                    now_iso,
                )
                reconciled += 1
        except Exception:
            logger.exception("failed to reconcile run_id=%s", run_id)
    return reconciled


def reconcile_stale_llm_claims(settings, db: Database, older_than_multiplier: float = 2.0) -> int:
    """Reclaim inflight LLM claims left behind by a dead process.

    A provider call cannot outlive llm_timeout_seconds, so a claim older
    than the timeout times the multiplier means the process died between
    the claim insert and its finally-delete.  Reclaiming is safe: a late
    writer from the dead attempt fails the claim_token ownership check in
    the proposal save path and stores nothing.
    """
    cutoff_seconds = settings.llm_timeout_seconds * max(older_than_multiplier, 1.0)
    cutoff_iso = iso(settings.now() - timedelta(seconds=cutoff_seconds))
    with db.transaction() as connection:
        cursor = connection.execute(
            "DELETE FROM llm_proposal_inflight WHERE started_at < ?", (cutoff_iso,)
        )
        reclaimed = cursor.rowcount
    if reclaimed:
        logger.warning("reclaimed %s stale LLM inflight claims", reclaimed)
    return reclaimed
