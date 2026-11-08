import json
from pathlib import Path

from cover_letter.generator import (
    GeneratedCoverLetter,
    validate_generated_cover_letter,
)


ROOT = Path(__file__).resolve().parents[1]


def load_json(filename: str):
    path = ROOT / "data" / filename

    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def build_test_candidate_profile():
    return {
        "candidate_provided_evidence": [
            {
                "requirement_id": "REQ-001",
                "requirement": "Bookkeeping — 3+ years",
                "category": "experience",
                "original_status": "MISSING",
                "candidate_response": "Yes",
                "evidence": {
                    "experience_duration": "3 years",
                    "where": "TRR",
                    "details": (
                        "Used bookkeeping practices for financial "
                        "record management."
                    ),
                },
                "source": "candidate",
                "verified_by_candidate": True,
            },
            {
                "requirement_id": "REQ-002",
                "requirement": "QuickBooks Online — 3+ years",
                "category": "software",
                "original_status": "MISSING",
                "candidate_response": "Yes",
                "evidence": {
                    "experience_duration": "3 years",
                    "where": "TRR",
                    "details": (
                        "Used QuickBooks Online for bookkeeping and "
                        "financial record management."
                    ),
                },
                "source": "candidate",
                "verified_by_candidate": True,
            },
            {
                "requirement_id": "REQ-003",
                "requirement": "Payroll — 3+ years",
                "category": "experience",
                "original_status": "MISSING",
                "candidate_response": "Yes",
                "evidence": {
                    "experience_duration": "4 years",
                    "where": "TRR",
                    "details": (
                        "Handled payroll processing and related "
                        "payroll administration responsibilities."
                    ),
                },
                "source": "candidate",
                "verified_by_candidate": True,
            },
        ]
    }


def build_valid_cover_letter():
    return GeneratedCoverLetter(
        recipient_name="",
        company="Garage Living Vancouver",
        job_title="Bookkeeper and Payroll Administrator (Part Time)",
        salutation="Dear Hiring Manager",
        paragraphs=[
            (
                "I am writing to express my interest in the Bookkeeper "
                "and Payroll Administrator (Part Time) position at "
                "Garage Living Vancouver."
            ),
            (
                "I have three years of bookkeeping experience in "
                "financial record management and three years of "
                "QuickBooks Online experience supporting bookkeeping "
                "and financial record management."
            ),
            (
                "I also have four years of payroll processing experience "
                "and related payroll administration responsibilities. "
                "My background includes processing high volumes of "
                "financial transactions with speed, accuracy, and strict "
                "attention to detail."
            ),
            (
                "My experience also includes conducting daily cash "
                "reconciliations and maintaining data integrity. "
                "These responsibilities have strengthened my ability "
                "to maintain accurate financial information."
            ),
            (
                "I would welcome the opportunity to discuss how my "
                "verified bookkeeping, QuickBooks Online, payroll, and "
                "financial record management experience could support "
                "Garage Living Vancouver."
            ),
        ],
        closing="Sincerely",
        candidate_name="JASWANTH GOGINENI",
    )


def validate_cover_letter_for_test(
    cover_letter,
    resume_profile,
    job_profile,
    candidate_profile,
    match_result,
):
    return validate_generated_cover_letter(
        generated=cover_letter,
        resume_profile=resume_profile,
        job_profile=job_profile,
        candidate_profile=candidate_profile,
        match_result=match_result,
    )


def assert_valid_cover_letter(
    cover_letter,
    resume_profile,
    job_profile,
    candidate_profile,
    match_result,
):
    errors = validate_cover_letter_for_test(
        cover_letter=cover_letter,
        resume_profile=resume_profile,
        job_profile=job_profile,
        candidate_profile=candidate_profile,
        match_result=match_result,
    )

    if errors:
        raise AssertionError(
            "Valid cover letter was rejected:\n"
            + "\n".join(
                f"- {error}"
                for error in errors
            )
        )


def assert_invalid_claim_is_rejected(
    claim,
    resume_profile,
    job_profile,
    candidate_profile,
    match_result,
):
    cover_letter = build_valid_cover_letter()

    cover_letter.paragraphs = [
        claim
    ]

    errors = validate_cover_letter_for_test(
        cover_letter=cover_letter,
        resume_profile=resume_profile,
        job_profile=job_profile,
        candidate_profile=candidate_profile,
        match_result=match_result,
    )

    if not errors:
        raise AssertionError(
            f"Unsupported claim was NOT rejected:\n{claim}"
        )


def main():
    print("=" * 70)
    print("COVER LETTER CLAIM VALIDATION REGRESSION TEST")
    print("=" * 70)
    print()

    resume_profile = load_json(
        "resume_profile.json"
    )

    job_profile = load_json(
        "job_profile.json"
    )

    match_result = load_json(
        "rematch_result.json"
    )

    candidate_profile = (
        build_test_candidate_profile()
    )

    print(
        "Testing valid cover letter..."
    )

    valid_cover_letter = (
        build_valid_cover_letter()
    )

    assert_valid_cover_letter(
        cover_letter=valid_cover_letter,
        resume_profile=resume_profile,
        job_profile=job_profile,
        candidate_profile=candidate_profile,
        match_result=match_result,
    )

    print(
        "PASS: valid cover letter accepted."
    )

    print()

    unsupported_claims = [
        "I managed a team of 10 employees.",
        (
            "I am excited about the opportunity because "
            "I managed a team of 10 employees."
        ),
        (
            "I am writing to express my interest because "
            "I have five years of payroll experience."
        ),
        (
            "I look forward to contributing as a "
            "certified project manager."
        ),
        "I prepared GST and PST filings.",
        "I have extensive Dayforce experience.",
        "I prepared daily bank reconciliations.",
        "I managed month-end financial reporting.",
        "I have five years of payroll experience.",
        "I managed accounts payable and accounts receivable.",
        "I prepared balance sheets and profit and loss statements.",
        "I managed financial forecasting and budgeting.",
        "I supervised accounting operations.",
    ]

    print(
        f"Testing {len(unsupported_claims)} unsupported claims..."
    )

    print()

    for index, claim in enumerate(
        unsupported_claims,
        start=1,
    ):

        print(
            f"[{index}/{len(unsupported_claims)}] Testing: {claim}"
        )

        assert_invalid_claim_is_rejected(
            claim=claim,
            resume_profile=resume_profile,
            job_profile=job_profile,
            candidate_profile=candidate_profile,
            match_result=match_result,
        )

        print(
            "PASS: unsupported claim rejected."
        )

        print()

    print("=" * 70)
    print(
        "ALL COVER LETTER CLAIM VALIDATION TESTS PASSED"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()