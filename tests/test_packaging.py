"""Structural contracts for the service-modularity change.

These tests pin the *shape* of the codebase, not its behavior: the runtime
package must stay free of diagnostics-only shadow modules, extracted
support modules must never import back into the workflow facade, and the
facade's public and test-used private surface must remain stable.
"""
from __future__ import annotations

import ast
import importlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SUPPORT_MODULES = ("serialization", "run_records", "run_store", "run_recovery")

EXPECTED_SHADOWS = (
    "conflict_guard_shadow",
    "manifest_auth_shadow",
    "metadata_coverage_shadow",
    "policy_inventory_shadow",
    "relevance_candidate_shadow",
    "relevance_policy_shadow",
    "relevance_shadow",
    "retrieval_manifest_shadow",
    "review_consensus_shadow",
    "sentence_candidate_shadow",
)

FACADE_PUBLIC = (
    "create_run",
    "get_run",
    "decide",
    "execute",
    "request_llm_proposal",
    "save_conflict_review",
    "save_question_review",
    "reconcile_stale_runs",
    "reconcile_stale_llm_claims",
)

FACADE_INTERNAL = (
    "_iso",
    "_safe_json",
    "_append_event",
    "_transition",
    "_insert_evidence",
    "_insert_plan",
    "_insert_approval",
    "_insert_execution",
    "_load_run",
    "_load_plan",
    "_load_approval",
    "_load_evidence",
    "_load_executions",
    "_save_llm_proposal",
    "_attempt",
)


def test_no_shadow_modules_inside_runtime_package() -> None:
    offenders = list((ROOT / "app").rglob("*_shadow.py"))
    assert offenders == [], f"shadow modules must not ship in app/: {offenders}"


def test_shadow_modules_live_under_evals_and_import() -> None:
    for name in EXPECTED_SHADOWS:
        assert (ROOT / "evals" / "shadow" / f"{name}.py").is_file(), name
        importlib.import_module(f"evals.shadow.{name}")


def test_support_modules_do_not_import_workflow() -> None:
    for module in SUPPORT_MODULES:
        source = (ROOT / "app" / "services" / f"{module}.py").read_text(encoding="utf-8")
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.ImportFrom):
                assert not (node.module or "").startswith("app.services.workflow"), module
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name != "app.services.workflow", module


def test_support_modules_exist() -> None:
    for module in SUPPORT_MODULES:
        assert (ROOT / "app" / "services" / f"{module}.py").is_file(), module


def test_workflow_service_surface_is_stable() -> None:
    from app.services.workflow import WorkflowService

    for name in FACADE_PUBLIC + FACADE_INTERNAL:
        assert callable(getattr(WorkflowService, name)), name


def test_shipped_code_has_no_test_only_hosts() -> None:
    offenders = [path for path in (ROOT / "app").rglob("*.py") if "testclient" in path.read_text(encoding="utf-8")]
    assert offenders == [], f"test-only host allowlist leaked into shipped code: {offenders}"


def test_readme_structure_tree_matches_reality() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "run_store" in readme
    assert "shadow/" in readme
    assert (ROOT / "evals" / "shadow").is_dir()
