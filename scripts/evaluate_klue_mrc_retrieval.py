"""Evaluate source-passage retrieval using human-authored KLUE-MRC labels.

This is an offline retrieval check, not answer quality, approval safety, or
performance on procurement documents. Upstream rows are pinned by hash.
"""
from __future__ import annotations

import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services.corpus import Corpus, CorpusDocument
from app.services.retrieval import Retriever

MANIFEST = ROOT / "evals/klue_mrc_retrieval_manifest_v1.json"
API = "https://datasets-server.huggingface.co/rows"


def fetch_row(offset: int) -> dict:
    query = urlencode({"dataset": "klue/klue", "config": "mrc", "split": "validation",
                       "offset": offset, "length": 1})
    with urlopen(f"{API}?{query}", timeout=45) as response:
        payload = json.load(response)
    if len(payload.get("rows", [])) != 1 or payload["rows"][0]["row_idx"] != offset:
        raise ValueError(f"unexpected KLUE-MRC row at offset {offset}")
    return payload["rows"][0]["row"]


def fingerprint(row: dict) -> str:
    fields = {key: row[key] for key in ("guid", "context", "question", "is_impossible", "answers")}
    raw = json.dumps(fields, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def evaluate(manifest_path: Path = MANIFEST) -> dict:
    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes)
    items = manifest["rows"]
    offsets = [item["offset"] for item in items]
    if not items or len(offsets) != len(set(offsets)):
        raise ValueError("manifest must have unique, nonempty offsets")
    with ThreadPoolExecutor(max_workers=4) as executor:
        rows = list(executor.map(fetch_row, offsets))
    if any(fingerprint(row) != item["sha256"] or row["guid"] != item["guid"]
           for item, row in zip(items, rows)):
        raise ValueError("upstream KLUE row changed; review before re-evaluating")
    if any(row["is_impossible"] for row in rows) or len({row["context"] for row in rows}) != len(rows):
        raise ValueError("sample must contain distinct answerable passages")
    documents = tuple(
        CorpusDocument(
            row["guid"], "KLUE-MRC passage", "KLUE-MRC validation", manifest["dataset_url"],
            "public_summary", row["context"][:300], row["context"], None, None, None,
            None, None, "KLUE-MRC CC BY-SA 4.0", "source_chunk",
        ) for row in rows
    )
    corpus = Corpus("klue-mrc-v1", hashlib.sha256(manifest_bytes).hexdigest(), documents,
                    {doc.document_id: doc for doc in documents})
    retriever = Retriever(corpus)
    cases = []
    for item, row in zip(items, rows):
        hits = retriever.search(row["question"], top_k=5)
        retrieved = [hit.document.document_id for hit in hits]
        rank = retrieved.index(row["guid"]) + 1 if row["guid"] in retrieved else None
        cases.append({"offset": item["offset"], "guid": row["guid"],
                      "rank_top5": rank, "retrieved_top5": retrieved})
    return {
        "dataset": manifest["dataset_url"], "dataset_revision_at_manifest_creation": manifest["dataset_revision"],
        "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "scope": "human-authored third-party KLUE-MRC labels; 20 fixed answerable passages; retrieval only; no answer, gate, approval or business-domain evaluation",
        "documents": len(documents), "questions": len(cases),
        "hit_at_1": sum(c["rank_top5"] == 1 for c in cases),
        "hit_at_3": sum(c["rank_top5"] is not None and c["rank_top5"] <= 3 for c in cases),
        "hit_at_5": sum(c["rank_top5"] is not None for c in cases),
        "mrr_at_5": round(sum(1 / c["rank_top5"] for c in cases if c["rank_top5"]) / len(cases), 4),
        "cases": cases,
    }


if __name__ == "__main__":
    print(json.dumps(evaluate(), ensure_ascii=False, indent=2))
