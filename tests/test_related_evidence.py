"""Related evidence earns PARTIAL credit, never MATCHED (2026-11-09).

From the Cinematic Artist resume + EA job: "character posing" relates to
"posing characters using control rigs", "Collaborated in ... operations"
to "interpersonal skills", a Visual Effects diploma to "Degree in
Photography, Film, Art, Design". Before, all of these were MISSING.
"""

from jobs.matcher import match_resume_to_job


RESUME = {
    "contact": {"name": "Test Person"},
    "summary": (
        "3D artist specializing in lighting, shot composition and "
        "character posing. Formally trained in DSLR cinematography fundamentals."
    ),
    "skills": ["Autodesk Maya"],
    "experience": [
        {
            "company": "The Rec Room",
            "role": "Team Member",
            "responsibilities": [
                "Collaborated in high-volume venue operations under tight "
                "live event deadlines."
            ],
        }
    ],
    "education": [
        {"program": "Diploma in Visual Effects (3D Lighting Specialization)",
         "institution": "VFX Program"}
    ],
    "additional_sections": [
        {"heading": "Franchise & Community Engagement",
         "lines": ["Participated in official EA playtests, delivering "
                   "structured user feedback."]}
    ],
}


def status_of(requirement, category="skill", resume=RESUME, section="required_skills"):
    job = {"job_title": "Cinematic Artist", section: [requirement]}
    result = match_resume_to_job(resume, job).model_dump()
    for group in ("matched", "partial", "missing", "unknown", "personal_qualities"):
        for item in result[group]:
            return item["status"], item["evidence"], item["explanation"]
    raise AssertionError("no requirement produced")


def check_related_evidence_is_partial():
    cases = {
        "Experience posing characters using control rigs or sequencer animation tools":
            "character posing",
        "Excellent interpersonal skills with the ability to collaborate effectively with peers":
            "Collaborated",
        "A collaborative, driven mindset with the ability to perform well under pressure":
            "deadlines",
        "Able to interpret feedback constructively":
            "feedback",
        "Experience in sports photography or cinematography":
            "cinematography",
    }
    for requirement, quoted in cases.items():
        status, evidence, explanation = status_of(requirement)
        assert status == "PARTIAL", (requirement, status, evidence)
        assert any(quoted in line for line in evidence), (requirement, evidence)
        assert evidence[0].startswith('Related: "'), evidence
        assert "does not state this requirement directly" in explanation


def check_related_degree_is_partial():
    for section in ("education_requirements", "preferred_skills"):
        status, evidence, explanation = status_of(
            "Degree in Photography, Film, Art, Design, or a related discipline",
            section=section,
        )
        assert status == "PARTIAL", (section, status)
        assert "Visual Effects" in evidence[0], evidence
        assert "related creative and media field" in explanation, explanation


def check_no_false_credit():
    # Nothing related on the resume: stays MISSING.
    for requirement in (
        "Motivated self-starter",                       # no independent work shown
        "Strong technical aptitude and ability to quickly learn new tools",
        "Degree in Computer Science or Information Technology",
        "Experience with VoIP-based phone systems",
    ):
        status, evidence, _ = status_of(requirement)
        assert status == "MISSING", (requirement, status, evidence)

    # A stated duration needs real evidence of it, not related wording.
    status, _, _ = status_of(
        "3+ years working under pressure in a fast-paced studio"
    )
    assert status == "MISSING", status

    # A related diploma never counts as MATCHED for a named field.
    status, _, _ = status_of(
        "Degree in Photography, Film, Art, Design, or a related discipline",
        section="education_requirements",
    )
    assert status == "PARTIAL", status


def check_garage_living_unchanged():
    import json
    from pathlib import Path

    data = Path(__file__).resolve().parents[1] / "data"
    resume = json.loads((data / "resume_profile.json").read_text(encoding="utf-8"))
    job = json.loads((data / "job_profile.json").read_text(encoding="utf-8"))
    score = match_resume_to_job(resume, job).model_dump()["summary"]["overall_match_score"]
    # 30.78% until 2026-11-09; 28.89% since "Attention to detail" and
    # "Independent work" are personal qualities (listed, not scored).
    assert score == 28.89, score


def main():
    check_related_evidence_is_partial()
    check_related_degree_is_partial()
    check_no_false_credit()
    check_garage_living_unchanged()
    print("ALL RELATED EVIDENCE TESTS PASSED")


if __name__ == "__main__":
    main()
