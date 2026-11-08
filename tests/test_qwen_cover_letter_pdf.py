from __future__ import annotations

import json
import tempfile
from pathlib import Path

from pypdf import PdfReader

from cover_letter.generator import generate_cover_letter
from documents.cover_letter_pdf import generate_cover_letter_pdf


ROOT = Path(__file__).resolve().parents[1]

RESUME_PROFILE_PATH = (
    ROOT
    / "data"
    / "resume_profile.json"
)

JOB_PROFILE_PATH = (
    ROOT
    / "data"
    / "job_profile.json"
)

MATCH_RESULT_PATH = (
    ROOT
    / "data"
    / "rematch_result.json"
)

CANDIDATE_PROFILE_PATH = (
    ROOT
    / "data"
    / "requirement_updated_profile.json"
)


def load_json(path: Path) -> dict:
    with path.open(
        "r",
        encoding="utf-8",
    ) as file:
        return json.load(file)


def normalize_text(value: str) -> str:
    return " ".join(
        value.split()
    ).lower()


def main() -> None:

    print("=" * 70)
    print(
        "QWEN → COVER LETTER → CLAIM VALIDATION → PDF "
        "INTEGRATION TEST"
    )
    print("=" * 70)
    print()

    print("Loading resume profile...")
    resume_profile = load_json(
        RESUME_PROFILE_PATH
    )

    print("Loading job profile...")
    job_profile = load_json(
        JOB_PROFILE_PATH
    )

    print("Loading rematch result...")
    match_result = load_json(
        MATCH_RESULT_PATH
    )

    print(
        "Loading verified candidate evidence..."
    )
    candidate_profile = load_json(
        CANDIDATE_PROFILE_PATH
    )

    print()
    print("=" * 70)
    print("CALLING QWEN3:8B")
    print("=" * 70)
    print()

    generated = generate_cover_letter(
        resume_profile=resume_profile,
        job_profile=job_profile,
        candidate_profile=candidate_profile,
        match_result=match_result,
    )

    print(
        "PASS: generated cover letter passed "
        "claim validation."
    )

    assert generated.candidate_name.strip()

    assert generated.company == (
        job_profile["company"]
    )

    assert generated.job_title == (
        job_profile["job_title"]
    )

    assert generated.paragraphs

    assert 3 <= len(
        generated.paragraphs
    ) <= 5

    print(
        "PASS: generated cover letter has "
        "a valid structure."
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
        print(paragraph)
        print()

    print(
        f"Closing: {generated.closing}"
    )

    print(
        f"Candidate: {generated.candidate_name}"
    )

    print()
    print("=" * 70)
    print("GENERATING COVER LETTER PDF")
    print("=" * 70)
    print()

    with tempfile.TemporaryDirectory() as temp_dir:

        pdf_path = (
            Path(temp_dir)
            / "qwen_cover_letter.pdf"
        )

        generated_path = (
            generate_cover_letter_pdf(
                cover_letter=generated,
                output_path=pdf_path,
            )
        )

        assert generated_path.exists()

        assert (
            generated_path.stat().st_size > 0
        )

        print(
            "PASS: cover letter PDF created."
        )

        print(
            f"PDF: {generated_path}"
        )

        print(
            f"PDF size: "
            f"{generated_path.stat().st_size:,} bytes"
        )

        reader = PdfReader(
            str(generated_path)
        )

        assert len(reader.pages) >= 1

        print(
            f"PDF pages: {len(reader.pages)}"
        )

        extracted_text = "\n".join(
            page.extract_text() or ""
            for page in reader.pages
        )

        normalized_pdf = normalize_text(
            extracted_text
        )

        assert normalize_text(
            generated.candidate_name
        ) in normalized_pdf

        assert normalize_text(
            generated.company
        ) in normalized_pdf

        assert normalize_text(
            generated.job_title
        ) in normalized_pdf

        assert normalize_text(
            generated.salutation
        ) in normalized_pdf

        assert normalize_text(
            generated.closing
        ) in normalized_pdf

        for paragraph in generated.paragraphs:

            paragraph_normalized = normalize_text(
                paragraph
            )

            assert paragraph_normalized in normalized_pdf

        print(
            "PASS: PDF contains the generated "
            "cover-letter content."
        )

    print()
    print("=" * 70)
    print(
        "ALL QWEN → COVER LETTER → CLAIM VALIDATION "
        "→ PDF TESTS PASSED"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()