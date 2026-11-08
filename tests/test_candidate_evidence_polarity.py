from resume.generator import _build_candidate_facts as build_resume_facts
from cover_letter.generator import (
    _build_candidate_facts as build_cover_letter_facts,
    _build_source_fact_strings,
)


def main():
    candidate_profile = {
        "candidate_provided_evidence": [
            {
                "requirement_id": "REQ-NO",
                "requirement": "Payroll",
                "candidate_response": "No",
                "evidence": [
                    "Details: Never used PayrollSystemX."
                ],
                "verified_by_candidate": True,
            },
            {
                "requirement_id": "REQ-UNKNOWN",
                "requirement": "Accounting",
                "candidate_response": "Unsure",
                "evidence": [
                    "Details: Prepared annual tax filings."
                ],
                "verified_by_candidate": True,
            },
            {
                "requirement_id": "REQ-YES",
                "requirement": "QuickBooks Online",
                "candidate_response": " Yes ",
                "evidence": [
                    "Details: Used QuickBooks Online for bookkeeping."
                ],
                "verified_by_candidate": True,
            },
            {
                "requirement_id": "REQ-NATURAL",
                "requirement": "QuickBooks Online experience",
                "candidate_response": (
                    "I used QuickBooks Online for 4 years while working "
                    "as a bookkeeping assistant."
                ),
                "evidence": [
                    "Details: Created invoices and recorded payments."
                ],
                "verified_by_candidate": True,
            },
        ]
    }

    resume_facts = build_resume_facts({}, candidate_profile)
    resume_evidence = resume_facts["candidate_verified_evidence"]

    assert len(resume_evidence) == 2, (
        "Resume facts must exclude negative and unrecognized responses."
    )
    assert {
        item["requirement_id"] for item in resume_evidence
    } == {"REQ-YES", "REQ-NATURAL"}

    cover_facts = build_cover_letter_facts({}, candidate_profile)
    cover_evidence = cover_facts["candidate_verified_evidence"]

    assert len(cover_evidence) == 2, (
        "Cover-letter candidate facts must exclude negative and "
        "unrecognized responses."
    )
    assert {
        item["requirement_id"] for item in cover_evidence
    } == {"REQ-YES", "REQ-NATURAL"}

    source_facts = _build_source_fact_strings(
        {},
        candidate_profile,
        None,
    )
    source_text = " ".join(source_facts).casefold()

    assert "payrollsystemx" not in source_text, (
        "Negative-response evidence leaked into cover-letter source facts."
    )
    assert "annual tax filings" not in source_text, (
        "Unrecognized-response evidence leaked into cover-letter source facts."
    )
    assert "quickbooks online" in source_text, (
        "Explicit affirmative evidence should remain available."
    )

    print("PASS: negative and unrecognized evidence excluded.")
    assert "4 years" in source_text, (
        "Natural-language affirmative evidence was not retained."
    )

    print("PASS: explicit and natural-language affirmative evidence retained.")
    print("CANDIDATE EVIDENCE POLARITY TEST PASSED.")


if __name__ == "__main__":
    main()
