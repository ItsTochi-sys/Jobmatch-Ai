from resume.generator import build_resume_generation_prompt
from ai.qwen import ask_qwen


def main():
    print("=" * 70)
    print("QWEN RAW RESUME GENERATION RESPONSE TEST")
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

    job_profile = {
        "job_title": "Payroll Administrator",
        "company": "Test Company",
        "location": "Coquitlam, BC",
        "required_skills": [
            "Payroll",
            "QuickBooks Online",
            "Accounts Payable",
        ],
        "preferred_skills": [],
        "required_experience": [
            "2+ years payroll experience",
            "2+ years QuickBooks Online experience",
            "2+ years accounts payable experience",
        ],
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

    prompt = build_resume_generation_prompt(
        resume_profile=resume_profile,
        job_profile=job_profile,
        candidate_profile=candidate_profile,
    )

    print()
    print("Sending prompt to Qwen3:8B...")
    print()

    response = ask_qwen(prompt)

    print("=" * 70)
    print("RAW QWEN RESPONSE")
    print("=" * 70)
    print()

    print(response)

    print()
    print("=" * 70)
    print("END RAW RESPONSE")
    print("=" * 70)


if __name__ == "__main__":
    main()