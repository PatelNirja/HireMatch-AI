from datetime import datetime
from pydantic import BaseModel, Field

from app.schemas.job_schema import JobDescription
from app.schemas.resume_schema import Resume


class HealthResponse(BaseModel):
    status: str
    service: str
    database: str


class JobAnalyzeRequest(BaseModel):
    job_description: str = Field(
        ...,
        min_length=1,
        description="Raw job description text to analyze.",
    )


class JobAnalyzeResponse(BaseModel):
    job_id: int
    job_title: str | None = None
    extracted_requirements: JobDescription
    created_at: datetime


class ResumeParseResponse(BaseModel):
    filename: str
    resume: Resume


class ScoreBreakdown(BaseModel):
    skills: float | None = None
    experience: float | None = None
    projects: float | None = None
    education: float | None = None


class RelevantProjectItem(BaseModel):
    name: str
    matched_technologies: list[str] = Field(default_factory=list)


class CandidateScreeningResult(BaseModel):
    rank: int
    candidate_name: str
    source_file: str
    weighted_evidence_score: float | None = None
    score_breakdown: ScoreBreakdown
    matched_required_skills: list[str] = Field(default_factory=list)
    missing_required_skills: list[str] = Field(default_factory=list)
    matched_preferred_skills: list[str] = Field(default_factory=list)
    missing_preferred_skills: list[str] = Field(default_factory=list)
    relevant_projects: list[RelevantProjectItem] = Field(default_factory=list)
    evaluation_notes: list[str] = Field(default_factory=list)


class ScreeningFailure(BaseModel):
    file: str
    error: str


class ScreeningResponse(BaseModel):
    screening_id: int
    job_id: int
    job_title: str | None = None
    total_resumes: int
    successful_count: int
    failure_count: int
    ranked_candidates: list[CandidateScreeningResult] = Field(default_factory=list)
    failures: list[ScreeningFailure] = Field(default_factory=list)
    created_at: datetime
    disclaimer: str = (
        "Scores represent job-evidence matching only and are intended for HR "
        "decision support, not automated hiring or rejection."
    )


class ScreeningSummaryItem(BaseModel):
    screening_id: int
    job_id: int
    job_title: str | None = None
    total_resumes: int
    successful_count: int
    failure_count: int
    created_at: datetime


class ScreeningHistoryResponse(BaseModel):
    screenings: list[ScreeningSummaryItem] = Field(default_factory=list)


class ScreeningDetailResponse(ScreeningResponse):
    original_job_description: str
    extracted_requirements: JobDescription

