from groq import Groq
from pydantic import ValidationError

from app.config import GROQ_API_KEY
from app.schemas.resume_schema import Resume


def get_groq_client() -> Groq:
    """Create a Groq client on demand, validating that the API key is configured."""
    if not GROQ_API_KEY:
        raise ValueError(
            "GROQ_API_KEY is not configured. Set it in your .env file before calling Groq services."
        )
    return Groq(api_key=GROQ_API_KEY)


def parse_resume(resume_text: str) -> Resume:
    """Extract structured resume information from raw resume text using Groq."""
    if not resume_text or not resume_text.strip():
        raise ValueError("Resume text is empty and cannot be parsed.")

    client = get_groq_client()
    schema = Resume.model_json_schema()

    try:
        response = client.chat.completions.create(
            model="openai/gpt-oss-20b",
            temperature=0,
            messages=[
                {
                    "role": "system",
                    "content": """
                    You are a resume information extraction assistant.

                    Extract information only from the provided resume.
                    Do not invent missing information.
                    Use null for missing scalar values and empty lists when no items are available.

                    For each experience entry:
                    - Extract start_date and end_date in YYYY-MM or YYYY format when stated (use "Present" if currently active).
                    - Extract duration_months as a numeric value only if explicitly stated or directly computable from stated dates; otherwise null.
                    - Set employment_type to one of: "full_time", "part_time", "internship", "contract", or "unknown".
                    - Set total_experience_years only if the resume explicitly states a total years figure; otherwise null.

                    Do not extract or infer protected personal characteristics such as age, gender, religion, ethnicity, or marital status.
                    """,
                },
                {
                    "role": "user",
                    "content": resume_text,
                },
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "resume_extraction",
                    "schema": schema,
                },
            },
        )
    except Exception as exc:
        raise RuntimeError(f"Groq API request failed during resume parsing: {exc}") from exc

    result = response.choices[0].message.content
    if not result:
        raise ValueError("Groq returned an empty response while parsing the resume.")

    try:
        return Resume.model_validate_json(result)
    except ValidationError as exc:
        raise ValueError(f"Invalid structured resume response from Groq: {exc}") from exc
