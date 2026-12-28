from pydantic import BaseModel, Field


class JobDescription(BaseModel):
    job_title: str | None = None

    required_skills: list[str] = Field(default_factory=list)

    preferred_skills: list[str] = Field(default_factory=list)

    minimum_experience_years: float | None = None

    education_requirements: list[str] = Field(
        default_factory=list
    )

    required_education: list[str] = Field(
        default_factory=list
    )

    preferred_education: list[str] = Field(
        default_factory=list
    )

    required_degree_level: str | None = None

    preferred_degree_level: str | None = None

    accepted_fields_of_study: list[str] = Field(
        default_factory=list
    )

    education_is_mandatory: bool | None = None

    responsibilities: list[str] = Field(
        default_factory=list
    )
