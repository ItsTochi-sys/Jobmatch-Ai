from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List

from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
)


DEFAULT_OUTPUT_DIR = Path("data/generated")

# Page fill: a short resume is drawn with slightly larger text and more
# spacing, and a slightly long one a little smaller, so it fills one page.
# Level 0 is the original layout; the search stays within these bounds.
MIN_FILL_LEVEL = -1.0
MAX_FILL_LEVEL = 1.0
FILL_SEARCH_STEPS = 10


def _get_value(data: Any, key: str, default: Any = "") -> Any:
    if isinstance(data, dict):
        return data.get(key, default)

    return getattr(data, key, default)


def _as_list(value: Any) -> List[Any]:
    if value is None:
        return []

    if isinstance(value, list):
        return value

    return [value]


def _clean_text(value: Any) -> str:
    if value is None:
        return ""

    return str(value).strip()


def _escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _scales(level: float) -> tuple[float, float]:
    """(font scale, spacing scale) for a fill level in [-1, 1]."""
    if level >= 0:
        return 1 + 0.22 * level, 1 + 1.2 * level
    return 1 + 0.12 * level, 1 + 0.45 * level


def _build_styles(level: float = 0.0):
    styles = getSampleStyleSheet()
    font_scale, space_scale = _scales(level)

    built = {
        "name": ParagraphStyle(
            "ResumeName",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=18,
            leading=21,
            alignment=TA_CENTER,
            spaceAfter=4,
        ),
        "contact": ParagraphStyle(
            "ResumeContact",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=12,
            alignment=TA_CENTER,
            spaceAfter=10,
        ),
        "section": ParagraphStyle(
            "ResumeSection",
            parent=styles["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=11,
            leading=14,
            spaceBefore=9,
            spaceAfter=5,
        ),
        "body": ParagraphStyle(
            "ResumeBody",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=9.5,
            leading=13,
            spaceAfter=4,
        ),
        "bullet": ParagraphStyle(
            "ResumeBullet",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=9.2,
            leading=12.5,
            leftIndent=12,
            firstLineIndent=-7,
            spaceAfter=3,
        ),
        "job_title": ParagraphStyle(
            "ResumeJobTitle",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=9.7,
            leading=13,
            spaceAfter=1,
        ),
        "job_meta": ParagraphStyle(
            "ResumeJobMeta",
            parent=styles["Normal"],
            fontName="Helvetica-Oblique",
            fontSize=9,
            leading=12,
            spaceAfter=3,
        ),
    }

    line_scale = font_scale * (1 + 0.08 * (space_scale - 1))
    for style in built.values():
        style.fontSize *= font_scale
        style.leading *= line_scale
        style.spaceBefore *= space_scale
        style.spaceAfter *= space_scale

    built["_space"] = space_scale
    return built


def _paragraph(text: str, style) -> Paragraph:
    return Paragraph(_escape(text), style)


def _bullet(text: str, style) -> Paragraph:
    return Paragraph(f"• {_escape(text)}", style)


def _add_section(story: List[Any], title: str, styles: Dict[str, Any]) -> None:
    story.append(
        Paragraph(
            _escape(title.upper()),
            styles["section"],
        )
    )
    story.append(
        HRFlowable(
            width="100%",
            thickness=0.6,
            spaceBefore=0,
            spaceAfter=5 * styles["_space"],
        )
    )


def _add_bullets(
    story: List[Any],
    items: List[Any],
    styles: Dict[str, Any],
) -> None:
    for item in items:
        text = _clean_text(item)

        if text:
            story.append(_bullet(text, styles["bullet"]))


def generate_resume_pdf(
    resume: Dict[str, Any],
    output_path: str | Path,
) -> Path:
    """
    Generate an ATS-friendly PDF from a structured resume dictionary.

    Expected top-level fields may include:
        name
        contact
        email
        phone
        location
        linkedin
        portfolio
        summary
        professional_summary
        skills
        experience
        education
        certifications
        projects
    """

    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)

    level = _best_fill_level(resume)

    _render(resume, level, str(output))

    return output


