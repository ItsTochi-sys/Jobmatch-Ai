from pathlib import Path
from tempfile import TemporaryDirectory

from pypdf import PdfReader

from documents.pdf import generate_resume_pdf


def build_test_resume():
    return {
        "name": "Jaswanth Gogineni",
        "email": "gjbabu2@gmail.com",
        "phone": "(672) 699 - 3006",
        "location": "Burnaby, BC",
        "professional_summary": (
            "Jaswanth Gogineni brings 3+ years of experience in "
            "financial record management and payroll administration, "
            "including cashier responsibilities and high-volume cash handling."
        ),
        "skills": [
            "Office & Floor Operations",
            "Documentation Management",
            "Data Integrity",
            "High-Volume Cash Handling",
            "Ledger Accuracy",
            "Accountancy Foundations",
            "Microsoft Office 365",
            "Google Workspace",
        ],
        "experience": [
            {
                "title": (
                    "Games Host / Archery Host / "
                    "Archery Safety Officer / "
                    "Experience Facilitator / Cashier"
                ),
                "company": "Cineplex Entertainment (The Rec Room)",
                "location": "Burnaby, BC",
                "dates": "2023 – Present",
                "responsibilities": [
                    (
                        "Managed high-volume financial transactions "
                        "accurately while maintaining data integrity."
                    ),
                    (
                        "Enforced safety protocols and maintained "
                        "organized daily operations."
                    ),
                ],
                "achievements": [
                    (
                        "Earned 2nd highest sales performance in Canada "
                        "during a nationwide Cineplex sales competition."
                    )
                ],
            },
            {
                "title": "Cashier & Concessions Team Member",
                "company": "Sodexo",
                "location": "BC Place Stadium – Vancouver, BC",
                "dates": "2023 – 2024",
                "responsibilities": [
                    (
                        "Processed high volumes of financial transactions "
                        "with speed and accuracy."
                    )
                ],
                "achievements": [],
            },
        ],
        "education": [
            {
                "degree": "Bachelors in Accountancy",
                "institution": "University of Madras",
                "dates": "2016 – 2019",
            },
            {
                "degree": "Diploma in Advanced Visual Effects",
                "institution": "Kwantlen Polytechnic University",
                "dates": "2023 – 2025",
            },
        ],
        "certifications": [],
        "projects": [],
    }


def test_pdf_generation():
    resume = build_test_resume()

    with TemporaryDirectory() as temp_dir:
        output_path = Path(temp_dir) / "tailored_resume.pdf"

        result = generate_resume_pdf(
            resume=resume,
            output_path=output_path,
        )

        assert result == output_path
        assert output_path.exists()
        assert output_path.stat().st_size > 0

        reader = PdfReader(str(output_path))

        assert len(reader.pages) >= 1

        extracted_text = "\n".join(
            page.extract_text() or ""
            for page in reader.pages
        )

        normalized_text = extracted_text.upper()

        assert "JASWANTH GOGINENI" in normalized_text
        assert "PROFESSIONAL SUMMARY" in normalized_text
        assert "SKILLS" in normalized_text
        assert "EXPERIENCE" in normalized_text
        assert "EDUCATION" in normalized_text

        assert "CINEPLEX ENTERTAINMENT" in normalized_text
        assert "SODEXO" in normalized_text
        assert "BACHELORS IN ACCOUNTANCY" in normalized_text

        assert (
            "2ND HIGHEST SALES PERFORMANCE IN CANADA"
            in normalized_text
        )

    print("PDF generation test passed")


if __name__ == "__main__":
    test_pdf_generation()