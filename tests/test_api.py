from unittest.mock import patch

from fastapi.testclient import TestClient
import pymupdf
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.config import MAX_UPLOAD_SIZE_BYTES
from app.database.connection import Base, get_db
from app.database.models import JobRecord, ScreeningResultRecord, ScreeningSession
from app.main import app
from app.schemas.job_schema import JobDescription
from app.schemas.resume_schema import Education, Experience, Project, Resume


def _make_pdf_bytes(text: str) -> bytes:
    """Generate a minimal valid in-memory PDF containing the given text."""
    doc = pymupdf.open()
    page = doc.new_page()
    if text:
        page.insert_text((72, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


@pytest.fixture()
def client_and_session(tmp_path):
    """Provide a FastAPI TestClient wired to an isolated temporary SQLite database."""
    db_file = tmp_path / "test_hirematch.db"
    test_engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=test_engine
    )
    Base.metadata.create_all(bind=test_engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client, TestingSessionLocal
    app.dependency_overrides.clear()
    test_engine.dispose()


def test_root_and_health_endpoints(client_and_session):
    client, _ = client_and_session

    root_res = client.get("/")
    assert root_res.status_code == 200
    assert "HireMatch AI" in root_res.json()["message"]

    health_res = client.get("/health")
    assert health_res.status_code == 200
    assert health_res.json() == {
        "status": "ok",
        "service": "HireMatch AI",
        "database": "connected",
    }


@patch("app.api.routes.jobs.analyze_job_description")
def test_analyze_job_endpoint_persists_record(mock_analyze, client_and_session):
    client, SessionFactory = client_and_session
    mock_analyze.return_value = JobDescription(
        job_title="Python Backend Developer",
        required_skills=["Python", "FastAPI"],
        preferred_skills=["Docker"],
        minimum_experience_years=2.0,
    )

    response = client.post(
        "/api/analyze-job",
        json={"job_description": "Looking for a Python Backend Developer with FastAPI."},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["job_title"] == "Python Backend Developer"
    assert data["extracted_requirements"]["required_skills"] == ["Python", "FastAPI"]

    with SessionFactory() as db:
        job_row = db.scalar(select(JobRecord).where(JobRecord.id == data["job_id"]))
        assert job_row is not None
        assert "Python Backend Developer" in job_row.original_description


@patch("app.api.routes.screening.parse_resume")
def test_parse_resume_single_upload(mock_parse, client_and_session):
    client, _ = client_and_session
    mock_parse.return_value = Resume(
        name="Alice Smith",
        skills=["Python3", "FastAPI"],
    )

    pdf_bytes = _make_pdf_bytes("Alice Smith - Python3, FastAPI developer")
    response = client.post(
        "/api/parse-resume",
        files={"resume": ("alice.pdf", pdf_bytes, "application/pdf")},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["filename"] == "alice.pdf"
    assert payload["resume"]["name"] == "Alice Smith"


def test_parse_resume_validation_errors(client_and_session):
    client, _ = client_and_session

    # Invalid file extension
    res_ext = client.post(
        "/api/parse-resume",
        files={"resume": ("notes.txt", b"hello", "text/plain")},
    )
    assert res_ext.status_code == 400
    assert "Invalid file type" in res_ext.json()["detail"]

    # Invalid PDF signature with .pdf extension
    res_sig = client.post(
        "/api/parse-resume",
        files={"resume": ("fake.pdf", b"not a real pdf", "application/pdf")},
    )
    assert res_sig.status_code == 400
    assert "Invalid PDF signature" in res_sig.json()["detail"]

    # Empty file
    res_empty = client.post(
        "/api/parse-resume",
        files={"resume": ("empty.pdf", b"", "application/pdf")},
    )
    assert res_empty.status_code == 400
    assert "empty" in res_empty.json()["detail"].lower()

    # Oversized file
    oversized = b"%PDF-" + (b"0" * (MAX_UPLOAD_SIZE_BYTES + 10))
    res_big = client.post(
        "/api/parse-resume",
        files={"resume": ("huge.pdf", oversized, "application/pdf")},
    )
    assert res_big.status_code == 413
    assert "maximum allowed size" in res_big.json()["detail"]


@patch("app.services.upload_service.parse_resume")
@patch("app.api.routes.screening.analyze_job_description")
def test_screen_candidates_ranking_partial_failure_and_persistence(
    mock_analyze, mock_parse, client_and_session
):
    client, SessionFactory = client_and_session

    mock_analyze.return_value = JobDescription(
        job_title="Python Developer",
        required_skills=["Python", "FastAPI", "SQL"],
        preferred_skills=["Docker"],
        minimum_experience_years=2.0,
        preferred_degree_level="bachelor",
        accepted_fields_of_study=["Computer Science"],
        education_is_mandatory=False,
    )

    def fake_parse(text: str) -> Resume:
        if "Alice" in text:
            return Resume(
                name="Alice",
                skills=["Python3", "FastAPI", "SQL", "Docker"],
                experience=[
                    Experience(
                        role="Developer",
                        start_date="2022-01",
                        end_date="2024-01",
                        employment_type="full_time",
                    )
                ],
                projects=[
                    Project(name="API", technologies=["Python", "FastAPI", "SQL"])
                ],
                education=[Education(degree="B.S.", field="Computer Science")],
            )
        return Resume(
            name="Bob",
            skills=["Python"],
            experience=[
                Experience(
                    role="Junior Developer",
                    start_date="2023-01",
                    end_date="2024-01",
                    employment_type="full_time",
                )
            ],
        )

    mock_parse.side_effect = fake_parse

    alice_pdf = _make_pdf_bytes("Alice - Senior Python FastAPI SQL Docker")
    bob_pdf = _make_pdf_bytes("Bob - Junior Python")
    bad_pdf = b"corrupted-not-a-pdf"

    response = client.post(
        "/api/screen-candidates",
        data={"job_description": "Need Python, FastAPI, SQL developer with 2 years experience."},
        files=[
            ("resumes", ("bob.pdf", bob_pdf, "application/pdf")),
            ("resumes", ("corrupted.pdf", bad_pdf, "application/pdf")),
            ("resumes", ("alice.pdf", alice_pdf, "application/pdf")),
        ],
    )

    assert response.status_code == 200
    body = response.json()
    assert body["job_title"] == "Python Developer"
    assert body["total_resumes"] == 3
    assert body["successful_count"] == 2
    assert body["failure_count"] == 1
    assert body["failures"][0]["file"] == "corrupted.pdf"

    ranked = body["ranked_candidates"]
    assert [c["candidate_name"] for c in ranked] == ["Alice", "Bob"]
    assert [c["rank"] for c in ranked] == [1, 2]
    assert ranked[0]["weighted_evidence_score"] > ranked[1]["weighted_evidence_score"]

    # Verify SQLite persistence
    screening_id = body["screening_id"]
    with SessionFactory() as db:
        session_row = db.scalar(
            select(ScreeningSession).where(ScreeningSession.id == screening_id)
        )
        assert session_row is not None
        assert session_row.successful_count == 2
        assert session_row.failure_count == 1

        result_rows = db.scalars(
            select(ScreeningResultRecord).where(
                ScreeningResultRecord.screening_session_id == screening_id
            )
        ).all()
        assert len(result_rows) == 3

    # Verify screening history endpoint
    history_res = client.get("/api/screenings")
    assert history_res.status_code == 200
    screenings = history_res.json()["screenings"]
    assert len(screenings) == 1
    assert screenings[0]["screening_id"] == screening_id

    # Verify screening detail endpoint
    detail_res = client.get(f"/api/screenings/{screening_id}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["screening_id"] == screening_id
    assert len(detail["ranked_candidates"]) == 2
    assert len(detail["failures"]) == 1


def test_missing_screening_id_returns_404(client_and_session):
    client, _ = client_and_session
    response = client.get("/api/screenings/9999")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()

