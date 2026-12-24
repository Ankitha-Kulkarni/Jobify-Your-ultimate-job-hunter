from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class Job(BaseModel):
    id: str
    title: str
    company: str = "Unknown"
    location: str = ""
    url: str = ""
    description: str = ""
    source: str = "manual"


class Preferences(BaseModel):
    locations: list[str] = []
    min_salary: Optional[str] = None
    work_mode: str = "any"
    interests: list[str] = []


class Profile(BaseModel):
    name: str = ""
    cv_path: str = "cv.md"
    target_roles: list[str] = []
    skills: list[str] = []
    preferences: Preferences = Preferences()
    deal_breakers: list[str] = []


class SubScores(BaseModel):
    skills_match: float = Field(ge=0, le=5)
    role_fit: float = Field(ge=0, le=5)
    logistics_fit: float = Field(ge=0, le=5)
    growth_interest: float = Field(ge=0, le=5)


class ScoreResult(BaseModel):
    """What the LLM returns. The overall score is computed in code, not by the LLM."""

    sub_scores: SubScores
    matched_skills: list[str] = []
    missing_skills: list[str] = []
    deal_breakers_hit: list[str] = []
    rationale: str = ""


class Outcome(BaseModel):
    job: Job
    overall: float
    decision: str  # "apply" | "skip"
    reason: str
    result: Optional[ScoreResult] = None
