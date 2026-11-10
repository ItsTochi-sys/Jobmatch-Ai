import json
import re

from ai.qwen import (
    MODEL,
    client,
    model_options,
)
from jobs.schema import JobProfile
from jobs.posting_sections import (
    PREFERRED,
    QUALIFICATIONS,
    REQUIREMENT_SECTIONS,
    has_requirement_sections,
    labelled_posting,
    section_lines,
    split_posting,
    trace_requirement,
)


# Model host, context size, output cap and timeout are shared with the
# rest of the app (ai/qwen.py); see there for why they must match.


SYSTEM_INSTRUCTIONS = """
You are a strict job description analysis engine.

Your ONLY job is to extract factual information from the
supplied job description.

CRITICAL RULES:

1. NEVER invent information.
2. NEVER assume information that is not present.
3. NEVER add skills that are not present.
4. NEVER add certifications that are not present.
5. NEVER add education requirements that are not present.
6. NEVER add responsibilities that are not present.
7. NEVER add benefits that are not present.
8. NEVER add keywords that are not present.
9. Preserve the meaning of the original job posting.
10. Preserve important wording from the original posting.
11. Separate required qualifications from preferred qualifications.
12. Identify explicit requirements separately from preferences.
13. Extract individual skills separately.
14. Do NOT output a keywords field; ATS keywords are computed separately.
15. Do NOT treat benefits as ATS skill keywords.
16. Do NOT treat company culture statements as skills.
17. Do NOT treat equal-opportunity statements as requirements.
18. Do NOT treat salary or compensation as skills.
19. Do NOT treat benefits as skills.
20. Do NOT evaluate the candidate.
21. Do NOT compare against a resume.
22. Do NOT provide recommendations.
23. Do NOT rewrite the job description.
24. Return ONLY valid JSON.
"""


def ask_qwen(
    prompt: str,
    force_json: bool = False,
) -> str:
    """
    Send a prompt to the local Qwen model through Ollama.

    When force_json=True, Ollama's JSON response format is
    explicitly enabled and Qwen3 thinking is disabled.
    """

    kwargs = {
        "model": MODEL,
        "messages": [
            {
                "role": "system",
                "content": SYSTEM_INSTRUCTIONS,
            },
            {
                "role": "user",
                "content": prompt,
            },
        ],
        "options": model_options(0.0, seed=42),
    }

    if force_json:
        kwargs["format"] = "json"
        kwargs["think"] = False

    response = client.chat(
        **kwargs
    )

    message = response.get(
        "message",
        {},
    )

    content = message.get(
        "content",
        "",
    )

    if content is None:
        content = ""

    return str(
        content
    ).strip()


def _extract_json(text: str) -> dict:
    """
    Extract a JSON object from the model response.

    Handles:
    - raw JSON
    - markdown JSON code blocks
    - surrounding explanatory text
    """

    if not text:
        raise ValueError(
            "Qwen returned an empty response."
        )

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

        text = text.strip()

    if text.startswith("{") and text.endswith("}"):

        try:

            parsed = json.loads(
                text
            )

            if isinstance(
                parsed,
                dict,
            ):
                return parsed

        except json.JSONDecodeError:
            pass

    start = text.find("{")
    end = text.rfind("}")

    if start == -1 or end == -1:

        raise ValueError(
            "Qwen did not return a JSON object.\n\n"
            f"Raw Qwen response:\n{text}"
        )

    json_text = text[
        start:end + 1
    ]

    try:

        parsed = json.loads(
            json_text
        )

        if not isinstance(
            parsed,
            dict,
        ):

            raise ValueError(
                "Qwen returned JSON, but it was not "
                "a JSON object."
            )

        return parsed

    except json.JSONDecodeError as exc:

        raise ValueError(
            "Qwen returned invalid JSON.\n\n"
            f"JSON error: {exc}\n\n"
            f"Raw Qwen response:\n{text}"
        ) from exc


