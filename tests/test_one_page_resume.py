"""Every tailored resume is exactly one page (2026-11-09).

Before, a resume too long for one page at the smallest layout simply ran
onto a second page. Now the layout gets compact first, and only then are
the least important lines left out; the caller is told what was left out.
"""

import tempfile
from pathlib import Path

from pypdf import PdfReader

from documents.pdf import (
    ANSWERS_HEADING,
    generate_one_page_resume_pdf,
    generate_resume_pdf,
)
from resume.parser import extract_resume_text


def _resume(jobs=3, bullets=8, projects=3, extra_lines=10, answers=3, skills=30):
    return {
        "name": "TEST PERSON",
        "contact": {"name": "TEST PERSON", "email": "test@example.com",
                    "phone": "555 0100", "location": "Burnaby, BC"},
        "professional_summary": (
            "Lighting artist with a strong eye for composition. Trained in "
            "visual effects. Builds cinematic stills. Works in Maya and Unreal."
        ),
        "skills": [f"Skill number {index}" for index in range(skills)],
        "experience": [
            {
                "title": f"Role {job}",
                "company": f"Studio {job}",
                "dates": "2020 - 2024",
                "responsibilities": [
                    f"Job {job} duty {index}: lit and composed scenes for "
                    "marketing stills under tight deadlines with the team."
                    for index in range(bullets)
                ],
                "achievements": [],
            }
            for job in range(jobs)
        ],
        "education": [{"degree": "Diploma in Visual Effects",
                       "institution": "VFX School",
                       "details": ["Lighting specialization", "Honours"]}],
        "projects": [
            {"name": f"Project {index}",
             "description": "Designed cinematic lighting for a stills series.",
             "tools": ["Maya"]}
            for index in range(projects)
        ],
        "additional_sections": [
            {"heading": "Franchise & Community Engagement",
             "lines": [f"Community line {index} about EA playtests and sports."
                       for index in range(extra_lines)]},
            {"heading": ANSWERS_HEADING,
             "lines": [f"I answered requirement {index} honestly."
                       for index in range(answers)]},
        ],
    }


def _pages_and_text(resume):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "resume.pdf"
        removed = generate_one_page_resume_pdf(resume, path)
        pages = len(PdfReader(str(path)).pages)
        text = extract_resume_text(str(path))
    return pages, text, removed


def check_short_resume_untouched():
    pages, text, removed = _pages_and_text(_resume(jobs=1, bullets=3, projects=1,
                                                   extra_lines=2, answers=1, skills=8))
    assert pages == 1 and removed == [], (pages, removed)
    assert "I answered requirement 0 honestly." in text


def check_compact_layout_before_trimming():
    # Two pages at the old smallest size, one page in the compact range,
    # with nothing removed.
    from io import BytesIO
    from documents.pdf import MIN_FILL_LEVEL, _render

    resume = _resume(jobs=3, bullets=7, projects=2, extra_lines=6, answers=2, skills=20)
    assert _render(resume, MIN_FILL_LEVEL, BytesIO()) == 2, "fixture must need compact"
    pages, text, removed = _pages_and_text(resume)
    assert pages == 1, pages
    assert removed == [], removed


def check_very_long_resume_is_trimmed_to_one_page():
    resume = _resume(jobs=4, bullets=10, projects=4, extra_lines=14, answers=4, skills=40)
    pages, text, removed = _pages_and_text(resume)
    assert pages == 1, pages
    assert removed, "something had to be left out"

    # Long lists are shortened evenly before anything disappears: every
    # job keeps several bullets, the copied section is shortened but kept,
    # and the candidate's own answers are kept in full.
    for job in range(4):
        assert f"Job {job} duty 0" in text and f"Job {job} duty 3" in text, job
    assert "FRANCHISE & COMMUNITY ENGAGEMENT" in text, text
    for index in range(4):
        assert f"I answered requirement {index} honestly." in text, index
    assert not any(item.startswith(ANSWERS_HEADING) for item in removed), removed
    assert "TEST PERSON" in text and "test@example.com" in text

    # Nothing is rewritten: every removed item is reported verbatim.
    assert all('"' in item for item in removed), removed


def check_input_not_changed():
    resume = _resume(jobs=4, bullets=10, projects=4, extra_lines=14, answers=4, skills=40)
    before = repr(resume)
    _pages_and_text(resume)
    assert repr(resume) == before, "the caller's resume must not be modified"


def check_old_entry_point_also_one_page():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "resume.pdf"
        result = generate_resume_pdf(
            _resume(jobs=4, bullets=10, projects=4, extra_lines=14, answers=4, skills=40),
            path,
        )
        assert result == path
        assert len(PdfReader(str(path)).pages) == 1


def main():
    check_short_resume_untouched()
    check_compact_layout_before_trimming()
    check_very_long_resume_is_trimmed_to_one_page()
    check_input_not_changed()
    check_old_entry_point_also_one_page()
    print("ALL ONE-PAGE RESUME TESTS PASSED")


if __name__ == "__main__":
    main()
