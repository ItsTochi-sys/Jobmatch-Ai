from resume.generator import GeneratedResume, validate_generated_resume


def main():
    print("=" * 70)
    print("SAFE RESUME CLAIM VALIDATION TEST")
    print("=" * 70)

    resume_profile = {
        "name": "JASWANTH GOGINENI",
        "email": "gjbabu2@gmail.com",
        "phone": "(672) 699 - 3006",
        "location": "Burnaby, BC",
        "skills": [
            "Microsoft Office 365",
            "Google Workspace",
            "High-Volume Cash Handling",
            "Ledger Accuracy",
            "Accountancy Foundations",
        ],
        "experience": [
            {
                "job_title": (
                    "Games Host / Archery Host / "
                    "Archery Safety Officer / "
                    "Experience Facilitator / Cashier"
                ),
                "company": "Cineplex Entertainment",
                "location": "Burnaby, BC",
                "dates": "2023–Present",
                "responsibilities": [
                    "Guest service",
                    "Cash handling",
                    "Safety procedures",
                ],
                "achievements": [
                    (
                        "2nd highest sales performance in Canada "
                        "during a nationwide Cineplex sales competition."
                    )
                ],
                "tools": [],
            }
        ],
        "education": [
            {
                "degree": "Bachelor's in Accountancy",
                "institution": "University of Madras",
                "location": "Tamil Nadu, India",
                "dates": "2016–2019",
                "details": [],
            }
        ],
        "certifications": [],
        "projects": [],
    }

    candidate_profile = {
        "candidate_provided_evidence": [
            {
                "type": "job_requirement_response",
                "requirement_id": "REQ-001",
                "requirement": "Payroll — 2+ years",
                "candidate_response": "Yes",
                "evidence": [
                    "Experience duration: 4 years",
                    "Where: TRR",
                    (
                        "Details: Handled payroll processing "
                        "and related payroll administration responsibilities."
                    ),
                ],
                "source": "candidate",
                "verified_by_candidate": True,
            },
            {
                "type": "job_requirement_response",
                "requirement_id": "REQ-002",
                "requirement": "QuickBooks Online — 2+ years",
                "candidate_response": "Yes",
                "evidence": [
                    "Experience duration: 3 years",
                    "Where: TRR",
                    (
                        "Details: Used QuickBooks Online "
                        "for bookkeeping and financial record management."
                    ),
                ],
                "source": "candidate",
                "verified_by_candidate": True,
            },
        ]
    }

    safe_resume = {
        "contact": {
            "name": "JASWANTH GOGINENI",
            "email": "gjbabu2@gmail.com",
            "phone": "(672) 699 - 3006",
            "location": "Burnaby, BC",
            "linkedin": "",
            "portfolio": "",
        },
        "professional_summary": (
            "Accountancy professional with experience in payroll "
            "processing, QuickBooks Online, guest service, and cash "
            "handling. Background includes financial record management "
            "and safety procedures."
        ),
        "skills": [
            "Payroll Administration",
            "QuickBooks Online",
            "Financial Recordkeeping",
            "Microsoft Office Suite",
            "Google Workspace",
            "High-Volume Cash Handling",
            "Ledger Accuracy",
        ],
        "experience": [
            {
                "job_title": (
                    "Games Host / Archery Host / "
                    "Archery Safety Officer / "
                    "Experience Facilitator / Cashier"
                ),
                "company": "Cineplex Entertainment",
                "location": "Burnaby, BC",
                "dates": "2023–Present",
                "responsibilities": [
                    "Provided guest service",
                    "Handled cash",
                    "Followed safety procedures",
                ],
                "achievements": [
                    (
                        "Achieved 2nd highest sales performance "
                        "in Canada during a nationwide Cineplex "
                        "sales competition."
                    )
                ],
                "tools": [],
            }
        ],
        "education": [
            {
                "degree": "Bachelor's in Accountancy",
                "institution": "University of Madras",
                "location": "Tamil Nadu, India",
                "dates": "2016–2019",
                "details": [],
            }
        ],
        "certifications": [],
        "projects": [],
    }

    generated_resume = GeneratedResume.model_validate(
        safe_resume
    )

    errors = validate_generated_resume(
        generated=generated_resume,
        resume_profile=resume_profile,
        candidate_profile=candidate_profile,
    )

    print()
    print("Validator errors:")
    print("-" * 70)

    for error in errors:
        print(f"- {error}")

    print()
    print(f"Total validation errors: {len(errors)}")

    if errors:
        print()
        print(
            "FAIL: Validator rejected a resume containing "
            "reasonable paraphrases of verified information."
        )

        raise SystemExit(1)

    print()
    print(
        "PASS: Validator accepted the safe paraphrased resume."
    )

    print()
    print("=" * 70)
    print("SAFE CLAIM VALIDATION TEST PASSED")
    print("=" * 70)


if __name__ == "__main__":
    main()