def _ensure_list(value):
    """
    Normalize common LLM list formatting mistakes.
    """

    if value is None:
        return []

    if isinstance(
        value,
        list,
    ):
        return value

    if isinstance(
        value,
        str,
    ):

        value = value.strip()

        if not value:
            return []

        return [value]

    return [value]


def _normalize_string_list(value) -> list:
    """
    Convert an LLM-generated list into a clean list of strings.

    Qwen sometimes returns requirement objects in fields that
    JobProfile defines as List[str], for example:

        {
            "requirement": "2+ years payroll experience",
            "category": "experience",
            "importance": "required"
        }

    This function extracts the useful textual requirement
    instead of allowing the dictionary to reach Pydantic.
    """

    items = _ensure_list(
        value
    )

    normalized = []

    for item in items:

        if isinstance(
            item,
            str,
        ):

            text = item.strip()

            if text:
                normalized.append(
                    text
                )

            continue

        if isinstance(
            item,
            dict,
        ):

            text = str(
                item.get(
                    "requirement",
                    item.get(
                        "name",
                        item.get(
                            "skill",
                            item.get(
                                "value",
                                "",
                            ),
                        ),
                    ),
                )
            ).strip()

            if text:
                normalized.append(
                    text
                )

            continue

        text = str(
            item
        ).strip()

        if text:
            normalized.append(
                text
            )

    return normalized


def _normalize_job_data(
    data: dict,
) -> dict:
    """
    Normalize Qwen output before Pydantic validation.

    Handles both the expected schema and common Qwen variations,
    including dictionaries appearing inside List[str] fields.
    """

    if not isinstance(
        data,
        dict,
    ):

        raise ValueError(
            "Qwen returned JSON, but the top-level "
            "value was not an object."
        )

    # ---------------------------------------------------------
    # Fields that JobProfile defines as List[str]
    # ---------------------------------------------------------

    string_list_fields = [
        "required_skills",
        "preferred_skills",
        "required_experience",
        "education_requirements",
        "certifications",
        "responsibilities",
        "benefits",
        "keywords",
    ]

    for field in string_list_fields:

        data[field] = _normalize_string_list(
            data.get(
                field,
                [],
            )
        )

    # ---------------------------------------------------------
    # Structured requirements
    # ---------------------------------------------------------

    requirements = data.get(
        "requirements",
        [],
    )

    if not isinstance(
        requirements,
        list,
    ):

        requirements = [
            requirements
        ]

    normalized_requirements = []

    for item in requirements:

        # Qwen occasionally returns a plain string here.
        # Convert it into a valid JobRequirement object.
        if isinstance(
            item,
            str,
        ):

            requirement_text = item.strip()

            if not requirement_text:
                continue

            normalized_requirements.append(
                {
                    "requirement": requirement_text,
                    "category": "other",
                    "importance": "required",
                    "explicitly_required": True,
                }
            )

            continue

        if not isinstance(
            item,
            dict,
        ):
            continue

        requirement_text = str(
            item.get(
                "requirement",
                "",
            )
        ).strip()

        if not requirement_text:
            continue

        category = str(
            item.get(
                "category",
                "other",
            )
        ).strip().lower()

        importance = str(
            item.get(
                "importance",
                "preferred",
            )
        ).strip().lower()

        if importance not in {
            "required",
            "preferred",
        }:

            importance = "preferred"

        normalized_requirements.append(
            {
                "requirement": requirement_text,
                "category": category,
                "importance": importance,
                "explicitly_required": bool(
                    item.get(
                        "explicitly_required",
                        False,
                    )
                ),
            }
        )

    data["requirements"] = (
        normalized_requirements
    )

    return data


# =============================================================
# DETERMINISTIC EMPLOYMENT TYPE
# =============================================================

