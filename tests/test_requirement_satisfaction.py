import unittest

from jobs.matcher import (
    _claimed_years,
    _get_required_years,
    _classify_generic_requirement,
)


class RequirementSatisfactionTests(unittest.TestCase):
    """Baseline tests for requirement evidence and satisfaction."""

    def classify(
        self,
        requirement_text,
        category,
        profile=None,
        candidate_text="",
        job_context="",
    ):
        requirement = {
            "requirement": requirement_text,
            "category": category,
        }

        return _classify_generic_requirement(
            requirement,
            profile or {},
            candidate_text,
            job_context,
        )

    # ---------------------------------------------------------
    # Duration extraction
    # ---------------------------------------------------------

    def test_required_years_are_extracted(self):
        self.assertEqual(
            _get_required_years("At least five years of ERP administration"),
            5,
        )

    def test_explicit_candidate_duration_is_extracted(self):
        self.assertEqual(
            _claimed_years("One year of ERP administration experience"),
            1,
        )

    def test_missing_duration_returns_none(self):
        self.assertIsNone(
            _claimed_years(
                "Provided customer service, with no dates or duration given"
            )
        )

    def test_reversed_year_range_returns_none(self):
        self.assertIsNone(
            _claimed_years("Experience from 2024 to 2020")
        )

    def test_reversed_experience_duration_range_returns_none(self):
        self.assertIsNone(
            _claimed_years("5 to 3 years of experience")
        )

    def test_experience_duration_ranges_return_lower_endpoint(self):
        for phrase in (
            "3 to 5 years of experience",
            "3-5 years of experience",
            "3\u20135 years of experience",
            "3\u20145 years of experience",
        ):
            with self.subTest(phrase=phrase):
                self.assertEqual(_claimed_years(phrase), 3)

    # ---------------------------------------------------------
    # Candidate-provided duration evidence
    # ---------------------------------------------------------

    def test_insufficient_explicit_duration_is_not_matched(self):
        status, evidence, explanation = self.classify(
            "At least five years of ERP administration experience",
            "experience",
            candidate_text=(
                "ERP administration experience for one year"
            ),
        )

        self.assertEqual(status, "PARTIAL")
        self.assertTrue(evidence)
        self.assertIn("below the required", explanation)

    def test_sufficient_explicit_duration_can_be_matched(self):
        status, evidence, explanation = self.classify(
            "At least three years of payroll experience",
            "experience",
            candidate_text="Four years of payroll processing experience",
        )

        self.assertEqual(status, "MATCHED")
        self.assertTrue(evidence)
        self.assertIn("meets the required", explanation)

    def test_missing_duration_is_partial_not_matched(self):
        status, evidence, explanation = self.classify(
            "At least two years of customer service experience",
            "experience",
            candidate_text="Customer service experience",
        )

        self.assertEqual(status, "PARTIAL")
        self.assertIn("duration is not established", explanation)

    # ---------------------------------------------------------
    # Credential and education checks
    # ---------------------------------------------------------

    def test_missing_required_certification_is_not_matched(self):
        status, evidence, explanation = self.classify(
            "Hold a recognized payroll certification",
            "certification",
            profile={"certifications": []},
        )

        self.assertEqual(status, "MISSING")
        self.assertEqual(evidence, [])

    def test_unrelated_education_does_not_establish_cs_degree(self):
        status, evidence, explanation = self.classify(
            "Bachelor's degree in computer science",
            "education",
            profile={
                "education": [
                    {
                        "degree": "Bachelor's in Accountancy",
                        "institution": "Example University",
                        "details": [],
                    }
                ]
            },
        )

        # This test checks the current classifier's behavior.
        # A failure may expose overly broad education matching.
        self.assertNotEqual(status, "MATCHED")

    # ---------------------------------------------------------
    # Unknown and insufficient evidence
    # ---------------------------------------------------------

    def test_location_requirement_returns_unknown(self):
        status, evidence, explanation = self.classify(
            "Must be legally eligible to work at the specified location",
            "location",
        )

        self.assertEqual(status, "UNKNOWN")

    def test_original_resume_duration_without_years_is_partial(self):
        status, evidence, explanation = self.classify(
            "At least two years of customer service experience",
            "experience",
            profile={
                "experience": [
                    {
                        "job_title": "Customer Service Representative",
                        "company": "Example Company",
                        "responsibilities": [
                            "Provided customer service to guests"
                        ],
                        "achievements": [],
                        "description": "",
                    }
                ]
            },
        )

        self.assertEqual(status, "PARTIAL")
        self.assertIn("duration is not established", explanation)


    def test_vague_candidate_education_response_is_not_matched(self):
        status, evidence, explanation = self.classify(
            "Diploma in a related program",
            "education",
            profile={"education": []},
            candidate_text="Uni Tamil",
        )

        self.assertEqual(status, "MISSING")


    def test_repeating_vague_education_requirement_is_not_matched(self):
        status, evidence, explanation = self.classify(
            "Diploma in a related program",
            "education",
            profile={"education": []},
            candidate_text="Diploma in a related program",
            job_context="Complex health care environment",
        )

        self.assertEqual(status, "MISSING")

    def test_relevant_healthcare_administration_diploma_can_match(self):
        status, evidence, explanation = self.classify(
            "Diploma in a related program",
            "education",
            profile={"education": []},
            candidate_text="Diploma in Health Care Administration",
            job_context=(
                "Diploma in a related program; experience "
                "in a complex health care environment "
                "supporting senior level management."
            ),
        )

        self.assertEqual(status, "MATCHED")

    def test_unrelated_visual_effects_diploma_does_not_match_healthcare_requirement(self):
        status, evidence, explanation = self.classify(
            "Diploma in a related program",
            "education",
            profile={"education": []},
            candidate_text="Diploma in Advanced Visual Effects",
        )

        self.assertEqual(status, "MISSING")


if __name__ == "__main__":
    unittest.main(verbosity=2)
