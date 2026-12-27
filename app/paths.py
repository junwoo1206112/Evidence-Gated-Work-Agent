"""Repository-root resolution for checked-in runtime resources.

The app reads three kinds of repo-relative resources: the default corpus
path (``data/public_corpus``), the served verification record
(``docs/verification.md``) and the committed fixed-evaluation artifacts
(``evals/results.json``).  Deriving those locations from ``__file__`` ties the
app to a source checkout; when the package is installed (Docker image,
pip), the location must be stated explicitly instead.

Resolution order (evaluated at call time, not import time, so tests and
subprocesses can inject a value):
1. ``EGWA_REPO_ROOT`` environment variable (absolute path).
2. Fallback: the parent of the ``app`` package (a source checkout), which
   matches the historical behavior of local runs and the Render deployment.
"""
from __future__ import annotations

import os
from pathlib import Path

_PACKAGE_PARENT = Path(__file__).resolve().parents[1]


def repo_root() -> Path:
    override = os.environ.get("EGWA_REPO_ROOT", "").strip()
    if override:
        return Path(override).resolve()
    return _PACKAGE_PARENT
