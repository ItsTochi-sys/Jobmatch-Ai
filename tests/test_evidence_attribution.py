import json

from candidate.evidence import (
    build_requirement_attribution,
    get_requirement_attribution,
)
from candidate.requirement_updates import RequirementUpdate
from candidate.workflow import (
    apply_requirement_updates_and_rematch,
)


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

    attributions = build_requirement_attribution(
        result["after"],
        result["updated_profile"],
    )

    quickbooks = get_requirement_attribution(
        attributions,
        "REQ-002",
    )

    bookkeeping = get_requirement_attribution(
        attributions,
        "REQ-001",
    )

    assert quickbooks is not None
    assert bookkeeping is not None

    assert quickbooks["status"] == "MATCHED"
    assert quickbooks["candidate_evidence_count"] > 0

    assert bookkeeping["status"] == "MISSING"
    assert bookkeeping["candidate_evidence_count"] == 0

    print("=" * 70)
    print("EVIDENCE ATTRIBUTION TEST")
    print("=" * 70)

    print()
    print("REQ-002 — QuickBooks Online")
    print("-" * 70)
    print(f"Status: {quickbooks['status']}")
    print(
        f"Resume evidence: "
        f"{quickbooks['resume_evidence']}"
    )
    print(
        f"Candidate evidence count: "
        f"{quickbooks['candidate_evidence_count']}"
    )

    print()
    print("Candidate evidence:")

    for item in quickbooks["candidate_evidence"]:
        print(
            f"  {item.get('type')} | "
            f"{item.get('field', '')}"
        )

    print()
    print("REQ-001 — Bookkeeping")
    print("-" * 70)
    print(f"Status: {bookkeeping['status']}")
    print(
        f"Candidate evidence count: "
        f"{bookkeeping['candidate_evidence_count']}"
    )

    print()
    print("Total attribution records:")
    print(len(attributions))

    print()
    print("=" * 70)
    print("ALL EVIDENCE ATTRIBUTION TESTS PASSED")
    print("=" * 70)


if __name__ == "__main__":
    main()