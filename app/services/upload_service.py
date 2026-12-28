from pathlib import Path
import re

from fastapi import UploadFile

from app.config import MAX_UPLOAD_SIZE_BYTES, MAX_UPLOAD_SIZE_MB
from app.parsers.pdf_parser import extract_text_from_pdf_bytes
from app.schemas.job_schema import JobDescription
from app.services.batch_service import rank_candidates
from app.services.matching_service import evaluate_candidate
from app.services.resume_service import parse_resume


def sanitize_filename(filename: str | None) -> str:
    """Return a safe display-only filename without directory traversal characters."""
    if not filename or not filename.strip():
        return "unnamed.pdf"
    base = Path(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9._ -]", "_", base).strip()
    return cleaned or "unnamed.pdf"


def sanitize_error_message(exc: Exception) -> str:
    """Return a safe, user-facing error message without leaking keys or internals."""
    message = str(exc)
    lowered = message.lower()

    if "api_key" in lowered or "groq_api_key" in lowered or "authentication" in lowered:
        return "External AI extraction service is unavailable or misconfigured."
    if "groq api request failed" in lowered or "connection" in lowered or "timeout" in lowered:
        return "External AI extraction service failed to respond. Please try again."
    if "contains no extractable text" in lowered:
        return "PDF contains no extractable text."
    if "failed to open pdf" in lowered or "failed to read text from pdf" in lowered:
        return "PDF file is corrupted or unreadable."
    if "invalid structured" in lowered:
        return "AI extraction returned an invalid structured response."
    if "empty" in lowered:
        return "Uploaded file is empty."

    return message[:300]


async def read_and_validate_pdf_upload(
    upload: UploadFile,
    max_size_bytes: int = MAX_UPLOAD_SIZE_BYTES,
) -> tuple[str, bytes]:
    """Validate an uploaded PDF's extension, size, and signature, returning safe name and bytes."""
    safe_name = sanitize_filename(upload.filename)

    if not safe_name.lower().endswith(".pdf"):
        raise ValueError(f"Invalid file type for '{safe_name}'. Only .pdf files are supported.")

    content = await upload.read()
    await upload.close()

    if not content:
        raise ValueError(f"Uploaded file '{safe_name}' is empty.")

    if len(content) > max_size_bytes:
        raise ValueError(
            f"Uploaded file '{safe_name}' exceeds the maximum allowed size of {MAX_UPLOAD_SIZE_MB} MB."
        )

    if not content[:1024].lstrip().startswith(b"%PDF-"):
        raise ValueError(
            f"Invalid PDF signature for '{safe_name}'. The file is not a valid PDF."
        )

    return safe_name, content


def process_uploaded_pdf_bytes(
    filename: str,
    pdf_bytes: bytes,
    job: JobDescription,
) -> dict:
    """Synchronously extract, parse, and evaluate one uploaded PDF's bytes."""
    resume_text = extract_text_from_pdf_bytes(pdf_bytes, filename=filename)
    candidate = parse_resume(resume_text)
    evaluation = evaluate_candidate(candidate, job)
    evaluation["source_file"] = filename
    return evaluation


def rank_uploaded_evaluations(evaluations: list[dict]) -> list[dict]:
    """Rank evaluated uploaded resumes using the existing Phase 2 ranking function."""
    return rank_candidates(evaluations)

