from __future__ import annotations

from pathlib import Path

from app.paths import repo_root

ROOT = Path(__file__).resolve().parents[1]


def test_repo_root_defaults_to_source_checkout(monkeypatch) -> None:
    monkeypatch.delenv("EGWA_REPO_ROOT", raising=False)
    assert repo_root() == ROOT


def test_repo_root_env_override_wins(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("EGWA_REPO_ROOT", str(tmp_path))
    assert repo_root() == tmp_path.resolve()


def test_repo_root_env_override_strips_whitespace(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("EGWA_REPO_ROOT", f"  {tmp_path}  ")
    assert repo_root() == tmp_path.resolve()


def test_repo_root_env_empty_value_falls_back(monkeypatch) -> None:
    monkeypatch.setenv("EGWA_REPO_ROOT", "   ")
    assert repo_root() == ROOT
