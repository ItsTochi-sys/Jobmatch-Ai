import json
import re

from ai.qwen import ask_qwen
from ai.schemas import ResumeProfile
from resume.section_parser import (
    parse_additional_sections,
    parse_resume_sections,
)


SYSTEM_INSTRUCTIONS = """
You are a strict resume data extraction engine.

Your ONLY job is to extract factual information that is explicitly
present in the supplied resume section.

CRITICAL RULES:

1. NEVER invent information.
2. NEVER rewrite information.
3. NEVER embellish information.
4. NEVER add metrics that are not present.
5. NEVER add skills that are not explicitly present.
6. NEVER infer a skill from a job title.
7. NEVER infer a responsibility from a job title.
8. NEVER infer an achievement.
9. NEVER invent project names.
10. NEVER convert employment into projects.
11. NEVER convert projects into employment.
12. NEVER convert education into employment.
13. NEVER convert training into professional employment.
14. Preserve names exactly whenever possible.
15. Preserve job titles exactly whenever possible.
16. Preserve employer names exactly whenever possible.
17. Preserve dates exactly whenever possible.
18. Preserve locations exactly whenever possible.
19. Preserve factual responsibility wording.
20. Preserve factual achievement wording.
21. Extract individual skills separately.
22. If information is missing, return an empty string or empty list.
23. Do not provide recommendations.
24. Do not evaluate the candidate.
25. Do not improve grammar.
26. Do not summarize.
27. Do not interpret.
28. Return ONLY valid JSON.
"""


def _extract_json(text: str) -> dict:
    """
    Extract the first JSON object from the model response.
    """

    text = text.strip()

    if text.startswith("```"):
        text = re.sub(
            r"^```(?:json)?\s*",
            "",
            text,
            flags=re.IGNORECASE,
        )

        text = re.sub(
            r"\s*```$",
            "",
            text,
        )

    start = text.find("{")
    end = text.rfind("}")

    if start == -1 or end == -1:
        raise ValueError(
            "Qwen did not return a JSON object."
        )

    json_text = text[start:end + 1]

    try:
        return json.loads(json_text)

    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Qwen returned invalid JSON: {exc}"
        ) from exc


def _ensure_list(value):
    """
    Convert common LLM list mistakes into a Python list.
    """

    if value is None:
        return []

    if isinstance(value, list):
        return value

    if isinstance(value, str):

        value = value.strip()

        if not value:
            return []

        return [value]

    return [str(value)]


# Keys the model uses for the main text when it returns an object instead
# of a plain string, e.g. {"language": "English", "proficiency": "Fluent"}.
_ITEM_NAME_KEYS = (
    "name", "language", "skill", "title", "value", "url", "link", "keyword",
)


def _item_to_text(item) -> str:
    """One list entry as text. {"language": "English", "proficiency":
    "Fluent"} -> "English (Fluent)"; {"name": "Maya"} -> "Maya"."""

    if item is None:
        return ""

    if isinstance(item, dict):
        values = {
            key: _item_to_text(value)
            for key, value in item.items()
        }
        name_key = next(
            (key for key in _ITEM_NAME_KEYS if values.get(key)),
            None,
        )
        if name_key is None:
            name_key = next((key for key, value in values.items() if value), None)
        if name_key is None:
            return ""
        details = [
            value for key, value in values.items()
            if key != name_key and value
        ]
        name = values[name_key]
        return f"{name} ({', '.join(details)})" if details else name

    if isinstance(item, (list, tuple)):
        return ", ".join(text for text in map(_item_to_text, item) if text)

    return str(item).strip()


def _ensure_string_list(value) -> list:
    """Like _ensure_list, but every entry is a non-empty string."""

    texts = [_item_to_text(item) for item in _ensure_list(value)]
    return [text for text in texts if text]


