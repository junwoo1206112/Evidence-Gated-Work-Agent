from app.services.llm_proposal import build_provider


def test_connection_aborted_is_unavailable_without_exposing_error(settings, monkeypatch):
    from dataclasses import replace
    provider = build_provider(replace(settings, llm_mode="local_openai_compatible",
                                      llm_base_url="http://127.0.0.1:11434/v1"))
    def abort(_request):
        raise ConnectionAbortedError("private transport detail")
    monkeypatch.setattr(provider, "_open", abort)
    result = provider.propose("test", [])
    assert result.decision == "UNAVAILABLE"
    assert result.hold_reason == "provider_unavailable"
    assert result.proposal is None
