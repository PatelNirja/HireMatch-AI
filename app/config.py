import os
from dotenv import load_dotenv


load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")

# SQLite database URL (stored in project root by default, outside .hirematch)
DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./hirematch.db")

# Maximum PDF upload size (configurable via environment variable)
MAX_UPLOAD_SIZE_MB: int = int(os.getenv("MAX_UPLOAD_SIZE_MB", "5"))
MAX_UPLOAD_SIZE_BYTES: int = MAX_UPLOAD_SIZE_MB * 1024 * 1024

# Initial prototype weights for candidate-job evidence matching.
# These are configurable heuristics, not empirically validated hiring criteria.
EVALUATION_WEIGHTS: dict[str, float] = {
    "skills": 0.50,
    "experience": 0.25,
    "projects": 0.15,
    "education": 0.10,
}

SKILL_WEIGHTS: dict[str, float] = {
    "required": 0.80,
    "preferred": 0.20,
}

# Weight applied to internship or part-time duration relative to full-time experience.
INTERNSHIP_EXPERIENCE_WEIGHT: float = 0.50
PART_TIME_EXPERIENCE_WEIGHT: float = 0.50
