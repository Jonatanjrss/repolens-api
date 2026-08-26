import uuid
from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, field_validator


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    slug: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=64)
    repository_url: AnyHttpUrl | None = None


class ProjectOut(ProjectCreate):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    created_at: datetime


class TokenOut(BaseModel):
    id: uuid.UUID
    prefix: str
    token: str
    created_at: datetime


class RuleResultIn(BaseModel):
    rule_id: str = Field(min_length=1, max_length=128)
    status: Literal["passed", "failed", "skipped"]
    points: Decimal
    evidence: dict[str, Any] | list[Any] | str | None = None
    guidance: str = Field(default="", max_length=10_000)


class RuleResultOut(RuleResultIn):
    model_config = ConfigDict(from_attributes=True)


class RunIn(BaseModel):
    commit_sha: str = Field(pattern=r"^[0-9a-fA-F]{40,64}$")
    branch: str = Field(min_length=1, max_length=255)
    score: Decimal = Field(ge=0, le=100)
    schema_version: Literal["1"]
    scanned_at: datetime
    results: Sequence[RuleResultIn] = Field(max_length=10_000)

    @field_validator("scanned_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("scanned_at must include timezone")
        return value


class RunOut(RunIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    project_id: uuid.UUID
    received_at: datetime
    results: Sequence[RuleResultOut]


class RunPage(BaseModel):
    items: list[RunOut]
    next_cursor: str | None


class TrendPoint(BaseModel):
    commit_sha: str
    score: Decimal
    scanned_at: datetime


class RuleSummary(BaseModel):
    rule_id: str
    passed: int
    failed: int
    skipped: int


class TrendsOut(BaseModel):
    project_id: uuid.UUID
    points: list[TrendPoint]
    rule_summary: list[RuleSummary]


class ErrorBody(BaseModel):
    code: str
    message: str
    request_id: str
    details: list[dict[str, str]] | None = None


class ErrorOut(BaseModel):
    error: ErrorBody
