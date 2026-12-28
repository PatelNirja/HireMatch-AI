import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.schemas.job_schema import JobDescription
from app.schemas.resume_schema import Education, Experience, Project, Resume
from app.services.batch_service import process_multiple_resumes, rank_candidates
from app.services.matching_service import (
    calculate_experience_score,
    calculate_overall_weighted_score,
    calculate_skill_score,
    evaluate_candidate,
    evaluate_education,
    evaluate_projects,
    extract_candidate_skills,
)
from app.services.skill_normalizer import normalize_skill


class TestSkillMatching(unittest.TestCase):
    def test_exact_skill_matches_and_missing_required(self):
        candidate_skills = {"python", "fastapi"}
        score, matched, missing = calculate_skill_score(
            candidate_skills, ["Python", "FastAPI", "SQL"]
        )
        self.assertEqual(matched, {"python", "fastapi"})
        self.assertEqual(missing, {"sql"})
        self.assertAlmostEqual(score, 66.67, places=2)

    def test_skill_aliases_normalization(self):
        self.assertEqual(normalize_skill("Python3"), "python")
        self.assertEqual(normalize_skill("REST APIs"), "rest api")
        self.assertEqual(normalize_skill("nodejs"), "node.js")

        candidate = Resume(
            name="Alias Candidate",
            skills=["Python3", "REST APIs"],
            projects=[Project(name="API Service", technologies=["nodejs", "Postgres"])],
        )
        extracted = extract_candidate_skills(candidate)
        self.assertIn("python", extracted)
        self.assertIn("rest api", extracted)
        self.assertIn("node.js", extracted)
        self.assertIn("postgresql", extracted)

        score, matched, missing = calculate_skill_score(
            extracted, ["python", "rest api", "node.js", "postgresql"]
        )
        self.assertEqual(score, 100.0)
        self.assertEqual(missing, set())
        self.assertEqual(len(matched), 4)

    def test_empty_skill_lists(self):
        score, matched, missing = calculate_skill_score(set(), ["python"])
        self.assertEqual(score, 0.0)
        self.assertEqual(matched, set())
        self.assertEqual(missing, {"python"})

        na_score, na_matched, na_missing = calculate_skill_score({"python"}, [])
        self.assertIsNone(na_score)
        self.assertEqual(na_matched, set())
        self.assertEqual(na_missing, set())


class TestExperienceMatching(unittest.TestCase):
    def test_experience_below_and_above_requirement(self):
        job = JobDescription(minimum_experience_years=2.0)

        cand_below = Resume(
            experience=[
                Experience(
                    role="Backend Developer",
                    start_date="2023-01",
                    end_date="2024-07",
                    employment_type="full_time",
                )
            ]
        )
        res_below = calculate_experience_score(cand_below, job)
        self.assertTrue(res_below["applicable"])
        self.assertEqual(res_below["candidate_years"], 1.5)
        self.assertEqual(res_below["score"], 75.0)

        cand_above = Resume(
            experience=[
                Experience(
                    role="Senior Developer",
                    start_date="2020-01",
                    end_date="2023-01",
                    employment_type="full_time",
                )
            ]
        )
        res_above = calculate_experience_score(cand_above, job)
        self.assertEqual(res_above["candidate_years"], 3.0)
        self.assertEqual(res_above["score"], 100.0)

    def test_overlapping_experience_not_double_counted(self):
        job = JobDescription(minimum_experience_years=2.0)
        candidate = Resume(
            experience=[
                Experience(
                    role="Developer",
                    start_date="2022-01",
                    end_date="2023-01",
                    employment_type="full_time",
                ),
                Experience(
                    role="Freelance Consultant",
                    start_date="2022-06",
                    end_date="2023-06",
                    employment_type="contract",
                ),
            ]
        )
        res = calculate_experience_score(candidate, job)
        # Combined span is 2022-01 to 2023-06 = 17 months = 1.42 years, not 24 months
        self.assertEqual(res["candidate_years"], 1.42)

    def test_internship_weighted_less_than_full_time(self):
        job = JobDescription(minimum_experience_years=1.0)
        candidate = Resume(
            experience=[
                Experience(
                    role="Software Engineering Intern",
                    start_date="2023-01",
                    end_date="2024-01",
                    employment_type="internship",
                )
            ]
        )
        res = calculate_experience_score(candidate, job)
        self.assertEqual(res["candidate_years"], 0.5)
        self.assertEqual(res["score"], 50.0)

    def test_unknown_experience_not_treated_as_zero(self):
        job = JobDescription(minimum_experience_years=2.0)
        candidate = Resume(
            experience=[Experience(role="Developer", company="Acme Corp")]
        )
        res = calculate_experience_score(candidate, job)
        self.assertFalse(res["applicable"])
        self.assertIsNone(res["score"])

    def test_no_experience_requirement_is_not_applicable(self):
        job = JobDescription(minimum_experience_years=None)
        candidate = Resume(total_experience_years=3.0)
        res = calculate_experience_score(candidate, job)
        self.assertFalse(res["applicable"])
        self.assertIsNone(res["score"])


