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

# Every resume is one page. Below MIN_FILL_LEVEL the layout gets compact
# (smaller text, tighter spacing and margins) down to COMPACT_FLOOR, where
# body text is still about 7.8 pt. Only if that is not enough is content
# trimmed (see fit_resume_to_one_page).
COMPACT_FLOOR = -2.0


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
    """(font scale, spacing scale) for a fill level in [-2, 1]."""
    if level >= 0:
        return 1 + 0.22 * level, 1 + 1.2 * level
    if level >= MIN_FILL_LEVEL:
        return 1 + 0.12 * level, 1 + 0.45 * level
    # Compact range: from (0.88, 0.55) at -1 to (0.82, 0.30) at -2.
    extra = min(1.0, MIN_FILL_LEVEL - level)
    return 0.88 - 0.06 * extra, 0.55 - 0.25 * extra


def _margins(level: float) -> tuple[float, float]:
    """(side, top/bottom) margins in inches; tighter in the compact range."""
    if level >= MIN_FILL_LEVEL:
        return 0.65, 0.55
    extra = min(1.0, MIN_FILL_LEVEL - level)
    return 0.65 - 0.15 * extra, 0.55 - 0.15 * extra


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

    generate_one_page_resume_pdf(resume, output_path)
    return Path(output_path)


def generate_one_page_resume_pdf(
    resume: Dict[str, Any],
    output_path: str | Path,
) -> List[str]:
    """Write a one-page PDF; returns what had to be left out (usually [])."""

    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)

    fitted, level, removed = fit_resume_to_one_page(resume)

    _render(fitted, level, str(output))

    return removed


def _make_document(
    target,
    resume: Dict[str, Any],
    level: float = 0.0,
) -> SimpleDocTemplate:
    side, top = _margins(level)
    return SimpleDocTemplate(
        target,
        pagesize=LETTER,
        rightMargin=side * inch,
        leftMargin=side * inch,
        topMargin=top * inch,
        bottomMargin=top * inch,
        title="Tailored Resume",
        author=_clean_text(_get_value(resume, "name", "")),
    )


def _render(resume: Dict[str, Any], level: float, target) -> int:
    """Draw the resume at a fill level; returns the page count."""
    document = _make_document(target, resume, level)
    document.build(_build_story(resume, _build_styles(level)))
    return document.page


def _best_fill_level(resume: Dict[str, Any]) -> float | None:
    """
    Largest fill level that fits on one page, or None when the resume does
    not fit even at COMPACT_FLOOR.
    """
    if _render(resume, MAX_FILL_LEVEL, BytesIO()) <= 1:
        return MAX_FILL_LEVEL

    if _render(resume, COMPACT_FLOOR, BytesIO()) > 1:
        return None

    low, high = COMPACT_FLOOR, MAX_FILL_LEVEL  # low fits, high does not
    for _ in range(FILL_SEARCH_STEPS):
        middle = (low + high) / 2
        if _render(resume, middle, BytesIO()) <= 1:
            low = middle
        else:
            high = middle

    return low


# ------------------------------------------------------------------
# Trimming (only when even the compact layout needs a second page)
# ------------------------------------------------------------------
# Least important content goes first. Each step removes one item and
# returns a description of it, or None when it has nothing to remove.
# Text is only ever removed, never rewritten.

ANSWERS_HEADING = "Additional Qualifications"


def _copy(resume: Dict[str, Any]) -> Dict[str, Any]:
    import copy
    return copy.deepcopy(dict(resume))


def _trim_extra_section_line(resume, answers: bool, minimum: int):
    """Last line of the longest copied section (or of the answers section)
    that still has more than `minimum` lines."""
    sections = [
        section
        for section in _as_list(resume.get("additional_sections", []))
        if isinstance(section, dict)
        and (section.get("heading") == ANSWERS_HEADING) == answers
        and len(_as_list(section.get("lines", []))) > minimum
    ]
    if not sections:
        return None
    section = max(sections, key=lambda item: len(_as_list(item.get("lines", []))))
    lines = _as_list(section.get("lines", []))
    removed = lines.pop()
    section["lines"] = lines
    if not lines:
        resume["additional_sections"] = [
            item for item in _as_list(resume.get("additional_sections", []))
            if item is not section
        ]
    return f'{section.get("heading", "Section")}: "{_clean_text(removed)}"'


def _trim_last_project(resume, minimum: int):
    projects = _as_list(resume.get("projects", []))
    if len(projects) > minimum:
        removed = projects.pop()
        resume["projects"] = projects
        name = _get_value(removed, "name", "") if isinstance(removed, dict) else removed
        return f'Project: "{_clean_text(name)}"'
    return None


