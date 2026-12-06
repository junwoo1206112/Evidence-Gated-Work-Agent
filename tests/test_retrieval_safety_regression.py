"""Guard the two-record gate against known under-specified questions."""
import pytest


@pytest.mark.parametrize("query", [
    "시설공사 계약보증금에 관한 내용을 알려줘",
    "시설공사 계약보증금과 화성 정착지 우주 보험 약관을 함께 확인해줘",
    "우주선 계약보증금과 지연배상금의 화성 보험 규정을 확인해줘",
])
def test_single_topic_or_mixed_unsupported_request_does_not_gain_approval(client, query):
    response = client.post("/api/runs", json={"request": query, "demo_mode": "none"})
    assert response.status_code == 201
    body = response.json()
    assert body["run"]["status"] == "EVIDENCE_INSUFFICIENT"
    assert body["plan"] is None
