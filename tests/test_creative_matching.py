"""
Creative / 3D software matching and weak-word guards (EA Cinematic Artist
posting, 2026-11-08):
- named creative tools (Maya, Unreal/UE5, Photoshop...) are recognized,
  as whole words and across aliases;
- "experience" requirements naming tools that the resume lists only in
  skills/projects are PARTIAL, never MATCHED;
- everyday words ("clear", "details", "production", "workflows") are not
  evidence on their own.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jobs.matcher import (
    _creative_software_terms,
    _profile_to_dict,
    build_canonical_requirements,
    match_resume_to_job,
)


def profile(skills=None, bullets=None, summary=""):
    return _profile_to_dict({
        "contact": {"name": "Test Candidate"},
        "summary": summary,
        "skills": skills or [],
        "experience": [{"company": "Venue", "role": "Host", "responsibilities": bullets or []}],
        "education": [],
        "projects": [],
        "certifications": [],
    })


def status_of(resume, text, category="skill"):
    job = {
        "title": "t", "required_skills": [], "preferred_skills": [],
        "required_experience": [], "education_requirements": [], "keywords": [],
        "requirements": [{"requirement": text, "category": category,
                          "importance": "required", "explicitly_required": True}],
    }
    result = match_resume_to_job(resume, job)
    items = (result.matched + result.partial + result.missing + result.unknown
             + result.personal_qualities)
    return items[0].status


def run():
    print("=" * 60)
    print("CREATIVE MATCHING TEST")
    print("=" * 60)
    failures = []

    def expect(label, got, expected):
        print(f" - {label}: {got} ({'ok' if got == expected else 'FAIL, expected ' + str(expected)})")
        if got != expected:
            failures.append(label)

    # Term detection
    expect("aliases map to one name",
           _creative_software_terms("Unreal Engine (UE5/UE4), Autodesk Maya, 3ds Max"),
           ["unreal", "maya", "3ds max"])
    expect("'unity' not found inside 'community'",
           _creative_software_terms("community opportunity"), [])

    artist = profile(
        skills=["Autodesk Maya", "Unreal Engine (UE5/UE4)", "Adobe Photoshop", "Adobe Lightroom"],
        bullets=["Kept clear communication under tight live event deadlines."],
    )
    cashier = profile(
        skills=["Cash Handling", "Team Collaboration"],
        bullets=["Supported production workflows and kept details clear."],
    )

    # Named tools
    expect("3D software requirement matched by Maya/Unreal",
           status_of(artist, "Deep understanding of 3D software (Maya, 3ds Max) and/or real-time engines (Unreal, Frostbite)", "software"),
           "MATCHED")
    expect("UE5 in resume satisfies 'Unreal Engine'",
           status_of(artist, "Proficiency in real-time engine workflows (e.g., Unreal Engine)"),
           "MATCHED")
    expect("no creative tools -> 3D software missing",
           status_of(cashier, "Deep understanding of 3D software (Maya, 3ds Max)", "software"),
           "MISSING")

    # Experience with tools listed only in skills
    expect("experience with tools only in skills -> PARTIAL",
           status_of(artist, "Strong experience with Adobe Creative Suite, especially Photoshop and Lightroom", "experience"),
           "PARTIAL")
    expect("experience with tools nowhere in resume -> MISSING",
           status_of(cashier, "Strong experience with Adobe Creative Suite, especially Photoshop and Lightroom", "experience"),
           "MISSING")

    # Weak words
    expect("'clear' + 'details' is not evidence",
           status_of(cashier, "Ability to set clear priorities and use broad strokes to validate ideas before refining details"),
           "MISSING")
    expect("'workflows' alone is not evidence",
           status_of(cashier, "Excited to explore new workflows and techniques that enhance quality and efficiency"),
           "MISSING")
    expect("'under' + 'deadlines' is still evidence",
           status_of(artist, "Proven experience working under deadlines in a fast-paced creative environment", "experience"),
           "MATCHED")

    if failures:
        print("FAILURES:")
        for failure in failures:
            print(" -", failure)
        sys.exit(1)
    print("ALL CREATIVE MATCHING TESTS PASSED")


if __name__ == "__main__":
    run()