def _make_document(target, resume: Dict[str, Any]) -> SimpleDocTemplate:
    return SimpleDocTemplate(
        target,
        pagesize=LETTER,
        rightMargin=0.65 * inch,
        leftMargin=0.65 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
        title="Tailored Resume",
        author=_clean_text(_get_value(resume, "name", "")),
    )


def _render(resume: Dict[str, Any], level: float, target) -> int:
    """Draw the resume at a fill level; returns the page count."""
    document = _make_document(target, resume)
    document.build(_build_story(resume, _build_styles(level)))
    return document.page


def _best_fill_level(resume: Dict[str, Any]) -> float:
    """
    Largest fill level that still fits on one page. A resume too long for
    one page even at the smallest level keeps the original layout.
    """
    if _render(resume, MAX_FILL_LEVEL, BytesIO()) <= 1:
        return MAX_FILL_LEVEL

    if _render(resume, MIN_FILL_LEVEL, BytesIO()) > 1:
        return 0.0

    low, high = MIN_FILL_LEVEL, MAX_FILL_LEVEL  # low fits, high does not
    for _ in range(FILL_SEARCH_STEPS):
        middle = (low + high) / 2
        if _render(resume, middle, BytesIO()) <= 1:
            low = middle
        else:
            high = middle

    return low