def _detect_employment_type(
    job_text: str,
) -> str:

    text = job_text.lower()

    if re.search(
        r"\bpart[\s-]?time\b",
        text,
    ):
        return "Part-time"

    if re.search(
        r"\bfull[\s-]?time\b",
        text,
    ):
        return "Full-time"

    if re.search(
        r"\bcontract(?:or)?\b",
        text,
    ):
        return "Contract"

    if re.search(
        r"\btemporary\b",
        text,
    ):
        return "Temporary"

    if re.search(
        r"\bintern(?:ship)?\b",
        text,
    ):
        return "Internship"

    if re.search(
        r"\bseasonal\b",
        text,
    ):
        return "Seasonal"

    if re.search(
        r"\bcasual\b",
        text,
    ):
        return "Casual"

    return ""


# =============================================================
# DETERMINISTIC BENEFIT EXTRACTION
# =============================================================

COMMON_BENEFIT_TERMS = [
    "dental care",
    "dental insurance",
    "extended health care",
    "extended health benefits",
    "health care",
    "health insurance",
    "vision care",
    "vision insurance",
    "life insurance",
    "disability insurance",
    "paid vacation",
    "vacation pay",
    "paid time off",
    "pto",
    "sick days",
    "sick leave",
    "employee assistance program",
    "rrsp",
    "rrsp matching",
    "pension",
    "retirement plan",
    "retirement savings",
    "wellness program",
    "flexible schedule",
    "flexible hours",
]


def _extract_benefits_deterministic(
    job_text: str,
) -> list:

    text = job_text.lower()

    found = []

    replacements = {
        "pto": "PTO",
        "rrsp": "RRSP",
        "rrsp matching": "RRSP matching",
        "dental care": "Dental Care",
        "dental insurance": "Dental Insurance",
        "extended health care": "Extended Health Care",
        "extended health benefits": "Extended Health Benefits",
        "health care": "Health Care",
        "health insurance": "Health Insurance",
        "vision care": "Vision Care",
        "vision insurance": "Vision Insurance",
        "life insurance": "Life Insurance",
        "disability insurance": "Disability Insurance",
        "paid vacation": "Paid Vacation",
        "vacation pay": "Vacation Pay",
        "paid time off": "Paid Time Off",
        "sick days": "Sick Days",
        "sick leave": "Sick Leave",
        "employee assistance program": "Employee Assistance Program",
        "pension": "Pension",
        "retirement plan": "Retirement Plan",
        "retirement savings": "Retirement Savings",
        "wellness program": "Wellness Program",
        "flexible schedule": "Flexible Schedule",
        "flexible hours": "Flexible Hours",
    }

    for term in COMMON_BENEFIT_TERMS:

        if term.lower() not in text:
            continue

        display_term = replacements.get(
            term,
            term.title(),
        )

        if display_term.lower() not in [
            item.lower()
            for item in found
        ]:

            found.append(
                display_term
            )

    return found


# =============================================================
# ATS KEYWORD CLEANING
# =============================================================

def _clean_keywords(
    keywords: list,
    benefits: list,
) -> list:

    benefit_terms = {
        str(item).strip().lower()
        for item in benefits
    }

    excluded_terms = {
        "dental care",
        "dental insurance",
        "extended health care",
        "extended health benefits",
        "vision care",
        "vision insurance",
        "life insurance",
        "disability insurance",
        "paid vacation",
        "vacation pay",
        "paid time off",
        "pto",
        "sick days",
        "sick leave",
        "employee assistance program",
        "rrsp",
        "rrsp matching",
        "pension",
        "retirement plan",
        "retirement savings",
    }

    cleaned = []

    for keyword in keywords:

        keyword = str(
            keyword
        ).strip()

        if not keyword:
            continue

        normalized = keyword.lower()

        if normalized in benefit_terms:
            continue

        if normalized in excluded_terms:
            continue

        if normalized not in [
            item.lower()
            for item in cleaned
        ]:

            cleaned.append(
                keyword
            )

    return cleaned


# =============================================================
# ATS KEYWORDS FROM EXPLICIT JOB TERMS
# =============================================================

