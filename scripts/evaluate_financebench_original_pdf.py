"""Evaluate unchanged Agent retrieval on original FinanceBench filing PDFs.

Public 150-question sample by Patronus AI, CC BY-NC 4.0. The four-PDF,
26-question subset was fixed before scoring. Source files stay outside Git.
This measures evidence-page retrieval only, never answer or approval accuracy.
Requires pypdf 5.9.0 (`python -m pip install -e '.[dev]'`).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.request import urlopen

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services.corpus import Corpus, CorpusDocument
from app.services.retrieval import Retriever
from app.services.retrieval_fusion import EnglishRankFusionRetriever

MANIFEST = ROOT / "evals/financebench_original_pdf_manifest_v1.json"
PRIVATE_CACHE = Path.home() / ".cache/evidence-gated-work-agent/financebench"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def words_for_alignment(value: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]{3,}", value.lower()))


def fetch_verified(url: str, expected_sha: str, destination: Path, offline: bool) -> bytes:
    if destination.exists():
        data = destination.read_bytes()
    elif offline:
        raise FileNotFoundError(f"offline source missing: {destination}")
    else:
        with urlopen(url, timeout=90) as response:
            data = response.read()
        if sha256(data) != expected_sha:
            raise ValueError(f"upstream file hash changed: {url}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
    if sha256(data) != expected_sha:
        raise ValueError(f"source file hash mismatch: {destination}")
    return data


def evaluate(manifest_path: Path = MANIFEST, cache: Path = PRIVATE_CACHE,
             offline: bool = False, english_lexical: bool = False,
             english_morphology: bool = False, rank_fusion: bool = False) -> dict:
    if rank_fusion and (english_lexical or english_morphology):
        raise ValueError("rank fusion is a separate candidate; do not combine flags")
    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes)
    commit = manifest["source_commit"]
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("source commit must be pinned")
    base = f"https://raw.githubusercontent.com/patronus-ai/financebench/{commit}"
    raw = fetch_verified(f"{base}/data/financebench_open_source.jsonl",
                         manifest["dataset_jsonl_sha256"], cache / "financebench_open_source.jsonl", offline)
    by_id = {row["financebench_id"]: row for row in (json.loads(line) for line in raw.splitlines() if line)}
    cases = manifest["cases"]
    if len(cases) != len({item["financebench_id"] for item in cases}):
        raise ValueError("duplicate case ID")
    for item in cases:
        row = by_id.get(item["financebench_id"])
        if row is None or row["doc_name"] != item["doc_name"]:
            raise ValueError("benchmark question changed or missing")
        if sha256(row["question"].encode()) != item["question_sha256"]:
            raise ValueError("benchmark question text changed")
        if [e["evidence_page_num"] for e in row["evidence"]] != item["evidence_pages"]:
            raise ValueError("benchmark evidence pages changed")
        if [sha256(e["evidence_text"].encode()) for e in row["evidence"]] != item["evidence_text_sha256"]:
            raise ValueError("benchmark evidence text changed")

    pages_by_doc: dict[str, list[str]] = {}
    documents = []
    extraction = []
    for source in manifest["documents"]:
        name = source["doc_name"]
        if not re.fullmatch(r"[A-Z0-9_]+", name):
            raise ValueError("unsafe filing name")
        pdf = cache / f"{name}.pdf"
        fetch_verified(f"{base}/pdfs/{name}.pdf", source["pdf_sha256"], pdf, offline)
        reader = PdfReader(pdf)
        pages = [page.extract_text() or "" for page in reader.pages]
        pages_by_doc[name] = pages
        extraction.append({"doc_name": name, "pages": len(pages),
                           "empty_pages": sum(not page.strip() for page in pages)})
        for index, content in enumerate(pages):
            if not content.strip():
                continue
            page_id = f"{name}:{index}"
            documents.append(CorpusDocument(
                page_id, name, f"page {index}", f"{base}/pdfs/{name}.pdf",
                "public_summary", content[:300], content, None, None, None,
                None, None, "FinanceBench source filing; check source rights", "source_chunk",
            ))

    corpus = Corpus("financebench-original-pdf-v1", sha256(manifest_bytes), tuple(documents),
                    {doc.document_id: doc for doc in documents})
    retriever = (EnglishRankFusionRetriever(corpus) if rank_fusion else
                 Retriever(corpus, english_lexical=english_lexical,
                           english_morphology=english_morphology))
    results = []
    for item in cases:
        row = by_id[item["financebench_id"]]
        name = item["doc_name"]
        alignment = []
        for evidence in row["evidence"]:
            index = evidence["evidence_page_num"]
            if not isinstance(index, int) or not 0 <= index < len(pages_by_doc[name]):
                raise ValueError("gold page outside original PDF")
            gold_words = words_for_alignment(evidence.get("evidence_text_full_page", ""))
            pdf_words = words_for_alignment(pages_by_doc[name][index])
            overlap = len(gold_words & pdf_words) / max(1, len(gold_words))
            alignment.append(round(overlap, 3))
        if any(value < 0.8 for value in alignment):
            raise ValueError(f"benchmark evidence page does not align to original PDF: {item['financebench_id']}")
        hits = retriever.search(row["question"], top_k=10)
        retrieved = [hit.document.document_id for hit in hits]
        gold = [f"{name}:{page}" for page in item["evidence_pages"]]
        ranks = [retrieved.index(page) + 1 if page in retrieved else None for page in gold]
        results.append({"financebench_id": item["financebench_id"], "doc_name": name,
                        "question_type": item["question_type"], "reasoning": item["reasoning"],
                        "gold_pages": item["evidence_pages"], "gold_page_ranks_top10": ranks,
                        "retrieved_top10": retrieved, "page_alignment_overlap": alignment})
    return {
        "benchmark": manifest["benchmark"], "source_commit": commit,
        "manifest_sha256": sha256(manifest_bytes),
        "english_lexical": english_lexical,
        "english_morphology": english_morphology,
        "rank_fusion": rank_fusion,
        "scope": "original PDF page retrieval across four 2022 10-Ks; pre-existing human annotations; not newly blinded for this repo; no answer, composite-coverage or Agent approval evaluation",
        "documents": len(pages_by_doc), "indexed_pages": len(documents), "questions": len(results),
        "source_extraction": extraction,
        "any_gold_at_1": sum(any(rank == 1 for rank in case["gold_page_ranks_top10"]) for case in results),
        "any_gold_at_5": sum(any(rank is not None and rank <= 5 for rank in case["gold_page_ranks_top10"]) for case in results),
        "any_gold_at_10": sum(any(rank is not None for rank in case["gold_page_ranks_top10"]) for case in results),
        "all_gold_at_10": sum(all(rank is not None for rank in case["gold_page_ranks_top10"]) for case in results),
        "cases": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=PRIVATE_CACHE)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--english-lexical", action="store_true",
                        help="opt-in preregistered English word-level lexical candidate (default off = production behavior)")
    parser.add_argument("--english-morphology", action="store_true",
                        help="opt-in English inflection diagnostic; requires --english-lexical")
    parser.add_argument("--rank-fusion", action="store_true",
                        help="research-only fixed 0.7/0.3 English rank-fusion candidate")
    args = parser.parse_args()
    print(json.dumps(evaluate(cache=args.cache, offline=args.offline,
                              english_lexical=args.english_lexical,
                              english_morphology=args.english_morphology,
                              rank_fusion=args.rank_fusion), ensure_ascii=False, indent=2))
