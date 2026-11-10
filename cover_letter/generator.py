from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from ai.qwen import ask_qwen
from resume.generator import word_root
from resume.section_parser import additional_section_lines


class GeneratedCoverLetter(BaseModel):
    recipient_name: str = ""
    company: str = ""
    job_title: str = ""
    salutation: str = ""
    paragraphs: List[str] = Field(default_factory=list)
    closing: str = ""
    candidate_name: str = ""


GENERIC_TERMS = {
    "with",
    "this",
    "that",
    "from",
    "have",
    "has",
    "had",
    "been",
    "being",
    "into",
    "onto",
    "than",
    "then",
    "them",
    "they",
    "their",
    "there",
    "here",
    "your",
    "you",
    "our",
    "ours",
    "role",
    "position",
    "company",
    "team",
    "teams",
    "work",
    "worked",
    "working",
    "experience",
    "experienced",
    "background",
    "skill",
    "skills",
    "ability",
    "abilities",
    "knowledge",
    "strong",
    "strength",
    "professional",
    "professionally",
    "dedication",
    "dedicated",
    "opportunity",
    "contribute",
    "contributing",
    "contribution",
    "support",
    "supporting",
    "supported",
    "relevant",
    "directly",
    "effectively",
    "efficiently",
    "success",
    "successful",
    "successfully",
    "developed",
    "demonstrated",
    "ensure",
    "ensuring",
    "maintain",
    "maintaining",
    "accurate",
    "accuracy",
    "detail",
    "details",
    "foundation",
    "hands",
    "hand",
    "bring",
    "eager",
    "excited",
    "look",
    "looking",
    "forward",
    "believe",
    "confident",
    "proud",
    "particularly",
    "closely",
    "various",
    "day",
    "daily",
    "career",
    "careers",
    "necessary",
    "required",
    "requirements",
    "related",
    "growing",
    "family",
    "owned",
    "based",
    "general",
    "overall",
    "important",
    "essential",
    "professionals",
}


RESTRICTED_CLAIM_TERMS = {
    "reconciliation",
    "reconciliations",
    "reconcile",
    "reconciled",
    "reporting",
    "reported",
    "reports",
    "forecasting",
    "forecast",
    "budgeting",
    "budget",
    "budgets",
    "gst",
    "pst",
    "dayforce",
    "quickbooks",
    "quickbooks online",
    "accounts payable",
    "accounts receivable",
    "payables",
    "receivables",
    "payroll",
    "bookkeeping",
    "bookkeeper",
    "cashflow",
    "cash",
    "financial",
    "finance",
    "accounting",
    "accountancy",
    "compliance",
    "filings",
    "filing",
    "balance sheet",
    "balance sheets",
    "profit",
    "loss",
    "profit loss",
    "inventory",
    "inventory management",
    "inventory tracking",
    "inventory reconciliation",
    "administration",
    "administrative",
    "management",
    "managed",
    "managing",
    "supervised",
    "supervision",
    "leadership",
    "led",
    "analysis",
    "analyst",
    "auditing",
    "audit",
    "audited",
    "tax",
    "taxation",
    "statutory",
    "commission",
    "commissions",
    "financial transactions",
    "financial transaction",
    "financial operations",
    "accounting standards",
    "financial protocols",
    "cash reconciliation",
    "cash reconciliations",
    "accounting operations",
}


def _collect_strings(
    value: Any,
) -> List[str]:

    results: List[str] = []

    if isinstance(value, str):

        if value.strip():
            results.append(
                value.strip()
            )

        return results

    if isinstance(value, dict):

        for item in value.values():
            results.extend(
                _collect_strings(item)
            )

        return results

    if isinstance(value, list):

        for item in value:
            results.extend(
                _collect_strings(item)
            )

        return results

    return results


def _normalize_text(
    value: Any,
) -> str:

    if value is None:
        return ""

    return re.sub(
        r"\s+",
        " ",
        str(value),
    ).strip()


def _token_set(
    value: str,
) -> set[str]:

    normalized = _normalize_text(
        value
    ).lower()

    return set(
        re.findall(
            r"[a-z0-9]+(?:[-'][a-z0-9]+)*",
            normalized,
        )
    )


def _meaningful_tokens(
    value: str,
) -> set[str]:

    tokens = _token_set(value)

    return {
        token
        for token in tokens
        if len(token) > 3
        and token not in GENERIC_TERMS
    }


def _contains_core_terms(
    sentence: str,
    terms: List[str],
) -> bool:

    normalized = _normalize_text(
        sentence
    ).lower()

    for term in terms:

        if not term:
            continue

        if term.lower() in normalized:
            return True

    return False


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
        "languages": resume_profile.get(
            "languages",
            [],
        ),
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

            if not _is_affirmative_candidate_response(
                item.get("candidate_response")
            ):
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