def _build_deterministic_keywords(
    job_text: str,
) -> list:

    keyword_patterns = [
        "bookkeeper",
        "bookkeeping",
        "payroll administrator",
        "payroll",
        "quickbooks online",
        "accounts receivable",
        "accounts payable",
        "a/r",
        "a/p",
        "cash flow",
        "gst",
        "pst",
        "statutory filings",
        "financial reporting",
        "financial reports",
        "month-end",
        "month end",
        "inventory management",
        "inventory tracking",
        "inventory reconciliation",
        "dayforce",
        "balance sheet",
        "profit & loss",
        "p&l",
        "kpi",
        "kpis",
        "fiscal year-end",
        "fiscal year end",
        "year-end close",
        "year end close",
        "worksafe",
        "eht",
        "sales commissions",
        "timesheet documentation",
    ]

    display_names = {
        "bookkeeper": "Bookkeeper",
        "bookkeeping": "Bookkeeping",
        "payroll administrator": "Payroll Administrator",
        "payroll": "Payroll",
        "quickbooks online": "QuickBooks Online",
        "accounts receivable": "Accounts Receivable",
        "accounts payable": "Accounts Payable",
        "a/r": "A/R",
        "a/p": "A/P",
        "cash flow": "Cash Flow",
        "gst": "GST",
        "pst": "PST",
        "statutory filings": "Statutory Filings",
        "financial reporting": "Financial Reporting",
        "financial reports": "Financial Reports",
        "month-end": "Month-End",
        "month end": "Month-End",
        "inventory management": "Inventory Management",
        "inventory tracking": "Inventory Tracking",
        "inventory reconciliation": "Inventory Reconciliation",
        "dayforce": "Dayforce",
        "balance sheet": "Balance Sheet",
        "profit & loss": "Profit & Loss",
        "p&l": "P&L",
        "kpi": "KPI",
        "kpis": "KPIs",
        "fiscal year-end": "Fiscal Year-End",
        "fiscal year end": "Fiscal Year-End",
        "year-end close": "Year-End Close",
        "year end close": "Year-End Close",
        "worksafe": "WorkSafe",
        "eht": "EHT",
        "sales commissions": "Sales Commissions",
        "timesheet documentation": "Timesheet Documentation",
    }

    text_lower = job_text.lower()

    found = []

    for pattern in keyword_patterns:

        if pattern.lower() not in text_lower:
            continue

        display_name = display_names.get(
            pattern,
            pattern,
        )

        if display_name.lower() not in [
            item.lower()
            for item in found
        ]:

            found.append(
                display_name
            )

    return found


# =============================================================
# REQUIREMENT SAFETY NET
# =============================================================

