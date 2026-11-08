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


# Keywords for ALL-CAPS headings that are not exact aliases, e.g.
# "TECHNICAL & CREATIVE SKILLS" or "CINEMATIC PROJECTS & PORTFOLIO
# HIGHLIGHTS". Checked in this order.
HEADING_KEYWORDS = (
    ("projects", ("project", "portfolio")),
    ("skills", ("skill", "competenc", "proficienc", "toolkit")),
    ("experience", ("experience", "employment", "work history", "career history")),
    ("education", ("education", "academic")),
    ("certifications", ("certification", "certificate", "licens")),
    ("summary", ("summary", "profile", "objective")),
)

OTHER_SECTION = "other"
MAX_HEADING_WORDS = 6


def _looks_like_heading(line: str) -> bool:
    """Short line without sentence or list punctuation."""
    stripped = line.strip()
    words = stripped.split()
    return (
        0 < len(words) <= MAX_HEADING_WORDS
        and not re.search(r"[,.;|]$", stripped)
        and "," not in stripped
        and not re.search(r"\d", stripped)
    )


def _is_all_caps_heading(line: str) -> bool:
    letters = [char for char in line if char.isalpha()]
    return (
        len(letters) >= 3
        and all(char.isupper() for char in letters)
        and len(line.split()) >= 2
        and _looks_like_heading(line)
    )


def _detect_section_heading(line: str, allow_fallback: bool = False):
    """
    Return the internal section name if the line is a
    recognized resume section heading.

    Exact aliases always count. When allow_fallback is True (after the
    header), also accept:
      - short lines ending with an alias ("Technical & Creative Skills")
      - short ALL-CAPS lines containing a section keyword
      - other short ALL-CAPS lines, as an "other" section, so their
        content does not spill into the previous section
    """

    normalized = _normalize_heading(line)

    for section_name, aliases in SECTION_ALIASES.items():

        if normalized in aliases:
            return section_name

    if not allow_fallback or not _looks_like_heading(line):
        return None

    for section_name, aliases in SECTION_ALIASES.items():
        for alias in aliases:
            if normalized.endswith(" " + alias):
                return section_name

    if not _is_all_caps_heading(line):
        return None

    for section_name, keywords in HEADING_KEYWORDS:
        if any(keyword in normalized for keyword in keywords):
            return section_name

    return OTHER_SECTION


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
            line,
            allow_fallback=(current_section != "header"),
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