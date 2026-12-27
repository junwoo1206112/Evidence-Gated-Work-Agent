"""OpenSpec lifecycle integrity contracts.

Archived changes must have been promoted into the canonical openspec/specs
baseline verbatim, with no unfinished tasks left behind.  These tests make
the lifecycle irreversible: a future edit cannot quietly drift a canonical
spec away from its archived origin or archive a half-finished change.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHANGES = ROOT / "openspec" / "changes"
ARCHIVE = CHANGES / "archive"
SPECS = ROOT / "openspec" / "specs"

ARCHIVED_CHANGES = ("runtime-hardening", "service-modularity", "runtime-surface-consistency")


def requirement_bullets(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip().startswith("- ")]


def test_archived_changes_exist() -> None:
    for change in ARCHIVED_CHANGES:
        assert (ARCHIVE / change / "proposal.md").is_file(), change
        assert (ARCHIVE / change / "tasks.md").is_file(), change


def test_archived_changes_have_no_open_tasks() -> None:
    for change in ARCHIVED_CHANGES:
        tasks = (ARCHIVE / change / "tasks.md").read_text(encoding="utf-8")
        unchecked = re.findall(r"- \[ \]", tasks)
        assert not unchecked, f"{change} archived with unfinished tasks"


def test_archived_deltas_are_promoted_verbatim() -> None:
    for change in ARCHIVED_CHANGES:
        delta_root = ARCHIVE / change / "specs"
        capabilities = [path.parent for path in delta_root.glob("*/spec.md")]
        assert capabilities, change
        for capability in capabilities:
            canonical = SPECS / capability.name / "spec.md"
            assert canonical.is_file(), f"missing canonical spec for {capability.name}"
            delta_text = (capability / "spec.md").read_text(encoding="utf-8")
            canonical_text = canonical.read_text(encoding="utf-8")
            for bullet in requirement_bullets(delta_text):
                assert bullet in canonical_text, f"{change}/{capability.name}: {bullet[:60]}..."
            assert canonical_text.index("## Requirements") < canonical_text.index("- ")


def test_canonical_specs_trace_to_an_archive() -> None:
    archived_capabilities: set[str] = set()
    for change in ARCHIVED_CHANGES:
        archived_capabilities.update(path.name for path in (ARCHIVE / change / "specs").glob("*"))
    for spec_dir in SPECS.glob("*"):
        assert spec_dir.name in archived_capabilities, f"orphan canonical spec: {spec_dir.name}"


def test_live_changes_are_not_archived() -> None:
    for path in CHANGES.iterdir():
        if path.is_dir() and path.name != "archive":
            assert path.name not in ARCHIVED_CHANGES, path.name