def _build_supported_requirements(
    match_result: Optional[Dict[str, Any]],
) -> List[Dict[str, Any]]:

    if not match_result:
        return []

    supported: List[Dict[str, Any]] = []

    for key in (
        "matched",
        "partial",
    ):

        values = match_result.get(
            key,
            [],
        )

        if not isinstance(values, list):
            continue

        for item in values:

            if not isinstance(item, dict):
                continue

            status = _normalize_text(
                item.get(
                    "status",
                    "",
                )
            ).upper()

            if status in {
                "MATCHED",
                "PARTIAL",
            }:

                supported.append(item)

    return supported


def _build_job_context(
    job_profile: Dict[str, Any],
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
        "employment_type": job_profile.get(
            "employment_type",
            "",
        ),
        "summary": job_profile.get(
            "summary",
            "",
        ),
        "required_skills": job_profile.get(
            "required_skills",
            [],
        ),
        "preferred_skills": job_profile.get(
            "preferred_skills",
            [],
        ),
        "required_experience": job_profile.get(
            "required_experience",
            [],
        ),
        "education_requirements": job_profile.get(
            "education_requirements",
            [],
        ),
        "certifications": job_profile.get(
            "certifications",
            [],
        ),
        "responsibilities": job_profile.get(
            "responsibilities",
            [],
        ),
        "keywords": job_profile.get(
            "keywords",
            [],
        ),
    }


def build_cover_letter_context(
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
        "supported_requirements": (
            _build_supported_requirements(
                match_result
            )
        ),
        "job": _build_job_context(
            job_profile
        ),
    }


def build_cover_letter_prompt(
    context: Dict[str, Any],
) -> str:

    candidate_facts = context.get(
        "candidate_facts",
        {},
    )

    supported_requirements = context.get(
        "supported_requirements",
        [],
    )

    job = context.get(
        "job",
        {},
    )

    return f"""
You are generating a professional job application cover letter.

IMPORTANT RULES:

1. Never invent candidate facts.
2. Never infer professional experience from a job requirement.
3. Never claim that the candidate performed a task unless that task
   is explicitly supported by the candidate facts or verified candidate
   evidence.
4. Only emphasize requirements that are MATCHED or PARTIAL.
5. Do not claim missing requirements.
6. Do not convert a preferred requirement into claimed experience.
7. Do not invent years of experience.
8. Do not invent software experience.
9. Do not invent certifications.
10. Do not invent employers, job titles, responsibilities, achievements,
    dates, or education.
11. Generic statements about motivation, interest, confidence,
    willingness to contribute, and professional courtesy are allowed.
12. Statements about the candidate's actual professional history must
    be supported by the supplied candidate facts.
13. Keep the letter concise and professional.
14. Return JSON only.
15. Describe skills, tools and duties with the words used in the
    candidate facts. Do not upgrade them: if the facts say "handled",
    do not write "managed"; if they list a tool, do not invent what
    the candidate built with it.
16. Do not promise to improve the employer's systems (for example
    their efficiency, stability, security, infrastructure or
    modernization).
17. Do not claim physical abilities, licences, availability, years of
    experience or work authorization unless the facts state them.
18. The middle paragraph should describe two or three specific
    experiences from CANDIDATE FACTS that relate to this job.

TARGET JOB:
{json.dumps(job, indent=2, ensure_ascii=False)}

CANDIDATE FACTS:
{json.dumps(candidate_facts, indent=2, ensure_ascii=False)}

SUPPORTED REQUIREMENTS:
{json.dumps(supported_requirements, indent=2, ensure_ascii=False)}

Return exactly this JSON structure:

{{
  "recipient_name": "",
  "company": "",
  "job_title": "",
  "salutation": "",
  "paragraphs": [
    "",
    "",
    ""
  ],
  "closing": "Sincerely",
  "candidate_name": ""
}}

The paragraphs must contain only factual candidate claims supported
by the candidate facts, combined with generic professional language
and normal professional courtesy.
"""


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
        ).strip()

    try:

        parsed = json.loads(text)

        if isinstance(parsed, dict):
            return parsed

    except json.JSONDecodeError:
        pass

    match = re.search(
        r"\{.*\}",
        text,
        flags=re.DOTALL,
    )

    if not match:

        raise ValueError(
            "Qwen response did not contain a JSON object."
        )

    try:

        parsed = json.loads(
            match.group(0)
        )

    except json.JSONDecodeError as exc:

        raise ValueError(
            "Qwen response contained invalid JSON."
        ) from exc

    if not isinstance(parsed, dict):

        raise ValueError(
            "Qwen response JSON was not an object."
        )

    return parsed


def _validate_candidate_name(
    candidate_name: str,
    resume_profile: Dict[str, Any],
) -> List[str]:

    errors = []

    expected = _normalize_text(
        resume_profile.get(
            "contact",
            {},
        ).get(
            "name",
            "",
        )
    )

    actual = _normalize_text(
        candidate_name
    )

    if (
        expected
        and actual.lower()
        != expected.lower()
    ):

        errors.append(
            "Generated candidate name does not "
            "match the resume."
        )

    return errors


