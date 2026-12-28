# HireMatch AI

HireMatch AI is an AI-powered resume screening and candidate ranking system designed as an HR decision-support tool for the initial stages of recruitment.

The application extracts structured information from PDF resumes, analyzes job descriptions using the Groq API and Pydantic, evaluates candidates across skills, experience, projects, and education, and exposes both a CLI batch runner and a FastAPI backend backed by SQLite.

---

## Implemented Features

### Phase 1 & Phase 2 (Extraction, Matching & CLI Ranking)

- **PDF Resume Text Extraction:** Validates and extracts text from PDF files or in-memory uploaded PDF bytes using PyMuPDF.
- **Structured LLM Extraction:** Uses Groq (`openai/gpt-oss-20b`) and Pydantic schemas to extract resume details and job requirements.
- **Skill Normalization:** Maps common skill aliases (e.g., `python3 -> python`, `rest apis -> rest api`, `nodejs -> node.js`, `postgres -> postgresql`) to canonical names.
- **Experience Matching:** Merges overlapping employment intervals month-by-month, weights internships/part-time roles separately, treats missing experience as unavailable rather than zero, and marks no-requirement jobs as N/A.
- **Project & Education Relevance:** Evaluates project technologies/descriptions (ignoring negated mentions) and compares degree level and field of study without inventing equivalencies.
- **Overall Evaluation & CLI Batch Runner:** Combines applicable criterion scores using configurable prototype weights (`50 / 25 / 15 / 10`) with proportional weight redistribution, and ranks local PDFs in `data/resumes/`.

### Phase 3 (FastAPI Backend, File Uploads & SQLite Persistence)

- **FastAPI Backend:** REST API with automatic OpenAPI schema, Swagger UI (`/docs`), and ReDoc (`/redoc`).
- **Safe PDF Upload Handling:** Validates `.pdf` extensions, non-empty content, configurable max upload size (`MAX_UPLOAD_SIZE_MB`), and `%PDF-` file signatures in memory without trusting user-supplied filenames on disk.
- **Non-blocking Execution:** Runs synchronous PyMuPDF and Groq calls in FastAPI's threadpool (`run_in_threadpool`) so the event loop is not blocked.
- **Fault-Isolated Batch Screening:** Processes multiple uploaded PDFs in one request, returning ranked candidates and sanitized per-file failures separately.
- **SQLite Persistence (SQLAlchemy 2.x):** Stores analyzed jobs, screening sessions, and individual screening results with foreign-key relationships and transactional commits.

---

## Current Project Architecture

```text
HireMatch-AI/
├── app/
│   ├── __init__.py
│   ├── config.py                  # Environment config, upload limits, and scoring weights
│   ├── main.py                    # FastAPI application entrypoint and lifespan setup
│   ├── api/
│   │   ├── __init__.py
│   │   └── routes/
│   │       ├── __init__.py
│   │       ├── health.py          # GET / and GET /health
│   │       ├── jobs.py            # POST /api/analyze-job
│   │       └── screening.py       # /api/parse-resume, /api/screen-candidates, /api/screenings
│   ├── database/
│   │   ├── __init__.py
│   │   ├── connection.py          # SQLAlchemy 2.x engine, session, Base, init_db()
│   │   └── models.py              # JobRecord, ScreeningSession, ScreeningResultRecord
│   ├── parsers/
│   │   ├── __init__.py
│   │   └── pdf_parser.py          # PyMuPDF extraction from file paths and bytes
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── api_schema.py          # FastAPI request/response Pydantic schemas
│   │   ├── job_schema.py          # Pydantic schema for job descriptions
│   │   └── resume_schema.py       # Pydantic schema for structured resumes
│   └── services/
│       ├── __init__.py
│       ├── batch_service.py       # CLI batch PDF processing and candidate ranking
│       ├── job_service.py         # Groq-powered job description analysis
│       ├── matching_service.py    # Deterministic scoring for skills, exp, projects, edu
│       ├── resume_service.py      # Groq-powered resume parsing
│       ├── skill_normalizer.py    # Canonical skill alias normalization
│       └── upload_service.py      # Upload validation, error sanitization, and screening helpers
├── data/
│   ├── jobs/
│   │   └── sample_job.txt
│   └── resumes/
├── tests/
│   ├── __init__.py
│   ├── test_api.py                # FastAPI TestClient & SQLite persistence tests
│   └── test_matching_and_ranking.py
├── .env.example
├── .gitignore
├── requirements.txt
├── README.md
└── main.py                        # Phase 2 CLI batch screening entrypoint
```

