from typing import List, Literal

from pydantic import BaseModel, Field, field_validator


class RequirementUpdate(BaseModel):
    requirement_id: str = ""
    requirement: str = ""
    category: str = ""
    original_status: str = ""
    answer: Literal["yes", "no"] = "yes"
    candidate_response: str = ""
    evidence: List[str] = Field(default_factory=list)
    source: str = "candidate"
    verified_by_candidate: bool = True

    @field_validator("answer", mode="before")
    @classmethod
    def normalize_answer(cls, value):
        if value is None or not str(value).strip():
            return "yes"

        normalized = str(value).strip().lower()

        if normalized in {"yes", "y", "true", "1"}:
            return "yes"

        if normalized in {"no", "n", "false", "0"}:
            return "no"

        return normalized


class RequirementUpdateSet(BaseModel):
    updates: List[RequirementUpdate] = Field(default_factory=list)


def requirement_update_to_profile_update(requirement_update):
    """
    Convert a positive candidate response into candidate-profile additions.

    A No response is recorded for audit purposes but does not create
    positive candidate evidence.
    """
    from candidate.schema import CandidateProfileUpdate, CandidateUpdate

    profile_update = CandidateProfileUpdate()

    if requirement_update.answer != "yes":
        return profile_update

    requirement_id = requirement_update.requirement_id.strip()
    requirement = requirement_update.requirement.strip()
    candidate_response = requirement_update.candidate_response.strip()

    if candidate_response:
        profile_update.additions.append(
            CandidateUpdate(
                field=f"job_requirement:{requirement_id}",
                value=candidate_response,
                source="candidate",
                reason=f"Candidate response to {requirement}",
                verified_by_candidate=requirement_update.verified_by_candidate,
            )
        )

    for evidence in requirement_update.evidence:
        evidence = evidence.strip()

        if not evidence:
            continue

        profile_update.additions.append(
            CandidateUpdate(
                field=f"job_requirement_evidence:{requirement_id}",
                value=evidence,
                source="candidate",
                reason=f"Candidate-provided evidence for {requirement}",
                verified_by_candidate=requirement_update.verified_by_candidate,
            )
        )

    return profile_update


def apply_requirement_update(requirement_update, resume_profile):
    """
    Apply a requirement response to a copied resume profile.

    Previous candidate-provided records for the same requirement are
    replaced, so an updated No answer cannot retain an earlier Yes claim.
    The original resume profile is never modified.
    """
    from candidate.updater import apply_candidate_updates

    requirement_id = requirement_update.requirement_id.strip()

    updated_profile = dict(resume_profile)
    updated_profile["candidate_provided_evidence"] = [
        item
        for item in resume_profile.get("candidate_provided_evidence", [])
        if not (
            isinstance(item, dict)
            and str(item.get("requirement_id", "")).strip() == requirement_id
        )
        and not (
            isinstance(item, dict)
            and str(item.get("field", "")).strip().endswith(
                f":{requirement_id}"
            )
        )
    ]

    profile_update = requirement_update_to_profile_update(
        requirement_update
    )

    updated_profile = apply_candidate_updates(
        updated_profile,
        profile_update,
    )

    evidence = updated_profile.setdefault(
        "candidate_provided_evidence",
        [],
    )

    evidence.append(
        {
            "type": "job_requirement_response",
            "requirement_id": requirement_id,
            "requirement": requirement_update.requirement.strip(),
            "category": requirement_update.category.strip(),
            "original_status": requirement_update.original_status.strip(),
            "answer": requirement_update.answer,
            "candidate_response": (
                requirement_update.candidate_response.strip()
                if requirement_update.answer == "yes"
                else ""
            ),
            "evidence": (
                [
                    item.strip()
                    for item in requirement_update.evidence
                    if item.strip()
                ]
                if requirement_update.answer == "yes"
                else []
            ),
            "source": "candidate",
            "verified_by_candidate": (
                requirement_update.verified_by_candidate
            ),
        }
    )

    return updated_profile
