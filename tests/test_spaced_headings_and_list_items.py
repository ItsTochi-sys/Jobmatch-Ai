"""
Two failures seen on the public site with a designed PDF resume:

1. The model returned languages as objects ({"language": "English",
   "proficiency": "Fluent"}) and the whole resume failed to load.
2. The PDF text had spaces inside words ("SOFT SKI LLS"), so section
   headings were not recognized and skills, experience and education were
   lost into one unread section.

Also checks that the error raised for invalid data does not repeat the
resume's content.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ai.schemas import ResumeProfile
from resume.extractor import _normalize_profile_data
from resume.section_parser import (
    _detect_section_heading,
    parse_additional_sections,
    parse_resume_sections,
)
import resume.extractor as extractor


SPACED_RESUME = """PRIYA EXAMPLE
Pune, Maharashtra priya@example.com
SUMMARY
Compositor and matte painter.
SOFT SKI LLS
Creative Thinking
Matte Painting
EXPERI ENCE
Studio Example - Junior Compositor
EDUCA TION
Diploma in VFX, Example Academy
LANGU AGES
English
ACHIEVEMENTS
1st Place - Example Matte Painting Contest
"""

# A resume that writes headings normally: ALL-CAPS lines are employer
# names there and must stay entries, spaced or not.
NORMAL_HEADINGS = """Sam Lee
Summary
Generalist.
Experience
THE REC ROOM
Host
Education
Example College
"""


def check(condition, message):
    if not condition:
        print(f"FAIL: {message}")
        sys.exit(1)
    print(f"PASS: {message}")


def test_spaced_headings():
    sections = parse_resume_sections(SPACED_RESUME)
    check(sections.get("skills") == "Creative Thinking\nMatte Painting",
          "'SOFT SKI LLS' is read as the skills section")
    check(sections.get("experience") == "Studio Example - Junior Compositor",
          "'EXPERI ENCE' is read as the experience section")
    check(sections.get("education") == "Diploma in VFX, Example Academy",
          "'EDUCA TION' is read as the education section")
    check(sections.get("languages") == "English",
          "'LANGU AGES' is read as the languages section")

    additional = parse_additional_sections(SPACED_RESUME)
    check([section["heading"] for section in additional] == ["Achievements"],
          "only Achievements is kept as an additional section")

    check(_detect_section_heading("THE REC ROOM", True, False) is None,
          "ALL-CAPS employer stays an entry on a normal-heading resume")
    normal = parse_resume_sections(NORMAL_HEADINGS)
    check("THE REC ROOM" in normal.get("experience", ""),
          "employer line stays inside Experience")
    check(_detect_section_heading("Hyderabad, Telangana", True, True) is None,
          "a location line is not a heading")


def test_structured_list_items():
    data = {
        "contact": {"name": "Priya Example"},
        "skills": [{"skill": "Nuke", "level": "Advanced"}, "Maya"],
        "experience": [{
            "company": "Studio Example",
            "responsibilities": [{"description": "Composited 30 shots"}],
        }],
        "languages": [
            {"language": "English", "proficiency": "Fluent"},
            {"language": "Hindi", "proficiency": "Native"},
            None,
            "",
        ],
    }
    profile = ResumeProfile.model_validate(_normalize_profile_data(data))
    check(profile.languages == ["English (Fluent)", "Hindi (Native)"],
          "language objects become 'English (Fluent)' strings")
    check(profile.skills == ["Nuke (Advanced)", "Maya"],
          "skill objects become strings")
    check(profile.experience[0].responsibilities == ["Composited 30 shots"],
          "responsibility objects become strings")


def test_error_does_not_repeat_resume():
    secret = "priya.private@example.com"

    def fake_extract(name):
        def run(*args, **kwargs):
            if name == "contact":
                return {"name": "Priya Example", "email": secret}
            if name == "experience":
                return [{"company": secret, "dates": {"bad": "shape"}}]
            return []
        return run

    originals = {}
    for name in ("contact", "summary", "skills", "experience", "education",
                 "projects", "certifications", "languages"):
        attr = f"_extract_{name}"
        originals[attr] = getattr(extractor, attr)
        replacement = fake_extract(name)
        if name == "summary":
            replacement = lambda *args, **kwargs: ""
        setattr(extractor, attr, replacement)
    try:
        try:
            extractor.extract_resume_profile(
                "PRIYA EXAMPLE\n" + secret + "\nEXPERIENCE\nStudio\n"
            )
        except ValueError as exc:
            message = str(exc)
        else:
            message = ""
    finally:
        for attr, original in originals.items():
            setattr(extractor, attr, original)

    check("could not be converted into ResumeProfile" in message,
          "invalid extracted data raises a clear error")
    check("experience.0.dates" in message,
          "the error names the field that was wrong")
    check(secret not in message,
          "the error does not repeat the resume's content")


if __name__ == "__main__":
    test_spaced_headings()
    test_structured_list_items()
    test_error_does_not_repeat_resume()
    print()
    print("SPACED HEADINGS AND LIST ITEMS TESTS PASSED")
