import json
import re
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from ai.qwen import ask_qwen


# ============================================================
# GENERATED RESUME SCHEMAS
# ============================================================

class ResumeContact(BaseModel):
    name: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    linkedin: str = ""
    portfolio: str = ""


class ResumeExperience(BaseModel):
    job_title: str = ""
    company: str = ""
    location: str = ""
    dates: str = ""
    responsibilities: List[str] = Field(default_factory=list)
    achievements: List[str] = Field(default_factory=list)
    tools: List[str] = Field(default_factory=list)


class ResumeEducation(BaseModel):
    degree: str = ""
    institution: str = ""
    location: str = ""
    dates: str = ""
    details: List[str] = Field(default_factory=list)


class ResumeProject(BaseModel):
    name: str = ""
    description: str = ""
    skills: List[str] = Field(default_factory=list)
    tools: List[str] = Field(default_factory=list)
    link: str = ""


class GeneratedResume(BaseModel):
    contact: ResumeContact = Field(default_factory=ResumeContact)
    professional_summary: str = ""
    skills: List[str] = Field(default_factory=list)
    experience: List[ResumeExperience] = Field(default_factory=list)
    education: List[ResumeEducation] = Field(default_factory=list)
    certifications: List[str] = Field(default_factory=list)
    projects: List[ResumeProject] = Field(default_factory=list)


# ============================================================
# GENERAL HELPERS
# ============================================================

def _collect_strings(value: Any) -> List[str]:
    results: List[str] = []

    if isinstance(value, str):
        cleaned = value.strip()
        if cleaned:
            results.append(cleaned)

    elif isinstance(value, list):
        for item in value:
            results.extend(_collect_strings(item))

    elif isinstance(value, dict):
        for item in value.values():
            results.extend(_collect_strings(item))

    return results


def _normalize_text(value: str) -> str:
    value = value.lower()

    replacements = {
        "’": "'",
        "–": "-",
        "—": "-",
        "&": " and ",
    }

    for old, new in replacements.items():
        value = value.replace(old, new)

    # Keep only alphanumeric characters and a few meaningful
    # resume tokens. Punctuation such as periods and commas
    # must NOT remain attached to words.
    value = re.sub(
        r"[^a-z0-9+#/\- ]+",
        " ",
        value,
    )

    value = re.sub(
        r"\s+",
        " ",
        value,
    )

    return value.strip()


def _token_set(value: str) -> set:
    normalized = _normalize_text(value)

    if not normalized:
        return set()

    return set(normalized.split())


def _contains_core_terms(
    generated: str,
    source: str,
    minimum_overlap: int = 1,
) -> bool:

    generated_tokens = _token_set(generated)
    source_tokens = _token_set(source)

    if not generated_tokens or not source_tokens:
        return False

    overlap = generated_tokens.intersection(
        source_tokens
    )

    return len(overlap) >= minimum_overlap


def _source_text(value: Any) -> str:
    return " ".join(
        _collect_strings(value)
    )


def _values_from_keys(
    item: Dict[str, Any],
    keys: List[str],
) -> List[str]:

    values = []

    for key in keys:
        value = item.get(key)

        if isinstance(value, str):
            if value.strip():
                values.append(value.strip())

        elif isinstance(value, list):
            for entry in value:
                if isinstance(entry, str):
                    if entry.strip():
                        values.append(entry.strip())

    return values


# ============================================================
# CANDIDATE FACTS
# ============================================================

def _is_affirmative_candidate_response(response: Any) -> bool:
    """
    Accept short affirmative answers and clearly affirmative first-person
    statements. Reject negative, uncertain, empty, and unrecognized answers.
    This validates answer polarity; it does not independently verify a claim.
    """
    if not isinstance(response, str):
        return False

    text = " ".join(response.strip().casefold().split())
    if not text:
        return False

    if text in {"yes", "y", "true", "affirmative", "confirmed"}:
        return True

    # Fail closed when wording contains clear negation or uncertainty.
    negative_or_uncertain = (
        " never ",
        " not ",
        " don't ",
        " do not ",
        " doesn't ",
        " does not ",
        " didn't ",
        " did not ",
        " haven't ",
        " have not ",
        " hasn't ",
        " has not ",
        " can't ",
        " cannot ",
        " couldn't ",
        " could not ",
        " unsure",
        " uncertain",
        " maybe",
        "not sure",
        "don't know",
        "do not know",
        "not applicable",
    )
    padded = f" {text} "
    if any(marker in padded for marker in negative_or_uncertain):
        return False

    affirmative_starts = (
        "i used ",
        "i have used ",
        "i worked with ",
        "i have worked with ",
        "i have experience with ",
        "i have experience in ",
        "i have handled ",
        "i handled ",
        "i managed ",
        "i have managed ",
        "i prepared ",
        "i have prepared ",
        "i maintained ",
        "i have maintained ",
        "i supported ",
        "i have supported ",
        "i completed ",
        "i have completed ",
        "i administered ",
        "i have administered ",
        "i created ",
        "i have created ",
        "i was responsible for ",
        "i am experienced with ",
        "i am experienced in ",
        "i can use ",
        "i can operate ",
        "i can perform ",
    )
    return text.startswith(affirmative_starts)


