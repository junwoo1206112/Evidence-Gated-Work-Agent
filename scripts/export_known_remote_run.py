"""Save one known public demo run as a private JSON snapshot.

Usage: python scripts/export_known_remote_run.py https://example.onrender.com run_<32 hex> C:/private/run.json
This is a per-run read-only export, not a full SQLite backup or restore tool.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen


RUN_ID = re.compile(r"run_[0-9a-f]{32}\Z")


def export_run(base_url: str, run_id: str, destination: Path) -> dict:
    parsed = urlparse(base_url)
    if parsed.scheme != "https" or not parsed.netloc or parsed.path not in ("", "/"):
        raise ValueError("base URL must be an HTTPS origin")
    if not RUN_ID.fullmatch(run_id):
        raise ValueError("run ID must be run_ followed by 32 lowercase hex digits")
    destination = destination.resolve()
    if destination.exists():
        raise ValueError("destination already exists")

    with urlopen(f"{base_url.rstrip('/')}/api/runs/{run_id}", timeout=60) as response:
        payload = json.load(response)
    if payload.get("run", {}).get("run_id") != run_id:
        raise ValueError("remote response has a different run ID")
    if not isinstance(payload.get("audit"), list) or not isinstance(payload.get("evidence"), list):
        raise ValueError("remote response is missing audit or evidence")
    data = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8") + b"\n"
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("xb") as file:
        file.write(data)
    return {
        "path": str(destination), "sha256": hashlib.sha256(data).hexdigest(),
        "run_id": run_id, "audit_events": len(payload["audit"]),
        "audit_chain_valid_reported": payload.get("audit_chain", {}).get("valid"),
        "scope": "one known run snapshot; not server-side durable storage or complete history",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_url")
    parser.add_argument("run_id")
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(export_run(args.base_url, args.run_id, args.destination), ensure_ascii=False, indent=2))
