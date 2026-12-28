from datetime import date
import re

from app.config import (
    EVALUATION_WEIGHTS,
    INTERNSHIP_EXPERIENCE_WEIGHT,
    PART_TIME_EXPERIENCE_WEIGHT,
    SKILL_WEIGHTS,
)
from app.schemas.job_schema import JobDescription
from app.schemas.resume_schema import Education, Experience, Resume
from app.services.skill_normalizer import SKILL_ALIASES, normalize_skill


DEGREE_LEVELS: dict[str, int] = {
    "associate": 1,
    "bachelor": 2,
    "master": 3,
    "phd": 4,
}

DEGREE_KEYWORDS: dict[str, str] = {
    "associate": "associate",
    "a.s.": "associate",
    "a.a.": "associate",
    "bachelor": "bachelor",
    "bachelor's": "bachelor",
    "bachelors": "bachelor",
    "b.s.": "bachelor",
    "b.sc": "bachelor",
    "bsc": "bachelor",
    "b.e.": "bachelor",
    "b.tech": "bachelor",
    "btech": "bachelor",
    "b.a.": "bachelor",
    "master": "master",
    "master's": "master",
    "masters": "master",
    "m.s.": "master",
    "m.sc": "master",
    "msc": "master",
    "m.tech": "master",
    "mtech": "master",
    "m.a.": "master",
    "mba": "master",
    "phd": "phd",
    "ph.d.": "phd",
    "doctorate": "phd",
    "doctoral": "phd",
}

NEGATION_PATTERNS = (
    "no",
    "not",
    "not using",
    "without",
    "instead of",
    "replaced",
    "avoided",
    "never used",
    "lack of",
    "lacks",
)


def calculate_skill_score(
    candidate_skills: set[str] | list[str],
    job_skills: list[str],
) -> tuple[float | None, set[str], set[str]]:
    """Calculate percentage of job skills matched by the candidate's normalized skills."""
    normalized_candidate_skills = {
        normalize_skill(skill)
        for skill in candidate_skills
        if skill and skill.strip()
    }
    normalized_job_skills = {
        normalize_skill(skill)
        for skill in job_skills
        if skill and skill.strip()
    }

    matched_skills = normalized_candidate_skills & normalized_job_skills
    missing_skills = normalized_job_skills - normalized_candidate_skills

    if not normalized_job_skills:
        return None, matched_skills, missing_skills

    score = (len(matched_skills) / len(normalized_job_skills)) * 100.0
    return round(score, 2), matched_skills, missing_skills


def extract_candidate_skills(candidate: Resume) -> set[str]:
    """Collect normalized skills from both the skills list and project technologies."""
    all_skills: set[str] = set()

    for skill in candidate.skills:
        if skill and skill.strip():
            all_skills.add(normalize_skill(skill))

    for project in candidate.projects:
        for technology in project.technologies:
            if technology and technology.strip():
                all_skills.add(normalize_skill(technology))

    return all_skills


def calculate_weighted_score(
    required_score: float | None,
    preferred_score: float | None,
    skill_weights: dict[str, float] | None = None,
) -> float | None:
    """Combine required and preferred skill scores with weight redistribution if one is N/A."""
    weights = skill_weights or SKILL_WEIGHTS
    weighted_scores: list[tuple[float, float]] = []

    if required_score is not None:
        weighted_scores.append((required_score, weights["required"]))

    if preferred_score is not None:
        weighted_scores.append((preferred_score, weights["preferred"]))

    if not weighted_scores:
        return None

    total_weight = sum(weight for _, weight in weighted_scores)
    final_score = sum(score * weight for score, weight in weighted_scores) / total_weight
    return round(final_score, 2)


def _parse_year_month(date_str: str | None) -> int | None:
    """Convert a YYYY, YYYY-MM, or 'Present' date string into a linear month index."""
    if not date_str or not date_str.strip():
        return None

    cleaned = date_str.strip().lower()
    if cleaned in {"present", "current", "now", "ongoing"}:
        today = date.today()
        return today.year * 12 + today.month

    match_ym = re.match(r"^(\d{4})[-/](\d{1,2})$", cleaned)
    if match_ym:
        year = int(match_ym.group(1))
        month = int(match_ym.group(2))
        if 1 <= month <= 12:
            return year * 12 + month

    match_y = re.match(r"^(\d{4})$", cleaned)
    if match_y:
        year = int(match_y.group(1))
        return year * 12 + 1

    return None