def _normalize_profile_data(data: dict) -> dict:
    """
    Normalize common LLM formatting mistakes before Pydantic validation.
    """

    if not isinstance(data, dict):
        raise ValueError(
            "Qwen returned JSON, but the top-level value "
            "was not an object."
        )

    # ---------------------------------------------------------
    # Top-level fields
    # ---------------------------------------------------------

    for field in [
        "skills",
        "languages",
        "portfolio_links",
        "extracted_keywords",
    ]:
        data[field] = _ensure_string_list(
            data.get(field, [])
        )

    # ---------------------------------------------------------
    # Contact
    # ---------------------------------------------------------

    if not isinstance(
        data.get("contact"),
        dict,
    ):
        data["contact"] = {}

    # ---------------------------------------------------------
    # Experience
    # ---------------------------------------------------------

    experience = data.get(
        "experience",
        [],
    )

    if not isinstance(
        experience,
        list,
    ):
        experience = [experience]

    normalized_experience = []

    for item in experience:

        if not isinstance(
            item,
            dict,
        ):
            continue

        item["responsibilities"] = _ensure_string_list(
            item.get(
                "responsibilities",
                [],
            )
        )

        item["achievements"] = _ensure_string_list(
            item.get(
                "achievements",
                [],
            )
        )

        normalized_experience.append(
            item
        )

    data["experience"] = normalized_experience

    # ---------------------------------------------------------
    # Education
    # ---------------------------------------------------------

    education = data.get(
        "education",
        [],
    )

    if not isinstance(
        education,
        list,
    ):
        education = [education]

    normalized_education = []

    for item in education:

        if not isinstance(
            item,
            dict,
        ):
            continue

        item["details"] = _ensure_string_list(
            item.get(
                "details",
                [],
            )
        )

        normalized_education.append(
            item
        )

    data["education"] = normalized_education

    # ---------------------------------------------------------
    # Projects
    # ---------------------------------------------------------

    projects = data.get(
        "projects",
        [],
    )

    if not isinstance(
        projects,
        list,
    ):
        projects = [projects]

    normalized_projects = []

    for item in projects:

        if not isinstance(
            item,
            dict,
        ):
            continue

        item["skills"] = _ensure_string_list(
            item.get(
                "skills",
                [],
            )
        )

        item["tools"] = _ensure_string_list(
            item.get(
                "tools",
                [],
            )
        )

        normalized_projects.append(
            item
        )

    data["projects"] = normalized_projects

    # ---------------------------------------------------------
    # Certifications
    # ---------------------------------------------------------

    certifications = data.get(
        "certifications",
        [],
    )

    if not isinstance(
        certifications,
        list,
    ):
        certifications = [certifications]

    normalized_certifications = []

    for item in certifications:

        if not isinstance(
            item,
            dict,
        ):
            continue

        normalized_certifications.append(
            item
        )

    data["certifications"] = (
        normalized_certifications
    )

    return data


def _extract_contact(header_text: str) -> dict:
    """
    Extract contact information from the resume header.
    """

    prompt = f"""
{SYSTEM_INSTRUCTIONS}

Extract ONLY contact information from this resume header.

Return exactly this JSON structure:

{{
  "name": "",
  "email": "",
  "phone": "",
  "location": "",
  "linkedin": "",
  "portfolio": ""
}}

Rules:

- Copy the name exactly.
- Copy the email exactly.
- Copy the phone number exactly.
- Copy the location exactly.
- Only return LinkedIn if explicitly present.
- Only return a portfolio URL if explicitly present.
- Do not infer missing information.

HEADER:

---------------- HEADER START ----------------

{header_text}

----------------- HEADER END -----------------

Return ONLY JSON.
"""

    response = ask_qwen(prompt)

    return _extract_json(
        response
    )


def _extract_summary(summary_text: str) -> str:
    """
    Extract the summary without rewriting it.
    """

    if not summary_text.strip():
        return ""

    prompt = f"""
{SYSTEM_INSTRUCTIONS}

Extract the professional summary exactly as written.

Do NOT rewrite it.

Return exactly:

{{
  "summary": ""
}}

SUMMARY:

{summary_text}

Return ONLY JSON.
"""

    response = ask_qwen(prompt)

    data = _extract_json(
        response
    )

    return str(
        data.get(
            "summary",
            "",
        )
    ).strip()


