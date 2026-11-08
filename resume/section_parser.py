import re
from typing import Dict


SECTION_ALIASES = {
    "summary": {
        "summary",
        "professional summary",
        "profile",
        "professional profile",
        "objective",
        "career objective",
    },

    "skills": {
        "skills",
        "technical skills",
        "core skills",
        "key skills",
        "competencies",
        "core competencies",
        "technical competencies",
    },

    "experience": {
        "experience",
        "work experience",
        "professional experience",
        "employment",
        "employment history",
        "work history",
        "career history",
    },

    "education": {
        "education",
        "academic background",
        "academic history",
        "educational background",
    },

    "projects": {
        "projects",
        "personal projects",
        "academic projects",
        "selected projects",
        "portfolio projects",
        "project experience",
    },

    "certifications": {
        "certifications",
        "certificates",
        "licenses & certifications",
        "licenses and certifications",
    },

    "languages": {
        "languages",
        "language skills",
    },

    "awards": {
        "awards",
        "honors",
        "achievements",
        "accomplishments",
    },

    "transferable_strengths": {
        "transferable strengths",
        "transferable skills",
        "transferable competencies",
    },

    "availability": {
        "availability",
    },
}


def _normalize_heading(text: str) -> str:
    """
    Normalize a possible section heading.
    """

    text = text.strip().lower()

    text = re.sub(
        r"[:\-–—]+$",
        "",
        text,
    )

    text = re.sub(
        r"\s+",
        " ",
        text,
    )

    return text.strip()


def _detect_section_heading(line: str):
    """
    Return the internal section name if the line is a
    recognized resume section heading.
    """

    normalized = _normalize_heading(line)

    for section_name, aliases in SECTION_ALIASES.items():

        if normalized in aliases:
            return section_name

    return None


def parse_resume_sections(
    resume_text: str,
) -> Dict[str, str]:
    """
    Split resume text into recognizable sections.

    Text before the first recognized heading is stored
    under 'header'.

    Unknown content is preserved rather than discarded.
    """

    if not resume_text or not resume_text.strip():
        return {}

    lines = resume_text.splitlines()

    sections = {
        "header": []
    }

    current_section = "header"

    for raw_line in lines:

        line = raw_line.strip()

        if not line:
            continue

        detected_section = _detect_section_heading(
            line
        )

        if detected_section:

            current_section = detected_section

            if current_section not in sections:
                sections[current_section] = []

            continue

        sections.setdefault(
            current_section,
            []
        ).append(line)

    cleaned_sections = {}

    for name, section_lines in sections.items():

        text = "\n".join(
            line
            for line in section_lines
            if line.strip()
        ).strip()

        if text:
            cleaned_sections[name] = text

    return cleaned_sections


def print_resume_sections(
    resume_text: str,
):
    """
    Debug helper for displaying detected sections.
    """

    sections = parse_resume_sections(
        resume_text
    )

    print()
    print("=" * 60)
    print("RESUME SECTION DETECTION")
    print("=" * 60)

    if not sections:

        print()
        print("No sections detected.")

        return

    for section_name, content in sections.items():

        print()
        print(
            f"[{section_name.upper()}]"
        )

        print("-" * 60)

        print(content)


if __name__ == "__main__":

    print(
        "This module is imported by the application "
        "and requires resume text."
    )