def _build_candidate_facts(
    resume_profile: Dict[str, Any],
    candidate_profile: Optional[Dict[str, Any]],
) -> Dict[str, Any]:

    candidate_facts = {
        "contact": resume_profile.get(
            "contact",
            {},
        ),
        "summary": resume_profile.get(
            "summary",
            "",
        ),
        "skills": resume_profile.get(
            "skills",
            [],
        ),
        "experience": resume_profile.get(
            "experience",
            [],
        ),
        "education": resume_profile.get(
            "education",
            [],
        ),
        "certifications": resume_profile.get(
            "certifications",
            [],
        ),
        "projects": resume_profile.get(
            "projects",
            [],
        ),
        # Sections kept word for word (e.g. "Franchise & Community
        # Engagement"); facts the summary may draw on.
        "additional_sections": resume_profile.get(
            "additional_sections",
            [],
        ),
        "candidate_verified_evidence": [],
    }

    if candidate_profile:
        for item in candidate_profile.get(
            "candidate_provided_evidence",
            [],
        ):
            if not isinstance(item, dict):
                continue

            if item.get(
                "verified_by_candidate"
            ) is not True:
                continue

            response = item.get("candidate_response")
            if not _is_affirmative_candidate_response(response):
                continue

            candidate_facts[
                "candidate_verified_evidence"
            ].append(
                {
                    "requirement_id": item.get(
                        "requirement_id",
                        "",
                    ),
                    "candidate_response": item.get(
                        "candidate_response",
                        "",
                    ),
                    "evidence": item.get(
                        "evidence",
                        [],
                    ),
                }
            )

    return candidate_facts


# ============================================================
# SUPPORTED REQUIREMENTS
# ============================================================

def _build_supported_requirements(
    match_result: Optional[Dict[str, Any]],
) -> List[Dict[str, Any]]:

    if not match_result:
        return []

    supported = []

    for status in (
        "matched",
        "partial",
    ):

        items = match_result.get(
            status,
            [],
        )

        if not isinstance(items, list):
            continue

        for item in items:
            if not isinstance(item, dict):
                continue

            evidence = item.get(
                "evidence",
                [],
            )

            if not isinstance(evidence, list):
                evidence = []

            supported.append(
                {
                    "requirement_id": str(
                        item.get(
                            "requirement_id",
                            "",
                        )
                    ).strip(),
                    "requirement": str(
                        item.get(
                            "requirement",
                            "",
                        )
                    ).strip(),
                    "category": str(
                        item.get(
                            "category",
                            "",
                        )
                    ).strip(),
                    "status": str(
                        item.get(
                            "status",
                            status,
                        )
                    ).strip().upper(),
                    "importance": str(
                        item.get(
                            "importance",
                            "",
                        )
                    ).strip(),
                    "evidence": [
                        str(value).strip()
                        for value in evidence
                        if isinstance(value, str)
                        and value.strip()
                    ],
                }
            )

    return supported


# ============================================================
# JOB PRIORITIES
# ============================================================

def _build_job_priorities(
    job_profile: Dict[str, Any],
    match_result: Optional[Dict[str, Any]],
) -> Dict[str, Any]:

    return {
        "job_title": job_profile.get(
            "job_title",
            "",
        ),
        "company": job_profile.get(
            "company",
            "",
        ),
        "location": job_profile.get(
            "location",
            "",
        ),
        "supported_requirements": (
            _build_supported_requirements(
                match_result
            )
        ),
    }


# ============================================================
# GENERATION CONTEXT
# ============================================================

