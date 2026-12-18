from typing import Literal
from pydantic import BaseModel, Field, ConfigDict

class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")

class RunCreate(Strict):
    goal: str = Field(min_length=8, max_length=2000)
    workspace: str = Field(default="default", min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    require_approval: bool = True
    mode: Literal["demo", "live"] = "demo"

class Approval(Strict):
    approve: bool
    note: str = Field(default="", max_length=500)

class ToolStep(Strict):
    tool: Literal["search_knowledge", "get_metrics", "estimate_savings"]
    query: str = Field(min_length=1, max_length=300)
    rationale: str = Field(min_length=1, max_length=300)

class Plan(Strict):
    summary: str
    steps: list[ToolStep] = Field(min_length=1, max_length=3)

class Report(Strict):
    title: str
    summary: str
    findings: list[str]
    recommendations: list[str]
    sources: list[str]

class Evaluation(Strict):
    relevance: int = Field(ge=0, le=100)
    groundedness: int = Field(ge=0, le=100)
    completeness: int = Field(ge=0, le=100)
    clarity: int = Field(ge=0, le=100)
    feedback: str

    @property
    def score(self):
        return round((self.relevance + self.groundedness + self.completeness + self.clarity) / 4)
