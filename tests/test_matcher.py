import json
from pathlib import Path

from jobs.matcher import match_resume_to_job


BASE_DIR = Path(__file__).resolve().parent.parent
RESUME_PROFILE_PATH = BASE_DIR / "data" / "resume_profile.json"

BUSINESS_SYSTEMS_JOB = {
    "job_title": "Business Systems Administrator",
    "company": "Focus On The Family Canada",
    "location": "19946 80th Avenue, Langley, BC",
    "employment_type": "Full-time",
    "summary": (
        "Supports core business systems and connects ministry teams, "
        "business operations, technology platforms, and external vendors."
    ),
    "required_skills": [
        "Strong facilitation skills",
        "Business systems administration",
        "Data integrity",
        "Business process mapping",
        "End-user support",
        "System documentation",
    ],
    "preferred_skills": [
        "NetSuite administration",
        "SuiteScript",
        "SuiteFlow",
        "ERP configuration",
        "System integrations",
        "Data migration",
    ],
    "required_experience": [
        (
            "3 to 5 years administering or supporting an ERP system "
            "or comparable business-applications platform, including "
            "hands-on configuration"
        ),
        "Direct NetSuite administration experience",
        "Experience with scripting and workflow tools",
    ],
    "education_requirements": [
        (
            "Diploma or degree in Information Technology, Computer "
            "Information Systems, Business Technology Management, "
            "Business Administration, Computer Science, or a related field"
        )
    ],
    "certifications": [
        "Business analysis, ITIL, Power BI, NetSuite, SuiteFlow, or CRM training"
    ],
    "responsibilities": [
        (
            "Administer NetSuite users, roles, permissions, searches, "
            "reports, dashboards, and forms"
        ),
        "Develop, modify, and troubleshoot SuiteScript and SuiteFlow",
        "Document system maintenance and customizations",
        "Support change management and sandbox testing",
        "Provide end-user support, training, and documentation",
        "Map business processes and prepare functional specifications",
        "Support system integrations and validate data synchronization",
        "Maintain data integrity, deduplication, validation, and reconciliation",
        "Support data governance and reporting",
        "Improve user capability, adoption, and staff enablement",
    ],
    "benefits": [],
    "requirements": [
        {
            "requirement": (
                "You have a growing, personal relationship with Jesus Christ"
            ),
            "category": "other",
            "importance": "required",
            "explicitly_required": True,
        },
        {
            "requirement": (
                "Able to sign and adhere to our Christian Foundations "
                "and Standards"
            ),
            "category": "other",
            "importance": "required",
            "explicitly_required": True,
        },
    ],
    "keywords": [
        "NetSuite",
        "ERP",
        "SuiteScript",
        "SuiteFlow",
        "System integrations",
        "Data migration",
        "ITIL",
        "Power BI",
        "CRM",
    ],
}


def load_resume_profile():
    if not RESUME_PROFILE_PATH.exists():
        raise FileNotFoundError(
            f"Resume profile not found: {RESUME_PROFILE_PATH}"
        )

    with RESUME_PROFILE_PATH.open("r", encoding="utf-8") as file:
        return json.load(file)


def status_map(result):
    statuses = {}
    for group in (
        result.matched,
        result.partial,
        result.missing,
        result.unknown,
    ):
        for item in group:
            statuses[item.requirement] = item.status
    return statuses


def main():
    resume_profile = load_resume_profile()

    # Keep an in-memory copy so the test can check that matching does not
    # mutate the supplied resume profile.
    original_profile = json.dumps(
        resume_profile,
        sort_keys=True,
        ensure_ascii=False,
    )

    result = match_resume_to_job(
        resume_profile,
        BUSINESS_SYSTEMS_JOB,
    )

    after_profile = json.dumps(
        resume_profile,
        sort_keys=True,
        ensure_ascii=False,
    )

    statuses = status_map(result)
    summary = result.summary

    print("=" * 72)
    print("BUSINESS SYSTEMS ADMINISTRATOR — MATCHER REGRESSION TEST")
    print("=" * 72)
    print(f"Job: {BUSINESS_SYSTEMS_JOB['job_title']}")
    print(f"Company: {BUSINESS_SYSTEMS_JOB['company']}")
    print(f"Resume: {RESUME_PROFILE_PATH}")
    print()
    print(f"Overall score: {summary.overall_match_score}%")
    print(f"Required score: {summary.required_match_score}%")
    print(f"Preferred score: {summary.preferred_match_score}%")
    print(
        f"Matched: {summary.matched_count} | "
        f"Partial: {summary.partial_count} | "
        f"Missing: {summary.missing_count} | "
        f"Unknown: {summary.unknown_count}"
    )

    print()
    print("Requirement statuses:")
    for group_name, items in (
        ("MATCHED", result.matched),
        ("PARTIAL", result.partial),
        ("MISSING", result.missing),
        ("UNKNOWN", result.unknown),
    ):
        for item in items:
            print(
                f"[{group_name}] {item.requirement_id}: "
                f"{item.requirement}"
            )

    print()
    print("Running regression assertions...")

    # Basic result integrity.
    assert summary.matched_count == len(result.matched), (
        "Matched count does not match the matched result list."
    )
    assert summary.partial_count == len(result.partial), (
        "Partial count does not match the partial result list."
    )
    assert summary.missing_count == len(result.missing), (
        "Missing count does not match the missing result list."
    )
    assert summary.unknown_count == len(result.unknown), (
        "Unknown count does not match the unknown result list."
    )

    total = (
        summary.matched_count
        + summary.partial_count
        + summary.missing_count
        + summary.unknown_count
    )
    assert total > 0, "The matcher returned no evaluated requirements."

    # Evidence-based checks grounded in the current resume profile.
    assert statuses.get("Data integrity") == "MATCHED", (
        "Expected the resume's explicit Data Integrity skill to match."
    )
    assert statuses.get("Documentation") == "MATCHED", (
        "Expected the resume's documentation evidence to match."
    )

    # The resume does not currently claim direct NetSuite administration.
    assert statuses.get("Direct NetSuite administration experience") == "MISSING", (
        "NetSuite administration was marked as supported despite no direct "
        "NetSuite administration evidence in the current resume."
    )

    # The matcher should not mutate the source profile during a read-only match.
    assert original_profile == after_profile, (
        "Matching mutated the in-memory resume profile."
    )

    print("PASS: Result counts are internally consistent.")
    print("PASS: Data integrity is matched.")
    print("PASS: Documentation is matched.")
    print("PASS: Unsupported direct NetSuite experience remains missing.")
    print("PASS: The original resume profile was not mutated.")
    print()
    print("ALL BUSINESS SYSTEMS ADMINISTRATOR REGRESSION ASSERTIONS PASSED.")
    print("No project JSON files were written or overwritten.")


if __name__ == "__main__":
    main()
