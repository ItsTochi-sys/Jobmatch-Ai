"""Unrecognized resume sections are kept, and Improve answers reach the
tailored resume (2026-11-09).

Before: "Franchise & Community Engagement" and "AI & Technical Pipeline
Integration" on the Cinematic Artist resume were never read, and the
tailored resume was built from the resume-only match, so a downloaded
resume re-uploaded scored the same as before the candidate's answers.
"""

import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from documents.pdf import generate_resume_pdf
from jobs.matcher import match_resume_to_job
from resume.generator import GeneratedResume
from resume.parser import extract_resume_text
from resume.section_parser import (
    additional_section_lines,
    parse_additional_sections,
    parse_resume_sections,
)


ROOT = Path(__file__).resolve().parents[1]

RESUME_TEXT = """JASWANTH GOGINENI
CINEMATIC ARTIST
PROFESSIONAL SUMMARY
Detail-oriented 3D lighting artist.
AI & TECHNICAL PIPELINE INTEGRATION
AI-Assisted Workflow Project 2026
Integrated generative AI models and prompt-engineering pipelines for rapid previsualization and
automated asset description generation.
FRANCHISE & COMMUNITY ENGAGEMENT
EA Playtest Participant & Sports Gaming Enthusiast
Participated in official EA playtests, delivering structured user feedback.
Deep familiarity with martial arts (UFC) athlete rosters and current events.
Jaswanth Gogineni - Cinematic Artist Page 1 of 1
EDUCATION
Diploma in Visual Effects
AWARDS
Best Lighting Award 2025
"""


def check_sections_are_kept():
    sections = parse_additional_sections(RESUME_TEXT)
    headings = [section["heading"] for section in sections]
    assert headings == [
        "AI & Technical Pipeline Integration",   # acronym kept
        "Franchise & Community Engagement",
        "Awards",                                # recognized but never extracted
    ], headings

    ai_lines = sections[0]["lines"]
    # A sentence broken across PDF lines is joined back together.
    assert (
        "Integrated generative AI models and prompt-engineering pipelines "
        "for rapid previsualization and automated asset description generation."
        in ai_lines
    ), ai_lines

    franchise = sections[1]["lines"]
    assert "EA Playtest Participant & Sports Gaming Enthusiast" in franchise
    # Page footers are not resume content.
    assert not any("Page 1 of 1" in line for line in franchise), franchise

    # The structured sections are unchanged.
    assert "education" in parse_resume_sections(RESUME_TEXT)

    lines = additional_section_lines({"additional_sections": sections})
    assert "Franchise & Community Engagement" in lines
    assert any("UFC" in line for line in lines)


def check_matcher_counts_them():
    job = {
        "job_title": "Cinematic Artist",
        "required_skills": [
            "Expert knowledge of Hockey and/or UFC (martial arts) staying "
            "up to date with teams, players/fighters and current events",
        ],
    }
    base = {
        "contact": {"name": "Test"},
        "summary": "Detail-oriented 3D lighting artist.",
        "skills": ["Autodesk Maya"],
    }
    without = match_resume_to_job(base, job).model_dump()
    with_sections = match_resume_to_job(
        {**base, "additional_sections": parse_additional_sections(RESUME_TEXT)},
        job,
    ).model_dump()
    assert without["summary"]["matched_count"] == 0, without["summary"]
    assert with_sections["summary"]["matched_count"] == 1, with_sections["summary"]


def check_pdf_round_trip():
    """Sections written to the tailored PDF are read back from it."""
    payload = {
        "name": "JASWANTH GOGINENI",
        "contact": {"name": "JASWANTH GOGINENI", "email": "test@example.com"},
        "professional_summary": "Detail-oriented 3D lighting artist. Trained in VFX.",
        "skills": ["Autodesk Maya"],
        "projects": [{
            "name": "Lighting Project",
            "description": "Lit scenes in Maya.",
            "skills": ["Maya", "Katana"],
            "tools": ["Maya", "Katana"],
        }],
        "additional_sections": [
            {"heading": "Franchise & Community Engagement",
             "lines": ["EA Playtest Participant & Sports Gaming Enthusiast",
                       "Participated in official EA playtests, delivering structured user feedback."]},
            {"heading": "Additional Qualifications",
             "lines": ["I worked independently on my 3D lighting projects."]},
        ],
    }
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "resume.pdf"
        generate_resume_pdf(payload, path)
        text = extract_resume_text(str(path))

    assert "Maya, Katana, Maya" not in text, "project tools listed twice"
    sections = parse_additional_sections(text)
    headings = [section["heading"] for section in sections]
    assert headings == [
        "Franchise & Community Engagement",
        "Additional Qualifications",
    ], (headings, text)
    assert any(
        "worked independently" in line for line in sections[1]["lines"]
    ), sections


