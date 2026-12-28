from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.config import MAX_UPLOAD_SIZE_MB
from app.database.connection import get_db
from app.database.models import JobRecord, ScreeningResultRecord, ScreeningSession
from app.parsers.pdf_parser import extract_text_from_pdf_bytes
from app.schemas.api_schema import (
    CandidateScreeningResult,
    ResumeParseResponse,
    ScreeningDetailResponse,
    ScreeningFailure,
    ScreeningHistoryResponse,
    ScreeningResponse,
    ScreeningSummaryItem,
)
from app.schemas.job_schema import JobDescription
from app.services.job_service import analyze_job_description
from app.services.resume_service import parse_resume
from app.services.upload_service import (
    process_uploaded_pdf_bytes,
    rank_uploaded_evaluations,
    read_and_validate_pdf_upload,
    sanitize_error_message,
    sanitize_filename,
)

router = APIRouter(prefix="/api", tags=["Screening & Resumes"])


@router.post(
    "/parse-resume",
    response_model=ResumeParseResponse,
    status_code=status.HTTP_200_OK,
    summary="Parse a single PDF resume",
    description="Validate one uploaded PDF resume, extract its text, and return structured candidate fields.",
)
async def parse_resume_endpoint(
    resume: UploadFile = File(..., description="PDF resume file to parse."),
) -> ResumeParseResponse:
    """Extract structured candidate information from one uploaded PDF resume."""
    try:
        safe_name, pdf_bytes = await read_and_validate_pdf_upload(resume)
    except ValueError as exc:
        detail = str(exc)
        code = (
            status.HTTP_413_CONTENT_TOO_LARGE
            if f"{MAX_UPLOAD_SIZE_MB} MB" in detail
            else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(status_code=code, detail=detail) from exc

    try:
        resume_text = await run_in_threadpool(
            extract_text_from_pdf_bytes, pdf_bytes, safe_name
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=sanitize_error_message(exc),
        ) from exc

    try:
        parsed_resume = await run_in_threadpool(parse_resume, resume_text)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=sanitize_error_message(exc),
        ) from exc

    return ResumeParseResponse(filename=safe_name, resume=parsed_resume)


@router.post(
    "/screen-candidates",
    response_model=ScreeningResponse,
    status_code=status.HTTP_200_OK,
    summary="Screen and rank multiple PDF resumes",
    description=(
        "Analyze a job description once, evaluate multiple uploaded PDF resumes, "
        "rank successful candidates, record individual failures, and persist results to SQLite."
    ),
)
async def screen_candidates_endpoint(
    job_description: str = Form(..., description="Target job description text."),
    resumes: list[UploadFile] = File(..., description="One or more PDF resume files."),
    db: Session = Depends(get_db),
) -> ScreeningResponse:
    """Screen and rank multiple uploaded PDF resumes against a job description."""
    cleaned_job = job_description.strip()
    if not cleaned_job:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Job description must not be empty.",
        )

    if not resumes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one PDF resume must be uploaded.",
        )

    try:
        extracted_job = await run_in_threadpool(analyze_job_description, cleaned_job)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=sanitize_error_message(exc),
        ) from exc

    successful_evaluations: list[dict] = []
    failures: list[dict] = []

    for upload in resumes:
        safe_name = sanitize_filename(upload.filename)
        try:
            safe_name, pdf_bytes = await read_and_validate_pdf_upload(upload)
            evaluation = await run_in_threadpool(
                process_uploaded_pdf_bytes,
                safe_name,
                pdf_bytes,
                extracted_job,
            )
            successful_evaluations.append(evaluation)
        except Exception as exc:
            failures.append(
                {
                    "file": safe_name,
                    "error": sanitize_error_message(exc),
                }
            )

    ranked_candidates = rank_uploaded_evaluations(successful_evaluations)

    try:
        job_record = JobRecord(
            original_description=cleaned_job,
            extracted_requirements=extracted_job.model_dump(),
        )
        db.add(job_record)
        db.flush()

        session_record = ScreeningSession(
            job_id=job_record.id,
            total_resumes=len(resumes),
            successful_count=len(ranked_candidates),
            failure_count=len(failures),
        )
        db.add(session_record)
        db.flush()

        for candidate in ranked_candidates:
            db.add(
                ScreeningResultRecord(
                    screening_session_id=session_record.id,
                    candidate_name=candidate["candidate_name"],
                    source_filename=candidate["source_file"],
                    evidence_score=candidate["weighted_evidence_score"],
                    rank=candidate["rank"],
                    score_breakdown=candidate["score_breakdown"],
                    evaluation_notes=candidate["evaluation_notes"],
                    matched_required_skills=candidate["matched_required_skills"],
                    missing_required_skills=candidate["missing_required_skills"],
                    matched_preferred_skills=candidate["matched_preferred_skills"],
                    missing_preferred_skills=candidate["missing_preferred_skills"],
                    relevant_projects=candidate["relevant_projects"],
                    processing_status="success",
                    error_message=None,
                )
            )

        for failure in failures:
            db.add(
                ScreeningResultRecord(
                    screening_session_id=session_record.id,
                    candidate_name=None,
                    source_filename=failure["file"],
                    evidence_score=None,
                    rank=None,
                    score_breakdown=None,
                    evaluation_notes=None,
                    processing_status="failed",
                    error_message=failure["error"],
                )
            )

        db.commit()
        db.refresh(session_record)
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to persist screening session results.",
        ) from exc

    return ScreeningResponse(
        screening_id=session_record.id,
        job_id=job_record.id,
        job_title=extracted_job.job_title,
        total_resumes=session_record.total_resumes,
        successful_count=session_record.successful_count,
        failure_count=session_record.failure_count,
        ranked_candidates=[
            CandidateScreeningResult(**c) for c in ranked_candidates
        ],
        failures=[ScreeningFailure(**f) for f in failures],
        created_at=session_record.created_at,
    )


