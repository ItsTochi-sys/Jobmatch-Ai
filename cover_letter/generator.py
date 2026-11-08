from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from ai.qwen import ask_qwen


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

TARGET JOB:
{json.dumps(job, indent=2)}

CANDIDATE FACTS:
{json.dumps(candidate_facts, indent=2)}

SUPPORTED REQUIREMENTS:
{json.dumps(supported_requirements, indent=2)}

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

    normalized = _normalize_text(
        sentence
    ).lower()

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

    normalized_sentence = _normalize_text(
        sentence
    ).lower()

    sentence_tokens = _meaningful_tokens(
        sentence
    )

    for restricted_term in RESTRICTED_CLAIM_TERMS:

        if " " in restricted_term:

            if restricted_term not in normalized_sentence:
                continue

            for fact in source_facts:

                if restricted_term in _normalize_text(
                    fact
                ).lower():

                    return True

        else:

            if restricted_term not in _token_set(
                normalized_sentence
            ):
                continue

            for fact in source_facts:

                fact_tokens = _token_set(
                    fact
                )

                if restricted_term in fact_tokens:
                    return True

    supported_restricted_terms = 0

    for restricted_term in RESTRICTED_CLAIM_TERMS:

        if " " in restricted_term:

            if restricted_term not in normalized_sentence:
                continue

            supported = any(
                restricted_term
                in _normalize_text(
                    fact
                ).lower()
                for fact in source_facts
            )

        else:

            if restricted_term not in sentence_tokens:
                continue

            supported = any(
                restricted_term
                in _token_set(fact)
                for fact in source_facts
            )

        if supported:
            supported_restricted_terms += 1

    if supported_restricted_terms >= 2:
        return True

    return False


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


def _validate_paragraph(
    paragraph: str,
    source_facts: List[str],
    job_profile: Dict[str, Any],
) -> List[str]:

    errors = []

    paragraph = paragraph.strip()

    if not paragraph:
        return errors

    sentences = [
        sentence.strip()
        for sentence in re.split(
            r"(?<=[.!?])\s+",
            paragraph,
        )
        if sentence.strip()
    ]

    suspicious_sentences = []

    for sentence in sentences:

        meaningful = _meaningful_tokens(
            sentence
        )

        if not meaningful:
            continue

        if _is_generic_professional_sentence(
            sentence
        ):
            continue

        if _is_job_context_sentence(
            sentence,
            job_profile,
        ):
            continue

        if _contains_restricted_term(
            sentence
        ):

            if not _restricted_term_is_supported(
                sentence,
                source_facts,
            ):

                suspicious_sentences.append(
                    sentence
                )

                continue

        supported = False

        for fact in source_facts:

            fact_tokens = _meaningful_tokens(
                fact
            )

            if not fact_tokens:
                continue

            overlap = meaningful.intersection(
                fact_tokens
            )

            if len(overlap) >= 2:

                supported = True

                break

        if not supported:

            individually_supported = 0

            for token in meaningful:

                if any(
                    token
                    in _meaningful_tokens(fact)
                    for fact in source_facts
                ):

                    individually_supported += 1

            if individually_supported >= 2:
                supported = True

        if not supported:

            suspicious_sentences.append(
                sentence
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

    raw_response = ask_qwen(
        prompt,
        temperature=0.0,
        think=False,
    )

    parsed = _extract_json_object(
        raw_response
    )

    generated = GeneratedCoverLetter.model_validate(
        parsed
    )

    validation_errors = (
        validate_generated_cover_letter(
            generated=generated,
            resume_profile=resume_profile,
            job_profile=job_profile,
            candidate_profile=candidate_profile,
            match_result=match_result,
        )
    )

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