from dataclasses import replace

from app.services.manifest_auth_shadow import sign, verify
from app.services.policy_inventory_shadow import inspect
from tests.test_conflict_guard_shadow import setup_case


def test_external_key_mac_detects_payload_change_and_cross_run_replay():
    key = b"k" * 32
    tag = sign("run-a", "payload", key)
    assert verify("run-a", "payload", key, tag)
    assert not verify("run-b", "payload", key, tag)
    assert not verify("run-a", "changed", key, tag)
    assert not verify("run-a", "payload", b"z" * 32, tag)
    assert not verify("run-a", "payload", b"short", tag)
    # Recomputing an ordinary checksum with the altered payload cannot forge the MAC.
    import hashlib
    altered = "changed"
    forged_checksum = hashlib.sha256(altered.encode()).hexdigest()
    assert not verify("run-a", altered, key, forged_checksum)


def test_whole_corpus_inventory_finds_unreached_group_and_missing_metadata():
    _, hits = setup_case()
    doc = hits[0].document
    outside = replace(doc, document_id="outside", policy_key="p", policy_scope="s", policy_value="1")
    unknown = replace(doc, document_id="unknown", policy_key=None, policy_scope=None, policy_value=None)
    report = inspect([outside, unknown], ["unrelated"])
    assert report["unreached_groups"][0]["document_ids"] == ["outside"]
    assert report["incomplete_metadata"] == ["unknown"]
    assert report["status"] == "UNKNOWN"
