from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.connection import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class JobRecord(Base):
    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    original_description: Mapped[str] = mapped_column(Text, nullable=False)
    extracted_requirements: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )

    screening_sessions: Mapped[list["ScreeningSession"]] = relationship(
        back_populates="job",
        cascade="all, delete-orphan",
    )


class ScreeningSession(Base):
    __tablename__ = "screening_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    job_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    total_resumes: Mapped[int] = mapped_column(Integer, nullable=False)
    successful_count: Mapped[int] = mapped_column(Integer, nullable=False)
    failure_count: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )

    job: Mapped["JobRecord"] = relationship(back_populates="screening_sessions")
    results: Mapped[list["ScreeningResultRecord"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
    )


class ScreeningResultRecord(Base):
    __tablename__ = "screening_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    screening_session_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("screening_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    candidate_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    evidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    score_breakdown: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    evaluation_notes: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    matched_required_skills: Mapped[list[str] | None] = mapped_column(
        JSON, nullable=True
    )
    missing_required_skills: Mapped[list[str] | None] = mapped_column(
        JSON, nullable=True
    )
    matched_preferred_skills: Mapped[list[str] | None] = mapped_column(
        JSON, nullable=True
    )
    missing_preferred_skills: Mapped[list[str] | None] = mapped_column(
        JSON, nullable=True
    )
    relevant_projects: Mapped[list[dict] | None] = mapped_column(JSON, nullable=True)
    processing_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="success"
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    session: Mapped["ScreeningSession"] = relationship(back_populates="results")