def _trim_job_bullet(resume, minimum: int):
    """Last bullet of the job with the most bullets above `minimum`."""
    candidates = []
    for job in _as_list(resume.get("experience", [])):
        if not isinstance(job, dict):
            continue
        count = len(_as_list(job.get("responsibilities", []))) + len(
            _as_list(job.get("achievements", []))
        )
        if count > minimum:
            candidates.append((count, job))
    if not candidates:
        return None
    # Ties go to the later (usually older) job.
    best = max(count for count, _ in candidates)
    job = [job for count, job in candidates if count == best][-1]
    for field in ("achievements", "responsibilities"):
        values = _as_list(job.get(field, []))
        if values:
            removed = values.pop()
            job[field] = values
            title = _clean_text(job.get("title", "") or job.get("job_title", ""))
            return f'{title or "Experience"}: "{_clean_text(removed)}"'
    return None


def _trim_skill(resume, minimum: int):
    skills = _as_list(resume.get("skills", []))
    if len(skills) > minimum:
        removed = skills.pop()
        resume["skills"] = skills
        return f'Skill: "{_clean_text(removed)}"'
    return None


def _trim_education_detail(resume):
    for item in reversed(_as_list(resume.get("education", []))):
        if isinstance(item, dict) and _as_list(item.get("details", [])):
            details = _as_list(item.get("details", []))
            removed = details.pop()
            item["details"] = details
            return f'Education detail: "{_clean_text(removed)}"'
    return None


def _trim_summary_sentence(resume):
    import re
    key = "professional_summary" if resume.get("professional_summary") else "summary"
    sentences = [
        part for part in re.split(r"(?<=[.!?])\s+", _clean_text(resume.get(key, ""))) if part
    ]
    if len(sentences) > 2:
        removed = sentences.pop()
        resume[key] = " ".join(sentences)
        return f'Summary sentence: "{removed}"'
    return None


# Stages, least harmful first. Within a stage, steps take turns, so long
# lists are shortened evenly instead of one section disappearing while
# another keeps everything.
_TRIM_STAGES = (
    (lambda r: _trim_job_bullet(r, 6), lambda r: _trim_skill(r, 20)),
    (lambda r: _trim_extra_section_line(r, answers=False, minimum=3),
     lambda r: _trim_last_project(r, 2)),
    (lambda r: _trim_job_bullet(r, 4),),
    (lambda r: _trim_extra_section_line(r, answers=False, minimum=1),
     lambda r: _trim_last_project(r, 1)),
    (lambda r: _trim_job_bullet(r, 2), lambda r: _trim_skill(r, 12),
     _trim_education_detail),
    (lambda r: _trim_extra_section_line(r, answers=False, minimum=0),),
    (lambda r: _trim_extra_section_line(r, answers=True, minimum=1),),
    (lambda r: _trim_job_bullet(r, 1),),
    (_trim_summary_sentence,),
)


def _next_trim(resume) -> str | None:
    """Remove one item from the first stage that still has something."""
    for stage in _TRIM_STAGES:
        turn = resume.setdefault("_trim_turn", {}).get(id(stage), 0)
        for offset in range(len(stage)):
            step = stage[(turn + offset) % len(stage)]
            removed = step(resume)
            if removed:
                resume["_trim_turn"][id(stage)] = turn + offset + 1
                return removed
    return None


MAX_TRIMS = 200


def fit_resume_to_one_page(
    resume: Dict[str, Any],
) -> tuple[Dict[str, Any], float, List[str]]:
    """(resume that fits one page, fill level, descriptions of removed items)."""

    level = _best_fill_level(resume)
    if level is not None:
        return resume, level, []

    trimmed = _copy(resume)
    removed: List[str] = []

    for _ in range(MAX_TRIMS):
        step_removed = _next_trim(trimmed)
        if not step_removed:
            break   # nothing left that may be trimmed
        removed.append(step_removed)
        if _render(trimmed, COMPACT_FLOOR, BytesIO()) <= 1:
            trimmed.pop("_trim_turn", None)
            level = _best_fill_level(trimmed)
            return trimmed, (COMPACT_FLOOR if level is None else level), removed

    # Should not happen for a real resume: draw at the floor anyway.
    trimmed.pop("_trim_turn", None)
    return trimmed, COMPACT_FLOOR, removed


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

        for index, line in enumerate(lines):
            following = lines[index + 1] if index + 1 < len(lines) else ""
            if _is_entry_title(line, following):
                story.append(_paragraph(line, styles["job_title"]))
            else:
                story.append(_bullet(line, styles["bullet"]))

    return story


def _is_short_line(line: str) -> bool:
    return len(line.split()) <= 10 and not line.rstrip().endswith((".", "!", "?"))


def _is_entry_title(line: str, following: str = "") -> bool:
    """A short line followed by a longer detail line, e.g. "EA Playtest
    Participant & Sports Gaming Enthusiast" + its description, is an entry
    title. A list of short items ("Playing cricket", "Travelling") is a
    bulleted list."""
    return _is_short_line(line) and bool(following) and not _is_short_line(following)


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