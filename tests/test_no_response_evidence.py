from copy import deepcopy

from candidate.requirement_updates import (
    RequirementUpdate,
    apply_requirement_update,
)
from jobs.matcher import (
    _candidate_evidence,
    _candidate_evidence_for_requirement,
    _flatten_candidate_text,
)


REQUIREMENT_ID = "REQ-001"
REQUIREMENT_TEXT = (
    "3+ years experience as a Desktop Support analyst "
    "troubleshooting and resolving hardware/software issues."
)


def main():
    original_profile = {
        "contact": {"name": "Regression Test Candidate"},
        "skills": [],
        "experience": [],
        "education": [],
        "projects": [],
        "certifications": [],
        "candidate_provided_evidence": [
            {
                "type": "addition",
                "field": f"job_requirement:{REQUIREMENT_ID}",
                "value": "I have 3 years of Desktop Support experience.",
                "source": "candidate",
            },
            {
                "type": "addition",
                "field": f"job_requirement_evidence:{REQUIREMENT_ID}",
                "value": "Resolved hardware and software issues.",
                "source": "candidate",
            },
            {
                "type": "job_requirement_response",
                "requirement_id": REQUIREMENT_ID,
                "requirement": REQUIREMENT_TEXT,
                "answer": "yes",
                "candidate_response": "I have 3 years of Desktop Support experience.",
                "evidence": ["Resolved hardware and software issues."],
                "source": "candidate",
                "verified_by_candidate": True,
            },
        ],
    }
    original_snapshot = deepcopy(original_profile)

    no_update = RequirementUpdate(
        requirement_id=REQUIREMENT_ID,
        requirement=REQUIREMENT_TEXT,
        category="experience",
        original_status="MISSING",
        answer="no",
        candidate_response="",
        evidence=[],
        source="candidate",
        verified_by_candidate=True,
    )

    updated_profile = apply_requirement_update(
        no_update,
        original_profile,
    )

    # The original resume profile must remain unchanged.
    assert original_profile == original_snapshot, (
        "FAIL: The original resume profile was modified."
    )

    # A No response must remove the previous candidate claims
    # associated with this requirement.
    requirement_evidence = _candidate_evidence_for_requirement(
        updated_profile,
        REQUIREMENT_ID,
    )
    assert requirement_evidence == [], (
        "FAIL: Previous candidate evidence remains for this requirement: "
        f"{requirement_evidence}"
    )

    # Audit records must never be treated as matching evidence.
    matching_evidence = _candidate_evidence(updated_profile)
    assert all(
        item.get("type") != "job_requirement_response"
        for item in matching_evidence
    ), "FAIL: A response audit record entered matcher evidence."

    # The requirement's own wording must not leak into candidate text
    # through the No-response audit record.
    candidate_text = _flatten_candidate_text(
        updated_profile,
        REQUIREMENT_ID,
    )
    assert REQUIREMENT_TEXT.lower() not in candidate_text.lower(), (
        "FAIL: The requirement description leaked into candidate text: "
        f"{candidate_text!r}"
    )
    assert "3 years of Desktop Support experience" not in candidate_text, (
        "FAIL: Previous candidate claims remain in candidate text: "
        f"{candidate_text!r}"
    )

    # The No response should still be retained for audit purposes.
    audit_records = [
        item
        for item in updated_profile.get("candidate_provided_evidence", [])
        if isinstance(item, dict)
        and item.get("type") == "job_requirement_response"
        and item.get("requirement_id") == REQUIREMENT_ID
    ]
    assert len(audit_records) == 1, (
        f"FAIL: Expected one No-response audit record; found {len(audit_records)}."
    )
    assert audit_records[0].get("answer") == "no", (
        "FAIL: The audit record does not preserve the No response."
    )
    assert audit_records[0].get("candidate_response") == "", (
        "FAIL: The No response unexpectedly contains a candidate claim."
    )
    assert audit_records[0].get("evidence") == [], (
        "FAIL: The No response unexpectedly contains evidence."
    )

    print("PASS: Original resume profile remains unchanged.")
    print("PASS: Previous evidence for REQ-001 was removed.")
    print("PASS: Response audit records are excluded from matcher evidence.")
    print("PASS: The requirement description does not leak into candidate text.")
    print("PASS: The No response remains available for auditing.")
    print("\nALL NO-RESPONSE EVIDENCE REGRESSION TESTS PASSED.")


if __name__ == "__main__":
    main()
