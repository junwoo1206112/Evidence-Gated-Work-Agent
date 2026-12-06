from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class CreateRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request: str = Field(min_length=1, max_length=500)
    demo_mode: Literal["none", "fail_once", "fail_twice"] = "none"


class ApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject"]
    reason: str = Field(default="", max_length=300)


class ExecutionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idempotency_key: str = Field(min_length=8, max_length=64)


class QuestionReviewItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=500)
    status: Literal["supported", "unsupported", "uncertain"]
    evidence_ids: list[str] = Field(default_factory=list, max_length=20)


class QuestionReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[QuestionReviewItem] = Field(min_length=1, max_length=20)
    confirmed: bool = False


class ConflictReviewItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: str = Field(min_length=1, max_length=200)
    status: Literal["clear", "conflict", "uncertain"]
    reason: str = Field(min_length=1, max_length=300)


class ConflictReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[ConflictReviewItem] = Field(max_length=200)
