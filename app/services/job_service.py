from groq import Groq
from pydantic import ValidationError

from app.config import GROQ_API_KEY
from app.schemas.job_schema import JobDescription


def get_groq_client() -> Groq:
    """Create a Groq client on demand, validating that the API key is configured."""
    if not GROQ_API_KEY:
        raise ValueError(
            "GROQ_API_KEY is not configured. Set it in your .env file before calling Groq services."
        )
    return Groq(api_key=GROQ_API_KEY)


def analyze_job_description(job_text: str) -> JobDescription:
    """Extract structured job requirements from a job description using Groq."""
    if not job_text or not job_text.strip():
        raise ValueError("Job description text is empty and cannot be analyzed.")

    client = get_groq_client()
    schema = JobDescription.model_json_schema()

    try:
        response = client.chat.completions.create(
            model="openai/gpt-oss-20b",
            temperature=0,
            messages=[
                {
                    "role": "system",
                    "content": """
                    You are a job description analysis assistant.

                    Extract job requirements from the given text.
                    Do not invent requirements.
                    Use null for missing scalar values and empty lists for missing collections.

                    Guidelines:
                    - Separate required_skills (mandatory) from preferred_skills (nice to have / preferred).
                    - Extract minimum_experience_years as a numeric float when explicitly mentioned; otherwise null.
                    - Populate education_requirements with all stated education statements.
                    - Separate mandatory education into required_education and desirable/preferred education into preferred_education.
                    - Set required_degree_level or preferred_degree_level to one of "associate", "bachelor", "master", "phd", or null.
                    - Populate accepted_fields_of_study with explicitly named fields (e.g., "Computer Science").
                    - Set education_is_mandatory to true if education is required, false if only preferred/desirable, or null if no education requirement is mentioned.
                    """,
                },
                {
                    "role": "user",
                    "content": job_text,
                },
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "job_description_analysis",
                    "schema": schema,
                },
            },
        )
    except Exception as exc:
        raise RuntimeError(f"Groq API request failed during job analysis: {exc}") from exc

    result = response.choices[0].message.content
    if not result:
        raise ValueError("Groq returned an empty response while analyzing the job description.")

    try:
        return JobDescription.model_validate_json(result)
    except ValidationError as exc:
        raise ValueError(f"Invalid structured job response from Groq: {exc}") from exc
