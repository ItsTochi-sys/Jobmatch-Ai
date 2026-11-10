from typing import Any, Dict, List, Tuple
from copy import deepcopy
import hashlib
import json
import re

from jobs.matcher_schema import JobMatchResult, MatchItem
from resume.section_parser import additional_section_lines


# ============================================================
# BASIC HELPERS
# ============================================================

def _profile_to_dict(profile: Any) -> Dict[str, Any]:
    """Convert a Pydantic model or dict into a normal dictionary."""

    if hasattr(profile, "model_dump"):
        return profile.model_dump()

    if hasattr(profile, "dict"):
        return profile.dict()

    return deepcopy(profile)


def _normalize_text(value: Any) -> str:
    """Normalize text for conservative matching."""

    return re.sub(
        r"\s+",
        " ",
        str(value or "").strip().lower(),
    )


def _extract_years(text: str) -> float | None:
    """
    Extract the minimum explicit number of years from text.
    Supports numeric values and number words from one to ten.
    Returns the lower endpoint for valid year ranges.
    """
    value = str(text or "")

    number_words = {
        "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
        "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    }
    alternatives = "|".join(number_words)
    number = rf"(?:\d+(?:\.\d+)?|{alternatives})"

    def to_number(token: str) -> float | None:
        token = token.lower()
        if token in number_words:
            return float(number_words[token])
        try:
            return float(token)
        except ValueError:
            return None

    # Check ranges first so "3 to 5 years" returns 3, not 5.
    range_match = re.search(
        rf"\b({number})\s*(?:to|[-\u2013\u2014])\s*({number})\s*years?\b",
        value,
        flags=re.IGNORECASE,
    )

    if range_match:
        lower = to_number(range_match.group(1))
        upper = to_number(range_match.group(2))
        if lower is not None and upper is not None and lower <= upper:
            return lower
        return None

    match = re.search(
        rf"\b({number})\s*\+?\s*years?\b",
        value,
        flags=re.IGNORECASE,
    )

    if not match:
        return None

    return to_number(match.group(1))

def _format_years(years: float) -> str:
    """Format a numeric year value cleanly."""

    if float(years).is_integer():
        return str(int(years))

    return str(years)


def _slug_requirement(requirement: str) -> str:
    """
    Create a deterministic generic semantic key.

    A hash suffix prevents unrelated long requirements from
    accidentally receiving the same truncated key.
    """

    normalized = _normalize_text(requirement)

    normalized = re.sub(
        r"[^a-z0-9]+",
        "_",
        normalized,
    ).strip("_")

    if not normalized:
        return "generic_requirement"

    digest = hashlib.sha1(
        normalized.encode("utf-8")
    ).hexdigest()[:10]

    return f"generic_{normalized[:80]}_{digest}"


def _requirement_key(requirement: str) -> str:
    """
    Convert requirement text into a stable semantic key.

    Known requirements retain their historical keys so existing
    Garage Living tests remain stable.

    Unknown requirements receive deterministic generic keys.
    """

    text = _normalize_text(requirement)

    # Canonicalize equivalent typing speed-and-accuracy wording.
    if (
        ("typing" in text or re.search(r"\btype\b", text))
        and "speed" in text
        and "accuracy" in text
    ):
        return "typing_speed_accuracy"

    if "quickbooks" in text:
        return "quickbooks_online_years"

    if "bookkeeping" in text or "bookkeeper" in text:
        return "bookkeeping_years"

    if (
        "payroll" in text
        and "certification" not in text
        and "diploma" not in text
    ):
        return "payroll_years"

    if (
        "accounts receivable" in text
        or "a/r" in text
        or re.search(r"\bar\b", text)
    ):
        return "ar_years"

    if (
        "accounts payable" in text
        or "a/p" in text
    ):
        return "ap_years"

    if "inventory management" in text:
        return "inventory_years"

    if "secondary school" in text:
        return "secondary_school"

    if "cash flow" in text:
        return "cash_flow"

    if "gst/pst" in text or (
        "gst" in text and "pst" in text
    ):
        return "gst_pst"

    if (
        "month-end" in text
        or "month end" in text
    ):
        return "month_end_reporting"

    if "attention to detail" in text:
        return "attention_to_detail"

    if "time management" in text or "time-management" in text:
        return "time_management"

    if "organization" in text or "organisational" in text:
        return "organization"

    if "documentation" in text:
        return "documentation"

    if (
        "independent work" in text
        or "work independently" in text
        or "work autonomously" in text
    ):
        return "independent_work"

    if "financial communication" in text:
        return "financial_communication"

    if (
        "inventory tracking" in text
        or "inventory reconciliation" in text
    ):
        return "inventory_tracking_reconciliation"

    if "dayforce" in text:
        return "dayforce"

    if (
        "accounting/payroll certification" in text
        or (
            "accounting" in text
            and (
                "certification" in text
                or "diploma" in text
            )
        )
    ):
        return "accounting_payroll_certification"

    if "commute" in text:
        return "commute"

    return _slug_requirement(requirement)


def _req(
    key: str,
    category: str,
    importance: str,
    requirement: str,
    weight: float,
) -> Dict[str, Any]:
    """Create one normalized canonical requirement."""

    return {
        "key": key,
        "requirement": requirement,
        "category": category,
        "importance": importance,
        "explicitly_required": importance == "required",
        "weight": weight,
    }


def _generic_weight(category: str) -> float:
    """Return the default weight for unfamiliar requirements."""

    weights = {
        "experience": 5,
        "software": 5,
        "skill": 2,
        "education": 3,
        "certification": 3,
        "location": 0,
        "other": 2,
    }

    return weights.get(
        category,
        2,
    )


def _generic_category_from_requirement(
    requirement: str,
    fallback: str = "skill",
) -> str:
    """
    Infer a conservative category for an unfamiliar requirement.
    """
    text = _normalize_text(requirement)

    # Education requirements take precedence over other keywords.
    if any(
        phrase in text
        for phrase in (
            "degree",
            "diploma",
            "education",
            "bachelor",
            "master",
            "secondary school",
            "high school",
            "computer science",
            "information technology",
        )
    ):
        return "education"

    # Explicit experience language takes precedence over platform names.
    if any(
        phrase in text
        for phrase in (
            "years",
            "year experience",
            "years experience",
            "experience",
            "administering",
            "supporting",
            "worked with",
            "hands-on",
            "hands on",
        )
    ):
        return "experience"

    # Business systems administration describes a business function.
    # The word "systems" alone must not force it into software.
    if any(
        phrase in text
        for phrase in (
            "business systems administration",
            "business system administration",
            "business systems management",
            "business system management",
        )
    ):
        return "skill"

    if any(
        phrase in text
        for phrase in (
            "software",
            "platform",
            "erp",
            "system",
            "netsuite",
            "suiteflow",
            "suitescript",
            "power bi",
            "powerbi",
            "crm",
            "quickbooks",
            "dayforce",
            "application",
            "applications",
            "technology",
        )
    ):
        return "software"

    if any(
        phrase in text
        for phrase in (
            "certification",
            "certified",
            "certificate",
        )
    ):
        return "certification"

    if any(
        phrase in text
        for phrase in (
            "commute",
            "location",
            "relocate",
            "workplace",
            "onsite",
            "on-site",
        )
    ):
        return "location"

    return fallback


def _generic_requirement_from_text(
    text: str,
    category: str,
    importance: str,
) -> Dict[str, Any]:
    """
    Convert an unfamiliar requirement into a canonical
    requirement without relying on job-specific rules.
    """

    requirement = str(text).strip()

    inferred_category = _generic_category_from_requirement(
        requirement,
        fallback=category,
    )

    return _req(
        _requirement_key(requirement),
        inferred_category,
        importance,
        requirement,
        _generic_weight(inferred_category),
    )


# ============================================================
# CANONICAL REQUIREMENT BUILDER
# ============================================================

_NON_QUALIFICATION_PATTERNS = (
    re.compile(r"\brequired to report\b.{0,60}\bvaccines?\b", re.IGNORECASE),
    re.compile(r"\bmust apply (?:online|through|via)\b", re.IGNORECASE),
    re.compile(
        r"\b(?:internal|external) (?:career|careers|job|jobs) (?:portal|site|board|page)\b",
        re.IGNORECASE,
    ),
    # Instructions for current employees ("If you are an employee of
    # Intact or belairdirect, please apply ... on Internal Career Site").
    re.compile(
        r"\bif you are (?:an? )?(?:current |existing )?(?:employee|team member|staff)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"^\s*physical ability to perform (?:the )?(?:essential )?duties\b",
        re.IGNORECASE,
    ),
    # Applicant screening questions ("Are you legally authorized...?",
    # "Do you have experience...?") are not qualifications the resume
    # can prove or disprove; the stated requirements already cover them.
    re.compile(
        r"^\s*(?:are|do|does|have|has|can|will|would|is)\s+you\b.*\?\s*$",
        re.IGNORECASE | re.DOTALL,
    ),
    # Employer statements, not qualifications (Intact posting, 2026-11-09):
    # equal opportunity / equity, accommodation offers, land
    # acknowledgements.
    re.compile(r"\bequal (?:opportunity|employment)\b", re.IGNORECASE),
    re.compile(r"\bequity[- ](?:deserving|seeking|describing)\b", re.IGNORECASE),
    re.compile(
        r"\bwe (?:encourage|welcome|invite) (?:applications|applicants|candidates|people)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:accommodations?|adjustments?)\b.{0,120}\b(?:recruitment|hiring|application|selection|interview)\b",
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        r"\b(?:recruitment|hiring|application|selection|interview) process\b.{0,60}\baccessible\b",
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(r"\bland acknowledg\w*|\bwe acknowledge that we\b", re.IGNORECASE),
    # Job logistics: conditions of the job, not something a resume shows.
    re.compile(r"^\s*(?:start date|work model|schedule|shift|hours)\s*:", re.IGNORECASE),
    re.compile(r"\b\d+\s*hours? (?:per|a|each) week\b", re.IGNORECASE),
    re.compile(r"\bin[- ]office\b|\bhybrid (?:work|arrangement|model|schedule)\b", re.IGNORECASE),
    re.compile(
        r"^\s*(?:salary|pay|compensation|bonus|benefits?|pension|perks)\b",
        re.IGNORECASE,
    ),
)


def _is_non_qualification_text(text: str) -> bool:
    """True for application-process notices and generic boilerplate."""
    value = str(text or "")
    return any(p.search(value) for p in _NON_QUALIFICATION_PATTERNS)


def _requirement_tokens(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", str(text or "").lower())


def _remove_near_duplicate_requirements(
    requirements: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Conservatively drop restatements of a longer requirement already
    kept. Only items of 8+ words with the same importance are compared;
    the earlier item is kept.
    """
    kept: List[Dict[str, Any]] = []
    kept_tokens: List[List[str]] = []
    kept_cores = set()

    for requirement in requirements:
        tokens = _requirement_tokens(requirement.get("requirement", ""))
        duplicate = False

        # Same words apart from plurals and filler ("1 year of customer
        # service ..." / "1 years customer service ...") at any length.
        core = _requirement_core(tokens)
        if core and core in kept_cores:
            continue

        if len(tokens) >= 8:
            token_set = set(tokens)
            joined = " ".join(tokens)

            for other, other_tokens in zip(kept, kept_tokens):
                if len(other_tokens) < 8:
                    continue
                if other.get("importance") != requirement.get("importance"):
                    continue

                other_set = set(other_tokens)
                union = len(token_set | other_set)
                jaccard = (
                    len(token_set & other_set) / union if union else 0.0
                )
                other_joined = " ".join(other_tokens)
                short, long_ = sorted((joined, other_joined), key=len)
                contained = (
                    short in long_ and len(short) / len(long_) >= 0.75
                )

                if jaccard >= 0.85 or contained:
                    duplicate = True
                    break

        if not duplicate:
            kept.append(requirement)
            kept_tokens.append(tokens)
            if core:
                kept_cores.add(core)

    return kept


# "is an asset", "would be an advantage", "is a plus", "nice to have".
_ASSET_WORDING = (
    r"\b(?:an? )?assets?\b|\badvantage(?:ous)?\b|\bis a plus\b"
    r"|\bnice to have\b|\bpreferred\b|\bdesirable\b"
)


_CORE_FILLER = {"a", "an", "the", "of", "in", "with", "and", "or", "to", "for"}


def _requirement_core(tokens: List[str]) -> frozenset:
    words = set()
    for token in tokens:
        if token in _CORE_FILLER:
            continue
        if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
            token = token[:-1]
        words.add(token)
    return frozenset(words) if len(words) >= 3 else frozenset()


# ============================================================
# EXPERIENCE DURATION FROM JOB DATES
# ============================================================

_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}

_DATE_POINT = (
    r"(?:(?P<{p}m>\d{{1,2}})\s*/\s*(?P<{p}y1>(?:19|20)\d{{2}})"
    r"|(?P<{p}mon>[a-z]{{3,9}})\.?\s+(?P<{p}y2>(?:19|20)\d{{2}})"
    r"|(?P<{p}y3>(?:19|20)\d{{2}}))"
)
_DATE_RANGE = re.compile(
    _DATE_POINT.format(p="a")
    + r"\s*(?:-|–|—|to|until|till)\s*"
    + r"(?:(?P<present>present|current|now|today|ongoing)|"
    + _DATE_POINT.format(p="b")
    + r")",
    re.IGNORECASE,
)


def _date_point(match, prefix: str, is_end: bool):
    month = match.group(prefix + "m")
    if month:
        return int(match.group(prefix + "y1")), max(1, min(12, int(month)))
    name = match.group(prefix + "mon")
    if name and name[:3].lower() in _MONTHS:   # "Sept", "September" -> "sep"
        return int(match.group(prefix + "y2")), _MONTHS[name[:3].lower()]
    year = match.group(prefix + "y3") or match.group(prefix + "y2")
    if year:
        return int(year), (12 if is_end else 1)
    return None


def _job_months(dates: str):
    """(start, end) as month numbers for a date range, or None."""
    from datetime import date

    match = _DATE_RANGE.search(str(dates or ""))
    if not match:
        return None
    start = _date_point(match, "a", is_end=False)
    if match.group("present"):
        today = date.today()
        end = (today.year, today.month)
    else:
        end = _date_point(match, "b", is_end=True)
    if not start or not end:
        return None
    start_index = start[0] * 12 + start[1]
    end_index = end[0] * 12 + end[1]
    if end_index < start_index:
        return None
    return start_index, end_index


def _relevant_experience_years(
    requirement_text: str,
    profile: Dict[str, Any],
):
    """Years in dated jobs that relate to the requirement, overlapping
    jobs counted once. Returns (years or None, ["Title, Company (dates)"])."""

    area = [
        token
        for token in _strong_generic_tokens(requirement_text)
        if not token.isdigit() and token not in {"year", "years", "experience"}
    ]
    if not area:
        return None, []

    intervals = []
    labels = []

    for job in profile.get("experience", []) or []:
        if not isinstance(job, dict):
            continue
        span = _job_months(job.get("dates", ""))
        if span is None:
            continue
        text = _normalize_text(" ".join(
            [str(job.get(field, "") or "") for field in ("role", "title", "company")]
            + [str(value) for value in job.get("responsibilities", []) or []]
            + [str(value) for value in job.get("achievements", []) or []]
        ))
        if not any(_token_present(token, text) for token in area):
            continue
        intervals.append(span)
        title = ", ".join(
            part for part in (
                str(job.get("role", "") or job.get("title", "")).strip(),
                str(job.get("company", "")).strip(),
            ) if part
        )
        labels.append(f"{title} ({str(job.get('dates', '')).strip()})")

    if not intervals:
        return None, []

    # Union of month ranges; a range covers its start and end months.
    months = 0
    current_start, current_end = None, None
    for start, end in sorted(intervals):
        if current_end is None or start > current_end + 1:
            if current_end is not None:
                months += current_end - current_start + 1
            current_start, current_end = start, end
        else:
            current_end = max(current_end, end)
    months += current_end - current_start + 1

    return months / 12.0, labels


# ============================================================
# WORK ELIGIBILITY (shown, cannot be shown by a resume)
# ============================================================

WORK_ELIGIBILITY = "work eligibility"

_WORK_ELIGIBILITY = re.compile(
    r"\b(?:eligible|authori[sz]ed|entitled|permitted|legally able)\b.{0,25}\bwork\b"
    r"|\bwork (?:permit|authori[sz]ation|eligibility|visa)\b"
    r"|\bsponsorship\b",
    re.IGNORECASE,
)


# ============================================================
# PERSONAL QUALITIES (listed, never scored)
# ============================================================

PERSONAL_QUALITY = "personal quality"

_PERSONAL_QUALITY_CUES = re.compile(
    r"\bmindset\b|\battitude\b|\bself[- ]starter\b|\bself[- ]motivated\b"
    r"|\bmotivated\b|\bdriven\b|\beager\b|\bexcited\b|\benthusias\w*"
    r"|\bcurio\w*|\bdesire to\b|\bwilling\w*|\bteam player\b"
    r"|\binterpersonal\b|\bcollaborat\w*|\bindependent\w*|\bautonomous\w*"
    r"|\bfeedback\b|\baptitude\b|\bquick(?:ly)? (?:to )?learn\w*"
    r"|\blearn new\b|\bpriorit\w*|\bwork ethic\b|\bpositive\b|\badaptab\w*"
    r"|\bflexib\w*|\bunder pressure\b|\battention to detail\b"
    r"|\bdetail[- ]oriented\b|\bproactive\w*|\bsolution[- ]focused\b"
    # "integrity" only as a personal trait: "Data integrity" is a skill.
    r"|\bpassion\w*|\bprofessionalism\b|\baccountab\w*"
    r"|\b(?:proven|personal|high|honesty and|strong) integrity\b|\bintegrity and\b"
    r"|\bcourte\w*|\bresponsive\w*|\bforward[- ]think\w*|\bresults[- ]driven\b"
    r"|\bagile\b|\boriented\b|\bself[- ]starter\b|\bminimal supervision\b"
)

# Anything concrete keeps an item a real requirement.
_CONCRETE_REQUIREMENT = re.compile(
    r"\bexperience\b|\bexperienced\b|\byears?\b|\bdiploma\b"
    r"|\bdegree (?:in|or)\b|\b(?:university|college|bachelor'?s?|master'?s?) degree\b"
    r"|\bcertif\w*|\blicen[cs]\w*|\bbachelor\w*|\bmaster'?s\b"
)


def _is_personal_quality(requirement: str) -> bool:
    """True when every sentence/clause describes personality or attitude
    and nothing concrete (experience, years, credentials, named tools)
    is asked for.

    "Demonstrated passion for crafting high-end visual content. Ability
    to take a shot from previsualisation through final rendering" stays a
    requirement: its second sentence asks for a concrete ability.
    """

    text = _normalize_text(requirement)

    if not text or _CONCRETE_REQUIREMENT.search(text):
        return False

    if _creative_software_terms(text) or _technical_requirement_terms(text):
        return False

    parts = [
        part.strip()
        for part in re.split(r"(?<=[.!?;])\s+|;\s*", text)
        if len(part.strip().split()) >= 2
    ]

    return bool(parts) and all(
        _PERSONAL_QUALITY_CUES.search(part)
        for part in parts
    )


def build_canonical_requirements(
    job_profile: Any,
) -> List[Dict[str, Any]]:
    """
    Build one normalized list of job requirements.

    The matcher supports both:

    1. Historical specialized requirements used by the
       Garage Living test.
    2. Generic requirements from arbitrary job descriptions.

    Responsibilities and ATS keywords are NOT automatically
    converted into requirements because they are context rather
    than proof that a candidate possesses a qualification.

    Stable REQ IDs are assigned after deduplication.
    """

    profile = _profile_to_dict(job_profile)

    required_experience = (
        profile.get("required_experience", []) or []
    )

    required_skills = (
        profile.get("required_skills", []) or []
    )

    preferred_skills = (
        profile.get("preferred_skills", []) or []
    )

    education_requirements = (
        profile.get("education_requirements", []) or []
    )

    raw_requirements = (
        profile.get("requirements", []) or []
    )

    requirements: List[Dict[str, Any]] = []

    # --------------------------------------------------------
    # Detect historical specialized duration requirements
    # --------------------------------------------------------

    bookkeeping_years = None
    payroll_years = None
    ar_years = None
    ap_years = None
    inventory_years = None
    quickbooks_years = None

    all_duration_sources = []

    all_duration_sources.extend(
        required_experience
    )

    for item in raw_requirements:
        if isinstance(item, dict):
            all_duration_sources.append(
                item.get("requirement", "")
            )
        else:
            all_duration_sources.append(item)

    for item in all_duration_sources:

        text = str(item)
        normalized = _normalize_text(text)
        years = _extract_years(text)

        if years is None:
            continue

        if (
            "bookkeep" in normalized
            and bookkeeping_years is None
        ):
            bookkeeping_years = years

        elif (
            "payroll" in normalized
            and "certification" not in normalized
            and "diploma" not in normalized
            and payroll_years is None
        ):
            payroll_years = years

        elif (
            (
                "accounts receivable" in normalized
                or "a/r" in normalized
            )
            and ar_years is None
        ):
            ar_years = years

        elif (
            (
                "accounts payable" in normalized
                or "a/p" in normalized
            )
            and ap_years is None
        ):
            ap_years = years

        elif (
            "inventory management" in normalized
            and inventory_years is None
        ):
            inventory_years = years

        elif (
            "quickbooks" in normalized
            and quickbooks_years is None
        ):
            quickbooks_years = years

    # A QuickBooks duration requirement exists only when the job text
    # states the years. (An old fallback invented "3+ years" whenever
    # "QuickBooks Online" appeared among the keywords.)

    # --------------------------------------------------------
    # REQUIRED EXPERIENCE — historical mappings
    # --------------------------------------------------------

    if bookkeeping_years is not None:
        requirements.append(
            _req(
                "bookkeeping_years",
                "experience",
                "required",
                (
                    "Bookkeeping — "
                    f"{_format_years(bookkeeping_years)}+ years"
                ),
                5,
            )
        )

    if quickbooks_years is not None:
        requirements.append(
            _req(
                "quickbooks_online_years",
                "software",
                "required",
                (
                    "QuickBooks Online — "
                    f"{_format_years(quickbooks_years)}+ years"
                ),
                5,
            )
        )

    if payroll_years is not None:
        requirements.append(
            _req(
                "payroll_years",
                "experience",
                "required",
                (
                    "Payroll — "
                    f"{_format_years(payroll_years)}+ years"
                ),
                5,
            )
        )

    if ar_years is not None:
        requirements.append(
            _req(
                "ar_years",
                "experience",
                "required",
                (
                    "A/R — "
                    f"{_format_years(ar_years)}+ years"
                ),
                5,
            )
        )

    if ap_years is not None:
        requirements.append(
            _req(
                "ap_years",
                "experience",
                "required",
                (
                    "A/P — "
                    f"{_format_years(ap_years)}+ years"
                ),
                5,
            )
        )

    if inventory_years is not None:
        requirements.append(
            _req(
                "inventory_years",
                "experience",
                "required",
                (
                    "Inventory management — "
                    f"{_format_years(inventory_years)}+ years"
                ),
                5,
            )
        )

    known_duration_keys = {
        "bookkeeping_years",
        "quickbooks_online_years",
        "payroll_years",
        "ar_years",
        "ap_years",
        "inventory_years",
    }

    # --------------------------------------------------------
    # REQUIRED EXPERIENCE — generic fallback
    # --------------------------------------------------------

    for item in required_experience:

        text = str(item).strip()

        if not text:
            continue

        key = _requirement_key(text)

        if key in known_duration_keys:
            continue

        requirements.append(
            _generic_requirement_from_text(
                text,
                "experience",
                "required",
            )
        )

    # --------------------------------------------------------
    # REQUIRED EDUCATION
    # --------------------------------------------------------

    for item in education_requirements:

        text = str(item).strip()

        if not text:
            continue

        normalized = _normalize_text(text)

        if (
            "secondary school" in normalized
            or "high school" in normalized
        ):

            if not any(
                r["key"] == "secondary_school"
                for r in requirements
            ):
                requirements.append(
                    _req(
                        "secondary_school",
                        "education",
                        "required",
                        "Secondary School",
                        3,
                    )
                )

            continue

        requirements.append(
            _generic_requirement_from_text(
                text,
                "education",
                # "Degree or Diploma in IT ... would be an advantage"
                "preferred"
                if re.search(_ASSET_WORDING, text.lower())
                else "required",
            )
        )

    # --------------------------------------------------------
    # REQUIRED SKILLS — historical mappings
    # --------------------------------------------------------

    for item in required_skills:

        text = str(item).strip()

        if not text:
            continue

        normalized = _normalize_text(text)

        matched_specialized = False

        if "cash flow" in normalized:
            requirements.append(
                _req(
                    "cash_flow",
                    "skill",
                    "required",
                    "Cash flow management",
                    2,
                )
            )
            matched_specialized = True

        elif (
            "gst/pst" in normalized
            or (
                "gst" in normalized
                and "pst" in normalized
            )
        ):
            requirements.append(
                _req(
                    "gst_pst",
                    "skill",
                    "required",
                    "GST/PST reporting",
                    2,
                )
            )
            matched_specialized = True

        elif (
            "month-end" in normalized
            or "month end" in normalized
        ):
            requirements.append(
                _req(
                    "month_end_reporting",
                    "skill",
                    "required",
                    "Month-end financial reporting",
                    2,
                )
            )
            matched_specialized = True

        elif "attention to detail" in normalized:
            requirements.append(
                _req(
                    "attention_to_detail",
                    "skill",
                    "required",
                    # The posting's own wording, not a short label.
                    text,
                    2,
                )
            )
            matched_specialized = True

        elif (
            (
                "organization" in normalized
                or "organisational" in normalized
            )
            and "time management" not in normalized
        ):
            requirements.append(
                _req(
                    "organization",
                    "skill",
                    "required",
                    # The posting's own wording, not a short label.
                    text,
                    2,
                )
            )
            matched_specialized = True

        elif "documentation" in normalized:
            requirements.append(
                _req(
                    "documentation",
                    "skill",
                    "required",
                    "Documentation",
                    2,
                )
            )
            matched_specialized = True

        elif (
            "independent" in normalized
            or "independently" in normalized
            or "autonomous" in normalized
        ):
            requirements.append(
                _req(
                    "independent_work",
                    "skill",
                    "required",
                    # The posting's own wording, not a short label.
                    text,
                    2,
                )
            )
            matched_specialized = True

        elif "financial communication" in normalized:
            requirements.append(
                _req(
                    "financial_communication",
                    "skill",
                    "required",
                    "Financial communication",
                    2,
                )
            )
            matched_specialized = True

        if matched_specialized:
            continue

        requirements.append(
            _generic_requirement_from_text(
                text,
                "skill",
                "required",
            )
        )

    # --------------------------------------------------------
    # PREFERRED SKILLS
    # --------------------------------------------------------

    for item in preferred_skills:

        text = str(item).strip()

        if not text:
            continue

        normalized = _normalize_text(text)

        if (
            "inventory tracking" in normalized
            or "inventory reconciliation" in normalized
        ):

            requirements.append(
                _req(
                    "inventory_tracking_reconciliation",
                    "skill",
                    "preferred",
                    "Inventory tracking and reconciliation",
                    1,
                )
            )
            continue

        if "dayforce" in normalized:

            requirements.append(
                _req(
                    "dayforce",
                    "software",
                    "preferred",
                    "Dayforce experience",
                    1,
                )
            )
            continue

        requirements.append(
            _generic_requirement_from_text(
                text,
                "skill",
                "preferred",
            )
        )

    # --------------------------------------------------------
    # PREFERRED EDUCATION / QUALIFICATION
    # --------------------------------------------------------

    preferred_education_text = " ".join(
        str(item)
        for item in preferred_skills
    )

    normalized_preferred_education = _normalize_text(
        preferred_education_text
    )

    if (
        "accounting" in normalized_preferred_education
        and (
            "certification"
            in normalized_preferred_education
            or "diploma"
            in normalized_preferred_education
        )
    ):

        requirements.append(
            _req(
                "accounting_payroll_certification",
                "education",
                "preferred",
                "Accounting/payroll certification or diploma",
                1,
            )
        )

    # --------------------------------------------------------
    # EXPLICIT RAW REQUIREMENTS
    # --------------------------------------------------------

    for item in raw_requirements:

        if isinstance(item, dict):

            text = str(
                item.get(
                    "requirement",
                    "",
                )
            ).strip()

            category = str(
                item.get(
                    "category",
                    "other",
                )
            ).strip().lower()

            importance = str(
                item.get(
                    "importance",
                    "required",
                )
            ).strip().lower()

            if importance not in {
                "required",
                "preferred",
            }:
                importance = "required"

            explicitly_required = bool(
                item.get(
                    "explicitly_required",
                    importance == "required",
                )
            )

        else:

            text = str(item).strip()
            category = "other"
            importance = "required"
            explicitly_required = True

        if not text:
            continue

        key = _requirement_key(text)

        if any(
            existing["key"] == key
            for existing in requirements
        ):
            continue

        canonical = _generic_requirement_from_text(
            text,
            category,
            importance,
        )

        canonical["explicitly_required"] = (
            explicitly_required
        )

        requirements.append(
            canonical
        )

    # --------------------------------------------------------
    # COMMUTE
    # --------------------------------------------------------

    normalized_raw_text = _normalize_text(
        " ".join(
            (
                str(item.get("requirement", ""))
                if isinstance(item, dict)
                else str(item)
            )
            for item in raw_requirements
        )
    )

    if (
        "commute" in normalized_raw_text
        or "reliably commute" in normalized_raw_text
        or "reliable commute" in normalized_raw_text
    ):

        if not any(
            r["key"] == "commute"
            for r in requirements
        ):
            requirements.append(
                _req(
                    "commute",
                    "location",
                    "required",
                    "Reliable commute to the required workplace",
                    0,
                )
            )

    # --------------------------------------------------------
    # DEDUPLICATION
    # --------------------------------------------------------

    deduplicated: List[Dict[str, Any]] = []
    seen_keys = set()
    seen_texts = set()

    for requirement in requirements:

        key = requirement["key"]

        normalized_requirement = _normalize_text(
            requirement["requirement"]
        )

        if key in seen_keys:
            continue

        if (
            normalized_requirement
            and normalized_requirement in seen_texts
        ):
            continue

        seen_keys.add(key)

        if normalized_requirement:
            seen_texts.add(
                normalized_requirement
            )

        deduplicated.append(
            requirement
        )

    # --------------------------------------------------------
    # STABLE REQUIREMENT IDS
    # --------------------------------------------------------

    deduplicated = [
        r for r in deduplicated
        if not _is_non_qualification_text(r.get("requirement", ""))
    ]
    deduplicated = _remove_near_duplicate_requirements(deduplicated)

    # Certifications the posting lists (the analyzer files them separately)
    # count too, unless an existing requirement already says the same.
    for certification in profile.get("certifications", []) or []:
        text = str(certification).strip()
        if not text or _is_non_qualification_text(text):
            continue
        lowered = text.lower()
        if any(
            lowered in str(r.get("requirement", "")).lower()
            or str(r.get("requirement", "")).lower() in lowered
            for r in deduplicated
        ):
            continue
        importance = (
            "preferred" if re.search(_ASSET_WORDING, lowered) else "required"
        )
        deduplicated.append(
            _generic_requirement_from_text(text, "certification", importance)
        )

    # Every work-eligibility statement ("Must be eligible to work in
    # Canada", "No Canadian work experience required however must be
    # eligible to work in Canada") is one condition: keep the first.
    eligibility_seen = False
    grouped = []
    for requirement in deduplicated:
        if _WORK_ELIGIBILITY.search(str(requirement.get("requirement", ""))):
            if eligibility_seen:
                continue
            eligibility_seen = True
            requirement["category"] = WORK_ELIGIBILITY
        grouped.append(requirement)
    deduplicated = grouped

    for index, requirement in enumerate(
        deduplicated,
        start=1,
    ):

        requirement["requirement_id"] = (
            f"REQ-{index:03d}"
        )

        # Personality and attitude ("motivated self-starter", "excited to
        # explore...") cannot be proven by a resume: listed separately,
        # never scored.
        if _is_personal_quality(requirement.get("requirement", "")):
            requirement["category"] = PERSONAL_QUALITY
            requirement["weight"] = 0

    return deduplicated


# ============================================================
# CANDIDATE EVIDENCE
# ============================================================

def _candidate_evidence(
    profile: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Return only verified candidate-provided evidence."""

    evidence = (
        profile.get(
            "candidate_provided_evidence",
            [],
        )
        or []
    )

    result = []

    for item in evidence:

        if not isinstance(item, dict):
            continue

        # Response audit records describe the candidate's answer.
        # They must not be used as evidence for matching requirements.
        if item.get("type") == "job_requirement_response":
            continue

        if (
            item.get(
                "verified_by_candidate",
                True,
            )
            is False
        ):
            continue

        result.append(item)

    return result


def _candidate_evidence_for_requirement(
    profile: Dict[str, Any],
    requirement_id: str,
) -> List[Dict[str, Any]]:
    """
    Return only verified candidate evidence belonging to
    the specific requirement.
    """

    requirement_id = str(
        requirement_id or ""
    ).strip()

    if not requirement_id:
        return []

    result = []

    for item in _candidate_evidence(profile):

        item_requirement_id = str(
            item.get(
                "requirement_id",
                "",
            )
        ).strip()

        field = str(
            item.get(
                "field",
                "",
            )
        ).strip()

        if item_requirement_id == requirement_id:
            result.append(item)
            continue

        if field.endswith(
            f":{requirement_id}"
        ):
            result.append(item)

    return result


def _flatten_candidate_text(
    profile: Dict[str, Any],
    requirement_id: str = "",
) -> str:
    """
    Flatten candidate-provided evidence.

    When requirement_id is supplied, ONLY evidence belonging
    to that requirement is included.
    """

    if requirement_id:

        evidence_items = (
            _candidate_evidence_for_requirement(
                profile,
                requirement_id,
            )
        )

    else:

        evidence_items = _candidate_evidence(
            profile
        )

    chunks: List[str] = []

    for item in evidence_items:

        for field in (
            "requirement",
            "candidate_response",
            "value",
            "reason",
        ):

            chunks.append(
                str(
                    item.get(
                        field,
                        "",
                    )
                )
            )

        evidence = item.get(
            "evidence",
            [],
        ) or []

        if isinstance(evidence, dict):

            evidence = list(
                evidence.values()
            )

        if not isinstance(
            evidence,
            list,
        ):
            evidence = [evidence]

        for value in evidence:

            chunks.append(
                str(value)
            )

    return " ".join(chunks)


# ============================================================
# ORIGINAL RESUME EVIDENCE
# ============================================================

def _flatten_original_experience(
    profile: Dict[str, Any],
) -> str:
    """Flatten work-history evidence without unrelated skills or education."""
    chunks: List[str] = []

    experiences = profile.get("experience", []) or []
    if isinstance(experiences, dict):
        experiences = [experiences]

    for experience in experiences:
        if not isinstance(experience, dict):
            continue

        for field in (
            "company",
            "role",
            "title",
            "location",
            "responsibilities",
            "achievements",
            "description",
        ):
            value = experience.get(field, "")
            if isinstance(value, (list, tuple)):
                chunks.extend(str(item) for item in value)
            elif value:
                chunks.append(str(value))

    return " ".join(chunks)


def _flatten_original_resume(
    profile: Dict[str, Any],
) -> str:
    """Flatten original resume content."""

    chunks: List[str] = []

    chunks.extend(
        str(x)
        for x in (
            profile.get(
                "skills",
                [],
            )
            or []
        )
    )

    chunks.append(
        str(
            profile.get(
                "summary",
                "",
            )
        )
    )

    for experience in (
        profile.get(
            "experience",
            [],
        )
        or []
    ):

        if not isinstance(
            experience,
            dict,
        ):
            continue

        for field in (
            "company",
            "role",
            "location",
            "dates",
        ):

            chunks.append(
                str(
                    experience.get(
                        field,
                        "",
                    )
                )
            )

        chunks.extend(
            str(x)
            for x in (
                experience.get(
                    "responsibilities",
                    [],
                )
                or []
            )
        )

        chunks.extend(
            str(x)
            for x in (
                experience.get(
                    "achievements",
                    [],
                )
                or []
            )
        )

    for education in (
        profile.get(
            "education",
            [],
        )
        or []
    ):

        if not isinstance(
            education,
            dict,
        ):
            continue

        for field in (
            "institution",
            "program",
            "location",
            "dates",
        ):

            chunks.append(
                str(
                    education.get(
                        field,
                        "",
                    )
                )
            )

        chunks.extend(
            str(x)
            for x in (
                education.get(
                    "details",
                    [],
                )
                or []
            )
        )

    for project in (
        profile.get(
            "projects",
            [],
        )
        or []
    ):

        if not isinstance(
            project,
            dict,
        ):
            continue

        chunks.extend(
            str(
                project.get(
                    field,
                    "",
                )
            )
            for field in (
                "name",
                "description",
                "link",
            )
        )

        chunks.extend(
            str(x)
            for x in (
                project.get(
                    "skills",
                    [],
                )
                or []
            )
        )

        chunks.extend(
            str(x)
            for x in (
                project.get(
                    "tools",
                    [],
                )
                or []
            )
        )

    for certification in (
        profile.get(
            "certifications",
            [],
        )
        or []
    ):

        if not isinstance(
            certification,
            dict,
        ):
            continue

        chunks.extend(
            str(
                certification.get(
                    field,
                    "",
                )
            )
            for field in (
                "name",
                "issuer",
                "date",
            )
        )

    # Sections the extractor keeps word for word ("Franchise &
    # Community Engagement", "Awards", ...).
    chunks.extend(additional_section_lines(profile))

    return " ".join(
        chunk
        for chunk in chunks
        if chunk
    )


# ============================================================
# EDUCATION
# ============================================================

def _flatten_education(
    profile: Dict[str, Any],
) -> str:
    """Return only education-related resume text."""

    chunks: List[str] = []

    for education in (
        profile.get(
            "education",
            [],
        )
        or []
    ):

        if not isinstance(
            education,
            dict,
        ):
            continue

        for field in (
            "institution",
            "program",
            "location",
            "dates",
        ):

            chunks.append(
                str(
                    education.get(
                        field,
                        "",
                    )
                )
            )

        details = education.get(
            "details",
            [],
        ) or []

        if isinstance(
            details,
            list,
        ):

            chunks.extend(
                str(x)
                for x in details
            )

        else:

            chunks.append(
                str(details)
            )

    return " ".join(
        chunks
    )


# ============================================================
# YEAR ESTIMATION
# ============================================================

def _claimed_years(
    text: str,
) -> float | None:
    """Estimate duration conservatively."""

    explicit = _extract_years(
        text
    )

    if explicit is not None:
        return explicit

    match = re.search(
        r"(20\d{2})\s*(?:-|–|—|to)\s*(20\d{2}|present|current)",
        text,
        flags=re.IGNORECASE,
    )

    if not match:
        return None

    start = int(
        match.group(1)
    )

    end_text = match.group(2)

    if end_text.lower() in {
        "present",
        "current",
    }:
        from datetime import datetime

        end = datetime.now().year
    else:
        end = int(end_text)

    if end >= start:
        return float(
            end - start
        )

    return None


def _get_required_years(
    requirement: str,
) -> float | None:

    return _extract_years(
        requirement
    )


# ============================================================
# GENERIC TOKEN MATCHING
# ============================================================

_GENERIC_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "be",
    "being",
    "by",
    "can",
    "candidate",
    "for",
    "from",
    "have",
    "has",
    "had",
    "in",
    "including",
    "into",
    "is",
    "it",
    "its",
    "must",
    "of",
    "on",
    "or",
    "our",
    "related",
    "required",
    "should",
    "strong",
    "support",
    "supported",
    "that",
    "the",
    "their",
    "this",
    "to",
    "with",
    "will",
    "work",
    "working",
    "years",
    "year",
    "experience",
    "ability",
    "skills",
    "skill",
    "knowledge",
    "excellent",
    "good",
    "various",
    "level",
    "levels",
    "role",
    "responsibilities",
    "including",
    "individual",
    "individuals",
    "comfortable",
    "strongly",
    "preferred",
    "direct",
    "hands",
    "hand",
    "using",
    "use",
    "users",
    "user",
    "maintain",
    "maintaining",
    "provide",
    "providing",
    "ensure",
    "ensuring",
    "within",
    "across",
    "through",
    "via",
    "maintains",
    "maintained",
    "provides",
    "provided",
    "ensures",
    "ensured",
    "uses",
    "used",
}


_GENERIC_WEAK_TOKENS = {
    "business",
    "businesses",
    "system",
    "systems",
    "data",
    "support",
    "supporting",
    "platform",
    "platforms",
    "application",
    "applications",
    "management",
    "manage",
    "managed",
    "operations",
    "operational",
    "process",
    "processes",
    "team",
    "teams",
    "environment",
    "organization",
    "organizational",
    "communication",
    "documentation",
    "reporting",
    "reports",
    "report",
    "users",
    "user",
    "technical",
    "technology",
    "tools",
    "tool",
    "workflow",
    "workflows",
    "development",
    "developmental",
    "configuration",
    "administration",
    "administrative",
    "experience",
    "platform",
    # Everyday words that showed up as the only "evidence" for creative
    # job requirements (e.g. "under" + "production", "clear" + "details",
    # "players" + "events", "projects" for "balancing multiple projects").
    # "under" itself stays meaningful: "under ... deadlines" is real
    # evidence for "working under deadlines".
    "high",
    "end",
    "clear",
    "detail",
    "details",
    "real",
    "time",
    "final",
    "quality",
    "players",
    "events",
    "production",
    "project",
    "projects",
}


_DISTINCTIVE_TECHNICAL_TERMS = {
    "payroll",
    "netsuite",
    "suitescript",
    "suiteflow",
    "erp",
    "itil",
    "powerbi",
    "crm",
    "quickbooks",
    "dayforce",
    "workday",
    "salesforce",
    "sap",
    "oracle",
    "servicenow",
    "javascript",
    "python",
    "sql",
    "maya",
    "arnold",
    "nuke",
}


def _meaningful_tokens(
    text: str,
) -> List[str]:
    """
    Extract meaningful tokens.

    Generic professional words are removed so broad resume
    vocabulary cannot satisfy specialized requirements.
    """

    normalized = _normalize_text(
        text
    )

    tokens = re.findall(
        r"[a-z0-9]+",
        normalized,
    )

    result = []

    for token in tokens:

        if token in _GENERIC_STOPWORDS:
            continue

        if token in _GENERIC_WEAK_TOKENS:
            continue

        if (
            len(token) <= 2
            and not token.isdigit()
        ):
            continue

        result.append(token)

    return list(
        dict.fromkeys(
            result
        )
    )


def _token_present(
    token: str,
    text: str,
) -> bool:
    """
    Conservative token presence check.

    Handles common singular/plural variants.
    """

    normalized = _normalize_text(
        text
    )

    if re.search(
        rf"\b{re.escape(token)}\b",
        normalized,
    ):
        return True

    if token.endswith("s"):

        singular = token[:-1]

        if singular:
            return bool(
                re.search(
                    rf"\b{re.escape(singular)}\b",
                    normalized,
                )
            )

    return False


def _contains_phrase(
    text: str,
    phrase: str,
) -> bool:
    """Check whether a normalized phrase occurs as a phrase."""

    normalized_text = _normalize_text(text)
    normalized_phrase = _normalize_text(phrase)

    if not normalized_phrase:
        return False

    return normalized_phrase in normalized_text


# ============================================================
# SPECIALIZED GENERIC REQUIREMENT DETECTION
# ============================================================

_GENERIC_TECHNICAL_REQUIREMENT_PATTERNS = (
    "netsuite",
    "suitescript",
    "suiteflow",
    "power bi",
    "powerbi",
    "salesforce",
    "servicenow",
    "quickbooks",
    "dayforce",
    "workday",
    "sap",
    "oracle",
    "crm",
    "erp",
    "javascript",
    "python",
    "sql",
    "scripting",
    "workflow tools",
    "workflow tool",
)


# Named creative / 3D / post-production software. Matched as whole words
# (so "unity" never matches inside "community") and reduced to one
# canonical name per tool so "UE5" in a resume satisfies "Unreal".
_CREATIVE_SOFTWARE_ALIASES = (
    ("unreal engine", "unreal"),
    ("unreal", "unreal"),
    ("ue4", "unreal"),
    ("ue5", "unreal"),
    ("autodesk maya", "maya"),
    ("maya", "maya"),
    ("3ds max", "3ds max"),
    ("3dsmax", "3ds max"),
    ("3ds", "3ds max"),
    ("unity", "unity"),
    ("frostbite", "frostbite"),
    ("houdini", "houdini"),
    ("blender", "blender"),
    ("katana", "katana"),
    ("arnold", "arnold"),
    ("nuke", "nuke"),
    ("adobe photoshop", "photoshop"),
    ("photoshop", "photoshop"),
    ("adobe lightroom", "lightroom"),
    ("lightroom", "lightroom"),
    ("after effects", "after effects"),
    ("premiere pro", "premiere pro"),
    ("davinci resolve", "davinci resolve"),
    ("substance painter", "substance painter"),
    ("substance designer", "substance designer"),
    ("zbrush", "zbrush"),
    ("cinema 4d", "cinema 4d"),
    ("redshift", "redshift"),
    ("renderman", "renderman"),
    ("v ray", "v-ray"),
    ("vray", "v-ray"),
    ("motionbuilder", "motionbuilder"),
)

_CREATIVE_SOFTWARE_PATTERNS = tuple(
    (
        re.compile(
            r"(?<![a-z0-9])"
            + r"[\s\-]?".join(re.escape(part) for part in alias.split())
            + r"(?![a-z0-9])"
        ),
        canonical,
    )
    for alias, canonical in _CREATIVE_SOFTWARE_ALIASES
)


def _creative_software_terms(text: str) -> List[str]:
    """Canonical creative-software names mentioned in text, in order."""
    normalized = _normalize_text(text)
    found: List[str] = []
    for pattern, canonical in _CREATIVE_SOFTWARE_PATTERNS:
        if canonical not in found and pattern.search(normalized):
            found.append(canonical)
    return found


def _is_specialized_technical_requirement(
    requirement: str,
) -> bool:
    """Return True when a requirement needs exact technical evidence."""

    text = _normalize_text(
        requirement
    )

    return any(
        pattern in text
        for pattern in _GENERIC_TECHNICAL_REQUIREMENT_PATTERNS
    ) or bool(_creative_software_terms(text))


def _technical_requirement_terms(
    requirement: str,
) -> List[str]:
    """
    Extract exact technical terms from a generic requirement.
    """

    text = _normalize_text(
        requirement
    )

    terms: List[str] = []

    phrase_terms = [
        "netsuite",
        "suitescript",
        "suiteflow",
        "power bi",
        "powerbi",
        "power automate",
        "microsoft power automate",
        "salesforce",
        "servicenow",
        "quickbooks",
        "dayforce",
        "workday",
        "sap",
        "oracle",
        "crm",
        "erp",
        "javascript",
        "python",
        "sql",
        "scripting",
    ]

    for term in phrase_terms:

        # Whole words only: "erp" must not be found inside "interpret",
        # "interpersonal" or "enterprise".
        if re.search(
            r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])",
            text,
        ):
            terms.append(term)

    return list(
        dict.fromkeys(
            terms
        )
    )


def _specialized_technical_match(
    requirement: str,
    candidate_text: str,
) -> Tuple[bool, List[str]]:
    """
    Match specialized software/technology requirements.

    Specialized technical requirements require actual technical
    terminology. Generic words such as 'system', 'data',
    'business', 'support', or 'platform' are never sufficient.
    """

    if not candidate_text:
        return False, []

    requirement_text = _normalize_text(
        requirement
    )

    candidate_normalized = _normalize_text(
        candidate_text
    )

    terms = _technical_requirement_terms(
        requirement_text
    )

    creative_required = _creative_software_terms(
        requirement_text
    )

    if not terms and not creative_required:
        return False, []

    creative_in_resume = set(
        _creative_software_terms(
            candidate_normalized
        )
    )

    matched = [
        term
        for term in creative_required
        if term in creative_in_resume
    ]

    for term in terms:

        if term in {
            "power bi",
            "powerbi",
        }:
            if (
                "power bi" in candidate_normalized
                or "powerbi" in candidate_normalized
            ):
                matched.append("Power BI")

        elif _contains_phrase(
            candidate_normalized,
            term,
        ):
            matched.append(term)

    if not matched:
        return False, []

    return (
        True,
        [
            f"Resume evidence: {term}"
            for term in matched
        ],
    )


# ============================================================
# TECHNICAL DOMAIN MATCHING
# ============================================================

_TECHNICAL_DOMAIN_GROUPS = {
    "linux": (
        "linux",
        "ubuntu",
        "debian",
        "red hat",
        "red hat enterprise linux",
        "rhel",
        "fedora",
        "centos",
    ),
    "erp": (
        "erp",
        "enterprise resource planning",
        "netsuite",
        "sap",
        "oracle erp",
        "dynamics 365",
        "microsoft dynamics",
    ),
    "scripting": (
        "scripting",
        "scripts",
        "javascript",
        "suite script",
        "suitescript",
        "python",
    ),
    # Not the bare word "workflow": "explore new workflows" or "engine
    # workflows" are not workflow-automation requirements.
    "workflow": (
        "suiteflow",
        "workflow automation",
        "automated workflow",
        "automated workflows",
        "workflow tool",
        "workflow tools",
        "power automate",
    ),
    "integration": (
        "integration",
        "integrations",
        "api integration",
        "system integration",
        "systems integration",
    ),
    "migration": (
        "data migration",
        "system migration",
        "migration project",
        "migrated data",
    ),
    "configuration": (
        "configuration",
        "configured",
        "configuring",
        "system configuration",
    ),
    "system administration": (
        "system administration",
        "systems administration",
        "application administration",
        "erp administration",
        "netsuite administration",
    ),
    "data governance": (
        "data governance",
        "data integrity",
        "data quality",
        "data validation",
        "data reconciliation",
        "deduplication",
    ),
    "sdlc": (
        "sdlc",
        "software development lifecycle",
        "software development life cycle",
    ),
}


def _technical_domain_groups_for_requirement(
    requirement: str,
) -> List[str]:
    """
    Determine which specialized technical domains are explicitly
    requested by a requirement.
    """

    text = _normalize_text(
        requirement
    )

    groups = []

    for group_name, phrases in _TECHNICAL_DOMAIN_GROUPS.items():

        if any(
            phrase in text
            for phrase in phrases
        ):
            groups.append(group_name)

    return groups


def _is_technical_domain_requirement(
    requirement: str,
) -> bool:
    """
    Identify requirements that describe specialized technology,
    IT, data, or business-system domains.
    """

    return bool(
        _technical_domain_groups_for_requirement(
            requirement
        )
    )


def _technical_domain_match(
    requirement: str,
    candidate_text: str,
) -> Tuple[bool, List[str]]:
    """
    Require meaningful domain-specific terminology for
    specialized technology/IT requirements.

    A generic occurrence of words such as 'system', 'data',
    'support', 'configuration', or 'management' is not enough.

    For requirements containing multiple specialized domains,
    evidence must support the major domain combination rather
    than merely one incidental word.
    """

    if not candidate_text:
        return False, []

    requirement_text = _normalize_text(
        requirement
    )

    candidate_normalized = _normalize_text(
        candidate_text
    )

    groups = _technical_domain_groups_for_requirement(
        requirement_text
    )

    if not groups:
        return False, []

    matched_groups = []

    for group_name in groups:

        phrases = _TECHNICAL_DOMAIN_GROUPS[
            group_name
        ]

        matched_phrase = None

        for phrase in phrases:

            if phrase in candidate_normalized:
                matched_phrase = phrase
                break

        if matched_phrase:
            matched_groups.append(
                (
                    group_name,
                    matched_phrase,
                )
            )

    if not matched_groups:
        return False, []

    # A requirement mentioning a specific named technology
    # such as NetSuite/ERP/SuiteScript is satisfied only by
    # actual matching technical terminology.
    #
    # For multi-domain requirements, one exact strong domain
    # can establish partial relevance, but this function only
    # returns MATCHED evidence when the requirement is not
    # explicitly combining several independent technologies.
    strong_named_terms = {
        "netsuite",
        "suitescript",
        "suiteflow",
        "erp",
        "javascript",
        "python",
        "sql",
        "salesforce",
        "servicenow",
        "quickbooks",
        "dayforce",
        "workday",
        "sap",
        "oracle",
        "itil",
        "power bi",
        "powerbi",
        "crm",
    }

    named_requirement_terms = []

    for term in strong_named_terms:
        if term in requirement_text:
            named_requirement_terms.append(term)

    if named_requirement_terms:

        matched_named_terms = [
            term
            for term in named_requirement_terms
            if (
                term in candidate_normalized
                or (
                    term == "power bi"
                    and "powerbi" in candidate_normalized
                )
            )
        ]

        if not matched_named_terms:
            return False, []

        return (
            True,
            [
                f"Resume evidence: {term}"
                for term in matched_named_terms
            ],
        )

    # Generic technical-domain requirements need a meaningful
    # domain phrase, not merely generic vocabulary.
    evidence = [
        f"Resume evidence: {phrase}"
        for _, phrase in matched_groups
    ]

    # Requirements combining two or more distinct technical
    # domains should not be satisfied by one generic overlap.
    if len(groups) >= 2 and len(matched_groups) < 2:
        return False, []

    return True, evidence


# ============================================================
# EDUCATION MATCHING
# ============================================================

def _education_field_match(requirement, education_text):
    """Conservatively match education requirements against actual fields."""
    import re
    import unicodedata

    def normalize(value):
        value = unicodedata.normalize("NFKD", str(value or ""))
        value = "".join(
            char for char in value
            if not unicodedata.combining(char)
        )
        value = value.lower().replace("&", " and ")
        value = re.sub(r"[^a-z0-9]+", " ", value)
        return " ".join(value.split())

    req = normalize(requirement)
    edu = normalize(education_text)

    if not req or not edu:
        return False, []

    # Each group represents an explicitly named qualification field.
    # A generic diploma in another field must not satisfy these fields.
    discipline_groups = (
        (
            "information technology",
            "information technologies",
            "information tech",
            "it",
        ),
        (
            "computer information systems",
            "computer information system",
            "information systems",
            "information system",
        ),
        (
            "business technology management",
            "business technology management",
        ),
        (
            "business administration",
            "business administration",
        ),
        (
            "computer science",
            "computer sciences",
        ),
    )

    def contains_phrase(text, phrase):
        return (" " + phrase + " ") in (" " + text + " ")

    required_groups = [
        aliases
        for aliases in discipline_groups
        if any(contains_phrase(req, normalize(alias)) for alias in aliases)
    ]

    if required_groups:
        for aliases in required_groups:
            for alias in aliases:
                normalized_alias = normalize(alias)
                if contains_phrase(edu, normalized_alias):
                    return True, [
                        "Education field matches: " + alias
                    ]

        # Do not accept a generic diploma/degree when the job names
        # specific fields. "Related field" is not proof by itself.
        return False, []

    # Only genuinely generic requirements can accept any diploma/degree.
    generic_phrases = (
        "post secondary education",
        "secondary school",
        "high school",
        "college diploma or degree",
        "degree or diploma",
        "diploma or degree",
        "any degree",
        "any diploma",
        "a diploma",
        "a degree",
        "bachelor degree",
        "bachelors degree",
        "masters degree",
        "master degree",
    )

    if any(contains_phrase(req, normalize(p)) for p in generic_phrases):
        education_credentials = (
            "diploma",
            "degree",
            "bachelor",
            "bachelors",
            "master",
            "masters",
            "certificate",
        )
        if any(
            contains_phrase(edu, credential)
            for credential in education_credentials
        ):
            return True, ["Relevant education credential found"]

    # Conservative fallback for other field-specific requirements.
    stop_words = {
        "a", "an", "and", "or", "the", "in", "of", "for",
        "with", "related", "field", "degree", "diploma",
        "certificate", "college", "university", "program",
        "programs", "education", "post", "secondary",
    }

    tokens = {
        token for token in req.split()
        if len(token) > 2 and token not in stop_words
    }

    if tokens:
        matched_tokens = [
            token for token in tokens
            if contains_phrase(edu, token)
        ]
        if matched_tokens and len(matched_tokens) >= max(
            1, (len(tokens) + 1) // 2
        ):
            return True, [
                "Education field keyword match: "
                + ", ".join(matched_tokens)
            ]

    return False, []


# SENSITIVE REQUIREMENTS
# ============================================================

def _requirement_is_likely_sensitive(
    requirement: str,
) -> bool:
    """
    Identify requirements that should not be inferred from
    generic resume overlap.

    These are intentionally conservative.
    """

    text = _normalize_text(
        requirement
    )

    sensitive_terms = (
        "christ",
        "christian",
        "christianity",
        "jesus",
        "faith",
        "religious",
        "religion",
        "church",
        "bible",
        "personal relationship with",
        "religious belief",
    )

    return any(
        term in text
        for term in sensitive_terms
    )


# ============================================================
# GENERIC REQUIREMENT PROFILES
# ============================================================

_GENERIC_SOFT_SKILL_PHRASES = (
    "attention to detail",
    "communication",
    "interpersonal skills",
    "problem solving",
    "problem-solving",
    "time management",
    "organization",
    "organizational skills",
    "organized",
    "highly organized",
    "organised",
    "highly organised",
    "collaboration",
    "teamwork",
    "leadership",
    "adaptability",
    "sound judgment",
    "good judgment",
    "sound judgement",
    "good judgement",
    "decision making",
    "decision-making",
    "initiative",
    "prioritization",
    "facilitation",
    "conflict resolution",
    "customer service",
    "critical thinking",
    "analytical",
    "analytical skills",
    "written communication",
    "verbal communication",
)


def _is_broad_soft_skill_requirement(
    requirement: str,
) -> bool:
    """Identify common workplace/soft-skill requirements."""

    text = _normalize_text(
        requirement
    )

    return any(
        phrase in text
        for phrase in _GENERIC_SOFT_SKILL_PHRASES
    )


def _strong_generic_tokens(
    requirement: str,
) -> List[str]:
    """
    Return requirement tokens that can legitimately establish
    generic semantic overlap.

    Weak professional vocabulary, requirement grammar, and
    duration number words are deliberately excluded.
    """

    tokens = _meaningful_tokens(
        requirement
    )

    requirement_noise = {
        "least", "minimum", "min", "at", "above",
        "more", "than", "required", "requirement",
        "preferably", "approximately", "about",
        "one", "two", "three", "four", "five",
        "six", "seven", "eight", "nine", "ten",
    }

    return [
        token
        for token in tokens
        if token not in _GENERIC_WEAK_TOKENS
        and token not in _GENERIC_STOPWORDS
        and token not in requirement_noise
    ]

def _generic_requirement_match(
    requirement: str,
    candidate_text: str,
    category: str,
) -> Tuple[bool, List[str]]:
    """
    Category-aware generic matching.

    This is intentionally more conservative than simple token
    overlap. It prevents broad terms such as 'business',
    'system', 'data', 'support', and 'management' from
    independently producing matches.
    """

    normalized_requirement = _normalize_text(
        requirement
    )

    normalized_candidate = _normalize_text(
        candidate_text
    )

    if not normalized_candidate:
        return False, []

    if _requirement_is_likely_sensitive(
        normalized_requirement
    ):
        return False, []

    # --------------------------------------------------------
    # Exact phrase
    # --------------------------------------------------------

    is_analytical_requirement = (
        _is_broad_soft_skill_requirement(normalized_requirement)
        and re.search(
            r"\banalyt(?:ical|ics?)\b|\bdata analysis\b",
            normalized_requirement,
        )
        is not None
    )

    if (
        normalized_requirement
        and normalized_requirement in normalized_candidate
        and not is_analytical_requirement
    ):
        return (
            True,
            [
                f"Evidence: {normalized_requirement}"
            ],
        )

    # --------------------------------------------------------
    # Technical/software requirements
    # --------------------------------------------------------

    if (
        category == "software"
        or _is_specialized_technical_requirement(
            normalized_requirement
        )
    ):

        found, evidence = (
            _specialized_technical_match(
                normalized_requirement,
                normalized_candidate,
            )
        )

        if found:
            return True, evidence

        found, evidence = (
            _technical_domain_match(
                normalized_requirement,
                normalized_candidate,
            )
        )

        if found:
            return True, evidence

        # Do not use broad token overlap for software/technical
        # requirements.
        return False, []

    # --------------------------------------------------------
    # Specialized technical domains
    # --------------------------------------------------------

    if _is_technical_domain_requirement(
        normalized_requirement
    ):

        found, evidence = (
            _technical_domain_match(
                normalized_requirement,
                normalized_candidate,
            )
        )

        if found:
            return True, evidence

        return False, []

    # --------------------------------------------------------
    # Soft skills
    # --------------------------------------------------------

    if _is_broad_soft_skill_requirement(
        normalized_requirement
    ):

        # Targeted analytical evidence.
        if re.search(r"\banalyt(?:ical|ics?)\b|\bdata analysis\b", normalized_requirement):
            analytical_indicators = [
                "review", "reviewed", "reviewing",
                "analyze", "analyzed", "analysed", "analysis",
                "assess", "assessed", "evaluate", "evaluated",
                "compare", "compared", "identify", "identified",
                "verify", "verified", "investigate", "investigated",
                "discrepancy", "discrepancies",
                "inconsistency", "inconsistencies",
                "calculate", "calculated", "interpret", "interpreted",
                "checked",
            ]

            matched_indicators = [
                indicator
                for indicator in analytical_indicators
                if re.search(
                    r"\b" + re.escape(indicator) + r"\b",
                    candidate_text.lower(),
                )
            ]

            if len(matched_indicators) >= 2:
                return True, [
                    "Analytical evidence: " + ", ".join(matched_indicators)
                ]

            return False, []

        # Targeted organization evidence.
        # Candidate text is already scoped to this requirement ID.
        if re.search(
            r"\\b(?:highly\\s+)?(?:organiz(?:ed|ation|ational)|organis(?:ed|ation|ational))\\b",
            normalized_requirement,
        ):
            organization_indicators = (
                "scheduling",
                "schedule",
                "reminders",
                "booking",
                "bookings",
                "reservation",
                "reservations",
                "coordinating",
                "coordinated",
                "coordination",
                "tracked",
                "tracking",
                "maintained",
                "updated",
                "organized",
                "organised",
                "prioritized",
                "prioritised",
                "records",
                "planning",
                "planned",
            )

            matched_indicators = [
                indicator
                for indicator in organization_indicators
                if re.search(
                    rf"\\b{indicator}\\b",
                    normalized_candidate,
                )
            ]

            # Require multiple concrete indicators rather than
            # awarding a match for a generic claim alone.
            if len(matched_indicators) >= 2:
                return (
                    True,
                    [
                        "Evidence: organization-related activity "
                        f"({indicator})"
                        for indicator in matched_indicators[:3]
                    ],
                )

        # Targeted judgment and decision-making evidence.
        # Candidate text is already scoped to this requirement ID.
        if re.search(
            r"\b(?:judg(?:e)?ment|decision[ -]making)\b",
            normalized_requirement,
        ):
            judgment_indicators = (
                "assessed",
                "evaluated",
                "prioritized",
                "prioritised",
                "considered",
                "determined",
                "decided",
                "selected",
                "resolved",
                "identified",
                "weighed",
                "escalated",
                "risk",
                "safety",
                "procedure",
                "policy",
            )

            matched_indicators = [
                indicator
                for indicator in judgment_indicators
                if re.search(
                    rf"\b{indicator}\b",
                    normalized_candidate,
                )
            ]

            if matched_indicators:
                return (
                    True,
                    [
                        "Evidence: judgment-related activity "
                        f"({matched_indicators[0]})"
                    ],
                )

        # Targeted communication evidence.
        # Candidate text is already scoped to this requirement ID
        # by the existing matching pipeline.
        if re.search(
            r"\bcommunication\b",
            normalized_requirement,
        ):
            communication_indicators = (
                "communicat(?:e|ed|es|ing|ion|ions)",
                "phone",
                "telephone",
                "email",
                "emails",
                "correspondence",
                "explained",
                "explaining",
                "clarified",
                "clarifying",
                "discussed",
                "responded",
            )

            # Report the word actually found ("communication"), not the
            # pattern ("communicat(?:e|ed|...)").
            matched_indicators = []
            for indicator in communication_indicators:
                found_word = re.search(
                    rf"\b{indicator}\b",
                    normalized_candidate,
                )
                if found_word:
                    matched_indicators.append(found_word.group(0))

            if matched_indicators:
                return (
                    True,
                    [
                        "Evidence: communication-related activity "
                        f"({matched_indicators[0]})"
                    ],
                )

        # Exact phrase already handled above.
        #
        # For soft skills, require at least one strong semantic
        # term. Do not treat words such as 'business',
        # 'management', 'support', or 'communication' alone as
        # evidence for unrelated requirements.
        tokens = _strong_generic_tokens(
            normalized_requirement
        )

        matched_tokens = [
            token
            for token in tokens
            if _token_present(
                token,
                normalized_candidate,
            )
        ]

        if len(matched_tokens) >= 1:
            return (
                True,
                [
                    f"Evidence: {token}"
                    for token in matched_tokens[:3]
                ],
            )

        return False, []

    # --------------------------------------------------------
    # Generic experience requirements
    # --------------------------------------------------------

    if category == "experience":

        tokens = _strong_generic_tokens(
            normalized_requirement
        )

        matched_tokens = [
            token
            for token in tokens
            if _token_present(
                token,
                normalized_candidate,
            )
        ]

        # Experience requirements need domain substance.
        # One weak/general token is never sufficient.
        if len(matched_tokens) >= 2:

            return (
                True,
                [
                    f"Evidence: {token}"
                    for token in matched_tokens[:5]
                ],
            )

        # A distinctive technical term can establish an
        # experience-area match.
        distinctive = [
            token
            for token in matched_tokens
            if token in _DISTINCTIVE_TECHNICAL_TERMS
        ]

        if distinctive:

            return (
                True,
                [
                    f"Evidence: {token}"
                    for token in distinctive
                ],
            )

        return False, []

    # --------------------------------------------------------
    # Generic skills
    # --------------------------------------------------------

    tokens = _strong_generic_tokens(
        normalized_requirement
    )

    matched_tokens = [
        token
        for token in tokens
        if _token_present(
            token,
            normalized_candidate,
        )
    ]

    if not matched_tokens:
        return False, []

    # One distinctive term is strong enough.
    distinctive = [
        token
        for token in matched_tokens
        if token in _DISTINCTIVE_TECHNICAL_TERMS
    ]

    if distinctive:

        return (
            True,
            [
                f"Evidence: {token}"
                for token in distinctive
            ],
        )

    # For ordinary generic skills, require two meaningful
    # overlapping terms. This avoids matching on isolated words
    # such as 'business', 'data', or 'management'.
    if len(matched_tokens) >= 2:

        return (
            True,
            [
                f"Evidence: {token}"
                for token in matched_tokens[:5]
            ],
        )

    return False, []


def _generic_text_match(
    requirement: str,
    candidate_text: str,
    category: str = "skill",
) -> Tuple[
    bool,
    List[str],
]:
    """
    Conservative category-aware generic matching.

    This function intentionally does not infer possession from
    broad vocabulary alone.
    """

    return _generic_requirement_match(
        requirement,
        candidate_text,
        category,
    )


def _office_365_skill_alias_match(
    requirement: str,
    profile: Dict[str, Any],
    category: str,
) -> Tuple[bool, List[str]]:
    """
    Match equivalent Office 365 skill labels without inferring
    work experience from a skills-list entry.
    """

    if str(category or "").strip().lower() != "skill":
        return False, []

    normalized_requirement = _normalize_text(requirement)

    office_aliases = {
        "ms office/m365",
        "ms office m365",
        "microsoft office 365",
        "microsoft 365",
        "m365",
    }

    if normalized_requirement not in office_aliases:
        return False, []

    skills = profile.get("skills", []) or []
    if isinstance(skills, str):
        skills = [skills]

    accepted_skill_labels = {
        "ms office/m365",
        "ms office m365",
        "microsoft office 365",
        "microsoft 365",
        "m365",
    }

    for skill in skills:
        normalized_skill = _normalize_text(skill)

        if normalized_skill in accepted_skill_labels:
            return (
                True,
                [f"Resume skill evidence: {normalized_skill}"],
            )

    return False, []


def _generic_resume_match(
    requirement: str,
    profile: Dict[str, Any],
    category: str = "skill",
) -> Tuple[
    bool,
    List[str],
]:
    alias_found, alias_evidence = _office_365_skill_alias_match(
        requirement,
        profile,
        category,
    )
    if alias_found:
        return True, alias_evidence

    if str(category or "").strip().lower() == "experience":
        resume_text = _flatten_original_experience(profile)
    else:
        resume_text = _flatten_original_resume(profile)

    return _generic_text_match(
        requirement,
        resume_text,
        category,
    )


def _generic_candidate_match(
    requirement: str,
    candidate_text: str,
    category: str = "skill",
) -> Tuple[
    bool,
    List[str],
]:

    return _generic_text_match(
        requirement,
        candidate_text,
        category,
    )


# ============================================================
# HISTORICAL SPECIALIZED MATCHING
# ============================================================

_TIME_MANAGEMENT_SIGNALS = (
    ("scheduling", re.compile(r"\bschedul\w*")),
    ("prioritizing", re.compile(r"\bprioriti[sz]\w*")),
    ("deadlines", re.compile(r"\bdeadlines?\b")),
    ("timelines", re.compile(r"\btimelines?\b")),
    ("coordination", re.compile(r"\bcoordinat\w*")),
    ("time management", re.compile(r"\btime[ -]management\b")),
)


def _time_management_signals(text: str) -> List[str]:
    """Distinct concrete time-management signals found in text."""
    value = str(text or "").lower()
    return [
        label
        for label, pattern in _TIME_MANAGEMENT_SIGNALS
        if pattern.search(value)
    ]


def _has_candidate_evidence_for_key(
    requirement_key: str,
    candidate_text: str,
) -> bool:

    text = _normalize_text(
        candidate_text
    )

    if not text:
        return False

    if requirement_key == "quickbooks_online_years":
        return "quickbooks" in text

    if requirement_key == "bookkeeping_years":
        return "bookkeep" in text

    if requirement_key == "payroll_years":
        return "payroll" in text

    if requirement_key == "ar_years":
        return (
            "accounts receivable" in text
            or "a/r" in text
        )

    if requirement_key == "ap_years":
        return (
            "accounts payable" in text
            or "a/p" in text
        )

    if requirement_key == "inventory_years":
        return "inventory" in text

    if requirement_key == "cash_flow":
        return "cash flow" in text

    if requirement_key == "gst_pst":
        return (
            "gst" in text
            and "pst" in text
        )

    if requirement_key == "month_end_reporting":
        return (
            "month-end" in text
            or "month end" in text
        )

    if requirement_key == "attention_to_detail":
        return "attention to detail" in text

    if requirement_key == "organization":
        return (
            "organization" in text
            or "organised" in text
            or "organized" in text
        )

    if requirement_key == "documentation":
        return (
            "documentation" in text
            or "document" in text
        )

    if requirement_key == "independent_work":
        return (
            "independent" in text
            or "independently" in text
            or "autonomous" in text
        )

    if requirement_key == "financial_communication":
        return (
            "financial communication" in text
            or (
                "financial" in text
                and "communication" in text
            )
        )

    if requirement_key == "inventory_tracking_reconciliation":
        return (
            "inventory tracking" in text
            or "inventory reconciliation" in text
        )

    if requirement_key == "dayforce":
        return "dayforce" in text

    if requirement_key == "accounting_payroll_certification":
        return (
            "accounting" in text
            or "payroll certification" in text
            or "payroll diploma" in text
        )

    if requirement_key == "time_management":
        return len(_time_management_signals(text)) >= 1

    return False


def _has_original_evidence_for_key(
    requirement_key: str,
    profile: Dict[str, Any],
) -> Tuple[
    bool,
    str,
]:

    normalized_profile = _normalize_text(
        _flatten_original_resume(
            profile
        )
    )

    if not normalized_profile:
        return False, ""

    keyword_map = {

        "quickbooks_online_years": [
            "quickbooks",
        ],

        "bookkeeping_years": [
            "bookkeep",
        ],

        "payroll_years": [
            "payroll",
        ],

        "ar_years": [
            "accounts receivable",
            "a/r",
        ],

        "ap_years": [
            "accounts payable",
            "a/p",
        ],

        "inventory_years": [
            "inventory",
        ],

        "cash_flow": [
            "cash flow",
        ],

        "gst_pst": [
            "gst",
            "pst",
        ],

        "month_end_reporting": [
            "month-end",
            "month end",
        ],

        "attention_to_detail": [
            "attention to detail",
        ],

        "organization": [
            "organization",
            "organised",
            "organized",
        ],

        "documentation": [
            "documentation",
            "document",
        ],

        "independent_work": [
            "independent",
            "independently",
            "autonomous",
        ],

        "financial_communication": [
            "financial communication",
        ],

        "inventory_tracking_reconciliation": [
            "inventory tracking",
            "inventory reconciliation",
        ],

        "dayforce": [
            "dayforce",
        ],

        "accounting_payroll_certification": [
            "accounting",
            "payroll certification",
            "payroll diploma",
        ],
    }

    if requirement_key == "time_management":
        signals = _time_management_signals(normalized_profile)
        # Two indirect signals (scheduling + deadlines...), or the skill
        # named outright ("Time management and adaptability").
        if len(signals) >= 2 or "time management" in signals:
            return True, ", ".join(signals[:3])
        return False, ""

    keywords = keyword_map.get(
        requirement_key,
        [],
    )

    for keyword in keywords:

        if keyword in normalized_profile:

            # A lone adjective such as 'organized' is not evidence of
            # organization skills; require a concrete anchor as well.
            if requirement_key == "organization" and not re.search(
                r"\b(?:schedul\w*|prioritiz\w*|prioritis\w*|deadlines?|"
                r"timelines?|coordinat\w*|plan(?:s|ned|ning)?)\b",
                normalized_profile,
            ):
                return False, ""

            return (
                True,
                keyword,
            )

    return False, ""


def _get_candidate_duration(
    requirement_key: str,
    candidate_text: str,
) -> float | None:

    text = _normalize_text(
        candidate_text
    )

    relevant = False

    if requirement_key == "quickbooks_online_years":
        relevant = "quickbooks" in text

    elif requirement_key == "bookkeeping_years":
        relevant = "bookkeep" in text

    elif requirement_key == "payroll_years":
        relevant = "payroll" in text

    elif requirement_key == "ar_years":
        relevant = (
            "accounts receivable" in text
            or "a/r" in text
        )

    elif requirement_key == "ap_years":
        relevant = (
            "accounts payable" in text
            or "a/p" in text
        )

    elif requirement_key == "inventory_years":
        relevant = "inventory" in text

    else:

        relevant = (
            _extract_years(
                candidate_text
            ) is not None
        )

    if not relevant:
        return None

    return _claimed_years(
        candidate_text
    )


# ============================================================
# GENERIC CLASSIFICATION
# ============================================================

def _related_education_candidate_match(
    requirement: str,
    candidate_text: str,
    job_context: str,
) -> Tuple[bool, List[str]]:
    """Match a claimed related diploma only when its field is contextualized."""

    req = _normalize_text(requirement)
    candidate = _normalize_text(candidate_text)
    context = _normalize_text(job_context)

    if not req or not candidate or not context:
        return False, []

    if not any(
        phrase in req
        for phrase in (
            "related program",
            "related field",
            "related discipline",
        )
    ):
        return False, []

    credentials = (
        "diploma",
        "degree",
        "certificate",
        "bachelor",
        "master",
    )

    if not any(
        credential in candidate.split()
        for credential in credentials
    ):
        return False, []

    # A healthcare field is accepted only when the job context
    # also establishes healthcare as the relevant domain.
    healthcare_terms = (
        "health care",
        "healthcare",
        "medical",
        "hospital",
        "clinical",
        "nursing",
        "patient care",
    )

    context_has_healthcare = any(
        term in context for term in healthcare_terms
    )
    candidate_has_healthcare = any(
        term in candidate for term in healthcare_terms
    )

    if context_has_healthcare and candidate_has_healthcare:
        return True, [
            "Candidate-provided education: "
            + candidate_text.strip()
        ]

    return False, []


# ============================================================
# RELATED EVIDENCE (PARTIAL ONLY)
# ============================================================
# When nothing on the resume fully meets a requirement, wording that is
# clearly related still deserves partial credit. Each rule names the kind
# of requirement and the resume wording that relates to it. These never
# produce MATCHED, and the evidence quotes the resume line found.
#
# Deliberately explicit: counting shared words gave false partials such
# as "visual" or "services" alone.

_RELATED_EVIDENCE_RULES = (
    (
        "teamwork and collaboration",
        r"\binterpersonal|\bcollaborat|\bteam\s?work|\bteam player"
        r"|\bpart of a (?:collaborative )?team",
        r"\bcollaborat\w*|\bteamwork\b|\bcross[- ]functional\b"
        r"|\bteam members?\b|\bworked (?:closely )?with (?:a |the )?team",
    ),
    (
        "working under deadlines and pressure",
        r"\bpressure\b|\bdeadlines?\b|\bfast[- ]paced\b|\btime[- ]sensitive\b",
        r"\bdeadlines?\b|\bfast[- ]paced\b|\bpeak (?:periods|hours|times)\b"
        r"|\bhigh[- ]volume\b|\btight timelines?\b|\bunder pressure\b",
    ),
    (
        "character posing and animation",
        r"\bpos(?:e|ing) characters?\b|\bcharacter pos\w*|\bcontrol rigs?\b"
        r"|\brigging\b|\banimation tools\b",
        r"\bcharacter pos\w*|\bpos(?:ed|ing) characters?\b|\brigg?ing\b"
        r"|\bcontrol rigs?\b|\banimat\w*",
    ),
    (
        "feedback",
        r"\bfeedback\b|\bcritiques?\b",
        r"\bfeedback\b|\bcritiques?\b",
    ),
    (
        "working independently",
        r"\bindependent\w*|\bself[- ]starter\b|\bself[- ]motivated\b"
        r"|\bown initiative\b|\bminimal supervision\b",
        r"\bindependent\w*|\bself[- ](?:directed|taught|starter|motivated|initiated)\b"
        r"|\bown initiative\b|\bfreelanc\w*",
    ),
    (
        "learning new tools",
        r"\btechnical aptitude\b|\bquick(?:ly)? (?:to )?learn"
        r"|\blearn (?:new )?(?:tools|software|technolog\w*|pipelines)",
        r"\bself[- ]taught\b|\bquickly learn\w*|\blearn(?:ed|t)\b|\badopt\w*"
        r"|\bintegrat\w* (?:new|generative|ai)\b|\bexperiment\w*",
    ),
    (
        "improving workflows and techniques",
        r"\bnew (?:workflows|techniques)\b|\bexplore new\b"
        r"|\bcontinuous(?:ly)? improv\w*",
        # Improvement wording, not the bare word "workflows": a cashier
        # who "supported production workflows" has not explored new ones.
        r"\bautomat\w*|\bexperiment\w*|\bimprov(?:ed|ing)\b|\bstreamlin\w*"
        r"|\boptimi[sz]\w*|\b(?:new|ai|enhanced|automated) workflows?\b",
    ),
    (
        "problem solving",
        r"\bsolution[- ]focused\b|\bproblem[- ]solv\w*|\bsolve (?:issues|problems)\b",
        r"\bsolv(?:ed|ing)\b|\bproblem[- ]solving\b|\bresolv(?:ed|ing)\b"
        r"|\bsolutions?\b",
    ),
    (
        "photography and cinematography",
        r"\b(?:sports? )?(?:photography|cinematography)\b",
        r"\bphotograph\w*|\bcinematograph\w*",
    ),
)

_MAX_EVIDENCE_LENGTH = 140


def _resume_evidence_lines(profile: Dict[str, Any]) -> List[str]:
    """Readable resume lines to quote as evidence, in resume order."""

    lines: List[str] = []

    summary = str(profile.get("summary", "") or "")
    lines.extend(
        part.strip()
        for part in re.split(r"(?<=[.!?])\s+", summary)
        if part.strip()
    )

    for experience in profile.get("experience", []) or []:
        if isinstance(experience, dict):
            for field in ("responsibilities", "achievements"):
                lines.extend(
                    str(value)
                    for value in experience.get(field, []) or []
                )

    for project in profile.get("projects", []) or []:
        if isinstance(project, dict):
            description = str(project.get("description", "") or "")
            lines.extend(
                part.strip()
                for part in re.split(r"(?<=[.!?])\s+", description)
                if part.strip()
            )

    for education in profile.get("education", []) or []:
        if isinstance(education, dict):
            lines.extend(str(value) for value in education.get("details", []) or [])

    lines.extend(additional_section_lines(profile, include_headings=False))
    lines.extend(str(skill) for skill in profile.get("skills", []) or [])

    return [line.strip() for line in lines if line and line.strip()]


def _quote(line: str) -> str:
    line = " ".join(line.split())
    if len(line) > _MAX_EVIDENCE_LENGTH:
        line = line[: _MAX_EVIDENCE_LENGTH - 1].rstrip() + "\u2026"
    return f'"{line}"'


def _related_evidence_partial(
    requirement_text: str,
    profile: Dict[str, Any],
) -> Tuple[str, List[str], str] | None:
    """PARTIAL with quoted resume lines when related wording is found."""

    if _get_required_years(requirement_text) is not None:
        return None   # a stated duration needs real evidence of it

    if _requirement_is_likely_sensitive(requirement_text):
        return None

    requirement = _normalize_text(requirement_text)
    lines = _resume_evidence_lines(profile)

    topics: List[str] = []
    quotes: List[str] = []

    for topic, requirement_pattern, resume_pattern in _RELATED_EVIDENCE_RULES:
        if not re.search(requirement_pattern, requirement):
            continue
        for line in lines:
            if re.search(resume_pattern, _normalize_text(line)):
                topics.append(topic)
                quote = _quote(line)
                if quote not in quotes:
                    quotes.append(quote)
                break

    if not topics:
        return None

    return (
        "PARTIAL",
        [f"Related: {quote}" for quote in quotes[:2]],
        (
            "The resume shows related experience ("
            + ", ".join(topics)
            + ") but does not state this requirement directly."
        ),
    )


# Families of related study fields. A credential in the same family as a
# field the job names counts as partial: related, not the field named.
_EDUCATION_FIELD_FAMILIES = (
    (
        "creative and media",
        (
            "photography", "film", "art", "arts", "design", "animation",
            "visual effects", "vfx", "cinematography", "media",
            "graphic design", "fine arts", "multimedia", "game design",
            "digital media", "illustration",
        ),
    ),
    (
        "computing",
        (
            "information technology", "computer science",
            "information systems", "computer information systems",
            "software engineering", "computer engineering",
            "business technology management",
        ),
    ),
    (
        "business",
        (
            "business administration", "business", "commerce",
            "accounting", "accountancy", "finance", "economics",
            "management",
        ),
    ),
)


def _related_field_education(
    requirement_text: str,
    profile: Dict[str, Any],
) -> Tuple[str, List[str], str] | None:
    """PARTIAL when the resume's education is in a field related to one
    the job names (e.g. a Visual Effects diploma for a Photography, Film,
    Art or Design degree)."""

    def plain_words(text: str) -> str:
        # " degree in photography film art design ... " (no punctuation,
        # so "Photography," still matches " photography ").
        return " " + " ".join(re.findall(r"[a-z0-9]+", str(text).lower())) + " "

    requirement = plain_words(requirement_text)

    for family, fields in _EDUCATION_FIELD_FAMILIES:
        if not any(f" {field} " in requirement for field in fields):
            continue
        for education in profile.get("education", []) or []:
            if not isinstance(education, dict):
                continue
            program = str(
                education.get("program", "")
                or education.get("degree", "")
                or ""
            ).strip()
            text = plain_words(program)
            if program and any(f" {field} " in text for field in fields):
                return (
                    "PARTIAL",
                    [f"Related: {_quote(program)}"],
                    (
                        f"The resume shows study in a related {family} "
                        "field, but not the qualification or field the "
                        "job names."
                    ),
                )

    return None


def _classify_generic_requirement(
    requirement: Dict[str, Any],
    profile: Dict[str, Any],
    candidate_text: str,
    job_context: str = "",
) -> Tuple[
    str,
    List[str],
    str,
]:

    requirement_text = requirement[
        "requirement"
    ]

    category = requirement[
        "category"
    ]

    # --------------------------------------------------------
    # Candidate-provided evidence
    # --------------------------------------------------------

    if candidate_text and category != "education":

        candidate_found, candidate_evidence = (
            _generic_candidate_match(
                requirement_text,
                candidate_text,
                category,
            )
        )

        if candidate_found:

            required_years = _get_required_years(
                requirement_text
            )

            if required_years is not None:

                candidate_years = _claimed_years(
                    candidate_text
                )

                if candidate_years is not None:

                    if candidate_years >= required_years:

                        return (
                            "MATCHED",
                            [
                                (
                                    "Candidate-provided evidence: "
                                    f"{_format_years(candidate_years)} years"
                                )
                            ],
                            (
                                "Candidate-provided evidence "
                                "meets the required "
                                f"{_format_years(required_years)}+ years."
                            ),
                        )

                    return (
                        "PARTIAL",
                        [
                            (
                                "Candidate-provided evidence: "
                                f"{_format_years(candidate_years)} years"
                            )
                        ],
                        (
                            "Candidate-provided evidence "
                            f"indicates {_format_years(candidate_years)} years, "
                            "below the required "
                            f"{_format_years(required_years)}+ years."
                        ),
                    )

                return (
                    "PARTIAL",
                    candidate_evidence,
                    (
                        "Candidate-provided evidence "
                        "supports the experience area, "
                        "but the required duration is "
                        "not established."
                    ),
                )

            return (
                "MATCHED",
                [
                    "Candidate-provided evidence"
                ],
                (
                    "Candidate-provided evidence "
                    "supports this requirement."
                ),
            )

    # --------------------------------------------------------
    # Education
    # --------------------------------------------------------

    if category == "education":

        education_text = _flatten_education(
            profile
        )

        found, evidence = _education_field_match(
            requirement_text,
            education_text,
        )

        if found:

            return (
                "MATCHED",
                evidence,
                (
                    "The resume contains relevant "
                    "education evidence."
                ),
            )

        candidate_found, candidate_evidence = (
            _related_education_candidate_match(
                requirement_text,
                candidate_text,
                job_context,
            )
        )

        if candidate_found:

            return (
                "MATCHED",
                candidate_evidence,
                (
                    "The candidate-provided qualification "
                    "matches the education field indicated "
                    "by the job context."
                ),
            )

        related = _related_field_education(
            requirement_text,
            profile,
        )

        if related is not None:
            return related

        return (
            "MISSING",
            [],
            (
                "No sufficient education evidence "
                "was found for the required field."
            ),
        )

    # --------------------------------------------------------
    # Certification
    # --------------------------------------------------------

    if category == "certification":

        certification_chunks = []

        for item in (
            profile.get(
                "certifications",
                [],
            )
            or []
        ):

            if not isinstance(
                item,
                dict,
            ):
                continue

            certification_chunks.extend(
                str(
                    item.get(
                        field,
                        "",
                    )
                )
                for field in (
                    "name",
                    "issuer",
                    "date",
                )
            )

        certification_text = " ".join(
            certification_chunks
        )

        found, evidence = _generic_text_match(
            requirement_text,
            certification_text,
            category,
        )

        if found:

            return (
                "MATCHED",
                evidence,
                (
                    "The resume contains relevant "
                    "certification evidence."
                ),
            )

        return (
            "MISSING",
            [],
            (
                "No sufficient certification "
                "evidence was found."
            ),
        )

    # --------------------------------------------------------
    # Location
    # --------------------------------------------------------

    if category == "location":

        return (
            "UNKNOWN",
            [],
            (
                "The resume does not establish "
                "whether the candidate satisfies "
                "this location requirement."
            ),
        )

    if category == WORK_ELIGIBILITY:

        return (
            "UNKNOWN",
            [],
            (
                "A resume does not show work eligibility; "
                "confirm it in your application."
            ),
        )

    # --------------------------------------------------------
    # Generic original resume evidence
    # --------------------------------------------------------

    found, evidence = _generic_resume_match(
        requirement_text,
        profile,
        category,
    )

    if found:

        required_years = _get_required_years(
            requirement_text
        )

        if required_years is not None:

            # Add up the dated jobs that relate to this requirement.
            years, jobs = _relevant_experience_years(
                requirement_text,
                profile,
            )

            if years is not None and years >= required_years:
                return (
                    "MATCHED",
                    [f"About {_format_years(round(years, 1))} years: {job}" for job in jobs][:3],
                    (
                        f"The resume's related jobs add up to about "
                        f"{_format_years(round(years, 1))} years, meeting the "
                        f"required {_format_years(required_years)}+ years."
                    ),
                )

            if years is not None and years > 0:
                return (
                    "PARTIAL",
                    [f"About {_format_years(round(years, 1))} years: {job}" for job in jobs][:3],
                    (
                        f"The resume's related jobs add up to about "
                        f"{_format_years(round(years, 1))} years, below the "
                        f"required {_format_years(required_years)}+ years."
                    ),
                )

            return (
                "PARTIAL",
                evidence,
                (
                    "The resume contains relevant "
                    "experience evidence, but the "
                    "required duration is not established."
                ),
            )

        return (
            "MATCHED",
            evidence,
            (
                "The resume contains relevant "
                "evidence for this requirement."
            ),
        )

    # --------------------------------------------------------
    # Experience with named tools that the resume lists only in
    # skills or projects: relevant, but work experience with the
    # tool is not shown, so never more than PARTIAL.
    # --------------------------------------------------------

    if str(category or "").strip().lower() == "experience":

        named_tools = list(
            dict.fromkeys(
                _creative_software_terms(requirement_text)
                + _technical_requirement_terms(requirement_text)
            )
        )

        if named_tools:

            whole_resume = _normalize_text(
                _flatten_original_resume(profile)
            )

            resume_creative = set(
                _creative_software_terms(whole_resume)
            )

            found_tools = [
                tool
                for tool in named_tools
                if tool in resume_creative
                or (
                    tool not in dict(_CREATIVE_SOFTWARE_ALIASES).values()
                    and re.search(
                        r"(?<![a-z0-9])"
                        + re.escape(tool)
                        + r"(?![a-z0-9])",
                        whole_resume,
                    )
                )
            ]

            if found_tools:

                return (
                    "PARTIAL",
                    [
                        f"Listed in resume skills/projects: {tool}"
                        for tool in found_tools
                    ],
                    (
                        "The resume lists "
                        + ", ".join(found_tools)
                        + " in its skills or projects, but work "
                        "experience with them is not shown."
                    ),
                )

    # A degree/diploma requirement filed under another category (the
    # analyzer sometimes lists "Degree in Photography, Film, Art..." as a
    # preferred skill) still gets the related-field check.
    if re.search(
        r"\b(?:degree|diploma|bachelor\w*|master\w*|certificate)\b",
        _normalize_text(requirement_text),
    ):
        related = _related_field_education(
            requirement_text,
            profile,
        )
        if related is not None:
            return related

    if str(category or "").strip().lower() not in ("certification", "location"):
        related = _related_evidence_partial(
            requirement_text,
            profile,
        )
        if related is not None:
            return related

    return (
        "MISSING",
        [],
        (
            "No sufficient evidence was found "
            "for this requirement."
        ),
    )


# ============================================================
# CLASSIFICATION
# ============================================================

def _classify_requirement(
    requirement: Dict[str, Any],
    profile: Dict[str, Any],
    job_context: str = "",
) -> Tuple[
    str,
    List[str],
    str,
]:

    key = requirement["key"]

    requirement_id = requirement[
        "requirement_id"
    ]

    requirement_text = requirement[
        "requirement"
    ]

    candidate_text = _flatten_candidate_text(
        profile,
        requirement_id,
    )

    # --------------------------------------------------------
    # Commute
    # --------------------------------------------------------

    if key == "commute":

        return (
            "UNKNOWN",
            [],
            (
                "The resume does not establish "
                "whether the candidate can reliably "
                "commute to the required workplace."
            ),
        )

    # --------------------------------------------------------
    # Secondary school
    # --------------------------------------------------------

    if key == "secondary_school":

        education = (
            profile.get(
                "education",
                [],
            )
            or []
        )

        if education:

            evidence = [
                str(
                    item.get(
                        "program",
                        "",
                    )
                )
                for item in education
                if isinstance(
                    item,
                    dict,
                )
                and item.get(
                    "program"
                )
            ]

            return (
                "MATCHED",
                evidence,
                (
                    "The candidate has "
                    "post-secondary education, "
                    "which establishes completion "
                    "of secondary school."
                ),
            )

        return (
            "MISSING",
            [],
            "No education evidence was found.",
        )

    # --------------------------------------------------------
    # Duration requirements
    # --------------------------------------------------------

    required_years = _get_required_years(
        requirement_text
    )

    if required_years is not None:

        candidate_years = (
            _get_candidate_duration(
                key,
                candidate_text,
            )
        )

        if candidate_years is not None:

            evidence = [
                (
                    "Candidate-provided evidence: "
                    f"{_format_years(candidate_years)} years"
                )
            ]

            if candidate_years >= required_years:

                return (
                    "MATCHED",
                    evidence,
                    (
                        "Candidate-provided evidence "
                        "meets the required "
                        f"{_format_years(required_years)}+ years."
                    ),
                )

            return (
                "PARTIAL",
                evidence,
                (
                    "Candidate-provided evidence "
                    f"indicates {_format_years(candidate_years)} years, "
                    "below the required "
                    f"{_format_years(required_years)}+ years."
                ),
            )

        original_found, original_keyword = (
            _has_original_evidence_for_key(
                key,
                profile,
            )
        )

        if original_found:

            return (
                "PARTIAL",
                [
                    f"Resume evidence: {original_keyword}"
                ],
                (
                    "The resume contains relevant "
                    "evidence, but the required "
                    "duration is not established."
                ),
            )

        if key.startswith("generic_"):

            # Add up the dated jobs that relate to this requirement
            # ("10/2024 to Current" as a Customer Service Cashier ...).
            years, jobs = _relevant_experience_years(
                requirement_text,
                profile,
            )

            if years is not None and years > 0:
                rounded = _format_years(round(years, 1))
                evidence = [f"About {rounded} years: {job}" for job in jobs][:3]
                if years >= required_years:
                    return (
                        "MATCHED",
                        evidence,
                        (
                            f"The resume's related jobs add up to about "
                            f"{rounded} years, meeting the required "
                            f"{_format_years(required_years)}+ years."
                        ),
                    )
                return (
                    "PARTIAL",
                    evidence,
                    (
                        f"The resume's related jobs add up to about "
                        f"{rounded} years, below the required "
                        f"{_format_years(required_years)}+ years."
                    ),
                )

            found, evidence = _generic_resume_match(
                requirement_text,
                profile,
                requirement["category"],
            )

            if found:

                return (
                    "PARTIAL",
                    evidence,
                    (
                        "The resume contains relevant "
                        "experience evidence, but the "
                        "required duration is not established."
                    ),
                )

        return (
            "MISSING",
            [],
            (
                "No sufficient evidence was found "
                "for the required experience duration."
            ),
        )

    # --------------------------------------------------------
    # Dayforce
    # --------------------------------------------------------

    if key == "dayforce":

        if _has_candidate_evidence_for_key(
            key,
            candidate_text,
        ):

            return (
                "MATCHED",
                [
                    "Candidate-provided Dayforce experience"
                ],
                (
                    "Candidate-provided evidence "
                    "confirms Dayforce experience."
                ),
            )

        found, keyword = (
            _has_original_evidence_for_key(
                key,
                profile,
            )
        )

        if found:

            return (
                "MATCHED",
                [
                    f"Resume evidence: {keyword}"
                ],
                (
                    "The resume contains "
                    "Dayforce evidence."
                ),
            )

        return (
            "MISSING",
            [],
            "No Dayforce evidence was found.",
        )

    # --------------------------------------------------------
    # Accounting/payroll certification
    # --------------------------------------------------------

    if key == "accounting_payroll_certification":

        education = (
            profile.get(
                "education",
                [],
            )
            or []
        )

        certifications = (
            profile.get(
                "certifications",
                [],
            )
            or []
        )

        evidence = []

        for item in education:

            if not isinstance(
                item,
                dict,
            ):
                continue

            program = str(
                item.get(
                    "program",
                    "",
                )
            )

            normalized_program = (
                _normalize_text(
                    program
                )
            )

            if (
                "account" in normalized_program
                or "payroll" in normalized_program
            ):

                evidence.append(
                    program
                )

        for item in certifications:

            if not isinstance(
                item,
                dict,
            ):
                continue

            name = str(
                item.get(
                    "name",
                    "",
                )
            )

            if name:
                evidence.append(
                    name
                )

        if evidence:

            return (
                "MATCHED",
                evidence,
                (
                    "Relevant accounting/payroll "
                    "education or certification "
                    "was found."
                ),
            )

        if _has_candidate_evidence_for_key(
            key,
            candidate_text,
        ):

            return (
                "MATCHED",
                [
                    "Candidate-provided "
                    "accounting/payroll qualification"
                ],
                (
                    "Candidate-provided evidence "
                    "confirms a relevant qualification."
                ),
            )

        return (
            "MISSING",
            [],
            (
                "No relevant accounting/payroll "
                "certification or diploma was found."
            ),
        )

    # --------------------------------------------------------
    # Generic requirement
    # --------------------------------------------------------

    if key.startswith("generic_"):

        return _classify_generic_requirement(
            requirement,
            profile,
            candidate_text,
            job_context,
        )

    # --------------------------------------------------------
    # Known specialized skills
    # --------------------------------------------------------

    if _has_candidate_evidence_for_key(
        key,
        candidate_text,
    ):

        return (
            "MATCHED",
            [
                "Candidate-provided evidence"
            ],
            (
                "Candidate-provided evidence "
                "directly supports this requirement."
            ),
        )

    found, keyword = (
        _has_original_evidence_for_key(
            key,
            profile,
        )
    )

    if found:

        return (
            "MATCHED",
            [
                f"Resume evidence: {keyword}"
            ],
            (
                "The resume contains relevant "
                "evidence for this requirement."
            ),
        )

    return (
        "MISSING",
        [],
        (
            "No sufficient evidence was found "
            "for this requirement."
        ),
    )


# ============================================================
# SCORING
# ============================================================

def _weighted_score(
    requirements: List[Dict[str, Any]],
    statuses: Dict[str, str],
) -> float:
    """
    Calculate weighted score.

    MATCHED = 1.0
    PARTIAL = 0.5
    MISSING = 0
    UNKNOWN = excluded

    Requirements with weight 0 are excluded.
    """

    total_weight = 0.0
    earned_weight = 0.0

    for requirement in requirements:

        weight = float(
            requirement.get(
                "weight",
                0,
            )
        )

        if weight <= 0:
            continue

        key = requirement["key"]

        status = statuses.get(
            key,
            "MISSING",
        )

        if status == "UNKNOWN":
            continue

        total_weight += weight

        if status == "MATCHED":

            earned_weight += weight

        elif status == "PARTIAL":

            earned_weight += (
                weight * 0.5
            )

    if total_weight <= 0:
        return 0.0

    return round(
        (
            earned_weight
            / total_weight
        ) * 100,
        2,
    )


# ============================================================
# MAIN MATCHER
# ============================================================


def _semantic_fallback_is_safe(requirement: Dict[str, Any]) -> bool:
    """
    Restrict semantic recovery to an explicit set of lower-risk,
    transferable skills. Specialized, technical, financial, credential,
    duration, and responsibility requirements remain deterministic.
    """
    text = str(requirement.get("requirement", "")).strip().lower()
    category = str(requirement.get("category", "")).strip().lower()
    key = str(requirement.get("key", "")).strip().lower()

    allowed_keys = {
        "attention_to_detail",
        "organization",
        "documentation",
        "independent_work",
        "facilitation_skills",
        "communication_skills",
        "interpersonal_skills",
        "teamwork",
    }

    if not text or key not in allowed_keys:
        return False

    if category not in {"skill", "soft_skill", "interpersonal", "communication"}:
        return False

    if _get_required_years(text) is not None:
        return False

    protected_terms = re.compile(
        r"\b("
        r"degree|diploma|certificate|certification|licensed|licence|license|"
        r"bachelor|master|doctorate|professional|senior|advanced|expert|"
        r"minimum|at least|years?|"
        r"administer|administration|administrator|configure|configuration|"
        r"implement|implementation|architect|architecture|lead|leadership|"
        r"manage|management|manager|ownership|independently resolve|"
        r"develop|development|design|integrate|integration|"
        r"netsuite|suiteflow|suitescript|dayforce|quickbooks|"
        r"payroll|accounting|financial|finance|cash flow|gst|pst|tax|"
        r"inventory|reconciliation|reporting|"
        r"erp|database|sql|python|linux|firewall|microsoft 365|"
        r"office 365|excel|maya|server|network|data integrity|"
        r"end-user support|business process mapping|system integrations|"
        r"data migration"
        r")\b",
        re.IGNORECASE,
    )

    return protected_terms.search(text) is None


def _semantic_evidence_supports_requirement(
    requirement: Dict[str, Any],
    evidence: str,
) -> bool:
    """
    Require a skill-specific evidence anchor in addition to embedding
    similarity. This is a conservative filter, not proof of proficiency.
    """
    key = str(requirement.get("key", "")).strip().lower()
    text = str(evidence or "").strip().lower()

    anchors = {
        "attention_to_detail": (
            "attention to detail", "detail-oriented", "checked for errors",
            "checking for errors", "verified accuracy", "verify accuracy",
            "accurate", "accuracy", "quality checks", "quality control",
            "proofread", "proofreading", "double-check",
        ),
        "organization": (
            "organized", "organised", "organization", "organisation",
            "prioritized", "prioritised", "prioritize", "prioritise",
            "scheduled tasks", "coordinated tasks", "managed competing",
            "multiple priorities", "workflow coordination", "time management",
        ),
        "documentation": (
            "documented", "documentation", "maintained records",
            "maintained accurate records", "kept accurate records",
            "recorded information", "written procedures", "procedures",
            "reports", "logs", "record keeping", "recordkeeping",
            "written instructions", "prepared records",
        ),
        "independent_work": (
            "worked independently", "independently completed",
            "self-directed", "minimal supervision", "without supervision",
            "independently managed",
        ),
        "facilitation_skills": (
            "facilitated", "facilitation", "led a discussion",
            "guided a group", "workshop", "meeting facilitation",
        ),
        "communication_skills": (
            "communicated", "communication", "explained information",
            "presented information", "written communication",
            "verbal communication", "customer inquiries",
        ),
        "interpersonal_skills": (
            "interpersonal", "built rapport", "resolved conflict",
            "collaborated", "customer relations", "relationship building",
        ),
        "teamwork": (
            "teamwork", "collaborated", "worked with a team",
            "cross-functional team", "supported teammates",
        ),
    }

    phrases = anchors.get(key, ())
    return any(phrase in text for phrase in phrases)


def _apply_semantic_fallback(
    requirement: Dict[str, Any],
    ranked_evidence: List[Dict[str, Any]],
) -> Tuple[str, List[str], str] | None:
    """
    Use semantic similarity to find candidate evidence, but require a
    requirement-specific evidence anchor before returning PARTIAL.
    """
    if not _semantic_fallback_is_safe(requirement):
        return None

    threshold = 0.62

    for item in ranked_evidence:
        try:
            score = float(item.get("similarity", 0.0))
        except (TypeError, ValueError):
            continue

        evidence = str(item.get("evidence", "")).strip()

        if (
            evidence
            and score >= threshold
            and _semantic_evidence_supports_requirement(
                requirement,
                evidence,
            )
        ):
            return (
                "PARTIAL",
                [
                    f"Possible semantic evidence ({score:.1%} similarity): "
                    f"{evidence}"
                ],
                (
                    "Semantic analysis found potentially relevant evidence "
                    "with a requirement-specific wording anchor. This is a "
                    "partial match only; verify the original resume before "
                    "treating the requirement as fully met."
                ),
            )

    return None


def match_resume_to_job(
    resume_profile: Any,
    job_profile: Any,
    semantic_evidence_by_requirement: Dict[str, List[Dict[str, Any]]] | None = None,
) -> JobMatchResult:
    """
    Deterministic resume-to-job matching engine.

    Qwen is intentionally not used for final scoring.
    """

    profile = _profile_to_dict(
        resume_profile
    )

    requirements = (
        build_canonical_requirements(
            job_profile
        )
    )

    matched: List[MatchItem] = []
    partial: List[MatchItem] = []
    missing: List[MatchItem] = []
    unknown: List[MatchItem] = []
    personal_qualities: List[MatchItem] = []

    statuses: Dict[str, str] = {}

    job_context = " ".join(
        str(item.get("requirement", ""))
        for item in requirements
        if isinstance(item, dict)
    )

    for requirement in requirements:

        status, evidence, explanation = (
            _classify_requirement(
                requirement,
                profile,
                job_context,
            )
        )

        key = requirement["key"]

        # Semantic recovery is considered only when the existing
        # matcher reports MISSING. Protected requirement types remain
        # governed by the original deterministic classifier.
        if (
            status == "MISSING"
            and semantic_evidence_by_requirement
        ):
            ranked_evidence = semantic_evidence_by_requirement.get(
                str(requirement.get("requirement_id", "")),
                [],
            )
            semantic_result = _apply_semantic_fallback(
                requirement,
                ranked_evidence,
            )
            if semantic_result is not None:
                status, evidence, explanation = semantic_result

        statuses[key] = status

        item = MatchItem(
            requirement_id=(
                requirement[
                    "requirement_id"
                ]
            ),
            requirement=(
                requirement[
                    "requirement"
                ]
            ),
            category=(
                requirement[
                    "category"
                ]
            ),
            status=status,
            evidence=evidence,
            explanation=explanation,
            importance=(
                requirement[
                    "importance"
                ]
            ),
        )

        if requirement.get("category") == PERSONAL_QUALITY:

            # Listed separately; never counted or scored.
            personal_qualities.append(item)

        elif status == "MATCHED":

            matched.append(item)

        elif status == "PARTIAL":

            partial.append(item)

        elif status == "UNKNOWN":

            unknown.append(item)

        else:

            missing.append(item)

    # --------------------------------------------------------
    # Summary counts
    # --------------------------------------------------------

    required_requirements = [
        r
        for r in requirements
        if r["importance"] == "required"
        and r.get("category") != PERSONAL_QUALITY
    ]

    preferred_requirements = [
        r
        for r in requirements
        if r["importance"] == "preferred"
        and r.get("category") != PERSONAL_QUALITY
    ]

    def count_status(
        items: List[Dict[str, Any]],
        status: str,
    ) -> int:

        return sum(
            1
            for item in items
            if statuses.get(
                item["key"]
            ) == status
        )

    matched_count = len(matched)
    partial_count = len(partial)
    missing_count = len(missing)
    unknown_count = len(unknown)

    required_matched = count_status(
        required_requirements,
        "MATCHED",
    )

    required_partial = count_status(
        required_requirements,
        "PARTIAL",
    )

    required_missing = count_status(
        required_requirements,
        "MISSING",
    )

    required_unknown = count_status(
        required_requirements,
        "UNKNOWN",
    )

    # --------------------------------------------------------
    # Scores
    # --------------------------------------------------------

    required_score = _weighted_score(
        required_requirements,
        statuses,
    )

    preferred_score = _weighted_score(
        preferred_requirements,
        statuses,
    )

    if (
        required_requirements
        and preferred_requirements
    ):

        overall_score = round(
            (
                required_score * 0.80
            )
            + (
                preferred_score * 0.20
            ),
            2,
        )

    elif required_requirements:

        overall_score = required_score

    elif preferred_requirements:

        overall_score = preferred_score

    else:

        overall_score = 0.0

    # --------------------------------------------------------
    # Strengths
    # --------------------------------------------------------

    strengths: List[str] = []

    for item in matched:

        if item.importance == "required":

            strengths.append(
                f"Meets required: {item.requirement}"
            )

    for item in matched:

        if item.importance == "preferred":

            strengths.append(
                f"Meets preferred: {item.requirement}"
            )

    # --------------------------------------------------------
    # Concerns
    # --------------------------------------------------------

    concerns: List[str] = []

    for item in missing:

        if item.importance == "required":

            concerns.append(
                (
                    "Missing required evidence: "
                    f"{item.requirement}"
                )
            )

    for item in partial:

        if item.importance == "required":

            concerns.append(
                (
                    "Partial required evidence: "
                    f"{item.requirement}"
                )
            )

    for item in unknown:

        if item.importance == "required":

            concerns.append(
                (
                    "Unknown candidate information: "
                    f"{item.requirement}"
                )
            )

    # --------------------------------------------------------
    # Recommendations
    # --------------------------------------------------------

    recommendations: List[str] = []

    for item in missing:

        if item.importance == "required":

            recommendations.append(
                (
                    "Only add evidence for "
                    f"'{item.requirement}' if the "
                    "candidate genuinely has this "
                    "experience or qualification."
                )
            )

    for item in partial:

        if item.importance == "required":

            recommendations.append(
                (
                    "Clarify legitimate duration "
                    "or scope for "
                    f"'{item.requirement}' if the "
                    "candidate has additional "
                    "relevant experience."
                )
            )

    for item in unknown:

        if item.importance == "required":

            recommendations.append(
                (
                    "Confirm candidate information "
                    f"for '{item.requirement}' before "
                    "finalizing the application."
                )
            )

    return JobMatchResult(
        summary={
            "overall_match_score": overall_score,
            "required_match_score": required_score,
            "preferred_match_score": preferred_score,
            "matched_count": matched_count,
            "partial_count": partial_count,
            "missing_count": missing_count,
            "unknown_count": unknown_count,
            "matched_required_count": required_matched,
            "partial_required_count": required_partial,
            "missing_required_count": required_missing,
            "unknown_required_count": required_unknown,
        },
        matched=matched,
        partial=partial,
        missing=missing,
        unknown=unknown,

        personal_qualities=personal_qualities,
        strengths=strengths,
        concerns=concerns,
        recommendations=recommendations,
    )


# ============================================================
# COMPATIBILITY ALIAS
# ============================================================

def match_resume_to_job_profile(
    resume_profile: Any,
    job_profile: Any,
) -> JobMatchResult:

    return match_resume_to_job(
        resume_profile,
        job_profile,
    )


# ============================================================
# COMMAND-LINE TEST
# ============================================================

if __name__ == "__main__":

    print("=" * 70)
    print("JOBMATCH AI — CANONICAL REQUIREMENTS")
    print("=" * 70)

    with open(
        "data/job_profile.json",
        "r",
        encoding="utf-8",
    ) as f:

        job_profile = json.load(f)

    with open(
        "data/resume_profile.json",
        "r",
        encoding="utf-8",
    ) as f:

        resume_profile = json.load(f)

    requirements = (
        build_canonical_requirements(
            job_profile
        )
    )

    for requirement in requirements:

        print(
            f"{requirement['requirement_id']} "
            f"[{requirement['importance']}] "
            f"[{requirement['category']}] "
            f"{requirement['requirement']}"
        )

    print()

    print(
        f"Total requirements: "
        f"{len(requirements)}"
    )

    print()

    print("=" * 70)
    print("MATCH RESULT")
    print("=" * 70)

    result = match_resume_to_job(
        resume_profile,
        job_profile,
    )

    print(
        json.dumps(
            result.model_dump(),
            indent=2,
        )
    )