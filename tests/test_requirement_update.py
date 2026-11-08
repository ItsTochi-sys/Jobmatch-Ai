from candidate.requirement_updates import (
    RequirementUpdate,
    apply_requirement_update,
)


def main():
    original_profile = {
        "contact": {
            "name": "Test Candidate",
        },
        "skills": [
            "Microsoft Office",
        ],
        "experience": [],
        "education": [],
        "projects": [],
        "certifications": [],
    }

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

    updated_profile = apply_requirement_update(
        update,
        original_profile,
    )

    requirement_records = [
        item
        for item in updated_profile["candidate_provided_evidence"]
        if item.get("type") == "job_requirement_response"
    ]

    assert len(requirement_records) == 1

    requirement_record = requirement_records[0]

    print("=" * 70)
    print("REQUIREMENT UPDATE TEST")
    print("=" * 70)

    print()
    print("Original profile:")
    print(original_profile)

    print()
    print("Updated profile:")
    print(updated_profile)

    print()
    print("Original profile contains candidate evidence:")
    print("candidate_provided_evidence" in original_profile)

    print()
    print("Updated profile contains candidate evidence:")
    print("candidate_provided_evidence" in updated_profile)

    print()
    print("Requirement ID:")
    print(requirement_record["requirement_id"])

    print()
    print("Original status:")
    print(requirement_record["original_status"])

    print()
    print("Candidate response:")
    print(requirement_record["candidate_response"])

    print()
    print("Evidence count:")
    print(len(requirement_record["evidence"]))

    print()
    print("Verification:")
    print(requirement_record["verified_by_candidate"])

    assert "candidate_provided_evidence" not in original_profile
    assert "candidate_provided_evidence" in updated_profile
    assert requirement_record["requirement_id"] == "REQ-002"
    assert requirement_record["original_status"] == "MISSING"
    assert requirement_record["verified_by_candidate"] is True
    assert len(requirement_record["evidence"]) == 3

    print()
    print("=" * 70)
    print("ALL REQUIREMENT UPDATE TESTS PASSED")
    print("=" * 70)


if __name__ == "__main__":
    main()