"""Typed contracts shared by the API, the agent and the report generator."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

TaskStatus = Literal["pending", "running", "done", "failed", "skipped"]
HypothesisStatus = Literal["verified", "suspected", "unverified", "inconclusive"]


class FailureRule(BaseModel):
    tool: str
    mode: Literal["timeout", "malformed", "empty", "parse_exception", "temporary_failure"]
    times: int = Field(1, ge=1, le=10)


class InvestigationRequest(BaseModel):
    goal: str = Field(min_length=10, max_length=2000)
    service: str | None = Field(None, max_length=80)
    scenario: str | None = Field(None, pattern=r"^[A-Za-z0-9_\-]{1,64}$")
    data_sources: list[Literal["logs", "deployments", "metrics", "api", "database"]] | None = None
    max_iterations: int | None = Field(None, ge=1, le=50)
    max_tool_calls: int | None = Field(None, ge=1, le=100)
    failure_injection: list[FailureRule] | None = None
    llm_mode: Literal["mock", "openai"] | None = None


class GoalSpec(BaseModel):
    service: str = "unknown"
    incident_description: str = ""
    symptoms: list[str] = []
    timeframe: str | None = None
    incident_time: str | None = None
    data_sources: list[str] = []
    desired_outcome: str = ""
    constraints: list[str] = []
    missing_info: list[str] = []


class Task(BaseModel):
    id: str
    description: str
    objective: str = ""
    tool: str
    inputs: dict[str, Any] = {}
    depends_on: list[str] = []
    status: TaskStatus = "pending"
    expected_evidence: str = ""
    completion_criteria: str = ""
    attempts: int = 0
    result_summary: str = ""
    skip_reason: str | None = None
    origin: Literal["initial", "reflection"] = "initial"


class Evidence(BaseModel):
    id: str
    task_id: str
    tool: str
    kind: str
    summary: str
    facts: dict[str, Any] = {}
    timestamp: str | None = None
    source: str | None = None


class Hypothesis(BaseModel):
    id: str = "H?"
    category: str
    statement: str
    status: HypothesisStatus
    confidence: Literal["low", "medium", "high"] = "low"
    supporting_evidence: list[str] = []
    contradicting_evidence: list[str] = []
    rationale: str = ""
    onset: str | None = None
    downgraded_from: str | None = None


class Reflection(BaseModel):
    assessment: Literal["ok", "empty", "failed", "unexpected", "insufficient"] = "ok"
    notes: str = ""
    new_tasks: list[Task] = []
    modify_tasks: dict[str, dict[str, Any]] = {}
    skip_task_ids: list[str] = []
    conclude: bool = False


class ToolErrorInfo(BaseModel):
    type: str
    message: str
    retryable: bool = False
    hint: str | None = None


class ToolResult(BaseModel):
    tool: str
    ok: bool
    data: dict[str, Any] | None = None
    error: ToolErrorInfo | None = None
    metadata: dict[str, Any] = {}


class StrictOut(BaseModel):
    """Base for tool outputs: unknown fields are rejected so malformed responses are detected."""
    model_config = ConfigDict(extra="forbid")