def _validate_job_metadata(
    generated: GeneratedCoverLetter,
    job_profile: Dict[str, Any],
) -> List[str]:

    errors = []

    expected_company = _normalize_text(
        job_profile.get(
            "company",
            "",
        )
    )

    expected_title = _normalize_text(
        job_profile.get(
            "job_title",
            "",
        )
    )

    actual_company = _normalize_text(
        generated.company
    )

    actual_title = _normalize_text(
        generated.job_title
    )

    if (
        expected_company
        and actual_company.lower()
        != expected_company.lower()
    ):

        errors.append(
            "Generated company does not "
            "match the job profile."
        )

    if (
        expected_title
        and actual_title.lower()
        != expected_title.lower()
    ):

        errors.append(
            "Generated job title does not "
            "match the job profile."
        )

    return errors


def _validate_salutation(
    salutation: str,
) -> List[str]:

    errors = []

    if not salutation.strip():

        errors.append(
            "Cover letter salutation is empty."
        )

    return errors


def _is_generic_professional_sentence(
    sentence: str,
) -> bool:

    # Compare without the closing punctuation; otherwise no pattern
    # (except ones ending in "[.!]?") could ever match a full sentence.
    normalized = _normalize_text(
        sentence
    ).lower().rstrip(" .!")

    patterns = [
        r"^i am confident that my background and enthusiasm will "
        r"contribute positively to the guest experience and the "
        r"overall success of the restaurant[.!]?$",
        r"\bi am writing to express my interest\b",
        r"\bi am excited about the opportunity\b",
        r"\bi am eager to\b",
        r"\bi look forward to\b",
        r"\bi would welcome the opportunity\b",
        r"\bi am confident in my ability to contribute\b",
        r"\bi am confident that i can contribute\b",
        r"\bi believe i can contribute\b",
        r"\bi am pleased to apply\b",
        r"\bi would be excited to contribute\b",
        r"\bi look forward to discussing\b",
        r"\bi am enthusiastic about\b",
        r"\bi am particularly interested in\b",
        r"\bthank you for considering my application\b",
        r"\bthank you for your consideration\b",
        r"\bthank you for your time and consideration\b",
        r"\bthank you for taking the time to consider\b",
        r"\bthank you for reviewing my application\b",
        r"\bi look forward to hearing from you\b",
        r"\bi look forward to speaking with you\b",
    ]

    # Only exempt a sentence when the entire sentence matches
    # approved generic wording. Do not exempt factual claims merely
    # because they begin with a generic application phrase.
    return any(
        re.fullmatch(
            pattern,
            normalized,
        )
        for pattern in patterns
    )


def _is_job_context_sentence(
    sentence: str,
    job_profile: Dict[str, Any],
) -> bool:

    normalized = _normalize_text(
        sentence
    ).lower()

    job_title = _normalize_text(
        job_profile.get(
            "job_title",
            "",
        )
    ).lower()

    company = _normalize_text(
        job_profile.get(
            "company",
            "",
        )
    ).lower()

    location = _normalize_text(
        job_profile.get(
            "location",
            "",
        )
    ).lower()

    context_terms = []

    if job_title:
        context_terms.append(
            job_title
        )

    if company:
        context_terms.append(
            company
        )

    if location:
        context_terms.append(
            location
        )

    for term in context_terms:

        if term and term in normalized:
            return True

    job_context_phrases = [
        "this position",
        "this role",
        "this opportunity",
        "your team",
        "your company",
        "the position",
        "the role",
        "the opportunity",
    ]

    return any(
        phrase in normalized
        for phrase in job_context_phrases
    )


def _contains_restricted_term(
    sentence: str,
) -> bool:

    normalized = _normalize_text(
        sentence
    ).lower()

    tokens = _token_set(
        normalized
    )

    for term in RESTRICTED_CLAIM_TERMS:

        if " " in term:

            if term in normalized:
                return True

        elif term in tokens:

            return True

    return False


def _restricted_term_is_supported(
    sentence: str,
    source_facts: List[str],
) -> bool:
    """Every finance/admin/leadership term in the sentence must appear
    in the candidate's facts. (One supported term used to excuse the
    others in the same sentence.)"""

    normalized_sentence = _normalize_text(
        sentence
    ).lower()

    sentence_tokens = _token_set(
        normalized_sentence
    )

    normalized_facts = [
        _normalize_text(fact).lower()
        for fact in source_facts
    ]
    fact_tokens = set()
    for fact in normalized_facts:
        fact_tokens |= _token_set(fact)

    for restricted_term in RESTRICTED_CLAIM_TERMS:

        if " " in restricted_term:

            if restricted_term not in normalized_sentence:
                continue

            if not any(
                restricted_term in fact
                for fact in normalized_facts
            ):
                return False

        else:

            if restricted_term not in sentence_tokens:
                continue

            if restricted_term not in fact_tokens:
                return False

    return True


