"""Regressions from Resume_3.docx + the Intact "Claims Adjuster I" posting
(2026-11-09).

- Title-case headings with ALL-CAPS employer names: the employers were
  read as new sections, so the resume had no experience at all and the
  tailored resume failed with "Unsupported generated employer".
- The skills table was read after "Disclaimer" (tables appended last).
- Two degrees from one school: the Bachelor's dates were checked against
  the Master's ("Unsupported generated education dates: '06/2021'").
- Equal-opportunity, accommodation and logistics statements counted as
  requirements; "1 year" / "1 years" duplicates; years of experience
  never computed from job dates; eligibility repeated.
"""

import tempfile
from pathlib import Path

from docx import Document

from jobs.matcher import (
    WORK_ELIGIBILITY,
    _is_non_qualification_text,
    _job_months,
    build_canonical_requirements,
    match_resume_to_job,
)
from resume.generator import ResumeEducation, _validate_education
from resume.parser import extract_resume_text
from resume.section_parser import parse_additional_sections, parse_resume_sections


def _make_docx(path: Path) -> None:
    document = Document()
    for line in ("Ninad Malve", "Vancouver, Canada", "Summary",
                 "Customer-focused professional with sales and service experience.",
                 "Skills"):
        document.add_paragraph(line)
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Upselling strategies\nRelationship management"
    table.cell(0, 1).text = "Conflict management\nTime management and adaptability"
    for line in ("Experience", "THE REC ROOM", "Vancouver, Canada",
                 "Customer Service Cashier/ Games Host 10/2024 to Current",
                 "Deliver personalized customer service by identifying needs.",
                 "TATA CONSULTANCY SERVICES", "Mumbai, India",
                 "Information Processing Specialist 09/2021 to 08/2022",
                 "Validated airwaybills for DHL UK imports project.",
                 "Education", "BACHELOR OF MANAGEMENT STUDIES 06/2021",
                 "Hobbies and Interests", "Playing cricket",
                 "Disclaimer", "I hereby affirm that the information is accurate."):
        document.add_paragraph(line)
    document.save(str(path))


def check_docx_and_sections():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "resume.docx"
        _make_docx(path)
        text = extract_resume_text(str(path))

    lines = text.splitlines()
    # The skills table stays under "Skills", one skill per line.
    skills_at = lines.index("Skills")
    assert lines[skills_at + 1] == "Upselling strategies", lines[skills_at:skills_at + 3]
    assert "Time management and adaptability" in lines
    assert lines.index("Time management and adaptability") < lines.index("Experience")

    sections = parse_resume_sections(text)
    # ALL-CAPS employer names stay inside Experience.
    assert "THE REC ROOM" in sections["experience"], sections
    assert "TATA CONSULTANCY SERVICES" in sections["experience"], sections
    assert "Time management" in sections["skills"], sections
    # The disclaimer is never reused; interests are kept.
    headings = [s["heading"] for s in parse_additional_sections(text)]
    assert headings == ["Hobbies and Interests"], headings
    assert "hereby affirm" not in " ".join(
        line for s in parse_additional_sections(text) for line in s["lines"]
    )


def check_caps_headings_still_work():
    text = (
        "JANE DOE\nSUMMARY\nLighting artist.\nEXPERIENCE\nStudio A 2020 - 2022\n"
        "Lit scenes.\nFRANCHISE & COMMUNITY ENGAGEMENT\nEA playtests.\n"
    )
    headings = [s["heading"] for s in parse_additional_sections(text)]
    assert headings == ["Franchise & Community Engagement"], headings


def check_same_school_two_degrees():
    source = {"education": [
        {"institution": "Vidyalankar School of Information Technology",
         "program": "MASTER'S OF COMMERCE: BUSINESS MANAGEMENT", "dates": "07/2023"},
        {"institution": "Vidyalankar School of Information Technology",
         "program": "BACHELOR OF MANAGEMENT STUDIES", "dates": "06/2021"},
    ]}
    bachelor = ResumeEducation(
        degree="Bachelor of Management Studies",
        institution="Vidyalankar School of Information Technology",
        dates="06/2021",
    )
    assert _validate_education(bachelor, source) == []


def check_job_statements_are_not_requirements():
    for text in (
        "We encourage applications from individuals who are members of "
        "equity-deserving groups, including but not limited to women.",
        "If we can provide a specific adjustment to make the recruitment "
        "process more accessible for you, please let us know.",
        "We are an equal opportunity employer",
        "Start Date: January 21, 2027",
        "Must be flexible to work 35 hours per week, Monday to Friday",
        "Work Model: This role requires full-time in-office work for the first 6 months",
    ):
        assert _is_non_qualification_text(text), text
    for text in (
        "Must be eligible to work in Canada.",
        "Experience with workplace accommodations and return-to-work programs",
        "1 year of customer service or administrative experience",
    ):
        assert not _is_non_qualification_text(text), text


def check_duplicates_and_eligibility():
    job = {"required_skills": [
        "1 year of customer service or administrative experience",
        "Must be eligible to work in Canada.",
        "1 years customer service or administrative experience",
        "No Canadian work experience required however must be eligible to work in Canada.",
    ]}
    requirements = build_canonical_requirements(job)
    texts = [r["requirement"] for r in requirements]
    assert texts == [
        "1 year of customer service or administrative experience",
        "Must be eligible to work in Canada.",
    ], texts
    assert requirements[1]["category"] == WORK_ELIGIBILITY


def check_years_from_job_dates():
    assert _job_months("09/2021 to 08/2022") == (2021 * 12 + 9, 2022 * 12 + 8)
    assert _job_months("Sept 2019 - Jan 2020") == (2019 * 12 + 9, 2020 * 12 + 1)
    assert _job_months("2026") is None

    profile = {
        "contact": {"name": "T"},
        "experience": [
            {"role": "Customer Service Cashier", "company": "The Rec Room",
             "dates": "01/2020 to 06/2021",
             "responsibilities": ["Delivered customer service to guests."]},
            {"role": "Information Processing Specialist", "company": "TCS",
             "dates": "07/2021 to 12/2021",
             "responsibilities": ["Validated airwaybills."]},
        ],
    }

    def status(requirement):
        result = match_resume_to_job(profile, {"required_skills": [requirement]}).model_dump()
        for group in ("matched", "partial", "missing", "unknown"):
            for item in result[group]:
                return item["status"], item["evidence"], item["explanation"]

    got = status("1 year of customer service experience")
    assert got[0] == "MATCHED", got           # 18 months in a related job
    assert "1.5 years" in got[1][0], got
    got = status("3 years of customer service experience")
    assert got[0] == "PARTIAL" and "below the required 3+" in got[2], got
    got = status("2 years of payroll experience")
    assert got[0] == "MISSING", got           # no related job


def main():
    check_docx_and_sections()
    check_caps_headings_still_work()
    check_same_school_two_degrees()
    check_job_statements_are_not_requirements()
    check_duplicates_and_eligibility()
    check_years_from_job_dates()
    print("ALL INTACT RESUME TESTS PASSED")


if __name__ == "__main__":
    main()
