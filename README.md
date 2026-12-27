# HireMatch AI

HireMatch AI is an AI-powered resume screening and candidate ranking system designed as an HR decision-support tool for the initial stages of recruitment.

The application extracts structured information from PDF resumes, analyzes job descriptions using the Groq API and Pydantic, evaluates candidates across skills, experience, projects, and education, and produces an explainable ranked list of candidates.

---

## Completed Phase 2 Features

- **PDF Resume Text Extraction:** Validates and extracts text from PDF resumes using PyMuPDF with clear error handling for missing, corrupted, or empty files.
- **Structured LLM Extraction:** Uses Groq (`openai/gpt-oss-20b`) and Pydantic schemas to extract resume details (including structured experience dates, durations, employment types, and education) and job requirements (mandatory vs. preferred skills, minimum experience, and education requirements).
- **Skill Normalization:** Maps common skill aliases (e.g., `python3 -> python`, `rest apis -> rest api`, `nodejs -> node.js`, `postgres -> postgresql`) to canonical names before scoring.
- **Module 8 — Experience Matching:** Calculates experience match scores while:
  - Preventing double-counting of overlapping employment periods
  - Weighting internships and part-time roles separately from full-time employment
  - Treating missing experience as unavailable rather than zero
  - Marking the criterion as not applicable when no minimum experience is required
- **Module 9 — Project & Education Relevance:**
  - Evaluates candidate projects against technologies from job requirements and responsibilities while ignoring negated mentions in descriptions
  - Evaluates candidate education against degree level, field of study, and mandatory vs. preferred status without inventing equivalencies
- **Module 10 — Overall Candidate Evaluation:** Combines applicable criterion scores using configurable prototype weights with proportional weight redistribution when criteria are not applicable or unavailable.
- **Module 11 — Batch Resume Processing & Ranking:** Analyzes the job description once, processes all PDFs in `data/resumes/`, isolates per-resume failures without halting the batch, and prints a ranked report.
- **Automated Unit Tests:** Deterministic test suite using Python's built-in `unittest` without requiring live Groq API calls.

---

## Current Project Architecture

```text
HireMatch-AI/
├── app/
│   ├── __init__.py
│   ├── config.py                  # Environment config and configurable scoring weights
│   ├── parsers/
│   │   ├── __init__.py
│   │   └── pdf_parser.py          # PyMuPDF text extraction and validation
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── job_schema.py          # Pydantic schema for job descriptions
│   │   └── resume_schema.py       # Pydantic schema for structured resumes
│   └── services/
│       ├── __init__.py
│       ├── batch_service.py       # Batch PDF processing and candidate ranking
│       ├── job_service.py         # Groq-powered job description analysis
│       ├── matching_service.py    # Deterministic scoring for skills, exp, projects, edu
│       ├── resume_service.py      # Groq-powered resume parsing
│       └── skill_normalizer.py    # Canonical skill alias normalization
├── data/
│   ├── jobs/
│   │   └── sample_job.txt
│   └── resumes/
├── tests/
│   ├── __init__.py
│   └── test_matching_and_ranking.py
├── .env.example
├── requirements.txt
├── README.md
└── main.py                        # Batch screening and ranking CLI entrypoint
```

---

## How to Run the Application (Windows PowerShell)

1. Activate the local Python virtual environment (or call `.\.hirematch\Scripts\python.exe` directly):

   ```powershell
   .\.hirematch\Scripts\Activate.ps1
   ```

2. Ensure `.env` contains your `GROQ_API_KEY`:

   ```env
   GROQ_API_KEY=your_groq_api_key_here
   ```