def _build_source_fact_strings(
    resume_profile: Dict[str, Any],
    candidate_profile: Optional[Dict[str, Any]],
    match_result: Optional[Dict[str, Any]],
) -> List[str]:

    facts = []

    contact = resume_profile.get(
        "contact",
        {},
    )

    if isinstance(contact, dict):

        for key in (
            "name",
            "location",
            "linkedin",
            "portfolio",
        ):

            value = contact.get(
                key,
                "",
            )

            if (
                isinstance(value, str)
                and value.strip()
            ):

                facts.append(
                    value.strip()
                )

    summary = resume_profile.get(
        "summary",
        "",
    )

    if (
        isinstance(summary, str)
        and summary.strip()
    ):

        facts.append(
            summary.strip()
        )

    for key in (
        "skills",
        "languages",
    ):

        values = resume_profile.get(
            key,
            [],
        )

        if isinstance(values, list):

            for value in values:

                if (
                    isinstance(value, str)
                    and value.strip()
                ):

                    facts.append(
                        value.strip()
                    )

    for key in (
        "experience",
        "education",
        "certifications",
        "projects",
    ):

        values = resume_profile.get(
            key,
            [],
        )

        if isinstance(values, list):

            for value in values:

                if isinstance(value, dict):

                    facts.extend(
                        _collect_strings(value)
                    )

                elif isinstance(value, str):

                    if value.strip():

                        facts.append(
                            value.strip()
                        )

    if candidate_profile:

        evidence_items = candidate_profile.get(
            "candidate_provided_evidence",
            [],
        )

        if isinstance(
            evidence_items,
            list,
        ):

            for item in evidence_items:

                if not isinstance(item, dict):
                    continue

                if item.get(
                    "verified_by_candidate"
                ) is not True:

                    continue

                if not _is_affirmative_candidate_response(
                    item.get("candidate_response")
                ):

                    continue

                response = item.get(
                    "candidate_response",
                    "",
                )

                if (
                    isinstance(response, str)
                    and response.strip()
                ):

                    facts.append(
                        response.strip()
                    )

                evidence = item.get(
                    "evidence",
                    [],
                )

                facts.extend(
                    _collect_strings(
                        evidence
                    )
                )

    # Sections kept word for word ("Franchise & Community Engagement").
    facts.extend(additional_section_lines(resume_profile))

    supported_requirements = (
        _build_supported_requirements(
            match_result
        )
    )

    for requirement in supported_requirements:

        requirement_text = requirement.get(
            "requirement",
            "",
        )

        if requirement_text:

            facts.append(
                requirement_text
            )

        for evidence in requirement.get(
            "evidence",
            [],
        ):

            if evidence:

                facts.append(
                    evidence
                )

    return facts


FIRST_PERSON_WORDS = {
    "i",
    "i'm",
    "i've",
    "i'd",
    "i'll",
    "me",
    "my",
    "mine",
    "myself",
}

