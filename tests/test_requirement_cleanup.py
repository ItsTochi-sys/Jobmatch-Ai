import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jobs.matcher import build_canonical_requirements

LONG_A = (
    "Diploma in a related program plus three to four (3-4) years' recent, "
    "related experience in a complex health care environment with "
    "progressively more responsible secretarial and administrative "
    "positions supporting senior level management, experience in "
    "information analysis and benchmarking"
)
LONG_B = LONG_A + ", or an equivalent combination of education, training and experience."
SKILL_A = (
    "Advanced computer skills in spreadsheet, database, graphics and word "
    "processing programs (e.g. Microsoft Excel, Access, PowerPoint, Word, and Visio)"
)
SKILL_B = (
    "Advanced computer skills in spreadsheet, database, graphics and word "
    "processing programs is required, e.g. Microsoft Excel, Access, PowerPoint, "
    "Word, and Visio."
)
JUNK_1 = "Physical ability to perform the duties of the position."
JUNK_2 = (
    "Employees of VCH must apply online via the Internal Career Portal on "
    "CareerHub, you are currently viewing the External Career Portal."
)
QUESTION_1 = "Are you legally authorized to work in Canada?"
QUESTION_2 = (
    "Do you have experience writing scripts in Python for system "
    "administration or automation?"
)


def raw(text):
    return {
        "requirement": text,
        "category": "other",
        "importance": "required",
        "explicitly_required": True,
    }


def run():
    print("=" * 60)
    print("REQUIREMENT CLEANUP TEST")
    print("=" * 60)

    profile = {
        "title": "Analyst/Administrative Assistant",
        "required_experience": [LONG_A],
        "required_skills": [SKILL_A],
        "preferred_skills": [],
        "education_requirements": ["Diploma in a related program"],
        "requirements": [
            raw(LONG_B), raw(SKILL_B), raw(JUNK_1), raw(JUNK_2),
            raw(QUESTION_1), raw(QUESTION_2),
            raw("Strong written and verbal communication skills"),
            raw("typing with a high degree of speed and accuracy"),
            raw("Ability to type with a high degree of speed and accuracy"),
        ],
        "keywords": [],
    }

    texts = [r["requirement"] for r in build_canonical_requirements(profile)]
    for t in texts:
        print(" -", t[:90])

    lowered = [t.lower() for t in texts]
    assert not any("physical ability" in t for t in lowered), "junk 1 kept"
    assert not any("career portal" in t for t in lowered), "junk 2 kept"
    assert not any("legally authorized" in t for t in lowered), "screening question 1 kept"
    assert not any(t.startswith("do you have") for t in lowered), "screening question 2 kept"
    assert sum(t.startswith("diploma in a related program plus") for t in lowered) == 1, "long duplicate kept"
    assert sum(t.startswith("advanced computer skills") for t in lowered) == 1, "skills duplicate kept"
    assert any("communication" in t for t in lowered), "real requirement was dropped"
    assert any(t.strip() == "diploma in a related program" for t in lowered), "short diploma item dropped"

    typing_items = [
        item for item in build_canonical_requirements(profile)
        if item["key"] == "typing_speed_accuracy"
    ]
    assert len(typing_items) == 1, (
        "Expected exactly one canonical typing speed/accuracy requirement; "
        f"found {len(typing_items)}"
    )

    print("Typing duplicate regression passed")
    print("ALL REQUIREMENT CLEANUP TESTS PASSED")


if __name__ == "__main__":
    run()