@router.get(
    "/screenings",
    response_model=ScreeningHistoryResponse,
    summary="List previous screening sessions",
)
def list_screenings_endpoint(
    db: Session = Depends(get_db),
) -> ScreeningHistoryResponse:
    """Retrieve all persisted screening sessions ordered by most recent first."""
    stmt = (
        select(ScreeningSession)
        .options(joinedload(ScreeningSession.job))
        .order_by(ScreeningSession.created_at.desc(), ScreeningSession.id.desc())
    )
    sessions = db.scalars(stmt).all()

    items = [
        ScreeningSummaryItem(
            screening_id=s.id,
            job_id=s.job_id,
            job_title=(s.job.extracted_requirements or {}).get("job_title")
            if s.job
            else None,
            total_resumes=s.total_resumes,
            successful_count=s.successful_count,
            failure_count=s.failure_count,
            created_at=s.created_at,
        )
        for s in sessions
    ]
    return ScreeningHistoryResponse(screenings=items)


@router.get(
    "/screenings/{screening_id}",
    response_model=ScreeningDetailResponse,
    summary="Get screening session details",
)
def get_screening_detail_endpoint(
    screening_id: int,
    db: Session = Depends(get_db),
) -> ScreeningDetailResponse:
    """Retrieve full ranked results and failure details for a screening session."""
    stmt = (
        select(ScreeningSession)
        .options(
            joinedload(ScreeningSession.job),
            joinedload(ScreeningSession.results),
        )
        .where(ScreeningSession.id == screening_id)
    )
    session_record = db.scalars(stmt).unique().first()
    if session_record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Screening session {screening_id} not found.",
        )

    extracted_job = JobDescription.model_validate(
        session_record.job.extracted_requirements
    )

    ranked_candidates: list[CandidateScreeningResult] = []
    failures: list[ScreeningFailure] = []

    sorted_results = sorted(
        session_record.results,
        key=lambda r: (r.rank is None, r.rank or 0),
    )
    for row in sorted_results:
        if row.processing_status == "success":
            ranked_candidates.append(
                CandidateScreeningResult(
                    rank=row.rank or 0,
                    candidate_name=row.candidate_name or "Unknown Candidate",
                    source_file=row.source_filename,
                    weighted_evidence_score=row.evidence_score,
                    score_breakdown=row.score_breakdown or {},
                    matched_required_skills=row.matched_required_skills or [],
                    missing_required_skills=row.missing_required_skills or [],
                    matched_preferred_skills=row.matched_preferred_skills or [],
                    missing_preferred_skills=row.missing_preferred_skills or [],
                    relevant_projects=row.relevant_projects or [],
                    evaluation_notes=row.evaluation_notes or [],
                )
            )
        else:
            failures.append(
                ScreeningFailure(
                    file=row.source_filename,
                    error=row.error_message or "Unknown error",
                )
            )

    return ScreeningDetailResponse(
        screening_id=session_record.id,
        job_id=session_record.job_id,
        job_title=extracted_job.job_title,
        total_resumes=session_record.total_resumes,
        successful_count=session_record.successful_count,
        failure_count=session_record.failure_count,
        ranked_candidates=ranked_candidates,
        failures=failures,
        created_at=session_record.created_at,
        original_job_description=session_record.job.original_description,
        extracted_requirements=extracted_job,
    )

