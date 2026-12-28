from pathlib import Path
from tabulate import tabulate

from app.services.batch_service import process_multiple_resumes
from app.services.job_service import analyze_job_description


def _format_score(value: float | None) -> str:
    return f"{value:.2f}%" if value is not None else "N/A"


def display_ranking_report(job_title: str | None, batch_result: dict) -> None:
    """Print a readable console summary of ranked candidates and any processing errors."""
    print("=" * 72)
    print(f"HireMatch AI - Candidate Job-Evidence Ranking")
    print(f"Target Role: {job_title or 'Unspecified Role'}")
    print(
        f"Resumes Found: {batch_result['total_files']} | "
        f"Evaluated: {batch_result['processed_count']} | "
        f"Failed: {batch_result['failed_count']}"
    )
    print("=" * 72)

    ranked = batch_result["ranked_candidates"]
    if ranked:
        rows = []
        for candidate in ranked:
            breakdown = candidate["score_breakdown"]
            rows.append(
                [
                    candidate["rank"],
                    candidate["candidate_name"],
                    candidate.get("source_file", "-"),
                    _format_score(candidate["weighted_evidence_score"]),
                    _format_score(breakdown["skills"]),
                    _format_score(breakdown["experience"]),
                    _format_score(breakdown["projects"]),
                    _format_score(breakdown["education"]),
                ]
            )

        headers = [
            "Rank",
            "Candidate",
            "File",
            "Evidence Score",
            "Skills",
            "Experience",
            "Projects",
            "Education",
        ]
        print("\n" + tabulate(rows, headers=headers, tablefmt="grid"))

        print("\nDetailed Candidate Breakdown:")
        for candidate in ranked:
            print("-" * 72)
            print(
                f"#{candidate['rank']} {candidate['candidate_name']} "
                f"({candidate.get('source_file', '-')}) - "
                f"Evidence Score: {_format_score(candidate['weighted_evidence_score'])}"
            )
            print(
                f"  Matched Required Skills : "
                f"{', '.join(candidate['matched_required_skills']) or 'None'}"
            )
            print(
                f"  Missing Required Skills : "
                f"{', '.join(candidate['missing_required_skills']) or 'None'}"
            )
            print(
                f"  Matched Preferred Skills: "
                f"{', '.join(candidate['matched_preferred_skills']) or 'None'}"
            )
            print(
                f"  Missing Preferred Skills: "
                f"{', '.join(candidate['missing_preferred_skills']) or 'None'}"
            )
            if candidate["relevant_projects"]:
                proj_summary = "; ".join(
                    f"{p['name']} ({', '.join(p['matched_technologies'])})"
                    for p in candidate["relevant_projects"]
                )
            else:
                proj_summary = "None"
            print(f"  Relevant Projects       : {proj_summary}")
            print("  Evaluation Notes:")
            for note in candidate["evaluation_notes"]:
                print(f"    - {note}")
    else:
        print("\nNo candidates were successfully evaluated.")

    failures = batch_result["failures"]
    if failures:
        print("\nFailed Resumes:")
        for failure in failures:
            print(f"  - {failure['file']}: {failure['error']}")

    print(
        "\nDisclaimer: Scores represent job-evidence matching only and are intended "
        "for HR decision support, not automated hiring or rejection."
    )


def main() -> None:
    job_path = Path("data/jobs/sample_job.txt")
    resumes_dir = Path("data/resumes")

    with job_path.open("r", encoding="utf-8") as file:
        job_text = file.read()

    job = analyze_job_description(job_text)
    batch_result = process_multiple_resumes(resumes_dir, job)
    display_ranking_report(job.job_title, batch_result)


if __name__ == "__main__":
    main()