def _parse_duration_text_months(duration_text: str | None) -> float | None:
    """Parse explicit duration strings such as '1.5 years' or '6 months' into months."""
    if not duration_text or not duration_text.strip():
        return None

    text = duration_text.strip().lower()
    total_months = 0.0
    found = False

    year_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:years?|yrs?|yr)\b", text)
    if year_match:
        total_months += float(year_match.group(1)) * 12.0
        found = True

    month_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:months?|mos?|mo)\b", text)
    if month_match:
        total_months += float(month_match.group(1))
        found = True

    return total_months if found else None


def _get_experience_weight(exp: Experience) -> tuple[float, str]:
    """Return the experience weight factor and normalized category for an experience entry."""
    emp_type = (exp.employment_type or "").strip().lower()
    role_lower = (exp.role or "").strip().lower()

    if emp_type == "internship" or "intern" in role_lower:
        return INTERNSHIP_EXPERIENCE_WEIGHT, "internship"
    if emp_type == "part_time" or "part-time" in role_lower or "part time" in role_lower:
        return PART_TIME_EXPERIENCE_WEIGHT, "part_time"
    return 1.0, "full_time"


def calculate_experience_score(candidate: Resume, job: JobDescription) -> dict:
    """Calculate an experience match score (0-100) without double-counting overlaps."""
    required_years = job.minimum_experience_years
    if required_years is None or required_years <= 0:
        return {
            "score": None,
            "applicable": False,
            "candidate_years": None,
            "required_years": required_years,
            "explanation": (
                "No minimum experience requirement specified in the job description; "
                "experience criterion marked as not applicable."
            ),
        }

    month_weights: dict[int, float] = {}
    undated_effective_months = 0.0
    full_time_months = 0.0
    internship_months = 0.0
    has_measurable_experience = False

    for exp in candidate.experience:
        weight, category = _get_experience_weight(exp)
        start_idx = _parse_year_month(exp.start_date)
        end_idx = _parse_year_month(exp.end_date)

        if start_idx is not None and end_idx is not None and end_idx >= start_idx:
            has_measurable_experience = True
            span = max(end_idx - start_idx, 1)
            for month_idx in range(start_idx, start_idx + span):
                existing = month_weights.get(month_idx, 0.0)
                if weight > existing:
                    month_weights[month_idx] = weight
            if category == "internship":
                internship_months += span
            else:
                full_time_months += span
            continue

        months = exp.duration_months
        if months is None:
            months = _parse_duration_text_months(exp.duration)

        if months is not None and months >= 0:
            has_measurable_experience = True
            undated_effective_months += months * weight
            if category == "internship":
                internship_months += months
            else:
                full_time_months += months

    if has_measurable_experience:
        effective_months = sum(month_weights.values()) + undated_effective_months
        candidate_years = round(effective_months / 12.0, 2)
    elif candidate.total_experience_years is not None and candidate.total_experience_years >= 0:
        candidate_years = round(candidate.total_experience_years, 2)
    else:
        return {
            "score": None,
            "applicable": False,
            "candidate_years": None,
            "required_years": required_years,
            "explanation": (
                "Candidate experience duration is unavailable or could not be verified; "
                "missing experience information is not treated as zero."
            ),
        }

    score = round(min((candidate_years / required_years) * 100.0, 100.0), 2)

    details = [
        f"Candidate effective experience: {candidate_years} years "
        f"(required: {required_years} years)."
    ]
    if internship_months > 0:
        details.append(
            f"Includes {round(internship_months / 12.0, 2)} years of internship "
            f"weighted at {int(INTERNSHIP_EXPERIENCE_WEIGHT * 100)}%."
        )
    details.append(f"Experience match score: {score}%.")

    return {
        "score": score,
        "applicable": True,
        "candidate_years": candidate_years,
        "required_years": required_years,
        "explanation": " ".join(details),
    }