def _build_deterministic_requirements(
    job_text: str,
) -> list:

    text = job_text.lower()

    requirements = []

    def add_requirement(
        requirement: str,
        category: str,
        importance: str = "required",
        explicitly_required: bool = True,
    ):

        for existing in requirements:

            if (
                existing["requirement"].lower()
                == requirement.lower()
            ):
                return

        requirements.append(
            {
                "requirement": requirement,
                "category": category,
                "importance": importance,
                "explicitly_required": explicitly_required,
            }
        )

    # ---------------------------------------------------------
    # Generic numeric experience detection
    #
    # This catches patterns such as:
    #
    # 2+ years payroll experience
    # 2 years of QuickBooks Online experience
    # 3+ years accounts payable experience
    #
    # It supplements the existing specific safety net.
    # ---------------------------------------------------------

    generic_experience_pattern = re.compile(
        r"(\d+)\s*\+?\s*years?"
        r"(?:\s+of)?"
        r"\s+(.{2,80}?)"
        r"(?=\s*(?:[.;,\n]|$))",
        flags=re.IGNORECASE,
    )

    for match in generic_experience_pattern.finditer(
        job_text
    ):

        years = match.group(1).strip()
        experience_text = match.group(2).strip()

        experience_text = re.sub(
            r"\s+",
            " ",
            experience_text,
        )

        if not experience_text:
            continue

        # Avoid accidentally creating requirements from
        # unrelated numeric statements.
        useful_terms = (
            "experience",
            "bookkeeping",
            "bookkeeper",
            "payroll",
            "quickbooks",
            "accounts payable",
            "accounts receivable",
            "a/p",
            "a/r",
            "inventory",
            "accounting",
            "finance",
        )

        if not any(
            term in experience_text.lower()
            for term in useful_terms
        ):
            continue

        requirement = (
            f"{years}+ years {experience_text}"
            if "+" in match.group(0)
            else f"{years} years {experience_text}"
        )

        add_requirement(
            requirement,
            "experience",
        )

    # ---------------------------------------------------------
    # Existing specific safety-net patterns.
    # ---------------------------------------------------------

    experience_patterns = [
        (
            r"3\+?\s+years?.{0,40}bookkeeping",
            "3+ years bookkeeping experience",
        ),
        (
            r"3\+?\s+years?.{0,40}quickbooks online",
            "3+ years QuickBooks Online experience",
        ),
        (
            r"3\+?\s+years?.{0,40}payroll",
            "3+ years payroll experience",
        ),
        (
            r"3\+?\s+years?.{0,60}(?:a/r|a/p|accounts receivable|accounts payable)",
            "3+ years A/R and A/P experience",
        ),
        (
            r"2\s+years?.{0,40}inventory",
            "2 years inventory management",
        ),
    ]

    for pattern, requirement in experience_patterns:

        if re.search(
            pattern,
            text,
            flags=re.IGNORECASE | re.DOTALL,
        ):

            add_requirement(
                requirement,
                "experience",
            )

    if re.search(
        r"\bsecondary school\b|\bhigh school\b",
        text,
        flags=re.IGNORECASE,
    ):

        add_requirement(
            "Secondary School",
            "education",
        )

    if re.search(
        r"reliably commute",
        text,
        flags=re.IGNORECASE,
    ):

        match = re.search(
            r"reliably commute.{0,100}",
            job_text,
            flags=re.IGNORECASE,
        )

        if match:

            requirement = (
                match.group(0)
                .strip()
                .rstrip(".")
            )

            add_requirement(
                requirement,
                "location",
            )

    return requirements


# =============================================================
# MAIN ANALYZER
# =============================================================

def _keep_traceable_requirements(data: dict, labelled) -> dict:
    """Drop requirements that do not come from a QUALIFICATIONS or
    PREFERRED line of the posting; mark those from PREFERRED as preferred.
    """

    def origin(text):
        traced = trace_requirement(text, labelled)
        if traced and traced[0] in REQUIREMENT_SECTIONS:
            return traced[0]
        return None

    required_skills, preferred_skills = [], list(data.get("preferred_skills", []))
    for skill in data.get("required_skills", []):
        section = origin(skill)
        if section == QUALIFICATIONS:
            required_skills.append(skill)
        elif section == PREFERRED:
            preferred_skills.append(skill)
    data["required_skills"] = required_skills
    data["preferred_skills"] = [
        skill for skill in dict.fromkeys(preferred_skills) if origin(skill)
    ]

    for field in ("required_experience", "education_requirements", "certifications"):
        data[field] = [item for item in data.get(field, []) if origin(item)]

    kept = []
    for requirement in data.get("requirements", []):
        text = str(requirement.get("requirement", ""))
        section = origin(text)
        if section is None:
            continue
        # From a PREFERRED block, or worded as one ("is an asset",
        # "would be an advantage") inside a qualifications list.
        if section == PREFERRED or re.search(
            r"\b(?:an? )?assets?\b|\badvantage(?:ous)?\b|\bis a plus\b"
            r"|\bnice to have\b|\bpreferred\b|\bdesirable\b",
            text.lower(),
        ):
            requirement["importance"] = "preferred"
        kept.append(requirement)
    data["requirements"] = kept

    # The same for plain skill strings.
    asset = re.compile(
        r"\b(?:an? )?assets?\b|\badvantage(?:ous)?\b|\bis a plus\b"
        r"|\bnice to have\b|\bdesirable\b",
        re.IGNORECASE,
    )
    still_required = []
    for skill in data["required_skills"]:
        if asset.search(str(skill)):
            data["preferred_skills"].append(skill)
        else:
            still_required.append(skill)
    data["required_skills"] = still_required

    return data


