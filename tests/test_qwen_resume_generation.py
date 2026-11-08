import json

from resume.generator import generate_tailored_resume


def main():
    print("=" * 70)
    print("QWEN RESUME GENERATION TEST")
    print("=" * 70)

    with open(
        "data/resume_profile.json",
        "r",
        encoding="utf-8",
    ) as file:
        resume_profile = json.load(file)

    with open(
        "data/job_profile.json",
        "r",
        encoding="utf-8",
    ) as file:
        job_profile = json.load(file)

    candidate_profile = {
        "candidate_provided_evidence": [
            {
                "type": "job_requirement_response",
                "requirement_id": "REQ-001",
                "requirement": "Bookkeeping — 3+ years",
                "candidate_response": "Yes",
                "evidence": [
                    "Experience duration: 3 years",
                    "Where: TRR",
                    (
                        "Details: Used bookkeeping practices "
                        "for financial record management."
                    ),
                ],
                "source": "candidate",
                "verified_by_candidate": True,
            },
            {
                "type": "job_requirement_response",
                "requirement_id": "REQ-002",
                "requirement": "QuickBooks Online — 3+ years",
                "candidate_response": "Yes",
                "evidence": [
                    "Experience duration: 3 years",
                    "Where: TRR",
                    (
                        "Details: Used QuickBooks Online "
                        "for bookkeeping and financial "
                        "record management."
                    ),
                ],
                "source": "candidate",
                "verified_by_candidate": True,
            },
            {
                "type": "job_requirement_response",
                "requirement_id": "REQ-003",
                "requirement": "Payroll — 3+ years",
                "candidate_response": "Yes",
                "evidence": [
                    "Experience duration: 4 years",
                    "Where: TRR",
                    (
                        "Details: Handled payroll processing "
                        "and related payroll administration "
                        "responsibilities."
                    ),
                ],
                "source": "candidate",
                "verified_by_candidate": True,
            },
        ]
    }

    print()
    print("Calling Qwen3:8B...")
    print()

    try:
        generated = generate_tailored_resume(
            resume_profile=resume_profile,
            job_profile=job_profile,
            candidate_profile=candidate_profile,
        )

    except Exception as exc:
        print("=" * 70)
        print("QWEN GENERATION REJECTED")
        print("=" * 70)
        print()
        print(str(exc))
        raise SystemExit(1)

    print("=" * 70)
    print("QWEN GENERATION PASSED CLAIM VALIDATION")
    print("=" * 70)

    print()
    print("Professional Summary")
    print("-" * 70)
    print(generated.professional_summary)

    print()
    print("Skills")
    print("-" * 70)

    for skill in generated.skills:
        print(f"- {skill}")

    print()
    print("Experience")
    print("-" * 70)

    for experience in generated.experience:
        print()
        print(
            f"{experience.job_title} | "
            f"{experience.company} | "
            f"{experience.dates}"
        )

        for responsibility in experience.responsibilities:
            print(f"- {responsibility}")

        for achievement in experience.achievements:
            print(f"- ACHIEVEMENT: {achievement}")

        for tool in experience.tools:
            print(f"- TOOL: {tool}")

    print()
    print("Education")
    print("-" * 70)

    for education in generated.education:
        print(
            f"- {education.degree} | "
            f"{education.institution} | "
            f"{education.dates}"
        )

    print()
    print("Certifications")
    print("-" * 70)

    for certification in generated.certifications:
        print(f"- {certification}")

    print()
    print("Projects")
    print("-" * 70)

    for project in generated.projects:
        print(f"- {project.name}")

    print()
    print("=" * 70)
    print("ALL QWEN RESUME GENERATION TESTS PASSED")
    print("=" * 70)


if __name__ == "__main__":
    main()