# Ordinary cover-letter wording that states no qualification. A word
# here never needs support from the resume. Keep claims out of it:
# skills, tools, duties, industries and results must come from the
# candidate's facts.
LETTER_VOCABULARY = {
    # applying / interest
    "apply", "applying", "application", "applications", "interest",
    "interested", "interesting", "express", "expressing", "writing",
    "submit", "submitting", "considering", "consider", "consideration",
    "candidate", "candidacy", "position", "role", "opening", "posting",
    "opportunity", "opportunities", "join", "joining", "hope", "hoping",
    "welcome", "chance", "possibility", "discuss", "discussing",
    "discussion", "hearing", "speaking", "interview", "meeting",
    "thank", "thanks", "time", "sincerely", "regards", "attention",
    "review", "reviewing", "reading",
    # feelings / attitude
    "excited", "exciting", "excitement", "eager", "enthusiastic",
    "enthusiasm", "passion", "passionate", "motivated", "motivation",
    "drawn", "inspired", "admire", "appreciate", "glad", "happy",
    "pleased", "keen", "thrilled", "delighted", "committed",
    "commitment", "dedication", "dedicated", "confident", "believe",
    "certain", "sure",
    # fit / contribution (no claim of a specific skill)
    "align", "aligns", "aligned", "alignment", "match", "matches",
    "fit", "suited", "well-suited", "qualified", "qualifications",
    "value", "values", "valuable", "asset", "addition", "contribute",
    "contribution", "contributions", "help", "helping", "benefit",
    "offer", "offering", "bring", "bringing", "make", "making",
    "apply", "grow", "growth", "learn", "learning", "develop",
    "further", "continue", "continuing", "build", "expand", "career",
    "goals", "goal", "future", "next", "step", "positive", "meaningful",
    "impact", "difference", "success", "mission", "vision", "culture",
    "environment", "organization", "organisation", "company", "team",
    "teams", "colleagues", "people", "needs", "need", "seeking",
    "looking", "ideal", "great", "excellent", "unique", "particular",
    "particularly", "especially", "specifically", "also", "additionally",
    "furthermore", "moreover", "together", "throughout", "including",
    "such", "well", "both", "each", "every", "many", "several", "more",
    "most", "best", "better", "able", "ability", "capable", "ready",
    "prepared", "fully", "truly", "greatly", "highly", "strongly",
    "deeply", "always", "currently", "recently", "previously", "past",
    "previous", "current", "role's", "company's", "would", "could",
    "should", "will", "shall", "might", "must", "been", "being", "were",
    "what", "when", "where", "which", "while", "whom", "whose", "these",
    "those", "this", "that", "there", "their", "them", "they", "have",
    "into", "from", "with", "your", "yours", "about", "above", "after",
    "again", "against", "along", "among", "around", "because", "before",
    "below", "between", "beyond", "during", "except", "inside",
    "outside", "since", "through", "toward", "towards", "under",
    "until", "upon", "within", "without", "across", "also", "very",
    "much", "some", "other", "others", "another", "same", "only",
    "just", "even", "still", "already", "here", "know", "knowing",
    "allow", "allows", "enable", "enables", "provide", "providing",
    "ensure", "ensuring", "approach", "perspective", "skills", "skill",
    "skillset", "experience", "experiences", "background", "knowledge",
    "expertise", "strengths", "strength", "abilities", "capabilities",
    "qualities", "attributes", "role", "roles", "responsibilities",
    "work", "working", "worked", "position's", "dear",
    # Soft skills and personal qualities. The resume summary check treats
    # these as ordinary wording too; they cannot be verified either way.
    "organizational", "organized", "organization", "organisational",
    "teamwork", "collaboration", "collaborative", "communication",
    "interpersonal", "adapt", "adaptable", "adaptability", "dynamic",
    "independent", "independently", "problem", "problems", "solving",
    "solve", "attention", "precision", "precise", "diligent", "reliable",
    "reliability", "thorough", "careful", "punctual", "responsible",
    "proactive", "initiative", "curious", "curiosity", "creative",
    "creativity", "flexible", "flexibility", "patient", "friendly",
    "respectful", "honest", "integrity", "efficient", "efficiently",
    "effectively", "fast-paced", "paced", "pressure", "deadlines",
    "multitask", "multitasking", "prioritize", "priorities", "adept",
    "proficiency", "proficient", "competencies", "competence",
    "competent", "capacity", "understanding", "solid", "foundational",
    "foundation", "equipped", "honed", "sharpened", "gained", "acquired",
    "tasks", "task", "complex", "combined", "combination", "journey",
    "academic", "studies", "degree", "education", "educational",
    "training", "tools", "functions", "objectives", "business",
    "businesses", "leveraging", "leverage", "create", "creating",
    "enhance", "implementing", "implement", "drive", "performing",
    "perform", "available", "availability", "convenience", "earliest",
    "practical", "hands", "real", "world", "real-world", "day-to-day",
    "like", "using", "utilize", "utilizing", "utilized", "instrumental",
    "ongoing", "meticulous", "detail-oriented", "oriented", "transferable",
    "applicable", "relevant", "directly", "closely", "keenly", "aware",
    "strengthened", "strengthen", "information", "verified",
    "artistry", "compelling", "engaging", "striking", "polished",
}

# "three years" and "3 years" are the same claim.
_NUMBER_WORDS = {
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
    "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
    "eleven": "11", "twelve": "12", "fifteen": "15", "twenty": "20",
}


def _word_list(text: str) -> List[str]:
    """Lowercase words; hyphenated words are checked part by part and
    possessives lose their "'s" ("team's" -> "team")."""
    words = []
    for token in _token_set(text):
        for part in token.split("-"):
            if part.endswith("'s"):
                part = part[:-2]
            part = part.strip("'")
            part = _NUMBER_WORDS.get(part, part)
            if part:
                words.append(part)
    return words


def _root_set(texts: List[str]) -> set:
    roots = set()
    for text in texts:
        for word in _word_list(text):
            roots.add(word)
            roots.add(word_root(word))
    return roots


_ORDINARY_ROOTS = {
    word_root(word)
    for word in (LETTER_VOCABULARY | GENERIC_TERMS)
} | LETTER_VOCABULARY | GENERIC_TERMS


