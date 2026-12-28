from pydantic import BaseModel, Field


class Education(BaseModel):
    degree: str | None = None
    field: str | None = None
    institution: str | None = None
    graduation_year: int | None = None


class Experience(BaseModel):
    company: str | None = None
    role: str | None = None
    duration: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    duration_months: float | None = None
    employment_type: str | None = None
    responsibilities: list[str] = Field(default_factory=list)


class Project(BaseModel):
    name: str
    technologies: list[str] = Field(default_factory=list)
    description: str | None = None


class Resume(BaseModel):
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    location: str | None = None

    skills: list[str] = Field(default_factory=list)
    total_experience_years: float | None = None

    education: list[Education] = Field(default_factory=list)
    experience: list[Experience] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
