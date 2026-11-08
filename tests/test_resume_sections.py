"""
Resume section detection for designed resumes whose headings are not
exact aliases ("TECHNICAL & CREATIVE SKILLS", "CINEMATIC PROJECTS &
PORTFOLIO HIGHLIGHTS"), and ligature cleanup in extracted text.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from resume.parser import _replace_ligatures
from resume.section_parser import parse_resume_sections

RESUME = """ALEX RIVERA
LIGHTING ARTIST / LOOKDEV SPECIALIST
Vancouver, BC alex@example.com
PROFESSIONAL SUMMARY
Lighting artist focused on cinematic stills.
TECHNICAL & CREATIVE SKILLS
3D & Engines: Maya, Unreal Engine (UE5), Arnold.
SQL, AWS, GCP
CINEMATIC PROJECTS & PORTFOLIO HIGHLIGHTS
Stadium Night Render Project
Built a night-time stadium lighting setup.
WORK EXPERIENCE
Studio X | 2025
Lit 40 shots.
EDUCATION
Diploma in Visual Effects
COMMUNITY & FRANCHISE ENGAGEMENT
Regular playtest participant.
"""

TITLE_CASE = """Sam Lee
Summary
Generalist.
Technical & Creative Skills
Houdini, Nuke
"""


def run():
    print("=" * 60)
    print("RESUME SECTION DETECTION TEST")
    print("=" * 60)
    failures = []

    def expect(label, condition):
        print(f" - {label}: {'ok' if condition else 'FAIL'}")
        if not condition:
            failures.append(label)

    s = parse_resume_sections(RESUME)
    expect("name and title stay in header",
           s.get("header", "").startswith("ALEX RIVERA\nLIGHTING ARTIST"))
    expect("summary holds only the summary",
           s.get("summary") == "Lighting artist focused on cinematic stills.")
    expect("'TECHNICAL & CREATIVE SKILLS' -> skills",
           "Unreal Engine" in s.get("skills", ""))
    expect("comma list of acronyms is not a heading",
           "SQL, AWS, GCP" in s.get("skills", ""))
    expect("'CINEMATIC PROJECTS & ...' -> projects",
           s.get("projects", "").startswith("Stadium Night Render Project"))
    expect("experience unchanged", s.get("experience") == "Studio X | 2025\nLit 40 shots.")
    expect("unknown ALL-CAPS heading does not spill into education",
           s.get("education") == "Diploma in Visual Effects")
    expect("unknown ALL-CAPS heading content kept as 'other'",
           s.get("other") == "Regular playtest participant.")

    t = parse_resume_sections(TITLE_CASE)
    expect("title-case 'Technical & Creative Skills' -> skills",
           t.get("skills") == "Houdini, Nuke")

    expect("ligatures replaced",
           _replace_ligatures("workﬂows, ﬁeld, oﬃcial") == "workflows, field, official")

    if failures:
        print("FAILURES:")
        for failure in failures:
            print(" -", failure)
        sys.exit(1)
    print("ALL RESUME SECTION TESTS PASSED")


if __name__ == "__main__":
    run()
