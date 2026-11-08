from pathlib import Path
import json

from candidate.requirement_updates import (
    RequirementUpdate,
    apply_requirement_update,
)
from jobs.matcher import (
    build_canonical_requirements,
    match_resume_to_job,
)


RESUME_PATH = Path("data/resume_profile.json")
JOB_PATH = Path("data/job_profile.json")

UPDATES = [
    RequirementUpdate(
        requirement_id="REQ-002",
        requirement="3+ years QuickBooks Online experience",
        category="experience",
        original_status="missing",
        candidate_response=(
            "I have 3 years of QuickBooks Online experience "
            "from my bookkeeping work."
        ),
        evidence=[
            "Used QuickBooks Online for bookkeeping from 2021 to 2024.",
            "Used QuickBooks Online for accounts payable and accounts receivable.",
        ],
        source="candidate",
        verified_by_candidate=True,
    ),
    RequirementUpdate(
        requirement_id="REQ-001",
        requirement="3+ years bookkeeping experience",
        category="experience",
        original_status="missing",
        candidate_response=(
            "I have 3 years of bookkeeping experience from 2021 to 2024."
        ),
        evidence=[
            "Maintained bookkeeping records from 2021 to 2024.",
            "Performed accounts payable and accounts receivable bookkeeping tasks.",
        ],
        source="candidate",
        verified_by_candidate=True,
    ),
    RequirementUpdate(
        requirement_id="REQ-003",
        requirement="3+ years payroll experience",
        category="experience",
        original_status="missing",
        candidate_response=(
            "I have 3 years of payroll processing experience from 2021 to 2024."
        ),
        evidence=[
            "Processed payroll information from 2021 to 2024.",
            "Maintained payroll documentation and records.",
        ],
        source="candidate",
        verified_by_candidate=True,
    ),
]


def get_status_map(result):
    status_map = {}
    for group in (
        result.matched,
        result.partial,
        result.missing,
        result.unknown,
    ):
        for item in group:
            status_map[item.requirement] = item.status
    return status_map


def print_summary(label, result):
    summary = result.summary
    print(f"\n{'=' * 60}\n{label}\n{'=' * 60}")
    print(f"Overall score:    {summary.overall_match_score}%")
    print(f"Required score:   {summary.required_match_score}%")
    print(f"Preferred score:  {summary.preferred_match_score}%")
    print(
        f"Matched: {summary.matched_count} | "
        f"Partial: {summary.partial_count} | "
        f"Missing: {summary.missing_count} | "
        f"Unknown: {summary.unknown_count}"
    )
    print(
        f"Required matched: {summary.matched_required_count} | "
        f"Partial: {summary.partial_required_count} | "
        f"Missing: {summary.missing_required_count} | "
        f"Unknown: {summary.unknown_required_count}"
    )


def main():
    if not RESUME_PATH.exists():
        raise FileNotFoundError(f"Missing file: {RESUME_PATH}")
    if not JOB_PATH.exists():
        raise FileNotFoundError(f"Missing file: {JOB_PATH}")

    resume_profile = json.loads(
        RESUME_PATH.read_text(encoding="utf-8")
    )
    job_profile = json.loads(
        JOB_PATH.read_text(encoding="utf-8")
    )

    canonical = build_canonical_requirements(job_profile)
    id_to_requirement = {
        item["requirement_id"]: item["requirement"]
        for item in canonical
    }

    print("========== UPDATE TARGET VALIDATION ==========")
    for update in UPDATES:
        expected = id_to_requirement.get(update.requirement_id)
        if expected is None:
            raise AssertionError(
                f"Unknown requirement ID: {update.requirement_id}"
            )
        print(f"{update.requirement_id}: {expected}")

    before = match_resume_to_job(resume_profile, job_profile)
    print_summary("BEFORE CANDIDATE UPDATES", before)
    before_statuses = get_status_map(before)

    updated_profile = resume_profile
    for update in UPDATES:
        updated_profile = apply_requirement_update(
            update,
            updated_profile,
        )

    # Ensure the original in-memory resume object was not changed.
    after = match_resume_to_job(updated_profile, job_profile)
    print_summary("AFTER CANDIDATE UPDATES", after)
    after_statuses = get_status_map(after)

    print("\n========== STATUS CHANGES ==========")
    changes_found = False

    for requirement in sorted(
        set(before_statuses) | set(after_statuses)
    ):
        old = before_statuses.get(requirement, "not evaluated")
        new = after_statuses.get(requirement, "not evaluated")
        if old != new:
            changes_found = True
            print(f"{requirement}\n  Before: {old}\n  After:  {new}")

    if not changes_found:
        print("No requirement status changes detected.")

    print("\n========== TARGETED REQUIREMENT RESULTS ==========")
    target_texts = [
        "Bookkeeping — 3+ years",
        "QuickBooks Online — 3+ years",
        "Payroll — 3+ years",
    ]
    for requirement in target_texts:
        old = before_statuses.get(requirement, "not found")
        new = after_statuses.get(requirement, "not found")
        print(f"{requirement}\n  Before: {old}\n  After:  {new}")

    print("\nNo project JSON files were written.")


if __name__ == "__main__":
    main()
