from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.database.models import JobRecord
from app.schemas.api_schema import JobAnalyzeRequest, JobAnalyzeResponse
from app.services.job_service import analyze_job_description
from app.services.upload_service import sanitize_error_message

router = APIRouter(prefix="/api", tags=["Jobs"])


@router.post(
    "/analyze-job",
    response_model=JobAnalyzeResponse,
    status_code=status.HTTP_200_OK,
    summary="Analyze a job description",
    description="Extract structured skills, experience, and education requirements from a job description and store it.",
)
async def analyze_job_endpoint(
    payload: JobAnalyzeRequest,
    db: Session = Depends(get_db),
) -> JobAnalyzeResponse:
    """Analyze a submitted job description using Groq and persist the result."""
    cleaned_text = payload.job_description.strip()
    if not cleaned_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Job description must not be empty.",
        )

    try:
        extracted_job = await run_in_threadpool(analyze_job_description, cleaned_text)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=sanitize_error_message(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=sanitize_error_message(exc),
        ) from exc

    job_record = JobRecord(
        original_description=cleaned_text,
        extracted_requirements=extracted_job.model_dump(),
    )
    try:
        db.add(job_record)
        db.commit()
        db.refresh(job_record)
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to persist analyzed job description.",
        ) from exc

    return JobAnalyzeResponse(
        job_id=job_record.id,
        job_title=extracted_job.job_title,
        extracted_requirements=extracted_job,
        created_at=job_record.created_at,
    )

