from __future__ import annotations

from pathlib import Path
from typing import Union

from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
)

from cover_letter.generator import GeneratedCoverLetter


PathLike = Union[str, Path]


def generate_cover_letter_pdf(
    cover_letter: GeneratedCoverLetter,
    output_path: PathLike,
) -> Path:

    output_path = Path(output_path)
    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    document = SimpleDocTemplate(
        str(output_path),
        pagesize=LETTER,
        rightMargin=0.75 * inch,
        leftMargin=0.75 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
        title="Cover Letter",
        author=cover_letter.candidate_name,
    )

    styles = getSampleStyleSheet()

    name_style = ParagraphStyle(
        "CoverLetterName",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=16,
        leading=19,
        alignment=TA_LEFT,
        spaceAfter=5,
    )

    contact_style = ParagraphStyle(
        "CoverLetterContact",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=12,
        alignment=TA_LEFT,
        spaceAfter=2,
    )

    recipient_style = ParagraphStyle(
        "CoverLetterRecipient",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10,
        leading=14,
        alignment=TA_LEFT,
        spaceAfter=2,
    )

    subject_style = ParagraphStyle(
        "CoverLetterSubject",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=10,
        leading=14,
        alignment=TA_LEFT,
        spaceBefore=8,
        spaceAfter=12,
    )

    body_style = ParagraphStyle(
        "CoverLetterBody",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10.5,
        leading=15,
        alignment=TA_LEFT,
        spaceAfter=12,
    )

    closing_style = ParagraphStyle(
        "CoverLetterClosing",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10.5,
        leading=15,
        alignment=TA_LEFT,
        spaceBefore=4,
        spaceAfter=2,
    )

    story = []

    candidate_name = (
        cover_letter.candidate_name.strip()
    )

    if candidate_name:
        story.append(
            Paragraph(
                _escape(candidate_name),
                name_style,
            )
        )

    story.append(
        Paragraph(
            _escape(""),
            contact_style,
        )
    )

    recipient_name = (
        cover_letter.recipient_name.strip()
        or "Hiring Manager"
    )

    company = cover_letter.company.strip()

    job_title = cover_letter.job_title.strip()

    story.append(
        Spacer(
            1,
            0.18 * inch,
        )
    )

    recipient_block = [
        _escape(recipient_name),
    ]

    if company:
        recipient_block.append(
            _escape(company)
        )

    story.append(
        Paragraph(
            "<br/>".join(recipient_block),
            recipient_style,
        )
    )

    if job_title:
        story.append(
            Paragraph(
                _escape(
                    f"Re: {job_title}"
                ),
                subject_style,
            )
        )

    salutation = (
        cover_letter.salutation.strip()
        or "Dear Hiring Manager,"
    )

    if not salutation.endswith(
        (".", ",", "!", "?")
    ):
        salutation += ","

    story.append(
        Paragraph(
            _escape(salutation),
            body_style,
        )
    )

    for paragraph in cover_letter.paragraphs:

        cleaned = paragraph.strip()

        if not cleaned:
            continue

        story.append(
            Paragraph(
                _escape(cleaned),
                body_style,
            )
        )

    closing = (
        cover_letter.closing.strip()
        or "Sincerely"
    )

    story.append(
        Spacer(
            1,
            0.08 * inch,
        )
    )

    closing_block = [
        _escape(closing),
        "<br/><br/>",
        _escape(
            candidate_name
        ),
    ]

    story.append(
        KeepTogether(
            [
                Paragraph(
                    "".join(closing_block),
                    closing_style,
                )
            ]
        )
    )

    document.build(story)

    if not output_path.exists():
        raise RuntimeError(
            "Cover letter PDF was not created."
        )

    if output_path.stat().st_size <= 0:
        raise RuntimeError(
            "Cover letter PDF was created "
            "but is empty."
        )

    return output_path


def generate_cover_letter_pdf_in_default_directory(
    cover_letter: GeneratedCoverLetter,
    filename: str = "cover_letter.pdf",
) -> Path:

    output_path = (
        Path("data")
        / "generated"
        / filename
    )

    return generate_cover_letter_pdf(
        cover_letter=cover_letter,
        output_path=output_path,
    )


def _escape(value: str) -> str:
    value = str(value)

    return (
        value
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


if __name__ == "__main__":

    sample = GeneratedCoverLetter(
        recipient_name="Hiring Manager",
        company="Garage Living Vancouver",
        job_title=(
            "Bookkeeper and Payroll Administrator "
            "(Part Time)"
        ),
        salutation="Dear Hiring Manager",
        paragraphs=[
            (
                "I am writing to express my interest "
                "in the Bookkeeper and Payroll "
                "Administrator position at Garage "
                "Living Vancouver."
            ),
            (
                "My background includes bookkeeping, "
                "payroll processing, financial "
                "transactions, and maintaining "
                "accurate records."
            ),
            (
                "I would welcome the opportunity to "
                "discuss how my background can "
                "support your team."
            ),
        ],
        closing="Sincerely",
        candidate_name="JASWANTH GOGINENI",
    )

    path = (
        generate_cover_letter_pdf_in_default_directory(
            sample
        )
    )

    print(
        f"Cover letter PDF created: {path}"
    )