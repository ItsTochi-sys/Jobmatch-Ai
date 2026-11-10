"""Only the candidate's own words reach "Additional Qualifications".

A downloaded EA resume (2026-11-09) listed lines like "Skill: Katana.",
"Listed in resume skills/projects: unreal." and the job's requirement
texts, pasted into the Improve form from the Evidence check box. A
recruiter would read that as parser output.
"""

import os
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from candidate.answer_lines import clean_answer_lines, is_app_text
from resume.generator import GeneratedResume


ROOT = Path(__file__).resolve().parents[1]

REQUIREMENTS = [
    "Expert knowledge of Hockey and/or UFC (martial arts) staying up to date with teams, players/fighters and current events",
    "Experience posing characters using control rigs or sequencer animation tools",
    "Degree in Photography, Film, Art, Design, or a related discipline",
]

RESUME_TEXT = (
    "Detail-oriented 3D Visual Effects artist with expertise in lighting, "
    "shot composition, and AI-enhanced visualization workflows."
)

# Lines from the leaked resume (as pasted into the Improve form).
LEAKED = [
    "Expert knowledge of Hockey and/or UFC (martial arts) staying up to date with teams, players/fighters and current events",
    "Summary: Detail-oriented 3D Visual Effects artist with expertise in lighting, shot composition, and AI-enhanced visualization workflows.",
    "Skill: Exposure",
    "Skill: Katana",
    "Listed in resume skills/projects: unreal",
    "Project description: Designed dynamic, cinematic lighting environments in Autodesk Maya.",
    "Project name: Cinematic Stills & Shot Composition Project",
    'Related: "Diploma in Visual Effects (3D Lighting Specialization)"',
    "Education program: Diploma in Visual Effects (3D Lighting Specialization)",
    "Experience: Collaborated in high-volume venue operations.",
    "Possible semantic evidence (71.2% similarity): Summary: lighting",
    "■ Skill: Framing",
    "Degree in Photography, Film, Art, Design, or a related discipline.",
    # Already on the resume, word for word:
    "Detail-oriented 3D Visual Effects artist with expertise in lighting, shot composition, and AI-enhanced visualization workflows.",
]

OWN_WORDS = [
    "I posed characters with control rigs in Maya for a short film.",
    "- I follow UFC weekly and track fighter rankings and upcoming cards.",
    "Experienced lighting artist who worked independently on freelance jobs.",
]


def check_filter():
    assert clean_answer_lines(LEAKED, REQUIREMENTS, RESUME_TEXT) == []
    kept = clean_answer_lines(OWN_WORDS + LEAKED, REQUIREMENTS, RESUME_TEXT)
    assert kept == [
        "I posed characters with control rigs in Maya for a short film.",
        "I follow UFC weekly and track fighter rankings and upcoming cards.",
        "Experienced lighting artist who worked independently on freelance jobs.",
    ], kept
    # A sentence that merely starts with "Experienced" is not a label.
    assert not is_app_text("Experienced lighting artist who worked independently.")
    assert is_app_text("Experience: Collaborated in operations.")


def check_app_payload_and_form():
    os.environ["JOBMATCH_LOCAL_ONLY"] = "1"
    match = {
        "summary": {}, "matched": [], "partial": [], "unknown": [],
        "personal_qualities": [],
        "missing": [{"requirement_id": "REQ-001", "requirement": REQUIREMENTS[0],
                     "category": "skill", "importance": "required",
                     "status": "MISSING", "evidence": [], "explanation": ""}],
    }
    seen = {}

    def fake_pdf(payload, output_path):
        seen["payload"] = payload
        Path(output_path).write_bytes(b"%PDF-1.4 test")
        return []

    with patch("resume.generator.generate_tailored_resume",
               return_value=GeneratedResume(professional_summary="Artist. Trained.")), \
            patch("documents.pdf.generate_one_page_resume_pdf", side_effect=fake_pdf):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
        app.session_state["resume_profile"] = {"contact": {"name": "TEST PERSON"}}
        app.session_state["resume_text"] = RESUME_TEXT
        app.session_state["job_profile"] = {"job_title": "Cinematic Artist"}
        app.session_state["match_result"] = match
        app.session_state["candidate_updates"] = [{
            "requirement_id": "REQ-001", "requirement": REQUIREMENTS[0],
            "category": "skill", "original_status": "MISSING", "answer": "yes",
            "candidate_response": REQUIREMENTS[0],
            "evidence": LEAKED[1:6] + [OWN_WORDS[1]],
            "source": "candidate", "verified_by_candidate": True,
        }]
        app.run()
        next(b for b in app.button if b.label == "Generate Tailored Resume").click().run()
        assert not app.exception, app.exception

    sections = {s["heading"]: s["lines"] for s in seen["payload"]["additional_sections"]}
    assert sections.get("Additional Qualifications") == [
        "I follow UFC weekly and track fighter rankings and upcoming cards.",
    ], sections

    # The Improve form refuses a Yes that only repeats the requirement.
    with patch("candidate.workflow.apply_requirement_updates_and_rematch",
               side_effect=RuntimeError("not needed")):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
        app.session_state["resume_profile"] = {"contact": {"name": "TEST PERSON"}}
        app.session_state["job_profile"] = {"job_title": "Cinematic Artist"}
        app.session_state["match_result"] = match
        app.run()
        response_box = next(
            area for area in app.text_area if area.label == "Describe your experience"
        )
        response_box.input(REQUIREMENTS[0])
        next(
            b for b in app.button
            if b.label == "Save Response and Recalculate Match"
        ).click().run()
        assert not app.exception, app.exception
        errors = " ".join(element.value for element in app.error)
        assert "in your own words" in errors, errors
        assert app.session_state["candidate_updates"] == []


def main():
    check_filter()
    check_app_payload_and_form()
    print("ALL ANSWER LINE TESTS PASSED")


if __name__ == "__main__":
    main()