---

## Installation & Configuration (Windows PowerShell)

1. Activate the local virtual environment:

   ```powershell
   .\.hirematch\Scripts\Activate.ps1
   ```

2. Install dependencies:

   ```powershell
   .\.hirematch\Scripts\python.exe -m pip install -r requirements.txt
   ```

3. Copy `.env.example` to `.env` and configure your environment variables:

   ```env
   GROQ_API_KEY=your_groq_api_key_here
   DATABASE_URL=sqlite:///./hirematch.db
   MAX_UPLOAD_SIZE_MB=5
   ```

   By default, `hirematch.db` is created in the project root (outside `.hirematch/`) automatically when the FastAPI app starts.

---

## Running the FastAPI Backend

Start the development server on Windows PowerShell:

```powershell
.\.hirematch\Scripts\uvicorn.exe app.main:app --reload
```

Interactive API documentation is available at:

- **Swagger UI:** http://127.0.0.1:8000/docs
- **ReDoc:** http://127.0.0.1:8000/redoc
- **OpenAPI JSON:** http://127.0.0.1:8000/openapi.json

You can still run the Phase 2 CLI workflow at any time:

```powershell
.\.hirematch\Scripts\python.exe main.py
```

---

## API Endpoints

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/` | Welcome message and documentation links |
| `GET` | `/health` | API and SQLite database health status |
| `POST` | `/api/analyze-job` | Analyze a job description and persist it to SQLite |
| `POST` | `/api/parse-resume` | Extract structured data from one uploaded PDF resume |
| `POST` | `/api/screen-candidates` | Screen and rank multiple PDF resumes against a job description |
| `GET` | `/api/screenings` | List previous screening sessions |
| `GET` | `/api/screenings/{screening_id}` | Retrieve detailed ranked results for one screening session |

### Example: Uploading Resumes via PowerShell (`curl.exe`)

```powershell
curl.exe -X POST "http://127.0.0.1:8000/api/screen-candidates" `
  -F "job_description=Looking for a Python Developer with FastAPI and SQL experience." `
  -F "resumes=@data\resumes\Sample.pdf" `
  -F "resumes=@data\resumes\Sample1.pdf"
```

### Example JSON Response (`POST /api/screen-candidates`)

```json
{
  "screening_id": 1,
  "job_id": 1,
  "job_title": "Python Developer",
  "total_resumes": 2,
  "successful_count": 2,
  "failure_count": 0,
  "ranked_candidates": [
    {
      "rank": 1,
      "candidate_name": "Jane Doe",
      "source_file": "Sample.pdf",
      "weighted_evidence_score": 88.5,
      "score_breakdown": {
        "skills": 90.0,
        "experience": 100.0,
        "projects": 75.0,
        "education": 80.0
      },
      "matched_required_skills": ["fastapi", "python", "sql"],
      "missing_required_skills": [],
      "matched_preferred_skills": ["docker"],
      "missing_preferred_skills": ["aws"],
      "relevant_projects": [
        {
          "name": "API Gateway",
          "matched_technologies": ["fastapi", "python"]
        }
      ],
      "evaluation_notes": [
        "Skills match score: 90.0% (required: 3/3, preferred: 1/2)."
      ]
    }
  ],
  "failures": [],
  "created_at": "2026-12-28T13:05:00Z",
  "disclaimer": "Scores represent job-evidence matching only and are intended for HR decision support, not automated hiring or rejection."
}
```

---

## Running Automated Tests

All tests run deterministically with mocked Groq extraction and a temporary SQLite database:

```powershell
.\.hirematch\Scripts\python.exe -m pytest -v
```

---

## Known Limitations & Future Improvements

- **No Authentication Yet:** Endpoints are currently unauthenticated for local prototyping. Authentication and role-based access control (RBAC) must be added before production deployment.
- **Simple Table Creation:** Tables are created automatically at startup via `Base.metadata.create_all()`. Production deployments should use Alembic database migrations.
- **Prototype Scoring Weights:** The `50 / 25 / 15 / 10` weights are configurable starting heuristics, not empirically validated hiring criteria.
- **In-Memory PDF Processing:** Uploaded files are validated in memory up to `MAX_UPLOAD_SIZE_MB` without writing temporary files to disk; very large batch uploads in production should use streaming or object storage.
- **No Frontend Yet:** A recruiter UI (e.g., Streamlit or React) is planned for a future phase.

---

## Responsible AI

HireMatch AI is intended strictly as an HR decision-support tool. Candidate evaluations exclude protected personal characteristics and require human review before any recruitment decision is made.
