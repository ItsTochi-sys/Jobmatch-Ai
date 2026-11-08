import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jobs.matcher import build_canonical_requirements, _classify_requirement, _profile_to_dict

TEXT = "Highly organized professional with strong organizational skills"


def profile(summary="", bullets=None, skills=None):
    return _profile_to_dict({
        "contact": {"name": "T"}, "summary": summary, "skills": skills or [],
        "experience": [{"company": "X", "role": "Admin", "responsibilities": bullets or []}],
        "education": [], "projects": [], "certifications": [],
    })


def run():
    job = {"title": "t", "required_experience": [], "preferred_skills": [],
           "education_requirements": [], "keywords": [], "requirements": [],
           "required_skills": [TEXT]}
    req = build_canonical_requirements(job)[0]
    assert req["key"] == "organization", req["key"]

    def status(p):
        return _classify_requirement(req, p, TEXT)[0]

    s1 = status(profile(summary="Organized and detail-oriented professional"))
    assert s1 == "MISSING", f"lone 'organized' must not match, got {s1}"

    s2 = status(profile(bullets=["Assisted with event prep and maintaining organized inventory records under tight timelines"]))
    assert s2 == "MATCHED", f"organized + timelines should match, got {s2}"

    s3 = status(profile(summary="Friendly cashier"))
    assert s3 == "MISSING", f"unrelated resume must not match, got {s3}"

    print("ALL ORGANIZATION ANCHOR TESTS PASSED")


if __name__ == "__main__":
    run()