def _extract_technologies_from_text(text: str, candidate_terms: set[str]) -> set[str]:
    """Find normalized technologies in free text while ignoring negated mentions."""
    if not text or not text.strip():
        return set()

    lowered = " ".join(text.lower().split())
    found: set[str] = set()

    # Build lookup of surface forms -> canonical normalized skill
    surface_to_canonical: dict[str, str] = {}
    for alias, canonical in SKILL_ALIASES.items():
        if canonical in candidate_terms or not candidate_terms:
            surface_to_canonical[alias] = canonical
    for term in candidate_terms:
        surface_to_canonical[term] = term

    negation_prefix = "|".join(re.escape(p) for p in NEGATION_PATTERNS)

    for surface, canonical in surface_to_canonical.items():
        pattern = rf"(?<![a-z0-9_.]){re.escape(surface)}(?![a-z0-9_])"
        for match in re.finditer(pattern, lowered):
            context_before = lowered[max(0, match.start() - 25) : match.start()]
            if re.search(rf"(?:^|\b)(?:{negation_prefix})\s*$", context_before.strip()):
                continue
            found.add(canonical)
            break

    return found


def evaluate_projects(candidate: Resume, job: JobDescription) -> dict:
    """Evaluate how well candidate projects align with technologies in job requirements."""
    target_technologies: set[str] = {
        normalize_skill(skill)
        for skill in (job.required_skills + job.preferred_skills)
        if skill and skill.strip()
    }

    known_terms = set(SKILL_ALIASES.values()) | target_technologies
    for resp in job.responsibilities:
        target_technologies.update(_extract_technologies_from_text(resp, known_terms))

    if not target_technologies:
        return {
            "score": None,
            "applicable": False,
            "relevant_projects": [],
            "matched_technologies": [],
            "missing_technologies": [],
            "explanation": (
                "No target technologies found in job requirements or responsibilities; "
                "project relevance marked as not applicable."
            ),
        }

    if not candidate.projects:
        return {
            "score": None,
            "applicable": False,
            "relevant_projects": [],
            "matched_technologies": [],
            "missing_technologies": sorted(target_technologies),
            "explanation": (
                "No projects listed on the candidate's resume; "
                "project relevance evidence is unavailable."
            ),
        }

    tech_credits: dict[str, float] = {}
    relevant_projects: list[dict] = []

    for project in candidate.projects:
        explicit_techs = {
            normalize_skill(tech)
            for tech in project.technologies
            if tech and tech.strip()
        }
        matched_explicit = explicit_techs & target_technologies

        desc_techs = _extract_technologies_from_text(
            project.description or "", target_technologies
        )
        matched_desc_only = (desc_techs & target_technologies) - matched_explicit

        for tech in matched_explicit:
            tech_credits[tech] = 1.0
        for tech in matched_desc_only:
            tech_credits[tech] = max(tech_credits.get(tech, 0.0), 0.75)

        project_matched = sorted(matched_explicit | matched_desc_only)
        if project_matched:
            relevant_projects.append(
                {
                    "name": project.name,
                    "matched_technologies": project_matched,
                }
            )

    matched_technologies = sorted(tech_credits.keys())
    missing_technologies = sorted(target_technologies - set(matched_technologies))
    score = round((sum(tech_credits.values()) / len(target_technologies)) * 100.0, 2)

    explanation = (
        f"{len(relevant_projects)} of {len(candidate.projects)} project(s) matched "
        f"{len(matched_technologies)}/{len(target_technologies)} target technologies "
        f"(project relevance score: {score}%)."
    )

    return {
        "score": score,
        "applicable": True,
        "relevant_projects": relevant_projects,
        "matched_technologies": matched_technologies,
        "missing_technologies": missing_technologies,
        "explanation": explanation,
    }


def _normalize_degree_level(degree_text: str | None) -> str | None:
    """Map a degree string to a standard academic level without inventing equivalencies."""
    if not degree_text or not degree_text.strip():
        return None

    lowered = degree_text.strip().lower()
    if lowered in DEGREE_LEVELS:
        return lowered

    for keyword, level in DEGREE_KEYWORDS.items():
        if re.search(rf"(?<![a-z]){re.escape(keyword)}(?![a-z])", lowered):
            return level
    return None