3. Place PDF resumes in `data\resumes\` and the target job description in `data\jobs\sample_job.txt`.

4. Run the application:

   ```powershell
   .\.hirematch\Scripts\python.exe main.py
   ```

---

## How to Run Automated Tests

The test suite uses Python's built-in `unittest` and mock data (no live Groq API key required):

```powershell
.\.hirematch\Scripts\python.exe -m unittest discover -s tests -v
```

---

## Scoring Formula

All scores are presented as **job-evidence matching scores** (0–100%, rounded to 2 decimal places) rather than predictions of candidate quality or hiring success.

### 1. Skills Score (50% default weight)

- Required skills match:

  $$\text{required\_score} = \frac{|\text{matched\_required}|}{|\text{required\_skills}|} \times 100$$

- Preferred skills match:

  $$\text{preferred\_score} = \frac{|\text{matched\_preferred}|}{|\text{preferred\_skills}|} \times 100$$

- Combined skills score (80% required, 20% preferred, redistributed if one is empty):

  $$\text{skills\_score} = \frac{0.80 \cdot \text{required\_score} + 0.20 \cdot \text{preferred\_score}}{w_{\text{active}}}$$

### 2. Experience Score (25% default weight)

- Overlapping date intervals are merged month-by-month so overlapping roles are never counted twice.
- Internships and part-time roles are weighted at `0.50` by default (`INTERNSHIP_EXPERIENCE_WEIGHT` in `app/config.py`).
- When minimum experience `R > 0` is specified and candidate effective years `E` are available:

  $$\text{experience\_score} = \min\left(\frac{E}{R} \times 100,\ 100\right)$$

### 3. Project Relevance Score (15% default weight)

- Target technologies are collected from required skills, preferred skills, and job responsibilities.
- Explicit `project.technologies` matches earn `1.0` credit; non-negated `project.description` matches earn `0.75` credit.

  $$\text{projects\_score} = \frac{\sum \text{tech\_credits}}{|\text{target\_technologies}|} \times 100$$

### 4. Education Score (10% default weight)

- Compares candidate degree level (`associate < bachelor < master < phd`) and field of study against explicitly stated job requirements without inventing equivalencies.

### 5. Overall Weighted Evidence Score & Weight Redistribution

$$\text{weighted\_evidence\_score} = \frac{\sum_{i \in \text{applicable}} w_i \cdot s_i}{\sum_{i \in \text{applicable}} w_i}$$

If any criterion is `N/A` (not required by the job) or unavailable (missing from the resume), its weight is redistributed proportionally among the applicable criteria.

---

## Example Ranking Output

```text
========================================================================
HireMatch AI - Candidate Job-Evidence Ranking
Target Role: Python Developer
Resumes Found: 2 | Evaluated: 2 | Failed: 0
========================================================================

+--------+-------------------+-------------+------------------+----------+--------------+------------+-------------+
|   Rank | Candidate         | File        | Evidence Score   | Skills   | Experience   | Projects   | Education   |
+========+===================+=============+==================+==========+==============+============+=============+
|      1 | Jane Doe          | Sample.pdf  | 91.25%           | 90.00%   | 100.00%      | 75.00%     | 100.00%     |
+--------+-------------------+-------------+------------------+----------+--------------+------------+-------------+
|      2 | John Smith        | Sample1.pdf | 68.50%           | 70.00%   | 50.00%       | 75.00%     | 100.00%     |
+--------+-------------------+-------------+------------------+----------+--------------+------------+-------------+
```

---

## Known Limitations

- **Prototype Weights:** The `50 / 25 / 15 / 10` weights and `0.50` internship factor are configurable starting heuristics, not empirically validated hiring criteria.
- **Keyword & Alias Coverage:** Skill normalization relies on an explicit alias dictionary (`SKILL_ALIASES`) rather than semantic embeddings.
- **Unstructured Dates:** Resumes with vague experience timelines (e.g., missing dates and durations) cannot be scored for experience and are marked unavailable rather than assumed to be zero.
- **No Persistence or UI Yet:** FastAPI, Streamlit, and database storage are planned for later phases.

---

## Responsible AI

HireMatch AI is intended strictly as an HR decision-support tool. Candidate evaluations exclude protected personal characteristics and require human review before any recruitment decision is made.
