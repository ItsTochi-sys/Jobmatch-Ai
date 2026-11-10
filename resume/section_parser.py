import re
from typing import Any, Dict, List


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

    "interests": {
        "interests",
        "hobbies",
        "hobbies and interests",
        "hobbies & interests",
        "personal interests",
    },

    # Not resume content to reuse: never copied to a tailored resume.
    "ignored": {
        "disclaimer",
        "declaration",
        "references",
        "references available upon request",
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


def _compact(text: str) -> str:
    """Letters and digits only: 'soft ski lls' -> 'softskills'."""
    return re.sub(r"[^a-z0-9]", "", text.lower())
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


def caps_headings_allowed(resume_text: str) -> bool:
    """False when the resume writes its headings normally ("Summary",
    "Experience") - then an ALL-CAPS line such as "THE REC ROOM" is an
    entry title (an employer), not a new section."""
    alias_lines = []
    for raw_line in resume_text.splitlines():
        line = raw_line.strip()
        normalized = _normalize_heading(line)
        if any(normalized in aliases for aliases in SECTION_ALIASES.values()):
            alias_lines.append(line)
    letters_upper = [
        all(char.isupper() for char in line if char.isalpha())
        for line in alias_lines
    ]
    return not (len(alias_lines) >= 2 and not any(letters_upper))


def _detect_section_heading(
    line: str,
    allow_fallback: bool = False,
    allow_caps: bool = True,
):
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
    # Some designed PDFs come out with spaces inside words ("SOFT SKI LLS",
    # "EXPERI ENCE"), so headings are also compared with spaces removed.
    compact = _compact(normalized)

    for section_name, aliases in SECTION_ALIASES.items():

        if normalized in aliases:
            return section_name

    if not _looks_like_heading(line):
        return None

    # A spaced-out exact alias ("EXPERI ENCE") counts even in the header,
    # like the alias itself would.
    for section_name, aliases in SECTION_ALIASES.items():
        if any(compact == _compact(alias) for alias in aliases):
            return section_name

    if not allow_fallback:
        return None

    for section_name, aliases in SECTION_ALIASES.items():
        for alias in aliases:
            if normalized.endswith(" " + alias):
                return section_name
            # "SOFT SKI LLS" -> "softskills" ends with "skills"
            if (
                allow_caps
                and _is_all_caps_heading(line)
                and compact.endswith(_compact(alias))
            ):
                return section_name

    if not allow_caps or not _is_all_caps_heading(line):
        return None

    for section_name, keywords in HEADING_KEYWORDS:
        if any(
            keyword in normalized or _compact(keyword) in compact
            for keyword in keywords
        ):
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
    allow_caps = caps_headings_allowed(resume_text)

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
            allow_caps=allow_caps,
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


# Sections the structured extractor does not read. They are kept word for
# word as "additional sections" so nothing on the resume is lost.
ADDITIONAL_SECTION_TYPES = {
    OTHER_SECTION,
    "awards",
    "transferable_strengths",
    "availability",
    "interests",
}


def _display_heading(line: str) -> str:
    """'FRANCHISE & COMMUNITY ENGAGEMENT' -> 'Franchise & Community Engagement'."""
    heading = re.sub(r"[:\-–—]+$", "", line.strip()).strip()
    letters = [char for char in heading if char.isalpha()]
    if letters and all(char.isupper() for char in letters):
        small = {"and", "or", "of", "the", "for", "in", "at", "to", "a", "an", "with"}
        words = []
        for index, word in enumerate(heading.split()):
            lower = word.lower()
            if index and lower in small:
                words.append(lower)
            elif len(word) <= 2:
                words.append(word)  # acronyms: AI, IT, UX, 3D
            else:
                words.append(word[:1].upper() + word[1:].lower())
        heading = " ".join(words)
    return heading


# "Jaswanth Gogineni — Cinematic Artist ... Page 1 of 1" and similar
# page footers are not resume content.
_PAGE_FOOTER = re.compile(r"\bpage\s+\d+\s*(?:of|/)\s*\d+\b", re.IGNORECASE)


def _join_wrapped_lines(lines: List[str]) -> List[str]:
    """Rejoin sentences that a PDF broke across lines.

    A line continues the previous one when it starts with a lowercase
    letter ("...pipelines for rapid previsualization and" +
    "automated asset description generation.").
    """
    joined: List[str] = []
    for line in lines:
        if joined and line[:1].islower():
            joined[-1] = joined[-1].rstrip() + " " + line
        else:
            joined.append(line)
    return joined


def parse_additional_sections(
    resume_text: str,
) -> List[Dict[str, Any]]:
    """
    Sections with headings the extractor does not read (for example
    "Franchise & Community Engagement" or "Awards"), in resume order:
    [{"heading": "...", "lines": ["...", ...]}, ...]
    """

    if not resume_text or not resume_text.strip():
        return []

    sections: List[Dict[str, Any]] = []
    current = None
    in_header = True
    allow_caps = caps_headings_allowed(resume_text)

    for raw_line in resume_text.splitlines():

        line = raw_line.strip()

        if not line:
            continue

        detected = _detect_section_heading(
            line,
            allow_fallback=not in_header,
            allow_caps=allow_caps,
        )

        if detected:
            in_header = False
            if detected in ADDITIONAL_SECTION_TYPES:
                current = {
                    "heading": _display_heading(line),
                    "lines": [],
                }
                sections.append(current)
            else:
                current = None
            continue

        if current is not None and not _PAGE_FOOTER.search(line):
            current["lines"].append(line)

    return [
        {
            "heading": section["heading"],
            "lines": _join_wrapped_lines(section["lines"]),
        }
        for section in sections
        if section["lines"]
    ]


def additional_section_lines(
    profile: Any,
    include_headings: bool = True,
) -> List[str]:
    """Every line of a profile's additional sections (dict or model)."""

    if hasattr(profile, "model_dump"):
        profile = profile.model_dump()

    if not isinstance(profile, dict):
        return []

    lines: List[str] = []

    for section in profile.get("additional_sections", []) or []:
        if hasattr(section, "model_dump"):
            section = section.model_dump()
        if not isinstance(section, dict):
            continue
        heading = str(section.get("heading", "") or "").strip()
        if include_headings and heading:
            lines.append(heading)
        for line in section.get("lines", []) or []:
            text = str(line or "").strip()
            if text:
                lines.append(text)

    return lines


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