def check_app_uses_answers():
    os.environ["JOBMATCH_LOCAL_ONLY"] = "1"
    original_match = {"summary": {"overall_match_score": 40.0}, "matched": [],
                      "partial": [], "unknown": [],
                      "missing": [{"requirement_id": "REQ-001",
                                   "requirement": "Independent work",
                                   "category": "skill", "importance": "required",
                                   "status": "MISSING", "evidence": [],
                                   "explanation": ""}]}
    updated_match = {"summary": {"overall_match_score": 60.0}, "matched": [],
                     "partial": [], "missing": [], "unknown": []}
    seen = {}

    def fake_generate(**kwargs):
        seen["match_result"] = kwargs["match_result"]
        return GeneratedResume(professional_summary="Lighting artist. Trained in VFX.")

    def fake_pdf(payload, output_path):
        seen["payload"] = payload
        Path(output_path).write_bytes(b"%PDF-1.4 test")
        return Path(output_path)

    with patch("resume.generator.generate_tailored_resume", side_effect=fake_generate), \
            patch("documents.pdf.generate_resume_pdf", side_effect=fake_pdf), \
            patch("candidate.workflow.apply_requirement_updates_and_rematch",
                  return_value={
                      "after": updated_match,
                      "score_change": {
                          "overall_before": 40.0, "overall_after": 60.0,
                          "overall_change": 20.0, "required_before": 40.0,
                          "required_after": 60.0, "required_change": 20.0,
                      },
                      "requirement_changes": [],
                  }):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
        app.session_state["resume_profile"] = {
            "contact": {"name": "JASWANTH GOGINENI"},
            "additional_sections": parse_additional_sections(RESUME_TEXT),
        }
        app.session_state["job_profile"] = {"job_title": "Cinematic Artist"}
        app.session_state["match_result"] = original_match
        app.session_state["candidate_updates"] = [
            {"requirement_id": "REQ-001", "requirement": "Independent work",
             "category": "skill", "original_status": "MISSING", "answer": "yes",
             "candidate_response": "i worked independently on my lighting projects",
             "evidence": ["Planned my own shot deadlines"],
             "source": "candidate", "verified_by_candidate": True},
            {"requirement_id": "REQ-002", "requirement": "Sports photography",
             "category": "experience", "original_status": "MISSING", "answer": "no",
             "candidate_response": "", "evidence": [],
             "source": "candidate", "verified_by_candidate": True},
        ]
        app.run()
        assert not app.exception, app.exception

        # Parsed tab shows the kept sections.
        labels = [expander.label for expander in app.expander]
        assert "Franchise & Community Engagement" in labels, labels

        button = next(b for b in app.button if b.label == "Generate Tailored Resume")
        button.click().run()
        assert not app.exception, app.exception

    # The tailored resume is built from the with-answers match ...
    assert seen["match_result"] == updated_match, seen.get("match_result")
    # ... and carries the original's extra sections plus the Yes answers.
    sections = seen["payload"]["additional_sections"]
    assert [s["heading"] for s in sections] == [
        "AI & Technical Pipeline Integration",
        "Franchise & Community Engagement",
        "Awards",
        "Additional Qualifications",
    ], sections
    assert sections[-1]["lines"] == [
        "I worked independently on my lighting projects.",
        "Planned my own shot deadlines.",
    ], sections[-1]


def main():
    check_sections_are_kept()
    check_matcher_counts_them()
    check_pdf_round_trip()
    check_app_uses_answers()
    print("ALL ADDITIONAL SECTION TESTS PASSED")


if __name__ == "__main__":
    main()
