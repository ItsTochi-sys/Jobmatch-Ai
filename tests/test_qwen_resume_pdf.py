import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from pypdf import PdfReader

from documents.pdf import generate_resume_pdf
from resume.generator import generate_tailored_resume


def load_json(path: str):
    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def build_candidate_profile():
    return {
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


def model_dump(value):
    if hasattr(value, "model_dump"):
        return value.model_dump()

    if hasattr(value, "dict"):
        return value.dict()

    return value


def normalize_text(value: str) -> str:
    """
    Normalize PDF-extracted text so line wrapping and
    repeated whitespace do not cause false test failures.
    """
    value = value.upper()
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def assert_content_present(
    content: str,
    extracted_text: str,
    label: str,
):
    normalized_content = normalize_text(content)
    normalized_pdf = normalize_text(extracted_text)

    assert normalized_content in normalized_pdf, (
        f"{label} was not found in the generated PDF.\n"
        f"Expected:\n{content}\n"
    )


def build_pdf_resume(generated, resume_profile):
    generated_data = model_dump(generated)

    experience_items = []

    for experience in generated_data.get("experience", []):
        experience_items.append(
            {
                "title": experience.get("job_title", ""),
                "company": experience.get("company", ""),
                "location": experience.get("location", ""),
                "dates": experience.get("dates", ""),
                "responsibilities": experience.get(
                    "responsibilities",
                    [],
                ),
                "achievements": experience.get(
                    "achievements",
                    [],
                ),
            }
        )

    education_items = []

    for education in generated_data.get("education", []):
        education_items.append(
            {
                "degree": education.get("degree", ""),
                "institution": education.get(
                    "institution",
                    "",
                ),
                "dates": education.get("dates", ""),
            }
        )

    project_items = []

    for project in generated_data.get("projects", []):
        project_items.append(
            {
                "name": project.get("name", ""),
                "description": project.get(
                    "description",
                    "",
                ),
                "skills": project.get("skills", []),
                "tools": project.get("tools", []),
            }
        )

    return {
        "name": resume_profile.get(
            "name",
            "Jaswanth Gogineni",
        ),
        "email": resume_profile.get(
            "email",
            "gjbabu2@gmail.com",
        ),
        "phone": resume_profile.get(
            "phone",
            "(672) 699 - 3006",
        ),
        "location": resume_profile.get(
            "location",
            "Burnaby, BC",
        ),
        "professional_summary": generated_data.get(
            "professional_summary",
            "",
        ),
        "skills": generated_data.get(
            "skills",
            [],
        ),
        "experience": experience_items,
        "education": education_items,
        "certifications": generated_data.get(
            "certifications",
            [],
        ),
        "projects": project_items,
    }


def main():
    print("=" * 70)
    print("QWEN → CLAIM VALIDATION → PDF INTEGRATION TEST")
    print("=" * 70)

    resume_profile = load_json(
        "data/resume_profile.json"
    )

    job_profile = load_json(
        "data/job_profile.json"
    )

    candidate_profile = build_candidate_profile()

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
        print("INTEGRATION TEST FAILED DURING QWEN GENERATION")
        print("=" * 70)
        print()
        print(str(exc))
        raise SystemExit(1)

    print("=" * 70)
    print("QWEN GENERATION AND CLAIM VALIDATION PASSED")
    print("=" * 70)

    pdf_resume = build_pdf_resume(
        generated,
        resume_profile,
    )

    print()
    print("Generating PDF...")

    with TemporaryDirectory() as temp_dir:
        output_path = (
            Path(temp_dir)
            / "qwen_validated_resume.pdf"
        )

        result = generate_resume_pdf(
            resume=pdf_resume,
            output_path=output_path,
        )

        assert result == output_path
        assert output_path.exists()
        assert output_path.stat().st_size > 0

        reader = PdfReader(
            str(output_path)
        )

        assert len(reader.pages) >= 1

        extracted_text = "\n".join(
            page.extract_text() or ""
            for page in reader.pages
        )

        normalized_text = normalize_text(
            extracted_text
        )

        assert "JASWANTH GOGINENI" in normalized_text
        assert "PROFESSIONAL SUMMARY" in normalized_text
        assert "SKILLS" in normalized_text
        assert "EXPERIENCE" in normalized_text
        assert "EDUCATION" in normalized_text

        assert_content_present(
            generated.professional_summary,
            extracted_text,
            "Professional summary",
        )

        for skill in generated.skills:
            assert_content_present(
                skill,
                extracted_text,
                f"Skill: {skill}",
            )

        for experience in generated.experience:
            assert_content_present(
                experience.job_title,
                extracted_text,
                f"Job title: {experience.job_title}",
            )

            assert_content_present(
                experience.company,
                extracted_text,
                f"Company: {experience.company}",
            )

            for responsibility in (
                experience.responsibilities
            ):
                assert_content_present(
                    responsibility,
                    extracted_text,
                    "Experience responsibility",
                )

            for achievement in (
                experience.achievements
            ):
                assert_content_present(
                    achievement,
                    extracted_text,
                    "Experience achievement",
                )

        for education in generated.education:
            assert_content_present(
                education.degree,
                extracted_text,
                f"Education degree: {education.degree}",
            )

            assert_content_present(
                education.institution,
                extracted_text,
                (
                    "Education institution: "
                    f"{education.institution}"
                ),
            )

        print()
        print(
            f"PDF created successfully: "
            f"{output_path.name}"
        )
        print(
            f"PDF pages: {len(reader.pages)}"
        )
        print(
            f"PDF size: {output_path.stat().st_size:,} bytes"
        )

    print()
    print("=" * 70)
    print("ALL QWEN → CLAIM VALIDATION → PDF TESTS PASSED")
    print("=" * 70)


if __name__ == "__main__":
    main()