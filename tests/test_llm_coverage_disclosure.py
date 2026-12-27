from types import SimpleNamespace

from app.services.llm_proposal import verify_proposal


def test_valid_quote_does_not_mean_all_user_questions_are_answered():
    evidence = [SimpleNamespace(document_id="refund", excerpt="영수증이 있으면 환불 가능합니다.")]
    proposal = {"summary": "답변", "claims": [{"text": evidence[0].excerpt, "evidence_ids": ["refund"]}], "caveats": []}
    # The verifier never receives the question, so ACCEPTED cannot mean coverage.
    assert verify_proposal(proposal, evidence) == ("ACCEPTED", None)
