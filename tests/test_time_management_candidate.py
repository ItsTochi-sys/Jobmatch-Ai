"""
Candidate-response branch for the time_management key.

The original resume needs >= 2 distinct time-management signals; a
candidate-typed claim needs >= 1. A "No" answer, or a "Yes" with no
concrete signal, must not change the status.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from candidate.requirement_updates import RequirementUpdate
from candidate.workflow import apply_requirement_updates_and_rematch
from jobs.matcher import build_canonical_requirements

REQUIREMENT = "Excellent time management skills"

JOB = {
    "title": "Office Assistant",
    "required_skills": [],
    "preferred_skills": [],
    "required_experience": [],
    "education_requirements": [],
    "keywords": [],
    "requirements": [
        {
            "requirement": REQUIREMENT,
            "category": "skill",
            "importance": "required",
            "explicitly_required": True,
        }
    ],
}

RESUME = {
    "contact": {"name": "Test Candidate"},
    "summary": "Friendly cashier",
    "skills": ["Cash Handling"],
    "experience": [
        {
            "company": "X",
            "role": "Cashier",
            "responsibilities": ["Served customers at the till"],
        }
    ],
    "education": [],
    "projects": [],
    "certifications": [],
}


def status_after(answer, response, evidence):
    req = build_canonical_requirements(JOB)[0]
    assert req["key"] == "time_management", req["key"]

    update = RequirementUpdate(
        requirement_id=req["requirement_id"],
        requirement=req["requirement"],
        category="skill",
        original_status="MISSING",
        answer=answer,
        candidate_response=response,
        evidence=evidence,
    )
    result = apply_requirement_updates_and_rematch(
        resume_profile=RESUME,
        job_profile=JOB,
        requirement_updates=[update],
    )

    def status_of(side):
        for bucket in ("matched", "partial", "missing", "unknown"):
            for item in result[side].get(bucket, []):
                if item.get("requirement_id") == req["requirement_id"]:
                    return item.get("status")
        return None

    return status_of("before"), status_of("after")


def run():
    print("=" * 60)
    print("TIME MANAGEMENT CANDIDATE-BRANCH TEST")
    print("=" * 60)

    cases = [
        ("yes, one signal (deadlines)", "yes",
         "I consistently met weekly deadlines.", [], "MATCHED"),
        ("yes, signal only in evidence lines", "yes",
         "Yes, I have this skill.", ["Planned and kept the weekly staff schedule"],
         "MATCHED"),
        ("yes, no concrete signal", "yes",
         "I am good with my time.", [], "MISSING"),
        ("no answer", "no",
         "I met deadlines.", [], "MISSING"),
    ]

    failures = []
    for label, answer, response, evidence, expected in cases:
        before, after = status_after(answer, response, evidence)
        print(f" - {label}: before {before}, after {after}")
        if before != "MISSING":
            failures.append(f"{label}: original status was {before}, expected MISSING")
        if after != expected:
            failures.append(f"{label}: expected {expected}, got {after}")

    if failures:
        print("FAILURES:")
        for f in failures:
            print(" -", f)
        sys.exit(1)
    print("ALL TIME MANAGEMENT CANDIDATE TESTS PASSED")


if __name__ == "__main__":
    run()