def _build_story(resume: Dict[str, Any], styles: Dict[str, Any]) -> List[Any]:
    story: List[Any] = []

    name = _clean_text(_get_value(resume, "name", ""))

    if name:
        story.append(_paragraph(name, styles["name"]))

    contact_parts = []

    contact = _get_value(resume, "contact", {})

    if isinstance(contact, dict):
        contact_sources = contact
    else:
        contact_sources = {}

    for key in ("email", "phone", "location", "linkedin", "portfolio"):
        value = _clean_text(
            contact_sources.get(
                key,
                _get_value(resume, key, ""),
            )
        )

        if value:
            contact_parts.append(value)

    if contact_parts:
        story.append(
            _paragraph(
                " | ".join(contact_parts),
                styles["contact"],
            )
        )

    summary = _clean_text(
        _get_value(
            resume,
            "professional_summary",
            _get_value(resume, "summary", ""),
        )
    )

    if summary:
        _add_section(story, "Professional Summary", styles)
        story.append(_paragraph(summary, styles["body"]))

    skills = _as_list(_get_value(resume, "skills", []))

    if skills:
        _add_section(story, "Skills", styles)

        clean_skills = [
            _clean_text(skill)
            for skill in skills
            if _clean_text(skill)
        ]

        if clean_skills:
            story.append(
                _paragraph(
                    " • ".join(clean_skills),
                    styles["body"],
                )
            )

    experience = _as_list(
        _get_value(resume, "experience", [])
    )

    if experience:
        _add_section(story, "Experience", styles)

        for item in experience:
            title = _clean_text(
                _get_value(item, "title", "")
            )

            company = _clean_text(
                _get_value(item, "company", "")
            )

            location = _clean_text(
                _get_value(item, "location", "")
            )

            dates = _clean_text(
                _get_value(item, "dates", "")
            )

            heading_parts = []

            if title:
                heading_parts.append(title)

            if company:
                heading_parts.append(company)

            heading = " | ".join(heading_parts)

            meta_parts = []

            if location:
                meta_parts.append(location)

            if dates:
                meta_parts.append(dates)

            meta = " | ".join(meta_parts)

            experience_block = []

            if heading:
                experience_block.append(
                    _paragraph(
                        heading,
                        styles["job_title"],
                    )
                )

            if meta:
                experience_block.append(
                    _paragraph(
                        meta,
                        styles["job_meta"],
                    )
                )

            responsibilities = _as_list(
                _get_value(
                    item,
                    "responsibilities",
                    [],
                )
            )

            achievements = _as_list(
                _get_value(
                    item,
                    "achievements",
                    [],
                )
            )

            bullets = []

            for responsibility in responsibilities:
                text = _clean_text(responsibility)

                if text:
                    bullets.append(text)

            for achievement in achievements:
                text = _clean_text(achievement)

                if text:
                    bullets.append(text)

            for bullet in bullets:
                experience_block.append(
                    _bullet(
                        bullet,
                        styles["bullet"],
                    )
                )

            if experience_block:
                story.append(
                    KeepTogether(experience_block)
                )
                story.append(Spacer(1, 4 * styles["_space"]))

    education = _as_list(
        _get_value(resume, "education", [])
    )

    if education:
        _add_section(story, "Education", styles)

        for item in education:
            if isinstance(item, dict):
                degree = _clean_text(
                    _get_value(item, "degree", "")
                )
                institution = _clean_text(
                    _get_value(item, "institution", "")
                )
                dates = _clean_text(
                    _get_value(item, "dates", "")
                )

                parts = [
                    value
                    for value in (
                        degree,
                        institution,
                        dates,
                    )
                    if value
                ]

                if parts:
                    story.append(
                        _bullet(
                            " | ".join(parts),
                            styles["bullet"],
                        )
                    )
            else:
                text = _clean_text(item)

                if text:
                    story.append(
                        _bullet(
                            text,
                            styles["bullet"],
                        )
                    )

    certifications = _as_list(
        _get_value(resume, "certifications", [])
    )

    if certifications:
        _add_section(
            story,
            "Certifications",
            styles,
        )
        _add_bullets(
            story,
            certifications,
            styles,
        )

    projects = _as_list(
        _get_value(resume, "projects", [])
    )

    if projects:
        _add_section(story, "Projects", styles)

        for project in projects:
            if isinstance(project, dict):
                project_name = _clean_text(
                    _get_value(project, "name", "")
                )

                description = _clean_text(
                    _get_value(project, "description", "")
                )

                skills_list = _as_list(
                    _get_value(project, "skills", [])
                )

                tools = _as_list(
                    _get_value(project, "tools", [])
                )

                block = []

                if project_name:
                    block.append(
                        _paragraph(
                            project_name,
                            styles["job_title"],
                        )
                    )

                if description:
                    block.append(
                        _paragraph(
                            description,
                            styles["body"],
                        )
                    )

                # Skills and tools often repeat each other; list each once.
                project_skills = list(dict.fromkeys(
                    _clean_text(value)
                    for value in (
                        skills_list + tools
                    )
                    if _clean_text(value)
                ))

                if project_skills:
                    block.append(
                        _bullet(
                            "Tools/Skills: "
                            + ", ".join(project_skills),
                            styles["bullet"],
                        )
                    )

                if block:
                    story.append(
                        KeepTogether(block)
                    )
                    story.append(Spacer(1, 4 * styles["_space"]))
            else:
                text = _clean_text(project)

                if text:
                    story.append(
                        _bullet(
                            text,
                            styles["bullet"],
                        )
                    )

    # Sections copied word for word from the original resume, and the
    # candidate's own "Additional Experience" answers.
    for section in _as_list(
        _get_value(resume, "additional_sections", [])
    ):
        heading = _clean_text(_get_value(section, "heading", ""))
        lines = [
            _clean_text(line)
            for line in _as_list(_get_value(section, "lines", []))
            if _clean_text(line)
        ]

        if not heading or not lines:
            continue

        _add_section(story, heading, styles)

        for line in lines:
            if _is_entry_title(line):
                story.append(_paragraph(line, styles["job_title"]))
            else:
                story.append(_bullet(line, styles["bullet"]))

    return story


def _is_entry_title(line: str) -> bool:
    """A short line without a full stop, e.g. "EA Playtest Participant &
    Sports Gaming Enthusiast", reads as an entry title, not a bullet."""
    return len(line.split()) <= 10 and not line.rstrip().endswith((".", "!", "?"))


def generate_resume_pdf_in_default_directory(
    resume: Dict[str, Any],
    filename: str = "tailored_resume.pdf",
) -> Path:
    """
    Generate a resume PDF inside data/generated/.
    """

    output_path = DEFAULT_OUTPUT_DIR / filename

    return generate_resume_pdf(
        resume=resume,
        output_path=output_path,
    )