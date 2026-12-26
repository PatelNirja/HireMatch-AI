# HireMatch AI

HireMatch AI is an AI-powered resume screening and candidate ranking system designed to simplify the initial stages of recruitment.

The application extracts structured information from candidate resumes, analyzes job descriptions, evaluates job-related skills and experience, and generates an explainable ranked list of candidates to assist recruiters in the shortlisting process.

## Problem Statement

Recruiters often receive a large number of resumes for a single job opening. Manually reviewing each resume to identify relevant skills, education, projects, and experience can be time-consuming and repetitive.

HireMatch AI aims to streamline this process by using Large Language Models (LLMs) to extract, analyze, and compare candidate information with job requirements.

## Key Features

- Resume information extraction using LLMs
- Structured output generation using Pydantic
- Job description analysis
- Required and preferred skill matching
- Candidate-job relevance scoring
- Missing skill identification
- Explainable candidate evaluation
- Multiple resume processing and ranking
- Recruiter-friendly dashboard

## Technology Stack

- **Language:** Python
- **LLM Provider:** Groq
- **Data Validation:** Pydantic
- **API Development:** FastAPI (planned)
- **Frontend:** Streamlit (planned)
- **Database:** SQLite (planned)
- **Version Control:** Git and GitHub

## System Workflow

1. Upload candidate resumes.
2. Provide a job description.
3. Extract text and structured candidate information.
4. Analyze job requirements.
5. Compare candidate profiles with job requirements.
6. Calculate job-match scores.
7. Rank candidates and provide explanations.
8. Allow recruiters to review the results and make final decisions.

## Project Status

Currently under development.

The first milestone focuses on structured resume information extraction using Groq API and Pydantic.

## Getting Started

Setup and installation instructions will be added as the project develops.

## Future Enhancements

- Semantic matching using embeddings
- Improved skill normalization
- Batch resume processing
- Export candidate rankings to Excel
- Interview question generation
- Recruitment database integration

## Responsible AI

HireMatch AI is intended to assist recruiters, not replace human hiring decisions. Candidate evaluations should be based on relevant skills, qualifications, and experience, with human review of the results.