def _unsupported_words(
    sentence: str,
    fact_roots: set,
    context_roots: set,
    job_roots: set,
) -> List[str]:
    """Words in a sentence that nothing supports.

    Sentences about the candidate (I / my / me) may use only words from
    the candidate's facts, the job title, company and location, and
    ordinary letter wording. Sentences about the company or role may
    also use the job description's words.
    """

    tokens = _token_set(sentence)
    is_claim = bool(tokens & FIRST_PERSON_WORDS)

    unsupported = []

    for word in sorted(set(_word_list(sentence))):

        if word.isdigit():
            # Numbers ("5 years", "2019") must appear in the facts.
            if word not in fact_roots:
                unsupported.append(word)
            continue

        if len(word) <= 3:
            continue

        if word in _ORDINARY_ROOTS:
            continue

        root = word_root(word)

        if root in _ORDINARY_ROOTS:
            continue

        if word in fact_roots or root in fact_roots:
            continue

        if word in context_roots or root in context_roots:
            continue

        if not is_claim and (word in job_roots or root in job_roots):
            continue

        unsupported.append(word)

    return unsupported


def _without_job_context(
    sentence: str,
    job_profile: Dict[str, Any],
) -> str:
    """The sentence with the job title, company and location removed."""
    text = _normalize_text(sentence)
    for key in ("job_title", "company", "location"):
        value = _normalize_text(job_profile.get(key, "") or "")
        if value:
            text = re.sub(re.escape(value), " ", text, flags=re.IGNORECASE)
    return text


def _unsupported_restricted_terms(
    sentence: str,
    source_facts: List[str],
) -> List[str]:
    normalized = _normalize_text(sentence).lower()
    tokens = _token_set(normalized)
    facts = [_normalize_text(fact).lower() for fact in source_facts]
    fact_tokens = set()
    for fact in facts:
        fact_tokens |= _token_set(fact)

    missing = []
    for term in sorted(RESTRICTED_CLAIM_TERMS):
        if " " in term:
            if term in normalized and not any(term in fact for fact in facts):
                missing.append(term)
        elif term in tokens and term not in fact_tokens:
            missing.append(term)
    return missing


def _validate_paragraph(
    paragraph: str,
    source_facts: List[str],
    job_profile: Dict[str, Any],
) -> List[str]:

    errors = []

    paragraph = paragraph.strip()

    if not paragraph:
        return errors

    fact_roots = _root_set(source_facts)
    context_roots = _root_set(
        [
            str(job_profile.get(key, "") or "")
            for key in ("job_title", "company", "location")
        ]
    )
    job_roots = _root_set(_collect_strings(job_profile))

    suspicious_sentences = []

    for sentence in re.split(
        r"(?<=[.!?])\s+",
        paragraph,
    ):

        sentence = sentence.strip()

        if not sentence:
            continue

        if _is_generic_professional_sentence(
            sentence
        ):
            continue

        # Finance/admin/leadership terms keep their stricter rule, but
        # naming the job (its title, company or location) is not a claim.
        claim_text = _without_job_context(sentence, job_profile)
        if (
            _contains_restricted_term(claim_text)
            and not _restricted_term_is_supported(
                claim_text,
                source_facts,
            )
        ):
            suspicious_sentences.append(
                f"{sentence} [not supported: "
                + ", ".join(
                    _unsupported_restricted_terms(
                        claim_text,
                        source_facts,
                    )
                )
                + "]"
            )
            continue

        unsupported = _unsupported_words(
            sentence,
            fact_roots,
            context_roots,
            job_roots,
        )

        if unsupported:
            suspicious_sentences.append(
                f"{sentence} [not supported: "
                + ", ".join(unsupported)
                + "]"
            )

    if suspicious_sentences:
        errors.append(
            "Unsupported cover-letter claim(s): "
            + " | ".join(
                suspicious_sentences
            )
        )

    return errors


def validate_generated_cover_letter(
    generated: GeneratedCoverLetter,
    resume_profile: Dict[str, Any],
    job_profile: Dict[str, Any],
    candidate_profile: Optional[Dict[str, Any]] = None,
    match_result: Optional[Dict[str, Any]] = None,
) -> List[str]:

    errors = []

    if not generated.paragraphs:

        errors.append(
            "Cover letter contains no paragraphs."
        )

    if len(generated.paragraphs) < 3:

        errors.append(
            "Cover letter must contain at least "
            "three paragraphs."
        )

    if len(generated.paragraphs) > 5:

        errors.append(
            "Cover letter must contain no more "
            "than five paragraphs."
        )

    errors.extend(
        _validate_candidate_name(
            generated.candidate_name,
            resume_profile,
        )
    )

    errors.extend(
        _validate_job_metadata(
            generated,
            job_profile,
        )
    )

    errors.extend(
        _validate_salutation(
            generated.salutation
        )
    )

    if not generated.closing.strip():

        errors.append(
            "Cover letter closing is empty."
        )

    source_facts = _build_source_fact_strings(
        resume_profile,
        candidate_profile,
        match_result,
    )

    for paragraph in generated.paragraphs:

        errors.extend(
            _validate_paragraph(
                paragraph,
                source_facts,
                job_profile,
            )
        )

    return errors


MAX_GENERATION_ATTEMPTS = 2

_BROKEN_CHARACTER = "\ufffd"


