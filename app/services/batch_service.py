from pathlib import Path

from app.parsers.pdf_parser import extract_text_from_pdf
from app.schemas.job_schema import JobDescription
from app.services.matching_service import evaluate_candidate
from app.services.resume_service import parse_resume


def process_resume(file_path: str | Path, job: JobDescription) -> dict:
    """Extract, parse, and evaluate a single PDF resume against an analyzed job."""
    path = Path(file_path)
    resume_text = extract_text_from_pdf(path)
    candidate = parse_resume(resume_text)
    evaluation = evaluate_candidate(candidate, job)
    evaluation["source_file"] = path.name
    return evaluation


def rank_candidates(candidates: list[dict]) -> list[dict]:
    """Rank evaluated candidates by weighted_evidence_score in descending order."""
    sorted_candidates = sorted(
        candidates,
        key=lambda item: (
            item.get("weighted_evidence_score") is not None,
            item.get("weighted_evidence_score") or 0.0,
        ),
        reverse=True,
    )

    ranked: list[dict] = []
    for idx, candidate in enumerate(sorted_candidates, start=1):
        entry = dict(candidate)
        entry["rank"] = idx
        ranked.append(entry)
    return ranked


def process_multiple_resumes(
    resume_directory: str | Path,
    job: JobDescription,
) -> dict:
    """Process all PDF resumes in a directory, rank successes, and record failures."""
    directory = Path(resume_directory)
    if not directory.exists() or not directory.is_dir():
        return {
            "ranked_candidates": [],
            "failures": [
                {
                    "file": str(directory),
                    "error": f"Resume directory not found: {directory}",
                }
            ],
            "total_files": 0,
            "processed_count": 0,
            "failed_count": 1,
        }

    pdf_files = sorted(
        [p for p in directory.iterdir() if p.is_file() and p.suffix.lower() == ".pdf"],
        key=lambda p: p.name.lower(),
    )

    if not pdf_files:
        return {
            "ranked_candidates": [],
            "failures": [],
            "total_files": 0,
            "processed_count": 0,
            "failed_count": 0,
        }

    evaluated: list[dict] = []
    failures: list[dict] = []

    for pdf_path in pdf_files:
        try:
            result = process_resume(pdf_path, job)
            evaluated.append(result)
        except Exception as exc:
            failures.append(
                {
                    "file": pdf_path.name,
                    "error": str(exc),
                }
            )

    ranked_candidates = rank_candidates(evaluated)

    return {
        "ranked_candidates": ranked_candidates,
        "failures": failures,
        "total_files": len(pdf_files),
        "processed_count": len(ranked_candidates),
        "failed_count": len(failures),
    }