def build_generation_context(
    resume_profile: Dict[str, Any],
    job_profile: Dict[str, Any],
    candidate_profile: Optional[Dict[str, Any]] = None,
    match_result: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:

    return {
        "candidate_facts": _build_candidate_facts(
            resume_profile,
            candidate_profile,
        ),
        "job_priorities": _build_job_priorities(
            job_profile,
            match_result,
        ),
    }


# ============================================================
# PROMPT
# ============================================================

def build_resume_generation_prompt(
    resume_profile: Dict[str, Any],
    job_profile: Dict[str, Any],
    candidate_profile: Optional[Dict[str, Any]] = None,
    match_result: Optional[Dict[str, Any]] = None,
) -> str:

    context = build_generation_context(
        resume_profile=resume_profile,
        job_profile=job_profile,
        candidate_profile=candidate_profile,
        match_result=match_result,
    )

    candidate_facts_json = json.dumps(
        context["candidate_facts"],
        indent=2,
        ensure_ascii=False,
    )

    job_priorities_json = json.dumps(
        context["job_priorities"],
        indent=2,
        ensure_ascii=False,
    )

    return f"""
You are generating an ATS-friendly resume from verified candidate information.

NON-NEGOTIABLE RULE:

NEVER INVENT OR INFER A CANDIDATE FACT.

The CANDIDATE FACTS section is authoritative.

You may:
- improve grammar;
- reorganize information;
- shorten wording;
- combine supported facts;
- emphasize relevant existing experience;
- emphasize MATCHED job requirements;
- carefully mention PARTIAL requirements using only their supplied evidence.

You may NOT:
- invent employment dates;
- invent job titles;
- invent employers;
- invent responsibilities;
- invent software experience;
- invent certifications;
- invent education;
- invent projects;
- invent achievements;
- invent skills;
- turn a job requirement into a candidate qualification;
- claim a missing requirement;
- claim an unknown requirement;
- increase an experience duration;
- invent accounting duties;
- infer duties merely because the target job asks for them.

The JOB PRIORITIES section contains ONLY requirements already
supported by the deterministic matcher.

MATCHED:
You may emphasize the requirement if supported by candidate facts
or verified candidate evidence.

PARTIAL:
You may mention only the evidence actually provided.
Do NOT claim the missing duration or missing scope.

MISSING and UNKNOWN requirements are deliberately absent.
Do not reconstruct them.

The target job controls relevance and ordering.
It does NOT create candidate qualifications.

============================================================
PROFESSIONAL SUMMARY REQUIREMENTS
============================================================

The professional_summary field MUST NOT be empty.

Write exactly ONE concise professional summary of approximately
2 sentences.

The summary should:
- describe the candidate's actual professional background;
- emphasize 2–4 relevant verified skills;
- emphasize relevant verified experience;
- optionally mention verified education when useful;
- be tailored toward the target role;
- use natural ATS-friendly terminology;
- remain factual.

The summary MUST NOT:
- invent accounting responsibilities;
- claim software experience that is not supported;
- claim years of experience that are not explicitly supported;
- claim missing job requirements;
- claim certifications that do not exist;
- claim a job title that does not exist;
- claim a target-job responsibility merely because it appears in
  the job description.

If there is not enough information for a strong targeted summary,
write a factual general professional summary rather than inventing
details.

============================================================
OUTPUT FORMAT
============================================================

Return ONLY valid JSON.
Do not use Markdown.
Do not add commentary.

Required top-level fields:

{{
  "contact": {{
    "name": "",
    "email": "",
    "phone": "",
    "location": "",
    "linkedin": "",
    "portfolio": ""
  }},
  "professional_summary": "",
  "skills": [],
  "experience": [],
  "education": [],
  "certifications": [],
  "projects": []
}}

Experience objects:

{{
  "job_title": "",
  "company": "",
  "location": "",
  "dates": "",
  "responsibilities": [],
  "achievements": [],
  "tools": []
}}

Education objects:

{{
  "degree": "",
  "institution": "",
  "location": "",
  "dates": "",
  "details": []
}}

Project objects:

{{
  "name": "",
  "description": "",
  "skills": [],
  "tools": [],
  "link": ""
}}

Preserve the candidate's actual job titles.

Do not rename a candidate position to match the target job.

Do not create a Payroll Administrator position unless that exact
position exists in the candidate facts.

Do not create a new employer for candidate-provided evidence.

CANDIDATE FACTS
================

{candidate_facts_json}

JOB PRIORITIES
================

{job_priorities_json}

FINAL SAFETY CHECK:

For every statement:

1. Is it supported by CANDIDATE FACTS?
2. If job-specific, is it supported by MATCHED/PARTIAL evidence?
3. If PARTIAL, am I claiming only what is established?
4. Did I invent a date, title, employer, responsibility, tool,
   skill, certification, education, project, or achievement?

For the professional summary specifically:

5. Does it contain at least two factual sentences?
6. Are its substantive claims supported?
7. Does it avoid unsupported job requirements?

If unsafe, remove the unsupported claim and replace it with a
supported factual statement.

Return JSON only.
""".strip()


# ============================================================
# JSON PARSING
# ============================================================

def _extract_json_object(
    raw_response: str,
) -> Dict[str, Any]:

    text = raw_response.strip()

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

        text = text.strip()

    try:
        parsed = json.loads(text)

        if not isinstance(parsed, dict):
            raise ValueError(
                "Qwen returned JSON that is not an object."
            )

        return parsed

    except json.JSONDecodeError:

        start = text.find("{")
        end = text.rfind("}")

        if start == -1 or end == -1 or end <= start:
            raise ValueError(
                "Qwen did not return a valid JSON object."
            )

        try:
            parsed = json.loads(
                text[start:end + 1]
            )
        except json.JSONDecodeError as exc:
            raise ValueError(
                "Qwen returned malformed JSON."
            ) from exc

        if not isinstance(parsed, dict):
            raise ValueError(
                "Qwen returned JSON that is not an object."
            )

        return parsed


def parse_generated_resume(
    raw_response: str,
) -> GeneratedResume:

    data = _extract_json_object(
        raw_response
    )

    return GeneratedResume.model_validate(
        data
    )


# ============================================================
# CONTACT VALIDATION
# ============================================================

def _validate_contact(
    generated: ResumeContact,
    source: Dict[str, Any],
) -> List[str]:

    errors = []

    source_contact = source.get(
        "contact",
        {},
    )

    for field in (
        "name",
        "email",
        "phone",
        "location",
        "linkedin",
        "portfolio",
    ):

        generated_value = str(
            getattr(
                generated,
                field,
                "",
            )
        ).strip()

        source_value = str(
            source_contact.get(
                field,
                "",
            )
        ).strip()

        if (
            generated_value
            and source_value
            and _normalize_text(
                generated_value
            )
            != _normalize_text(
                source_value
            )
        ):
            errors.append(
                f"Unsupported contact field: {field}"
            )

    return errors


# ============================================================
# EXPERIENCE VALIDATION
# ============================================================

def _experience_title(
    item: Dict[str, Any],
) -> str:

    for key in (
        "job_title",
        "title",
        "role",
        "position",
    ):

        value = item.get(key)

        if isinstance(value, str) and value.strip():
            return value.strip()

    return ""


def _experience_company(
    item: Dict[str, Any],
) -> str:

    for key in (
        "company",
        "employer",
        "organization",
    ):

        value = item.get(key)

        if isinstance(value, str) and value.strip():
            return value.strip()

    return ""


def _experience_dates(
    item: Dict[str, Any],
) -> str:

    for key in (
        "dates",
        "date",
        "employment_dates",
        "period",
    ):

        value = item.get(key)

        if isinstance(value, str) and value.strip():
            return value.strip()

    return ""


def _supported_experience_paraphrase(
    generated_statement: str,
    source_text: str,
) -> bool:
    """
    Narrow phrase equivalences only. Keep the general experience
    overlap threshold unchanged.
    """
    generated_normalized = _normalize_text(generated_statement)
    source_normalized = _normalize_text(source_text)

    equivalents = {
        "handled cash": ("cash handling",),
    }

    for source_phrase in equivalents.get(generated_normalized, ()):
        if f" {source_phrase} " in f" {source_normalized} ":
            return True

    return False


def _validate_experience(
    generated: ResumeExperience,
    source: Dict[str, Any],
) -> List[str]:

    errors = []

    source_experience = source.get(
        "experience",
        [],
    )

    matching_source = None

    for item in source_experience:

        if not isinstance(item, dict):
            continue

        source_company = _experience_company(
            item
        )

        if (
            generated.company.strip()
            and source_company
            and _normalize_text(
                generated.company
            )
            == _normalize_text(
                source_company
            )
        ):

            matching_source = item
            break

    if matching_source is None:

        if generated.company.strip():
            errors.append(
                "Unsupported generated employer: "
                f"'{generated.company}'"
            )

        return errors

    source_title = _experience_title(
        matching_source
    )

    source_dates = _experience_dates(
        matching_source
    )

    if generated.job_title.strip():

        if not _contains_core_terms(
            generated.job_title,
            source_title,
            minimum_overlap=1,
        ):

            errors.append(
                "Unsupported generated title: "
                f"'{generated.job_title}'"
            )

    if generated.dates.strip():

        if (
            not source_dates
            or not _contains_core_terms(
                generated.dates,
                source_dates,
                minimum_overlap=1,
            )
        ):

            errors.append(
                "Unsupported generated dates: "
                f"'{generated.dates}'"
            )

    source_entry_text = _source_text(
        matching_source
    )

    source_tools = _values_from_keys(
        matching_source,
        [
            "tools",
            "software",
            "systems",
        ],
    )

    candidate_skill_text = _source_text(
        source.get(
            "skills",
            [],
        )
    )

    allowed_tools_text = (
        source_entry_text
        + " "
        + " ".join(source_tools)
        + " "
        + candidate_skill_text
    )

    for tool in generated.tools:

        if not tool.strip():
            continue

        if not _contains_core_terms(
            tool,
            allowed_tools_text,
            minimum_overlap=1,
        ):

            errors.append(
                "Unsupported generated tool: "
                f"'{tool}'"
            )

    for statement in generated.responsibilities:

        if not statement.strip():
            continue

        if (
            not _contains_core_terms(
                statement,
                source_entry_text,
                minimum_overlap=2,
            )
            and not _supported_experience_paraphrase(
                statement,
                source_entry_text,
            )
        ):

            errors.append(
                "Unsupported generated responsibility: "
                f"'{statement}'"
            )

    for achievement in generated.achievements:

        if not achievement.strip():
            continue

        if not _contains_core_terms(
            achievement,
            source_entry_text,
            minimum_overlap=2,
        ):

            errors.append(
                "Unsupported generated achievement: "
                f"'{achievement}'"
            )

    return errors


# ============================================================
# EDUCATION VALIDATION
# ============================================================

def _education_degree(
    item: Dict[str, Any],
) -> str:

    for key in (
        "degree",
        "degree_name",
        "qualification",
        "program",
    ):

        value = item.get(key)

        if isinstance(value, str) and value.strip():
            return value.strip()

    return ""


def _education_institution(
    item: Dict[str, Any],
) -> str:

    for key in (
        "institution",
        "school",
        "university",
        "college",
    ):

        value = item.get(key)

        if isinstance(value, str) and value.strip():
            return value.strip()

    return ""


def _education_dates(
    item: Dict[str, Any],
) -> str:

    for key in (
        "dates",
        "date",
        "period",
    ):

        value = item.get(key)

        if isinstance(value, str) and value.strip():
            return value.strip()

    return ""


_GENERIC_INSTITUTION_WORDS = {
    "university",
    "college",
    "institute",
    "institution",
    "school",
    "academy",
    "polytechnic",
    "of",
    "the",
    "and",
    "in",
    "at",
}


def _dates_supported(
    generated_dates: str,
    source_dates: str,
) -> bool:
    """Generated education dates must use only years from the source.

    Compares by year so "2016–2019", "2016 - 2019" and "2016-2019"
    are treated alike. Falls back to word overlap when there is no year.
    """

    year_pattern = r"(?:19|20)\d{2}"
    generated_years = set(
        re.findall(year_pattern, generated_dates)
    )
    source_years = set(
        re.findall(year_pattern, source_dates)
    )

    if generated_years:
        return generated_years <= source_years

    return _contains_core_terms(
        generated_dates,
        source_dates,
        minimum_overlap=1,
    )


def _validate_education(
    generated: ResumeEducation,
    source: Dict[str, Any],
) -> List[str]:

    errors = []

    source_education = source.get(
        "education",
        [],
    )

    # Pick the source entry whose institution shares the most
    # distinctive words. Generic words such as "University" must not
    # pair "University of Madras" with "Kwantlen Polytechnic University".
    matching = None
    best_score = 0

    generated_institution_tokens = (
        _token_set(generated.institution)
        - _GENERIC_INSTITUTION_WORDS
    )

    for item in source_education:

        if not isinstance(item, dict):
            continue

        source_institution = (
            _education_institution(item)
        )

        if not source_institution:
            continue

        institution_score = len(
            generated_institution_tokens
            & (
                _token_set(source_institution)
                - _GENERIC_INSTITUTION_WORDS
            )
        )

        if institution_score == 0:
            continue

        # Two credentials from the same school (a Bachelor's and a
        # Master's) are told apart by the degree name.
        degree_score = len(
            _token_set(generated.degree)
            & _token_set(_education_degree(item))
        )
        score = institution_score * 100 + degree_score

        if score > best_score:
            matching = item
            best_score = score

    if matching is None:

        if generated.institution.strip():
            errors.append(
                "Unsupported generated education "
                "institution: "
                f"'{generated.institution}'"
            )

        return errors

    source_degree = _education_degree(
        matching
    )

    source_dates = _education_dates(
        matching
    )

    if generated.degree.strip():

        if not _contains_core_terms(
            generated.degree,
            source_degree,
            minimum_overlap=1,
        ):

            errors.append(
                "Unsupported generated education "
                "degree: "
                f"'{generated.degree}'"
            )

    if generated.dates.strip():

        if (
            not source_dates
            or not _dates_supported(
                generated.dates,
                source_dates,
            )
        ):

            errors.append(
                "Unsupported generated education "
                "dates: "
                f"'{generated.dates}'"
            )

    source_text = _source_text(
        matching
    )

    for detail in generated.details:

        if not detail.strip():
            continue

        if not _contains_core_terms(
            detail,
            source_text,
            minimum_overlap=2,
        ):

            errors.append(
                "Unsupported education detail: "
                f"'{detail}'"
            )

    return errors


# ============================================================
# SKILLS VALIDATION
# ============================================================

def _candidate_evidence_supports_skill(
    skill: str,
    candidate_facts: Optional[Dict[str, Any]],
) -> bool:
    """
    Accept a candidate skill only when an affirmative candidate
    evidence item explicitly supports the phrase or a narrow alias.

    Candidate evidence is an assertion by the candidate, not
    independent verification of employment history.
    """
    if not candidate_facts:
        return False

    evidence_items = candidate_facts.get(
        "candidate_verified_evidence",
        [],
    )

    evidence_text = _normalize_text(
        _source_text(evidence_items)
    )
    normalized_skill = _normalize_text(skill)

    if not normalized_skill or not evidence_text:
        return False

    padded_evidence = f" {evidence_text} "
    if f" {normalized_skill} " in padded_evidence:
        return True

    # Deliberately small alias list. Do not use broad token overlap
    # here: it could let a shared word support an unrelated skill.
    aliases = {
        "financial recordkeeping": (
            "financial record management",
        ),
        "financial record keeping": (
            "financial record management",
        ),
    }

    for alias in aliases.get(normalized_skill, ()):
        if f" {alias} " in padded_evidence:
            return True

    return False


# ============================================================
# SKILLS VALIDATION
# ============================================================

def _validate_skills(
    generated_skills: List[str],
    source: Dict[str, Any],
    supported_requirements: List[Dict[str, Any]],
    candidate_facts: Optional[Dict[str, Any]] = None,
) -> List[str]:

    errors = []

    source_skills = _source_text(
        source.get(
            "skills",
            [],
        )
    )

    supported_requirements_text = " ".join(
        str(item.get("requirement", ""))
        for item in supported_requirements
        if item.get("category") in {
            "skill",
            "software",
            "experience",
        }
    )

    allowed_source = (
        source_skills
        + " "
        + supported_requirements_text
    )

    for skill in generated_skills:

        skill = skill.strip()

        if not skill:
            continue

        if (
            not _contains_core_terms(
                skill,
                allowed_source,
                minimum_overlap=1,
            )
            and not _candidate_evidence_supports_skill(
                skill,
                candidate_facts,
            )
        ):

            errors.append(
                "Unsupported generated skill: "
                f"'{skill}'"
            )

    return errors


# ============================================================
# CERTIFICATION VALIDATION
# ============================================================

def _validate_certifications(
    generated: List[str],
    source: Dict[str, Any],
) -> List[str]:

    errors = []

    source_text = _source_text(
        source.get(
            "certifications",
            [],
        )
    )

    for certification in generated:

        certification = certification.strip()

        if not certification:
            continue

        if not _contains_core_terms(
            certification,
            source_text,
            minimum_overlap=1,
        ):

            errors.append(
                "Unsupported generated certification: "
                f"'{certification}'"
            )

    return errors


# ============================================================
# PROJECT VALIDATION
# ============================================================

def _validate_projects(
    generated: List[ResumeProject],
    source: Dict[str, Any],
) -> List[str]:

    errors = []

    source_projects = source.get(
        "projects",
        [],
    )

    source_names = {
        _normalize_text(
            str(
                item.get(
                    "name",
                    "",
                )
            )
        )
        for item in source_projects
        if isinstance(item, dict)
    }

    source_text = _source_text(
        source_projects
    )

    for project in generated:

        name = project.name.strip()

        if not name:
            continue

        if (
            _normalize_text(name)
            not in source_names
        ):

            errors.append(
                "Unsupported generated project: "
                f"'{name}'"
            )

            continue

        project_text = (
            project.description
            + " "
            + " ".join(project.skills)
            + " "
            + " ".join(project.tools)
            + " "
            + project.link
        )

        if project_text.strip():

            if not _contains_core_terms(
                project_text,
                source_text,
                minimum_overlap=2,
            ):

                errors.append(
                    "Unsupported project claims: "
                    f"'{name}'"
                )

    return errors


# ============================================================
# SUMMARY VALIDATION
# ============================================================

# Word forms the stemmer cannot join (irregular verbs and a few
# observed inflections). Shared with the cover-letter validator.
WORD_FORM_ALIASES = {
    "contributed": "contribute",
    "contributing": "contribute",
    "contributes": "contribute",
    "enforced": "enforce",
    "enforcing": "enforce",
    "enforces": "enforce",
    # Irregular past tenses ("Building X" supports "built X").
    "built": "build",
    "led": "lead",
    "wrote": "write",
    "written": "write",
    "made": "make",
    "taught": "teach",
    "ran": "run",
    "brought": "bring",
    "thought": "think",
    "sold": "sell",
    "drew": "draw",
    "drawn": "draw",
    "grew": "grow",
    "grown": "grow",
}


# Longest endings first, so one strip reaches the shared root:
# automate/automated/automating/automation -> "autom",
# participant/participate/participated -> "particip",
# frequent/frequently, formal/formally.
_STEM_SUFFIXES = (
    "ations",
    "ation",
    "ating",
    "ated",
    "ates",
    "ments",
    "ment",
    "ions",
    "ion",
    "ings",
    "ing",
    "ants",
    "ant",
    "ate",
    "ly",
    "ers",
    "er",
    "ed",
    "es",
    "s",
    "e",
)


def _word_stem(token: str) -> str:
    """Strip one common English suffix so word forms compare equal.

    Deliberately small: it only joins inflections of the same word
    (develop/developed/development), not different words.
    """

    for suffix in _STEM_SUFFIXES:

        if not token.endswith(suffix):
            continue

        if suffix == "s" and token.endswith("ss"):
            continue

        stem = token[: -len(suffix)]

        if len(stem) >= 4:
            # "management" -> "manage" -> "manag", like "managing".
            if stem.endswith("e") and len(stem) > 4:
                stem = stem[:-1]
            return stem

    return token


def word_root(token: str) -> str:
    """Comparable root of a word: irregular alias first, then stem."""
    return _word_stem(WORD_FORM_ALIASES.get(token, token))


def _validate_summary(
    summary: str,
    candidate_source_text: str,
    supported_requirement_text: str,
) -> List[str]:

    errors = []

    summary = summary.strip()

    if not summary:
        errors.append(
            "Professional summary is empty."
        )
        return errors

    sentences = [
        sentence.strip()
        for sentence in re.split(
            r"(?<=[.!?])\s+",
            summary,
        )
        if sentence.strip()
    ]

    if len(sentences) < 2:
        errors.append(
            "Professional summary must contain "
            "at least two sentences."
        )

    allowed_source = (
        candidate_source_text
        + " "
        + supported_requirement_text
    )

    generated_tokens = _token_set(
        summary
    )

    source_tokens = _token_set(
        allowed_source
    )

    # Treat these observed inflections as the same lexical concept.
    # Keep this mapping narrow to avoid broad stemming false positives.
    token_aliases = WORD_FORM_ALIASES

    # Keep the word as written for the error message; compare by alias.
    generated_words = {
        token: token_aliases.get(token, token)
        for token in generated_tokens
    }

    source_tokens = {
        token_aliases.get(token, token)
        for token in source_tokens
    }

    generic_terms = {
        "professional",
        "summary",
        "candidate",
        "strong",
        "ability",
        "background",
        "role",
        "roles",
        "team",
        "teams",
        "work",
        "worked",
        "working",
        "support",
        "supported",
        "supporting",
        "using",
        "used",
        "use",
        "responsible",
        "responsibility",
        "responsibilities",
        "environment",
        "environments",
        "company",
        "position",
        "job",
        "career",
        "relevant",
        "related",
        "experience",
        "experienced",
        "knowledge",
        "skills",
        "skill",
        "focused",
        "focus",
        "focuses",
        "detail",
        "details",
        "organized",
        "organization",
        "communication",
        "collaboration",
        "collaborative",
        "adaptable",
        "adaptability",
        "reliable",
        "reliability",
        "fast",
        "learning",
        "learner",
        "demonstrated",
        "demonstrate",
        "handle",
        "handling",
        "integrity",
        "professionalism",
        "customer",
        "customers",
        "service",
        "services",
        "operations",
        "operational",
        "administrative",
        "administration",
        "accuracy",
        "accurate",
        "high",
        "volume",
        "volumes",
        "cross",
        "functional",
        "conflict",
        "resolution",
        "safety",
        "documentation",
        "data",
        "financial",
        "finance",
        "accounting",
        "accountancy",
        "cashier",
        "cash",
        "transaction",
        "transactions",
        "education",
        "degree",
        "diploma",
        "bachelor",
        "bachelors",
        "brings",
        "bring",
        "dynamic",
        "including",
        "include",
        "includes",
        "proven",
        "proactively",
        "proactive",
        "dedicated",
        "motivated",
        "oriented",
        "capable",
        "skilled",
        "effective",
        "efficient",
        "consistently",
        "successfully",
        "through",
        "across",
        "within",
        "while",
        "along",
        "with",
        "for",
        "from",
        "into",
        "over",
        "about",
        "that",
        "which",
        "who",
        "their",
        "this",
        "these",
        "those",
        "also",
        "currently",
        "previously",
        "overall",
        "various",
        "multiple",
        "daily",
        "hands-on",
    }

    # Parts of hyphenated source words are supported on their own
    # ("automation-focused" supports "automation").
    source_tokens = source_tokens | {
        part
        for token in source_tokens
        if "-" in token
        for part in token.split("-")
        if part
    }

    # Word forms of a supported word are supported too
    # ("automation" -> "automating", "application" -> "applications").
    source_stems = {
        _word_stem(token)
        for token in source_tokens
    }

    suspicious = []

    for written, token in sorted(
        generated_words.items()
    ):

        if len(written) <= 3:
            continue

        if token in generic_terms:
            continue

        if token in source_tokens:
            continue

        if _word_stem(token) in source_stems:
            continue

        suspicious.append(written)

    if suspicious:

        errors.append(
            "Professional summary contains unsupported "
            "terms: "
            + ", ".join(suspicious)
        )

    return errors


# ============================================================
# COMPLETE VALIDATOR
# ============================================================

def validate_generated_resume(
    generated: GeneratedResume,
    resume_profile: Dict[str, Any],
    candidate_profile: Optional[Dict[str, Any]] = None,
    match_result: Optional[Dict[str, Any]] = None,
) -> List[str]:

    errors = []

    candidate_facts = _build_candidate_facts(
        resume_profile,
        candidate_profile,
    )

    candidate_source_text = _source_text(
        candidate_facts
    )

    supported_requirements = (
        _build_supported_requirements(
            match_result
        )
    )

    supported_requirement_text = _source_text(
        supported_requirements
    )

    errors.extend(
        _validate_contact(
            generated.contact,
            resume_profile,
        )
    )

    for experience in generated.experience:

        errors.extend(
            _validate_experience(
                experience,
                resume_profile,
            )
        )

    for education in generated.education:

        errors.extend(
            _validate_education(
                education,
                resume_profile,
            )
        )

    errors.extend(
        _validate_skills(
            generated.skills,
            resume_profile,
            supported_requirements,
            candidate_facts,
        )
    )

    errors.extend(
        _validate_certifications(
            generated.certifications,
            resume_profile,
        )
    )

    errors.extend(
        _validate_projects(
            generated.projects,
            resume_profile,
        )
    )

    errors.extend(
        _validate_summary(
            generated.professional_summary,
            candidate_source_text,
            supported_requirement_text,
        )
    )

    return errors


# ============================================================
# MAIN GENERATION FUNCTION
# ============================================================

MAX_GENERATION_ATTEMPTS = 2

_SUMMARY_TERMS_ERROR = "Professional summary contains unsupported terms"


def _repair_summary(
    generated: GeneratedResume,
    resume_profile: Dict[str, Any],
    candidate_profile: Optional[Dict[str, Any]],
    match_result: Optional[Dict[str, Any]],
) -> GeneratedResume:
    """Fix a summary that is the only problem left. Adds nothing.

    First drop the sentences that contain unsupported words. If fewer
    than two sentences remain, fall back to the resume's own summary.
    """

    candidate_source_text = _source_text(
        _build_candidate_facts(resume_profile, candidate_profile)
    )
    supported_requirement_text = _source_text(
        _build_supported_requirements(match_result)
    )

    def unsupported(sentence: str) -> bool:
        return any(
            error.startswith(_SUMMARY_TERMS_ERROR)
            for error in _validate_summary(
                sentence,
                candidate_source_text,
                supported_requirement_text,
            )
        )

    sentences = [
        sentence.strip()
        for sentence in re.split(
            r"(?<=[.!?])\s+",
            generated.professional_summary.strip(),
        )
        if sentence.strip()
    ]
    kept = [
        sentence
        for sentence in sentences
        if not unsupported(sentence)
    ]

    summary = " ".join(kept)
    if len(kept) < 2:
        summary = str(resume_profile.get("summary", "") or "").strip()

    return generated.model_copy(
        update={"professional_summary": summary}
    )


def _build_correction_instructions(
    errors: List[str],
) -> str:

    listed = "\n".join(
        f"- {error}"
        for error in errors
    )

    return f"""
============================================================
CORRECTION REQUIRED
============================================================

Your previous answer was rejected because it contained claims that
are not supported by CANDIDATE FACTS:

{listed}

Generate the complete JSON again. Remove or replace every rejected
item. Do not use any word listed as unsupported, and do not add
self-promotional words (for example "results-driven", "efficiency",
"improving") unless they appear in CANDIDATE FACTS. Copy dates
exactly as they appear for the matching entry in CANDIDATE FACTS.

Return JSON only.
""".strip()


def generate_tailored_resume(
    resume_profile: Dict[str, Any],
    job_profile: Dict[str, Any],
    candidate_profile: Optional[Dict[str, Any]] = None,
    match_result: Optional[Dict[str, Any]] = None,
) -> GeneratedResume:

    prompt = build_resume_generation_prompt(
        resume_profile=resume_profile,
        job_profile=job_profile,
        candidate_profile=candidate_profile,
        match_result=match_result,
    )

    errors: List[str] = []

    # One correction round: if the model adds an unsupported claim,
    # show it exactly what was rejected and ask for a fixed version.
    for attempt in range(MAX_GENERATION_ATTEMPTS):

        attempt_prompt = prompt

        if errors:
            attempt_prompt = (
                prompt
                + "\n\n"
                + _build_correction_instructions(errors)
            )

        raw_response = ask_qwen(
            attempt_prompt,
            temperature=0.0,
            think=False,
        )

        try:
            generated = parse_generated_resume(
                raw_response
            )
        except Exception as exc:
            errors = [
                f"The answer was not valid resume JSON ({exc})."
            ]
            continue

        errors = validate_generated_resume(
            generated=generated,
            resume_profile=resume_profile,
            candidate_profile=candidate_profile,
            match_result=match_result,
        )

        if not errors:
            break

    # Last resort: when the summary's wording is the only problem left,
    # repair it from supported sentences (or the original summary).
    if errors and all(
        error.startswith(_SUMMARY_TERMS_ERROR)
        for error in errors
    ):
        repaired = _repair_summary(
            generated,
            resume_profile,
            candidate_profile,
            match_result,
        )
        repaired_errors = validate_generated_resume(
            generated=repaired,
            resume_profile=resume_profile,
            candidate_profile=candidate_profile,
            match_result=match_result,
        )
        if not repaired_errors:
            generated = repaired
            errors = []

    if errors:

        formatted = "\n".join(
            f"- {error}"
            for error in errors
        )

        raise ValueError(
            "Generated resume failed deterministic "
            "claim validation:\n"
            + formatted
        )

    return generated


# ============================================================
# EMPTY RESUME
# ============================================================

def create_empty_generated_resume() -> GeneratedResume:
    return GeneratedResume()


# ============================================================
# MODULE TEST
# ============================================================

if __name__ == "__main__":
    print(
        "resume.generator loaded successfully."
    )