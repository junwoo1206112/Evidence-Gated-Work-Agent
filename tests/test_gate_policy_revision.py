from app.config import Settings
from tests.conftest import create_run, run_id_of, approve


def test_revision_change_updates_hash_and_blocks_existing_run(client, service, monkeypatch):
    run_id = run_id_of(create_run(client))
    before = service.settings.gate_config_hash()
    monkeypatch.setattr("app.config.GATE_POLICY_REVISION", "test-policy-v2")
    after = service.settings.gate_config_hash()
    assert before != after
    # A restarted app's gate captures the new settings hash.
    monkeypatch.setattr(service.gate, "config_hash", after)
    result = approve(client, run_id)
    assert result.status_code == 409
    assert result.json()["error"]["code"] == "E_CONFIG_CHANGED"
    assert service.db.count_rows(run_id)["executions"] == 0