def _extract_skills(skills_text: str) -> list:
    """
    Extract individual explicit skills.
    """

    if not skills_text.strip():
        return []

    prompt = f"""
{SYSTEM_INSTRUCTIONS}

Extract every individual skill explicitly present
in this skills section.

IMPORTANT:

The resume may group skills under categories.

For example:

Administrative Support:
Office Operations, Calendar Support, Event Coordination

You MUST return:

[
  "Office Operations",
  "Calendar Support",
  "Event Coordination"
]

Do NOT return the category itself as a skill.

Do NOT combine multiple skills into one item.

Do NOT invent skills.

Return exactly:

{{
  "skills": []
}}

SKILLS:

---------------- SKILLS START ----------------

{skills_text}

----------------- SKILLS END -----------------

Return ONLY JSON.
"""

    response = ask_qwen(prompt)

    data = _extract_json(
        response
    )

    return _ensure_list(
        data.get(
            "skills",
            [],
        )
    )


def _extract_experience(experience_text: str) -> list:
    """
    Extract professional employment entries.
    """

    if not experience_text.strip():
        return []

    prompt = f"""
{SYSTEM_INSTRUCTIONS}

Extract every professional employment entry from this
experience section.

IMPORTANT:

Each employer must be a separate experience object.

For example, if the resume contains:

Company A
Role | Dates
...

Company B
Role | Dates
...

Return TWO separate objects.

Do NOT merge employers.

Do NOT create an employer called "Employee".

Do NOT use the word "Employee" as a company unless the
resume explicitly says that is the employer name.

For each job:

company:
Exact employer/company name.

role:
Exact job title or titles.

location:
Exact location.

dates:
Exact dates.

responsibilities:
Only responsibilities explicitly stated.

achievements:
Only achievements explicitly stated.

Do not rewrite responsibilities.

Do not turn descriptions into stronger claims.

Return exactly:

{{
  "experience": []
}}

EXPERIENCE:

---------------- EXPERIENCE START ----------------

{experience_text}

----------------- EXPERIENCE END -----------------

Return ONLY JSON.
"""

    response = ask_qwen(prompt)

    data = _extract_json(
        response
    )

    return _ensure_list(
        data.get(
            "experience",
            [],
        )
    )


def _extract_education(education_text: str) -> list:
    """
    Extract educational institutions and programs.
    """

    if not education_text.strip():
        return []

    prompt = f"""
{SYSTEM_INSTRUCTIONS}

Extract every education entry from this education section.

For each entry identify:

institution:
Exact institution name.

program:
Exact degree, diploma, certificate, or program name.

location:
Exact location.

dates:
Exact dates.

details:
Only factual details explicitly written.

IMPORTANT:

Do not turn parenthetical descriptions into invented
program names.

Do not infer a program from an institution.

Do not convert education into work experience.

Return exactly:

{{
  "education": []
}}

EDUCATION:

---------------- EDUCATION START ----------------

{education_text}

----------------- EDUCATION END -----------------

Return ONLY JSON.
"""

    response = ask_qwen(prompt)

    data = _extract_json(
        response
    )

    return _ensure_list(
        data.get(
            "education",
            [],
        )
    )


def _extract_projects(projects_text: str) -> list:
    """
    Extract explicitly labeled projects.
    """

    if not projects_text.strip():
        return []

    prompt = f"""
{SYSTEM_INSTRUCTIONS}

Extract only projects explicitly presented as projects
in this section.

Do not invent projects.

For each project:

name:
Exact project name.

description:
Only explicitly stated description.

skills:
Only explicitly listed skills.

tools:
Only explicitly listed tools.

link:
Only explicitly listed project link.

Return exactly:

{{
  "projects": []
}}

PROJECTS:

---------------- PROJECTS START ----------------

{projects_text}

----------------- PROJECTS END -----------------

Return ONLY JSON.
"""

    response = ask_qwen(prompt)

    data = _extract_json(
        response
    )

    return _ensure_list(
        data.get(
            "projects",
            [],
        )
    )