def _extract_job_education_criteria(job: JobDescription) -> dict:
    """Extract degree level, accepted fields, and mandatory status from JobDescription."""
    all_edu_texts = (
        job.required_education + job.preferred_education + job.education_requirements
    )
    has_requirements = bool(
        all_edu_texts
        or job.required_degree_level
        or job.preferred_degree_level
        or job.accepted_fields_of_study
    )
    if not has_requirements:
        return {"has_requirements": False}

    is_mandatory = job.education_is_mandatory
    if is_mandatory is None:
        if job.required_education or job.required_degree_level:
            is_mandatory = True
        elif job.preferred_education or job.preferred_degree_level:
            is_mandatory = False
        else:
            joined = " ".join(all_edu_texts).lower()
            is_mandatory = not any(
                marker in joined for marker in ("desirable", "preferred", "nice to have")
            )

    target_degree = _normalize_degree_level(
        job.required_degree_level or job.preferred_degree_level
    )
    if target_degree is None:
        for text in all_edu_texts:
            target_degree = _normalize_degree_level(text)
            if target_degree is not None:
                break

    accepted_fields = [
        " ".join(f.strip().lower().split())
        for f in job.accepted_fields_of_study
        if f and f.strip()
    ]

    return {
        "has_requirements": True,
        "is_mandatory": is_mandatory,
        "target_degree": target_degree,
        "accepted_fields": accepted_fields,
        "raw_texts": [t.strip().lower() for t in all_edu_texts if t and t.strip()],
    }


def _score_single_education(edu: Education, criteria: dict) -> tuple[float, list[str]]:
    """Score one candidate Education entry against extracted job education criteria."""
    target_degree = criteria["target_degree"]
    accepted_fields = criteria["accepted_fields"]
    notes: list[str] = []

    degree_score: float | None = None
    field_score: float | None = None

    if target_degree is not None:
        cand_degree = _normalize_degree_level(edu.degree)
        if cand_degree is not None and DEGREE_LEVELS[cand_degree] >= DEGREE_LEVELS[target_degree]:
            degree_score = 100.0
            notes.append(f"Degree '{edu.degree}' meets {target_degree} level.")
        elif cand_degree is not None:
            degree_score = 0.0
            notes.append(
                f"Degree '{edu.degree}' ({cand_degree}) is below requested {target_degree} level."
            )
        else:
            degree_score = 0.0
            notes.append(f"Degree '{edu.degree or 'unspecified'}' could not be matched to {target_degree}.")

    if accepted_fields:
        cand_field = " ".join((edu.field or "").strip().lower().split())
        if cand_field and any(
            field in cand_field or cand_field in field for field in accepted_fields
        ):
            field_score = 100.0
            notes.append(f"Field of study '{edu.field}' matches requested field(s).")
        else:
            field_score = 0.0
            notes.append(
                f"Field of study '{edu.field or 'unspecified'}' does not explicitly match "
                f"{', '.join(accepted_fields)}."
            )

    if degree_score is not None and field_score is not None:
        return round((degree_score + field_score) / 2.0, 2), notes
    if degree_score is not None:
        return round(degree_score, 2), notes
    if field_score is not None:
        return round(field_score, 2), notes

    # Fallback when job only provides unparsed text without explicit degree level or fields
    cand_text = " ".join(filter(None, [edu.degree, edu.field])).lower()
    raw_texts = criteria["raw_texts"]
    if cand_text and any(
        token in text for text in raw_texts for token in cand_text.split() if len(token) > 2
    ):
        return 50.0, ["Partial keyword overlap with stated education requirements."]

    return 0.0, ["No explicit match with stated education requirements."]


