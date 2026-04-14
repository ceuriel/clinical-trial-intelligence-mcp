from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


class SourceCitation(BaseModel):
    source: str
    url: str | None = None
    note: str | None = None


class TrialRecord(BaseModel):
    trial_id: str
    title: str
    indication: str | None = None
    phase: str | None = None
    overall_status: str | None = None
    sponsor: str | None = None
    sponsor_type: str | None = None
    enrollment: int | None = None
    study_type: str | None = None
    intervention_model: str | None = None
    allocation: str | None = None
    masking: str | None = None
    primary_purpose: str | None = None
    biomarkers: list[str] = Field(default_factory=list)
    drugs: list[str] = Field(default_factory=list)
    targets: list[str] = Field(default_factory=list)
    countries: list[str] = Field(default_factory=list)
    start_date: str | None = None
    completion_date: str | None = None
    has_results: bool = False
    publications: list[str] = Field(default_factory=list)
    source_citations: list[SourceCitation] = Field(default_factory=list)
    raw: dict[str, Any] = Field(default_factory=dict)


class BenchmarkResponse(BaseModel):
    indication: str
    phase_filter: str | None = None
    geography_filter: str | None = None
    total_trials: int
    by_phase: dict[str, int]
    by_status: dict[str, int]
    by_sponsor: dict[str, int]
    median_enrollment: float | None
    biomarkers_seen: list[str]
    sample_trials: list[dict[str, Any]]
    citations: list[SourceCitation]


class CounterfactualResponse(BaseModel):
    trial_id: str
    observed_proxy_probability: float
    counterfactual_proxy_probability: float
    delta: float
    interventions: dict[str, Any]
    outcome_definition: str
    assumptions: list[str]
    warnings: list[str]
    citations: list[SourceCitation]


ToolMode = Literal['cli', 'http', 'off']
