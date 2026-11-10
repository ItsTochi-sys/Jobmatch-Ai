"""Regressions from the AI Automation Analyst resume (2026-11-09).

1. "University of Madras" was paired with "Kwantlen Polytechnic University"
   because both contain "University", so its real dates were rejected.
2. Summary words that are just other forms of resume words
   ("automating" vs "automation") were rejected.
3. Truly invented summary words must still be rejected.
4. One failed validation triggers a single corrected retry.
"""

from unittest.mock import patch

import resume.generator as generator
from resume.generator import (
    ResumeEducation,
    _dates_supported,
    _validate_education,
    _validate_summary,
    _word_stem,
)


SOURCE_PROFILE = {
    "education": [
        {
            "institution": "Kwantlen Polytechnic University",
            "program": "Advanced Diploma in Visual Effects",
            "dates": "2023–2025",
        },
        {
            "institution": "University of Madras",
            "program": "Bachelors in Accountancy",
            "dates": "2016–2019",
        },
        {
            "institution": "Pixelloid Studios",
            "program": "Certificate in 3D Animation & VFX",
            "dates": "2019–2022",
        },
    ]
}


def check_education_matching():
    madras = ResumeEducation(
        institution="University of Madras",
        degree="Bachelors in Accountancy",
        dates="2016–2019",
    )
    errors = _validate_education(madras, SOURCE_PROFILE)
    assert not errors, errors

    # The wrong years for the right school are still rejected.
    wrong_years = ResumeEducation(
        institution="University of Madras",
        degree="Bachelors in Accountancy",
        dates="2018–2021",
    )
    errors = _validate_education(wrong_years, SOURCE_PROFILE)
    assert any("dates" in error for error in errors), errors

    # A school that is only "University" in common is not matched.
    invented = ResumeEducation(
        institution="University of Toronto",
        degree="Bachelors in Accountancy",
        dates="2016–2019",
    )
    errors = _validate_education(invented, SOURCE_PROFILE)
    assert any("institution" in error for error in errors), errors


def check_dates():
    assert _dates_supported("2016 - 2019", "2016–2019")
    assert _dates_supported("2016-2019", "2016 – 2019")
    assert not _dates_supported("2015-2019", "2016–2019")


def check_summary_word_forms():
    assert _word_stem("automating") == _word_stem("automation")
    assert _word_stem("applications") == _word_stem("application")
    assert _word_stem("developed") == _word_stem("development")
    assert _word_stem("processes") == _word_stem("process")

    source = (
        "AI and automation-focused professional with development of a "
        "Python-based AI application and high-volume operations."
    )
    supported = (
        "Automation professional who developed Python applications. "
        "Brings high-volume operations experience."
    )
    errors = _validate_summary(supported, source, "")
    assert not errors, errors

    # Irregular past tense of a resume word ("Building JobMatch AI").
    errors = _validate_summary(
        "Built JobMatch AI, a Python application. Led daily operations.",
        "Building JobMatch AI, a Python application. Leading daily operations.",
        "",
    )
    assert not errors, errors

    invented = (
        "Results-driven automation professional who developed Python "
        "applications. Known for improving efficiency."
    )
    errors = _validate_summary(invented, source, "")
    assert errors, "Invented summary terms must be rejected."
    message = errors[0]
    for word in ("results-driven", "efficiency", "improving"):
        assert word in message, message


def check_single_retry():
    resume_profile = {
        "contact": {"name": "Test Person"},
        "summary": (
            "Automation professional who developed a Python application. "
            "Handles high-volume operations."
        ),
        "skills": ["Python"],
        "experience": [],
        "education": [],
        "certifications": [],
        "projects": [],
    }
    bad = (
        '{"contact": {"name": "Test Person"}, "professional_summary": '
        '"Results-driven automation professional. Improves efficiency.", '
        '"skills": [], "experience": [], "education": [], '
        '"certifications": [], "projects": []}'
    )
    good = (
        '{"contact": {"name": "Test Person"}, "professional_summary": '
        '"Automation professional who developed a Python application. '
        'Handles high-volume operations.", '
        '"skills": [], "experience": [], "education": [], '
        '"certifications": [], "projects": []}'
    )
    prompts = []

    def fake_ask(prompt, **kwargs):
        prompts.append(prompt)
        return bad if len(prompts) == 1 else good

    with patch.object(generator, "ask_qwen", side_effect=fake_ask):
        result = generator.generate_tailored_resume(
            resume_profile=resume_profile,
            job_profile={},
        )

    assert len(prompts) == 2, len(prompts)
    assert "CORRECTION REQUIRED" in prompts[1]
    assert "efficiency" in prompts[1]
    assert "Results-driven" not in result.professional_summary

    # Two bad answers in a row still fail loudly when the problem is not
    # just summary wording (here: an invented school). Summary-only
    # problems are repaired instead (see test_review_bug_fixes).
    invented_school = (
        '{"contact": {"name": "Test Person"}, "professional_summary": '
        '"Automation professional who developed a Python application. '
        'Handles high-volume operations.", '
        '"skills": [], "experience": [], '
        '"education": [{"institution": "Harvard University", '
        '"degree": "MBA", "dates": "2020"}], '
        '"certifications": [], "projects": []}'
    )
    prompts.clear()
    with patch.object(generator, "ask_qwen", return_value=invented_school):
        try:
            generator.generate_tailored_resume(
                resume_profile=resume_profile,
                job_profile={},
            )
        except ValueError as error:
            assert "claim validation" in str(error)
        else:
            raise AssertionError("Expected validation failure.")


def main():
    check_education_matching()
    check_dates()
    check_summary_word_forms()
    check_single_retry()
    print("PASS: resume generation fixes")


if __name__ == "__main__":
    main()
