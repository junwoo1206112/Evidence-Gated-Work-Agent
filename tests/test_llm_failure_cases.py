"""Offline regression checks; no LLM model or external API is contacted."""
from types import SimpleNamespace

import pytest

from app.config import Settings
from app.services.llm_proposal import OpenAICompatibleProposalProvider, verify_proposal
from tests.conftest import CORPUS_PATH


def proposal(text):
    return {"summary": "인용", "claims": [{"text": text, "evidence_ids": ["doc"]}], "caveats": []}


@pytest.mark.parametrize("quote", ["보증금은 100", "환급이 가능합니다"])
def test_partial_number_and_omitted_negation_are_held(quote):
    evidence = [SimpleNamespace(document_id="doc", excerpt="보증금은 1000원이며 환급이 가능합니다. 단, 조기 해지 시에는 불가능합니다.")]
    assert verify_proposal(proposal(quote), evidence)[0] == "HOLD"


def test_full_excerpt_is_accepted_as_non_authoritative_citation():
    text = "보증금은 1000원이며 환급이 가능합니다. 단, 조기 해지 시에는 불가능합니다."
    assert verify_proposal(proposal(text), [SimpleNamespace(document_id="doc", excerpt=text)])[0] == "ACCEPTED"


@pytest.mark.parametrize("body", [b"{bad json", b"\xff\xfe", b'{}', b'{"choices": []}', b'{"choices": [{"message": {"content": "not json"}}]}'])
def test_malformed_provider_http_response_fails_closed(tmp_path, monkeypatch, body):
    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self, size): return body

    monkeypatch.setattr("urllib.request.OpenerDirector.open", lambda opener, request, timeout=None: Response())
    placeholder = "fake-test-token"
    provider = OpenAICompatibleProposalProvider(Settings(db_path=tmp_path / "test.db", corpus_path=CORPUS_PATH,
        llm_api_key=placeholder, llm_mode="openai_compatible"))
    result = provider.propose("테스트", [])
    assert (result.decision, result.hold_reason, result.proposal) == ("HOLD", "malformed_provider_response", None)


def test_timeout_fails_closed(tmp_path, monkeypatch):
    def timeout(opener, request, timeout=None):
        raise TimeoutError("test timeout")
    monkeypatch.setattr("urllib.request.OpenerDirector.open", timeout)
    placeholder = "fake-test-token"
    provider = OpenAICompatibleProposalProvider(Settings(db_path=tmp_path / "test.db", corpus_path=CORPUS_PATH,
        llm_api_key=placeholder, llm_mode="openai_compatible"))
    result = provider.propose("테스트", [])
    assert (result.decision, result.hold_reason, result.proposal) == ("UNAVAILABLE", "provider_unavailable", None)


def test_incomplete_http_response_is_unavailable(tmp_path, monkeypatch):
    import http.client
    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self, size): raise http.client.IncompleteRead(b"partial", 100)
    monkeypatch.setattr("urllib.request.OpenerDirector.open", lambda opener, request, timeout=None: Response())
    placeholder = "fake-test-token"
    provider = OpenAICompatibleProposalProvider(Settings(db_path=tmp_path / "test.db", corpus_path=CORPUS_PATH,
        llm_api_key=placeholder, llm_mode="openai_compatible"))
    result = provider.propose("테스트", [])
    assert (result.decision, result.hold_reason, result.proposal) == ("UNAVAILABLE", "provider_unavailable", None)