def _extract_certifications(
    certifications_text: str,
) -> list:
    """
    Extract explicit certifications.
    """

    if not certifications_text.strip():
        return []

    prompt = f"""
{SYSTEM_INSTRUCTIONS}

Extract only certifications explicitly listed.

Return:

{{
  "certifications": []
}}

Each certification should contain:

name
issuer
date

Do not invent issuers or dates.

CERTIFICATIONS:

{certifications_text}

Return ONLY JSON.
"""

    response = ask_qwen(prompt)

    data = _extract_json(
        response
    )

    return _ensure_list(
        data.get(
            "certifications",
            [],
        )
    )


def _extract_languages(
    languages_text: str,
) -> list:
    """
    Extract explicitly listed languages.
    """

    if not languages_text.strip():
        return []

    prompt = f"""
{SYSTEM_INSTRUCTIONS}

Extract every explicitly listed language.

Return:

{{
  "languages": []
}}

LANGUAGES:

{languages_text}

Return ONLY JSON.
"""

    response = ask_qwen(prompt)

    data = _extract_json(
        response
    )

    return _ensure_list(
        data.get(
            "languages",
            [],
        )
    )


def _extract_links(
    header_text: str,
    resume_text: str,
) -> list:
    """
    Extract visible professional links using deterministic
    URL detection rather than asking the model to invent them.
    """

    combined_text = (
        header_text
        + "\n"
        + resume_text
    )

    urls = re.findall(
        r"https?://[^\s<>()]+",
        combined_text,
        flags=re.IGNORECASE,
    )

    cleaned = []

    for url in urls:

        url = url.rstrip(
            ".,;:)]}"
        )

        if url not in cleaned:
            cleaned.append(url)

    return cleaned


def _extract_keywords_deterministic(
    resume_text: str,
    skills: list,
) -> list:
    """
    Build initial keywords from explicitly extracted skills.

    We intentionally do not ask Qwen to invent keywords yet.
    """

    keywords = []

    for skill in skills:

        skill = str(skill).strip()

        if skill and skill not in keywords:
            keywords.append(skill)

    # Add explicitly visible technical/product terms
    # from the resume without generating new information.

    known_terms = [
        "Microsoft Office 365",
        "Google Workspace",
    ]

    lower_text = resume_text.lower()

    for term in known_terms:

        if term.lower() in lower_text:
            if term not in keywords:
                keywords.append(term)

    return keywords


def extract_resume_profile(
    resume_text: str,
) -> ResumeProfile:
    """
    Extract a structured resume profile by processing
    individual resume sections separately.
    """

    if not resume_text or not resume_text.strip():
        raise ValueError(
            "Resume text is empty."
        )

    sections = parse_resume_sections(
        resume_text
    )

    header_text = sections.get(
        "header",
        "",
    )

    summary_text = sections.get(
        "summary",
        "",
    )

    skills_text = sections.get(
        "skills",
        "",
    )

    experience_text = sections.get(
        "experience",
        "",
    )

    education_text = sections.get(
        "education",
        "",
    )

    projects_text = sections.get(
        "projects",
        "",
    )

    certifications_text = sections.get(
        "certifications",
        "",
    )

    languages_text = sections.get(
        "languages",
        "",
    )

    # ---------------------------------------------------------
    # Extract each section independently.
    # ---------------------------------------------------------

    contact = _extract_contact(
        header_text
    )

    summary = _extract_summary(
        summary_text
    )

    skills = _extract_skills(
        skills_text
    )

    experience = _extract_experience(
        experience_text
    )

    education = _extract_education(
        education_text
    )

    projects = _extract_projects(
        projects_text
    )

    certifications = _extract_certifications(
        certifications_text
    )

    languages = _extract_languages(
        languages_text
    )

    portfolio_links = _extract_links(
        header_text,
        resume_text,
    )

    extracted_keywords = (
        _extract_keywords_deterministic(
            resume_text,
            skills,
        )
    )

    # ---------------------------------------------------------
    # Build final profile.
    # ---------------------------------------------------------

    data = {
        "contact": contact,
        "summary": summary,
        "skills": skills,
        "experience": experience,
        "education": education,
        "projects": projects,
        "certifications": certifications,
        "languages": languages,
        "portfolio_links": portfolio_links,
        "extracted_keywords": extracted_keywords,
    }

    data = _normalize_profile_data(
        data
    )

    # Sections with headings the extractor does not structure are kept
    # word for word, so matching and the tailored resume can use them.
    data["additional_sections"] = parse_additional_sections(
        resume_text
    )

    try:

        return ResumeProfile.model_validate(
            data
        )

    except Exception as exc:

        # The resume's content is left out on purpose: this message can
        # reach logs and must not carry a visitor's personal details.
        problems = "; ".join(
            f"{'.'.join(str(part) for part in error.get('loc', ()))}: "
            f"{error.get('msg', '')}"
            for error in getattr(exc, "errors", lambda: [])()
        ) or type(exc).__name__
        raise ValueError(
            "Extracted resume data could not be "
            f"converted into ResumeProfile: {problems}"
        ) from exc