class TestProjectAndEducationMatching(unittest.TestCase):
    def test_project_matching_and_negated_context(self):
        job = JobDescription(
            required_skills=["Python", "FastAPI"],
            preferred_skills=["Docker"],
            responsibilities=["Work with PostgreSQL databases"],
        )
        candidate = Resume(
            projects=[
                Project(
                    name="HireMatch API",
                    technologies=["Python3", "FastAPI"],
                    description="Built REST service with Postgres without Docker.",
                )
            ]
        )
        res = evaluate_projects(candidate, job)
        self.assertTrue(res["applicable"])
        self.assertIn("python", res["matched_technologies"])
        self.assertIn("fastapi", res["matched_technologies"])
        self.assertIn("postgresql", res["matched_technologies"])
        self.assertNotIn("docker", res["matched_technologies"])
        self.assertIn("docker", res["missing_technologies"])
        self.assertEqual(len(res["relevant_projects"]), 1)
        self.assertGreater(res["score"], 0.0)

    def test_education_matching_and_missing_education(self):
        job = JobDescription(
            preferred_degree_level="bachelor",
            accepted_fields_of_study=["Computer Science"],
            education_is_mandatory=False,
        )

        cand_match = Resume(
            education=[Education(degree="B.S.", field="Computer Science")]
        )
        res_match = evaluate_education(cand_match, job)
        self.assertTrue(res_match["applicable"])
        self.assertEqual(res_match["score"], 100.0)

        cand_diff_field = Resume(
            education=[Education(degree="B.A.", field="History")]
        )
        res_diff = evaluate_education(cand_diff_field, job)
        self.assertEqual(res_diff["score"], 50.0)

        cand_missing = Resume(education=[])
        res_missing = evaluate_education(cand_missing, job)
        self.assertFalse(res_missing["applicable"])
        self.assertIsNone(res_missing["score"])


class TestOverallEvaluationAndWeightRedistribution(unittest.TestCase):
    def test_weight_redistribution_when_criteria_na(self):
        score, skipped = calculate_overall_weighted_score(
            {
                "skills": 80.0,
                "experience": None,
                "projects": 60.0,
                "education": None,
            }
        )
        # skills (0.50) and projects (0.15) -> (80*0.50 + 60*0.15) / 0.65 = 75.38
        self.assertAlmostEqual(score, 75.38, places=2)
        self.assertEqual(skipped, ["experience", "education"])

    def test_evaluate_candidate_with_missing_data(self):
        job = JobDescription(
            job_title="Python Developer",
            required_skills=["Python", "FastAPI"],
            minimum_experience_years=2.0,
            preferred_degree_level="bachelor",
            accepted_fields_of_study=["Computer Science"],
        )
        candidate = Resume(
            name=None,
            skills=["Python3"],
        )
        result = evaluate_candidate(candidate, job)
        self.assertEqual(result["candidate_name"], "Unknown Candidate")
        self.assertEqual(result["score_breakdown"]["skills"], 50.0)
        self.assertIsNone(result["score_breakdown"]["experience"])
        self.assertIsNone(result["score_breakdown"]["projects"])
        self.assertIsNone(result["score_breakdown"]["education"])
        self.assertEqual(result["weighted_evidence_score"], 50.0)


class TestBatchProcessingAndRanking(unittest.TestCase):
    def test_rank_candidates_descending(self):
        candidates = [
            {"candidate_name": "Low", "weighted_evidence_score": 45.0},
            {"candidate_name": "High", "weighted_evidence_score": 92.5},
            {"candidate_name": "NoneScore", "weighted_evidence_score": None},
            {"candidate_name": "Mid", "weighted_evidence_score": 70.0},
        ]
        ranked = rank_candidates(candidates)
        self.assertEqual(
            [c["candidate_name"] for c in ranked],
            ["High", "Mid", "Low", "NoneScore"],
        )
        self.assertEqual([c["rank"] for c in ranked], [1, 2, 3, 4])

    def test_empty_resume_directory(self):
        job = JobDescription(required_skills=["Python"])
        with tempfile.TemporaryDirectory() as tmp_dir:
            result = process_multiple_resumes(tmp_dir, job)
            self.assertEqual(result["total_files"], 0)
            self.assertEqual(result["processed_count"], 0)
            self.assertEqual(result["failed_count"], 0)
            self.assertEqual(result["ranked_candidates"], [])
            self.assertEqual(result["failures"], [])

    @patch("app.services.batch_service.parse_resume")
    @patch("app.services.batch_service.extract_text_from_pdf")
    def test_failure_of_one_resume_does_not_stop_batch(
        self, mock_extract, mock_parse
    ):
        job = JobDescription(required_skills=["Python", "FastAPI"])

        def fake_extract(path):
            if Path(path).name == "corrupted.pdf":
                raise ValueError("Corrupted PDF file")
            return f"Resume text for {Path(path).name}"

        def fake_parse(text):
            if "alice.pdf" in text:
                return Resume(name="Alice", skills=["Python", "FastAPI"])
            return Resume(name="Bob", skills=["Python"])

        mock_extract.side_effect = fake_extract
        mock_parse.side_effect = fake_parse

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            (tmp_path / "alice.pdf").write_bytes(b"%PDF-1.4")
            (tmp_path / "corrupted.pdf").write_bytes(b"bad")
            (tmp_path / "bob.pdf").write_bytes(b"%PDF-1.4")

            result = process_multiple_resumes(tmp_path, job)

            self.assertEqual(result["total_files"], 3)
            self.assertEqual(result["processed_count"], 2)
            self.assertEqual(result["failed_count"], 1)
            self.assertEqual(result["failures"][0]["file"], "corrupted.pdf")
            self.assertEqual(
                [c["candidate_name"] for c in result["ranked_candidates"]],
                ["Alice", "Bob"],
            )
            self.assertEqual(result["ranked_candidates"][0]["rank"], 1)
            self.assertEqual(result["ranked_candidates"][1]["rank"], 2)


if __name__ == "__main__":
    unittest.main()

