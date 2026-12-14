"""Structured output shapes. The LLM must fill these in; Pydantic checks the result.

If the model returns something that does not fit (for example severity "urgent"), the
call fails validation and is retried once, instead of passing bad data to the UI.
"""
from typing import Literal

from pydantic import BaseModel, Field

Severity = Literal["high", "medium", "low"]


class RepoAnalysis(BaseModel):
    """Step 1 of the workflow: what is this project?"""
    purpose: str = Field(description="One or two sentences: what the project does.")
    tech_stack: list[str] = Field(default_factory=list, description="Languages, frameworks, libraries.")
    architecture: str = Field(description="Short description of how the code is organised.")
    entry_points: list[str] = Field(default_factory=list, description="Files where the program starts.")
    risks: list[str] = Field(default_factory=list, description="Areas worth reviewing closely.")


class Finding(BaseModel):
    severity: Severity
    title: str = Field(description="Short headline, under 12 words.")
    file: str = Field(description="Path of the file the finding is about.")
    line: int | None = Field(default=None, description="Line number, if known.")
    explanation: str = Field(description="What is wrong and why it matters.")
    suggestion: str = Field(description="How to fix it, described in words (no full rewrite).")


class CodeReview(BaseModel):
    """Step 2 of the workflow: review result."""
    summary: str = Field(description="Two or three sentences on overall code quality.")
    overall_quality: Literal["poor", "fair", "good", "excellent"]
    findings: list[Finding] = Field(default_factory=list)


class Improvement(BaseModel):
    title: str
    rationale: str = Field(description="Why this change is worth making.")
    files: list[str] = Field(default_factory=list, description="Files that would be affected.")
    effort: Literal["small", "medium", "large"]


class ImprovementPlan(BaseModel):
    """Step 3 of the workflow: what to change. Nothing is applied automatically."""
    improvements: list[Improvement] = Field(default_factory=list)