def _fix_mojibake(text: str) -> str:
    """Undo UTF-8 read as Latin-1 ("kostklipÂ®" -> "kostklip®").

    Only applied when the whole text round-trips cleanly, so ordinary
    accented text is left alone.
    """
    if not text or not any("Â" <= ch <= "ô" for ch in text):
        return text
    try:
        fixed = text.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return text
    return fixed


def _use_job_metadata(
    generated: GeneratedCoverLetter,
    job_profile: Dict[str, Any],
) -> GeneratedCoverLetter:
    """Take the company and job title from the job profile, not the model.

    The model sometimes garbles symbols such as the "®" in "kostklip®"
    into a broken character, which then failed the company check.
    """

    company = str(job_profile.get("company", "") or "").strip()
    job_title = str(job_profile.get("job_title", "") or "").strip()

    def clean(text: str) -> str:
        text = _fix_mojibake(text)
        if _BROKEN_CHARACTER not in text:
            return text
        # "kostklip<broken>" -> "kostklip®" when that is the real name.
        if company:
            base = re.sub(r"[^\w\s&'.-]+$", "", company).strip()
            if base and base != company:
                text = re.sub(
                    re.escape(base) + _BROKEN_CHARACTER + "+",
                    company,
                    text,
                    flags=re.IGNORECASE,
                )
        return text.replace(_BROKEN_CHARACTER, "")

    update = {
        "paragraphs": [clean(paragraph) for paragraph in generated.paragraphs],
        "recipient_name": clean(generated.recipient_name),
        "salutation": clean(generated.salutation),
        "closing": clean(generated.closing),
        "candidate_name": clean(generated.candidate_name),
        "company": company or clean(generated.company),
        "job_title": job_title or clean(generated.job_title),
    }
    return generated.model_copy(update=update)


def _split_sentences(paragraph: str) -> List[str]:
    return [
        sentence.strip()
        for sentence in re.split(
            r"(?<=[.!?])\s+",
            paragraph.strip(),
        )
        if sentence.strip()
    ]


# A sentence opening with one of these leans on the sentence before it
# ("This experience honed..."). If that sentence was removed, it goes too.
_REFERRING_OPENERS = (
    "this ", "these ", "that ", "those ", "such ", "it ", "they ",
    "there ", "here ", "additionally", "also", "furthermore",
    "moreover", "in addition", "as a result", "through this",
    "through these", "in doing so", "doing so",
)

# Courtesy line added when the repair removed the letter's closing.
# It is on the generic allow-list and claims nothing about the candidate.
REPAIR_CLOSING = "Thank you for considering my application."


def _repair_letter(
    generated: GeneratedCoverLetter,
    resume_profile: Dict[str, Any],
    job_profile: Dict[str, Any],
    candidate_profile: Optional[Dict[str, Any]],
    match_result: Optional[Dict[str, Any]],
) -> tuple:
    """Remove rejected sentences (and sentences that referred to them).

    Returns (letter, number of the letter's own sentences kept). The only
    text ever added is REPAIR_CLOSING, when the original closing was lost.
    """

    source_facts = _build_source_fact_strings(
        resume_profile,
        candidate_profile,
        match_result,
    )

    paragraphs = []
    kept_count = 0
    previous_dropped = False
    last_paragraph_kept = False

    for index, paragraph in enumerate(generated.paragraphs):
        kept = []
        for sentence in _split_sentences(paragraph):
            rejected = bool(
                _validate_paragraph(
                    sentence,
                    source_facts,
                    job_profile,
                )
            )
            orphaned = previous_dropped and sentence.lower().startswith(
                _REFERRING_OPENERS
            )
            if rejected or orphaned:
                previous_dropped = True
                continue
            previous_dropped = False
            kept.append(sentence)

        if kept:
            paragraphs.append(" ".join(kept))
            kept_count += len(kept)
            last_paragraph_kept = index == len(generated.paragraphs) - 1

    has_courtesy = any(
        _is_generic_professional_sentence(sentence)
        for sentence in _split_sentences(paragraphs[-1])
    ) if paragraphs else False

    if paragraphs and not last_paragraph_kept and not has_courtesy:
        paragraphs.append(REPAIR_CLOSING)

    return (
        generated.model_copy(update={"paragraphs": paragraphs}),
        kept_count,
    )


def _drop_unsupported_sentences(
    generated: GeneratedCoverLetter,
    resume_profile: Dict[str, Any],
    job_profile: Dict[str, Any],
    candidate_profile: Optional[Dict[str, Any]],
    match_result: Optional[Dict[str, Any]],
) -> GeneratedCoverLetter:
    """Remove the sentences the validator rejects (see _repair_letter)."""
    return _repair_letter(
        generated,
        resume_profile,
        job_profile,
        candidate_profile,
        match_result,
    )[0]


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

Your previous answer was rejected for these reasons:

{listed}

