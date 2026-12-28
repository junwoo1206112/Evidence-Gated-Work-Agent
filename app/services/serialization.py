"""Small pure helpers shared across the service layer.

`iso` is the stored timestamp format; `safe_json` degrades corrupted stored
JSON to a caller-provided default instead of raising.
"""
from __future__ import annotations

import json
from datetime import datetime


def iso(value: datetime) -> str:
    return value.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def safe_json(value: str | None, default):
    if value is None:
        return default
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default