def analyze_job_description(
    job_text: str,
) -> JobProfile:

    if not job_text or not job_text.strip():

        raise ValueError(
            "Job description is empty."
        )

    # Read the posting by section first: requirements may only come from
    # its qualification parts, not from pay, company, equal-opportunity
    # or application notes.
    labelled = split_posting(job_text)
    structured = has_requirement_sections(labelled)
    posting_for_model = (
        labelled_posting(labelled) if structured else job_text
    )
    section_rules = (
        """
- The job description is divided into [SECTION: ...] blocks.
- Take requirements, skills, experience, education and certifications
  ONLY from the QUALIFICATIONS and PREFERRED blocks. Everything in a
  PREFERRED block is preferred.
- Take responsibilities from the RESPONSIBILITIES block.
- Never take a requirement from BENEFITS, COMPANY, EQUAL OPPORTUNITY,
  APPLICATION or INTRO blocks (pay, schedules, start dates, internal
  applicant instructions and diversity statements are not requirements).
- Read every QUALIFICATIONS and PREFERRED line; each bullet there is one
  requirement."""
        if structured
        else ""
    )

    prompt = f"""
Analyze the following complete job description.

Return ONLY one valid JSON object.

The JSON must exactly follow this structure:

{{
  "job_title": "",
  "company": "",
  "location": "",
  "employment_type": "",
  "summary": "",
  "required_skills": [],
  "preferred_skills": [],
  "required_experience": [],
  "education_requirements": [],
  "certifications": [],
  "responsibilities": [],
  "benefits": [],
  "requirements": []
}}

IMPORTANT TYPE RULES:

- required_skills MUST be an array of strings.
- preferred_skills MUST be an array of strings.
- required_experience MUST be an array of strings.
- education_requirements MUST be an array of strings.
- certifications MUST be an array of strings.
- responsibilities MUST be an array of strings.
- benefits MUST be an array of strings.

Only the requirements field may contain objects.

For every important qualification or condition, add a
requirement object:

{{
  "requirement": "",
  "category": "",
  "importance": "",
  "explicitly_required": false
}}

Rules:

- Extract only information explicitly present.
- Never invent information.
- Never evaluate a candidate.
- Never compare against a resume.
- Keep required and preferred qualifications separate.
- Preserve important wording.
- Extract individual skills.
- Preserve experience durations.
- Extract explicit education requirements.
- Extract explicit certifications.
- Extract responsibilities.
- Extract benefits separately.
- Do not invent synonyms.
- Treat every bullet under sections such as Qualifications, Knowledge & Abilities, Skills or Requirements as its own requirement object. Use category skill unless it is clearly experience, education or certification, and importance required unless the posting says preferred.
- Do not create requirement objects for benefits, application instructions, onboarding or health-policy notices, or equal-opportunity statements.
{section_rules}

Allowed requirement categories:

- skill
- experience
- education
- certification
- responsibility
- location
- schedule
- other

Allowed importance values:

- required
- preferred

JOB DESCRIPTION:

---------------- JOB START ----------------

{posting_for_model}

----------------- JOB END -----------------

Return ONLY the JSON object.
"""

    # =========================================================
    # FIRST ATTEMPT
    # =========================================================

    response = ask_qwen(
        prompt,
        force_json=True,
    )

    try:

        data = _extract_json(
            response
        )

    except ValueError as first_error:

        # =====================================================
        # SECOND ATTEMPT
        # =====================================================

        retry_prompt = f"""
Return ONLY valid JSON.

Do not provide explanations.
Do not provide reasoning.
Do not use markdown.
Do not use code fences.

Use exactly these top-level fields:

job_title
company
location
employment_type
summary
required_skills
preferred_skills
required_experience
education_requirements
certifications
responsibilities
benefits
requirements

IMPORTANT:

The following fields MUST contain ONLY strings:

required_skills
preferred_skills
required_experience
education_requirements
certifications
responsibilities
benefits

Do NOT put objects inside those fields.

Only requirements may contain objects.

The requirements field must contain objects with:

requirement
category
importance
explicitly_required

Extract only facts explicitly present in the job description.

JOB DESCRIPTION:

{job_text}
"""

        retry_response = ask_qwen(
            retry_prompt,
            force_json=True,
        )

        try:

            data = _extract_json(
                retry_response
            )

        except ValueError as second_error:

            raise ValueError(
                "Qwen failed to return valid JSON after "
                "two structured attempts.\n\n"
                f"First error:\n{first_error}\n\n"
                f"Second error:\n{second_error}"
            ) from second_error

    # =========================================================
    # NORMALIZE QWEN DATA
    # =========================================================

    data = _normalize_job_data(
        data
    )

    # =========================================================
    # DETERMINISTIC EMPLOYMENT TYPE
    # =========================================================

    detected_employment_type = (
        _detect_employment_type(
            job_text
        )
    )

    if detected_employment_type:

        data["employment_type"] = (
            detected_employment_type
        )

    # =========================================================
    # DETERMINISTIC BENEFITS
    # =========================================================

    deterministic_benefits = (
        _extract_benefits_deterministic(
            job_text
        )
    )

    combined_benefits = (
        data.get(
            "benefits",
            [],
        )
        + deterministic_benefits
    )

    data["benefits"] = []

    for benefit in combined_benefits:

        benefit = str(
            benefit
        ).strip()

        if not benefit:
            continue

        if benefit.lower() not in [
            item.lower()
            for item in data["benefits"]
        ]:

            data["benefits"].append(
                benefit
            )

    # =========================================================
    # DETERMINISTIC ATS KEYWORDS
    # =========================================================

    deterministic_keywords = (
        _build_deterministic_keywords(
            job_text
        )
    )

    # The LLM is no longer asked for keywords: that field caused
    # invented terms and repetition loops. Instead, reuse the skills
    # it already extracted, kept only if they appear verbatim.
    job_text_lower = job_text.lower()

    skill_keywords = [
        skill
        for skill in (
            data["required_skills"]
            + data["preferred_skills"]
        )
        if str(skill).strip()
        and str(skill).strip().lower() in job_text_lower
    ]

    data["keywords"] = _clean_keywords(
        skill_keywords + deterministic_keywords,
        data["benefits"],
    )

    # =========================================================
    # DETERMINISTIC REQUIREMENTS
    # =========================================================

    deterministic_requirements = (
        _build_deterministic_requirements(
            "\n".join(section_lines(labelled, REQUIREMENT_SECTIONS))
            if structured
            else job_text
        )
    )

    combined_requirements = (
        data.get(
            "requirements",
            [],
        )
        + deterministic_requirements
    )

    data["requirements"] = []

    for requirement in combined_requirements:

        if not isinstance(
            requirement,
            dict,
        ):
            continue

        requirement_text = str(
            requirement.get(
                "requirement",
                "",
            )
        ).strip()

        if not requirement_text:
            continue

        already_exists = False

        for existing in data["requirements"]:

            if (
                existing["requirement"].lower()
                == requirement_text.lower()
            ):

                already_exists = True
                break

        if not already_exists:

            data["requirements"].append(
                requirement
            )

    if structured:
        data = _keep_traceable_requirements(data, labelled)

    # =========================================================
    # PYDANTIC VALIDATION
    # =========================================================

    try:

        return JobProfile.model_validate(
            data
        )

    except Exception as exc:

        raise ValueError(
            "Qwen returned job data that could not "
            "be converted into JobProfile.\n\n"
            f"Validation error:\n{exc}\n\n"
            "Data:\n"
            f"{json.dumps(data, indent=2, ensure_ascii=False)}"
        ) from exc


if __name__ == "__main__":

    print(
        "This module analyzes job descriptions "
        "using Qwen."
    )