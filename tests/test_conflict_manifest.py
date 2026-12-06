import json

from tests.conftest import approve, create_run, run_id_of


def test_manifest_retains_hits_targets_and_reports_missing_metadata(client, service):
    result = create_run(client).json()
    run_id = result["run"]["run_id"]
    with service.db.read() as db:
        row = db.execute("SELECT * FROM retrieval_manifests WHERE run_id=?", (run_id,)).fetchone()
    manifest = json.loads(row["manifest_json"])
    assert {h["document"]["document_id"] for h in manifest["hits"]} == {e["document_id"] for e in result["evidence"]}
    assert result["conflict_scope"]["status"] == "UNKNOWN"
    assert result["conflict_scope"]["missing_metadata"] == manifest["missing_metadata"]
    keys = {(h["document"]["policy_key"], h["document"]["policy_scope"] or "")
            for h in manifest["hits"] if h["document"]["policy_key"] and h["score"] >= manifest["scan_floor"]}
    assert {d["document_id"] for d in manifest["conflict_targets"]} == {
        d.document_id for d in service.corpus.documents if (d.policy_key, d.policy_scope or "") in keys}


def test_manifest_key_removed_or_deleted_blocks_approval(client, service):
    for operation in ("key", "delete"):
        run_id = run_id_of(create_run(client))
        with service.db.transaction() as db:
            if operation == "delete":
                db.execute("DELETE FROM retrieval_manifests WHERE run_id=?", (run_id,))
            else:
                raw = db.execute("SELECT manifest_json FROM retrieval_manifests WHERE run_id=?", (run_id,)).fetchone()[0]
                manifest = json.loads(raw)
                manifest["hits"][0]["document"]["policy_key"] = None
                db.execute("UPDATE retrieval_manifests SET manifest_json=? WHERE run_id=?", (json.dumps(manifest), run_id))
        response = approve(client, run_id)
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "E_EVIDENCE_STALE"
