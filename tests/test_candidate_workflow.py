import json

from candidate.requirement_updates import RequirementUpdate
from candidate.workflow import apply_requirement_updates_and_rematch


RESUME_PATH = r".\data\resume_profile.json"
JOB_PATH = r".\data\job_profile.json"


def load_json(path):
    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def main():
    resume_profile = load_json(RESUME_PATH)
    job_profile = load_json(JOB_PATH)

    update = RequirementUpdate(
        requirement_id="REQ-002",
        requirement="QuickBooks Online — 3+ years",
        category="software",
        original_status="MISSING",
        candidate_response=(
            "I used QuickBooks Online for 4 years "
            "while working as a bookkeeping assistant."
        ),
        evidence=[
            "Used QuickBooks Online for approximately 4 years.",
            "Created invoices and recorded payments.",
            "Maintained bookkeeping records.",
        ],
        verified_by_candidate=True,
    )

    result = apply_requirement_updates_and_rematch(
        resume_profile=resume_profile,
        job_profile=job_profile,
        requirement_updates=[update],
    )

    score_change = result["score_change"]
    requirement_changes = result["requirement_changes"]

    print("=" * 70)
    print("CANDIDATE WORKFLOW TEST")
    print("=" * 70)

    print()
    print("Overall score:")
    print(
        f"Before: {score_change['overall_before']:.2f}%"
    )
    print(
        f"After:  {score_change['overall_after']:.2f}%"
    )
    print(
        f"Change: {score_change['overall_change']:+.2f}%"
    )

    print()
    print("Required score:")
    print(
        f"Before: {score_change['required_before']:.2f}%"
    )
    print(
        f"After:  {score_change['required_after']:.2f}%"
    )
    print(
        f"Change: {score_change['required_change']:+.2f}%"
    )

    print()
    print("Requirement status changes:")

    for change in requirement_changes:
        print(
            f"{change['requirement_id']} | "
            f"{change['requirement']}"
        )
        print(
            f"  Before: {change['before_status']}"
        )
        print(
            f"  After:  {change['after_status']}"
        )

    print()
    print("Candidate evidence records:")

    evidence_records = [
        item
        for item in result["updated_profile"].get(
            "candidate_provided_evidence",
            [],
        )
        if item.get("type") == "job_requirement_response"
    ]

    for item in evidence_records:
        print(
            f"  {item['requirement_id']} | "
            f"{item['verified_by_candidate']}"
        )

    print()
    print("Original profile preserved:")
    print(
        "candidate_provided_evidence"
        not in resume_profile
    )

    assert "candidate_provided_evidence" not in resume_profile

    assert score_change["overall_after"] > (
        score_change["overall_before"]
    )

    assert any(
        change["requirement_id"] == "REQ-002"
        and change["before_status"] == "MISSING"
        and change["after_status"] == "MATCHED"
        for change in requirement_changes
    )

    assert any(
        item["requirement_id"] == "REQ-002"
        for item in evidence_records
    )

    print()
    print("=" * 70)
    print("ALL CANDIDATE WORKFLOW TESTS PASSED")
    print("=" * 70)


if __name__ == "__main__":
    main()