from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import health, jobs, screening
from app.database.connection import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize SQLite tables on application startup."""
    init_db()
    yield


app = FastAPI(
    title="HireMatch AI API",
    description=(
        "AI-powered HR decision-support API for resume parsing, job requirement "
        "extraction, candidate-job evidence matching, and persistent screening rankings."
    ),
    version="0.3.0",
    lifespan=lifespan,
)

app.include_router(health.router)
app.include_router(jobs.router)
app.include_router(screening.router)