def evaluate_education(candidate: Resume, job: JobDescription) -> dict:
    """Compare candidate education against explicitly stated job education requirements."""
    criteria = _extract_job_education_criteria(job)
    if not criteria["has_requirements"]:
        return {
            "score": None,
            "applicable": False,
            "is_mandatory": None,
            "explanation": (
                "No education requirements specified in the job description; "
                "education criterion marked as not applicable."
            ),
        }

    if not candidate.education:
        return {
            "score": None,
            "applicable": False,
            "is_mandatory": criteria["is_mandatory"],
            "explanation": (
                "Candidate education information is missing; "
                "cannot verify education requirements."
            ),
        }

    best_score = -1.0
    best_notes: list[str] = []

    for edu in candidate.education:
        score, notes = _score_single_education(edu, criteria)
        if score > best_score:
            best_score = score
            best_notes = notes

    req_type = "mandatory" if criteria["is_mandatory"] else "preferred"
    explanation = f"Education requirement ({req_type}): " + " ".join(best_notes)

    return {
        "score": round(best_score, 2),
        "applicable": True,
        "is_mandatory": criteria["is_mandatory"],
        "explanation": explanation,
    }


def calculate_overall_weighted_score(
    score_breakdown: dict[str, float | None],
    weights: dict[str, float] | None = None,
) -> tuple[float | None, list[str]]:
    """Compute weighted evidence score, redistributing weights for N/A criteria."""
    active_weights = weights or EVALUATION_WEIGHTS
    applicable: list[tuple[str, float, float]] = []
    skipped_criteria: list[str] = []

    for criterion, weight in active_weights.items():
        score = score_breakdown.get(criterion)
        if score is not None:
            applicable.append((criterion, score, weight))
        else:
            skipped_criteria.append(criterion)

    if not applicable:
        return None, skipped_criteria

    total_weight = sum(weight for _, _, weight in applicable)
    weighted_sum = sum(score * weight for _, score, weight in applicable)
    return round(weighted_sum / total_weight, 2), skipped_criteria


def evaluate_candidate(candidate: Resume, job: JobDescription) -> dict:
    """Produce a complete, explainable job-evidence evaluation for a candidate."""
    candidate_skills = extract_candidate_skills(candidate)

    required_score, matched_required, missing_required = calculate_skill_score(
        candidate_skills, job.required_skills
    )
    preferred_score, matched_preferred, missing_preferred = calculate_skill_score(
        candidate_skills, job.preferred_skills
    )
    skills_score = calculate_weighted_score(required_score, preferred_score)

    experience_result = calculate_experience_score(candidate, job)
    project_result = evaluate_projects(candidate, job)
    education_result = evaluate_education(candidate, job)

    score_breakdown: dict[str, float | None] = {
        "skills": skills_score,
        "experience": experience_result["score"],
        "projects": project_result["score"],
        "education": education_result["score"],
    }

    weighted_evidence_score, skipped_criteria = calculate_overall_weighted_score(
        score_breakdown
    )

    evaluation_notes: list[str] = []
    if skills_score is None:
        evaluation_notes.append("No required or preferred skills specified in job description.")
    else:
        evaluation_notes.append(
            f"Skills match score: {skills_score}% "
            f"(required: {len(matched_required)}/{len(matched_required) + len(missing_required)}, "
            f"preferred: {len(matched_preferred)}/{len(matched_preferred) + len(missing_preferred)})."
        )

    evaluation_notes.append(experience_result["explanation"])
    evaluation_notes.append(project_result["explanation"])
    evaluation_notes.append(education_result["explanation"])

    if skipped_criteria:
        evaluation_notes.append(
            f"Weight redistributed proportionally because the following criteria were "
            f"not applicable or unavailable: {', '.join(skipped_criteria)}."
        )

    evaluation_notes.append(
        "Note: weighted_evidence_score reflects job-evidence matching only, "
        "not a prediction of candidate quality or hiring success."
    )

    return {
        "candidate_name": candidate.name or "Unknown Candidate",
        "weighted_evidence_score": weighted_evidence_score,
        "score_breakdown": score_breakdown,
        "matched_required_skills": sorted(matched_required),
        "missing_required_skills": sorted(missing_required),
        "matched_preferred_skills": sorted(matched_preferred),
        "missing_preferred_skills": sorted(missing_preferred),
        "relevant_projects": project_result["relevant_projects"],
        "evaluation_notes": evaluation_notes,
    }
