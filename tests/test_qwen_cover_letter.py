import json
from pathlib import Path

from cover_letter.generator import (
    GeneratedCoverLetter,
    generate_cover_letter,
    validate_generated_cover_letter,
)


ROOT = Path(__file__).resolve().parents[1]


def load_json(filename: str):
    path = ROOT / "data" / filename

    with path.open(
        "r",
        encoding="utf-8",
    ) as file:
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


def assert_generated_cover_letter_structure(
    cover_letter: GeneratedCoverLetter,
):
    if not isinstance(
        cover_letter,
        GeneratedCoverLetter,
    ):
        raise AssertionError(
            "generate_cover_letter() did not return "
            "GeneratedCoverLetter."
        )

    if not cover_letter.company.strip():
        raise AssertionError(
            "Generated cover letter has no company."
        )

    if not cover_letter.job_title.strip():
        raise AssertionError(
            "Generated cover letter has no job title."
        )

    if not cover_letter.salutation.strip():
        raise AssertionError(
            "Generated cover letter has no salutation."
        )

    if not cover_letter.paragraphs:
        raise AssertionError(
            "Generated cover letter contains no paragraphs."
        )

    if len(cover_letter.paragraphs) < 3:
        raise AssertionError(
            "Generated cover letter contains fewer "
            "than three paragraphs."
        )

    if len(cover_letter.paragraphs) > 5:
        raise AssertionError(
            "Generated cover letter contains more "
            "than five paragraphs."
        )

    if not cover_letter.closing.strip():
        raise AssertionError(
            "Generated cover letter has no closing."
        )

    if not cover_letter.candidate_name.strip():
        raise AssertionError(
            "Generated cover letter has no candidate name."
        )


def main():
    print("=" * 70)
    print(
        "QWEN → COVER LETTER → CLAIM VALIDATION "
        "INTEGRATION TEST"
    )
    print("=" * 70)
    print()

    print("Loading resume profile...")
    resume_profile = load_json(
        "resume_profile.json"
    )

    print("Loading job profile...")
    job_profile = load_json(
        "job_profile.json"
    )

    print("Loading rematch result...")
    match_result = load_json(
        "rematch_result.json"
    )

    print("Building verified candidate evidence...")
    candidate_profile = (
        build_test_candidate_profile()
    )

    print()
    print("=" * 70)
    print("CALLING QWEN3:8B")
    print("=" * 70)
    print()

    try:
        generated = generate_cover_letter(
            resume_profile=resume_profile,
            job_profile=job_profile,
            candidate_profile=candidate_profile,
            match_result=match_result,
        )

    except Exception as exc:
        print()
        print("=" * 70)
        print("QWEN COVER LETTER GENERATION FAILED")
        print("=" * 70)
        print()
        print(type(exc).__name__)
        print(str(exc))
        print()

        raise

    print()
    print("=" * 70)
    print("QWEN GENERATION COMPLETED")
    print("=" * 70)
    print()

    assert_generated_cover_letter_structure(
        generated
    )

    print(
        "PASS: generated cover letter has a valid structure."
    )

    print()

    print("=" * 70)
    print("GENERATED COVER LETTER")
    print("=" * 70)
    print()

    print(
        f"Recipient: {generated.recipient_name}"
    )

    print(
        f"Company:   {generated.company}"
    )

    print(
        f"Job title: {generated.job_title}"
    )

    print(
        f"Salutation: {generated.salutation}"
    )

    print()

    for index, paragraph in enumerate(
        generated.paragraphs,
        start=1,
    ):
        print(
            f"Paragraph {index}:"
        )
        print(
            paragraph
        )
        print()

    print(
        f"Closing: {generated.closing}"
    )

    print(
        f"Candidate: {generated.candidate_name}"
    )

    print()

    print("=" * 70)
    print("RUNNING EXPLICIT CLAIM VALIDATION")
    print("=" * 70)
    print()

    validation_errors = (
        validate_generated_cover_letter(
            generated=generated,
            resume_profile=resume_profile,
            job_profile=job_profile,
            candidate_profile=candidate_profile,
            match_result=match_result,
        )
    )

    if validation_errors:
        print(
            "CLAIM VALIDATION FAILED"
        )
        print()

        for error in validation_errors:
            print(
                f"- {error}"
            )

        raise AssertionError(
            "Generated cover letter failed "
            "explicit claim validation."
        )

    print(
        "PASS: generated cover letter passed "
        "deterministic claim validation."
    )

    print()

    print("=" * 70)
    print(
        "ALL QWEN → COVER LETTER → CLAIM VALIDATION "
        "TESTS PASSED"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()