Write the complete JSON again. Remove or replace every rejected
statement with one supported by the candidate facts. Do not add
self-promotional claims that are not in the candidate facts.

Return JSON only.
""".strip()


# A repaired letter may lose a whole paragraph of unsupported claims.
# It is still usable when it keeps this much honest content (the added
# courtesy line does not count toward the sentences).
REPAIRED_MIN_PARAGRAPHS = 2
REPAIRED_MIN_SENTENCES = 4
_TOO_FEW_PARAGRAPHS = "Cover letter must contain at least three paragraphs."


def _best_repaired_letter(
    attempts: List[GeneratedCoverLetter],
    resume_profile: Dict[str, Any],
    job_profile: Dict[str, Any],
    candidate_profile: Optional[Dict[str, Any]],
    match_result: Optional[Dict[str, Any]],
) -> Optional[GeneratedCoverLetter]:

    best = None
    best_sentences = 0

    for letter in attempts:

        repaired, sentence_count = _repair_letter(
            letter,
            resume_profile,
            job_profile,
            candidate_profile,
            match_result,
        )

        errors = validate_generated_cover_letter(
            generated=repaired,
            resume_profile=resume_profile,
            job_profile=job_profile,
            candidate_profile=candidate_profile,
            match_result=match_result,
        )

        if (
            len(repaired.paragraphs) >= REPAIRED_MIN_PARAGRAPHS
            and sentence_count >= REPAIRED_MIN_SENTENCES
        ):
            errors = [
                error
                for error in errors
                if error != _TOO_FEW_PARAGRAPHS
            ]

        if errors:
            continue

        if sentence_count > best_sentences:
            best = repaired
            best_sentences = sentence_count

    return best


def generate_cover_letter(
    resume_profile: Dict[str, Any],
    job_profile: Dict[str, Any],
    candidate_profile: Optional[Dict[str, Any]] = None,
    match_result: Optional[Dict[str, Any]] = None,
) -> GeneratedCoverLetter:

    context = build_cover_letter_context(
        resume_profile=resume_profile,
        job_profile=job_profile,
        candidate_profile=candidate_profile,
        match_result=match_result,
    )

    prompt = build_cover_letter_prompt(
        context
    )

    validation_errors: List[str] = []
    attempts: List[GeneratedCoverLetter] = []

    # One correction round: if the model adds an unsupported claim (or
    # returns unusable JSON), show it what was rejected and ask again.
    for attempt in range(MAX_GENERATION_ATTEMPTS):

        attempt_prompt = prompt

        if validation_errors:
            attempt_prompt = (
                prompt
                + "\n\n"
                + _build_correction_instructions(validation_errors)
            )

        raw_response = ask_qwen(
            attempt_prompt,
            temperature=0.0,
            think=False,
        )

        try:
            parsed = _extract_json_object(
                raw_response
            )

            generated = _use_job_metadata(
                GeneratedCoverLetter.model_validate(
                    parsed
                ),
                job_profile,
            )

            # The signature is the resume's name, exactly as written
            # there; the model is never trusted to copy it.
            resume_name = str(
                (resume_profile.get("contact") or {}).get("name", "")
                or ""
            ).strip()
            if resume_name:
                generated = generated.model_copy(
                    update={"candidate_name": resume_name}
                )
        except Exception as exc:
            validation_errors = [
                f"The answer was not valid cover-letter JSON ({exc})."
            ]
            continue

        attempts.append(generated)

        validation_errors = (
            validate_generated_cover_letter(
                generated=generated,
                resume_profile=resume_profile,
                job_profile=job_profile,
                candidate_profile=candidate_profile,
                match_result=match_result,
            )
        )

        if not validation_errors:
            break

    # Last resort: drop the rejected sentences from every attempt (the
    # retry is not always better than the first answer) and keep the
    # repaired letter that retains the most content.
    if validation_errors:
        repaired = _best_repaired_letter(
            attempts,
            resume_profile,
            job_profile,
            candidate_profile,
            match_result,
        )
        if repaired is not None:
            generated = repaired
            validation_errors = []

    if validation_errors:

        raise ValueError(
            "Generated cover letter failed "
            "deterministic claim validation:\n- "
            + "\n- ".join(
                validation_errors
            )
        )

    return generated


def create_empty_generated_cover_letter(
    resume_profile: Dict[str, Any],
    job_profile: Dict[str, Any],
) -> GeneratedCoverLetter:

    contact = resume_profile.get(
        "contact",
        {},
    )

    return GeneratedCoverLetter(
        recipient_name="Hiring Manager",
        company=job_profile.get(
            "company",
            "",
        ),
        job_title=job_profile.get(
            "job_title",
            "",
        ),
        salutation="Dear Hiring Manager",
        paragraphs=[],
        closing="Sincerely",
        candidate_name=contact.get(
            "name",
            "",
        ),
    )


if __name__ == "__main__":

    print(
        "Cover letter generator module loaded."
    )