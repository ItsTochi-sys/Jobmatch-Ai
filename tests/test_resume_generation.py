from resume.generator import (
    build_generation_context,
    create_empty_generated_resume,
)


def main():
    print("=" * 70)
    print("RESUME GENERATION CONTRACT TEST")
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
                "job_title": "Games Host / Archery Host / Cashier",
                "company": "Cineplex Entertainment",
                "location": "Burnaby, BC",
                "dates": "2023–Present",
                "responsibilities": [
                    "Guest service",
                    "Cash handling",
                    "Safety procedures",
                ],
                "achievements": [
                    "2nd highest sales performance in Canada during a nationwide Cineplex sales competition.",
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
                    "Details: Handled payroll processing and related payroll administration responsibilities.",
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
                    "Details: Used QuickBooks Online for bookkeeping and financial record management.",
                ],
                "source": "candidate",
                "verified_by_candidate": True,
            },
        ]
    }

    context = build_generation_context(
        resume_profile,
        job_profile,
        candidate_profile,
    )

    assert "original_resume" in context
    assert "verified_candidate_updates" in context
    assert "target_job" in context

    assert context["original_resume"] == resume_profile
    assert context["target_job"] == job_profile

    verified_updates = context["verified_candidate_updates"]

    assert len(verified_updates) == 2

    requirement_ids = {
        item["requirement_id"]
        for item in verified_updates
    }

    assert "REQ-001" in requirement_ids
    assert "REQ-002" in requirement_ids

    # Candidate-provided information must remain explicitly identified.
    for item in verified_updates:
        assert item["source"] == "candidate"
        assert item["verified_by_candidate"] is True

    # Build a safe baseline resume.
    generated_resume = create_empty_generated_resume(
        resume_profile
    )

    assert generated_resume.contact.name == "JASWANTH GOGINENI"
    assert generated_resume.contact.email == "gjbabu2@gmail.com"

    assert len(generated_resume.experience) == 1
    assert generated_resume.experience[0].company == (
        "Cineplex Entertainment"
    )

    assert generated_resume.education[0].degree == (
        "Bachelor's in Accountancy"
    )

    # Candidate updates must NOT automatically appear in the baseline
    # resume. They will only be inserted by the controlled generation
    # process later.
    assert "Payroll" not in generated_resume.skills
    assert "QuickBooks Online" not in generated_resume.skills

    # Accounts Payable was NOT verified by the candidate.
    # Therefore it must not appear in the baseline resume.
    assert "Accounts Payable" not in generated_resume.skills

    print()
    print("Generation context:")
    print(
        f"  Original resume: "
        f"{len(context['original_resume'])} top-level fields"
    )
    print(
        f"  Verified candidate updates: "
        f"{len(verified_updates)}"
    )
    print(
        f"  Target job: "
        f"{context['target_job']['job_title']}"
    )

    print()
    print("Verified candidate requirements:")

    for item in verified_updates:
        print(
            f"  {item['requirement_id']} | "
            f"{item['requirement']}"
        )

    print()
    print("Baseline resume:")
    print(
        f"  Name: "
        f"{generated_resume.contact.name}"
    )
    print(
        f"  Experience entries: "
        f"{len(generated_resume.experience)}"
    )
    print(
        f"  Education entries: "
        f"{len(generated_resume.education)}"
    )

    print()
    print("Safety checks:")
    print("  Original resume preserved: True")
    print("  Candidate updates isolated: True")
    print("  Unverified A/P excluded: True")
    print("  Baseline does not invent Payroll: True")
    print("  Baseline does not invent QuickBooks Online: True")

    print()
    print("=" * 70)
    print("ALL RESUME GENERATION CONTRACT TESTS PASSED")
    print("=" * 70)


if __name__ == "__main__":
    main()