def analyze_extraction_quality(
    profile: ResumeProfile,
    resume_text: str,
) -> dict:
    """
    Perform deterministic extraction-quality checks.
    """

    warnings = []
    checks = []

    # ---------------------------------------------------------
    # Contact
    # ---------------------------------------------------------

    if profile.contact.name:

        checks.append(
            "Candidate name detected."
        )

    else:

        warnings.append(
            "Candidate name was not detected."
        )

    if profile.contact.email:

        checks.append(
            "Email detected."
        )

    else:

        warnings.append(
            "Email address was not detected."
        )

    # ---------------------------------------------------------
    # Skills
    # ---------------------------------------------------------

    skill_count = len(
        profile.skills
    )

    if skill_count == 0:

        warnings.append(
            "No skills were extracted."
        )

    elif skill_count < 8:

        warnings.append(
            f"Only {skill_count} individual skills "
            "were extracted. The resume may contain "
            "additional skills."
        )

    else:

        checks.append(
            f"{skill_count} individual skills detected."
        )

    # ---------------------------------------------------------
    # Experience
    # ---------------------------------------------------------

    experience_count = len(
        profile.experience
    )

    if experience_count == 0:

        warnings.append(
            "No professional experience entries "
            "were extracted."
        )

    else:

        checks.append(
            f"{experience_count} experience entries detected."
        )

    # ---------------------------------------------------------
    # Education
    # ---------------------------------------------------------

    education_count = len(
        profile.education
    )

    if education_count == 0:

        warnings.append(
            "No education entries were extracted."
        )

    else:

        checks.append(
            f"{education_count} education entries detected."
        )

    # ---------------------------------------------------------
    # Projects
    # ---------------------------------------------------------

    project_count = len(
        profile.projects
    )

    if project_count > 0:

        checks.append(
            f"{project_count} project entries detected."
        )

    # ---------------------------------------------------------
    # Certifications
    # ---------------------------------------------------------

    certification_count = len(
        profile.certifications
    )

    if certification_count > 0:

        checks.append(
            f"{certification_count} certification(s) detected."
        )

    # ---------------------------------------------------------
    # Links
    # ---------------------------------------------------------

    link_count = len(
        profile.portfolio_links
    )

    if link_count > 0:

        checks.append(
            f"{link_count} professional link(s) detected."
        )

    # ---------------------------------------------------------
    # Resume text
    # ---------------------------------------------------------

    character_count = len(
        resume_text.strip()
    )

    if character_count < 1000:

        warnings.append(
            "Very little resume text was extracted. "
            "The document may be scanned, incomplete, "
            "or difficult to parse."
        )

    else:

        checks.append(
            f"{character_count:,} resume characters extracted."
        )

    # ---------------------------------------------------------
    # Status
    # ---------------------------------------------------------

    if len(warnings) == 0:

        status = "good"

    elif len(warnings) <= 2:

        status = "review"

    else:

        status = "likely_incomplete"

    return {
        "status": status,
        "warnings": warnings,
        "checks": checks,
        "skill_count": skill_count,
        "experience_count": experience_count,
        "education_count": education_count,
        "project_count": project_count,
        "certification_count": certification_count,
        "portfolio_link_count": link_count,
        "extracted_character_count": character_count,
    }


if __name__ == "__main__":

    print(
        "This module is imported by the application "
        "and requires a resume file."
    )