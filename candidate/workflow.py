from copy import deepcopy
from typing import Any, Dict, List

from candidate.requirement_updates import (
    RequirementUpdate,
    apply_requirement_update,
)
from jobs.matcher import match_resume_to_job, match_resume_to_job_profile


def _result_to_dict(result: Any) -> Dict[str, Any]:
    """
    Convert a matcher result into a plain dictionary.

    Supports both Pydantic models and dictionaries.
    """

    if hasattr(result, "model_dump"):
        return result.model_dump()

    if hasattr(result, "dict"):
        return result.dict()

    if isinstance(result, dict):
        return deepcopy(result)

    raise TypeError(
        f"Unsupported matcher result type: {type(result).__name__}"
    )


def _index_matches(result: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """
    Flatten matched/partial/missing/unknown results into a lookup
    keyed by stable requirement_id.
    """

    indexed = {}

    for status in (
        "matched",
        "partial",
        "missing",
        "unknown",
    ):
        for item in result.get(status, []):
            requirement_id = item.get("requirement_id")

            if requirement_id:
                indexed[requirement_id] = item

    return indexed


def get_requirement_changes(
    before: Dict[str, Any],
    after: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """
    Compare two matcher results and return only requirements whose
    status changed.
    """

    before_items = _index_matches(before)
    after_items = _index_matches(after)

    changes = []

    for requirement_id, after_item in after_items.items():
        before_item = before_items.get(requirement_id)

        if not before_item:
            continue

        before_status = before_item.get("status", "")
        after_status = after_item.get("status", "")

        if before_status != after_status:
            changes.append(
                {
                    "requirement_id": requirement_id,
                    "requirement": after_item.get(
                        "requirement",
                        "",
                    ),
                    "before_status": before_status,
                    "after_status": after_status,
                    "before_evidence": before_item.get(
                        "evidence",
                        [],
                    ),
                    "after_evidence": after_item.get(
                        "evidence",
                        [],
                    ),
                    "before_explanation": before_item.get(
                        "explanation",
                        "",
                    ),
                    "after_explanation": after_item.get(
                        "explanation",
                        "",
                    ),
                }
            )

    return changes


def calculate_score_change(
    before: Dict[str, Any],
    after: Dict[str, Any],
) -> Dict[str, float]:
    """
    Calculate score changes from matcher summaries.
    """

    before_summary = before.get("summary", {})
    after_summary = after.get("summary", {})

    overall_before = float(
        before_summary.get(
            "overall_match_score",
            0.0,
        )
    )

    overall_after = float(
        after_summary.get(
            "overall_match_score",
            0.0,
        )
    )

    required_before = float(
        before_summary.get(
            "required_match_score",
            0.0,
        )
    )

    required_after = float(
        after_summary.get(
            "required_match_score",
            0.0,
        )
    )

    return {
        "overall_before": overall_before,
        "overall_after": overall_after,
        "overall_change": round(
            overall_after - overall_before,
            2,
        ),
        "required_before": required_before,
        "required_after": required_after,
        "required_change": round(
            required_after - required_before,
            2,
        ),
    }


def _run_match(
    profile: Any,
    job_profile: Any,
    semantic_evidence_by_requirement: Any = None,
) -> Any:
    """
    Run the matcher. When semantic evidence from the ORIGINAL resume is
    supplied, use the same semantic-assisted path as the main app result;
    otherwise use the original deterministic wrapper.
    """
    if semantic_evidence_by_requirement:
        return match_resume_to_job(
            profile,
            job_profile,
            semantic_evidence_by_requirement=semantic_evidence_by_requirement,
        )
    return match_resume_to_job_profile(profile, job_profile)


def apply_requirement_updates_and_rematch(
    resume_profile: Dict[str, Any],
    job_profile: Dict[str, Any],
    requirement_updates: List[RequirementUpdate],
    semantic_evidence_by_requirement: Any = None,
) -> Dict[str, Any]:
    """
    Apply one or more candidate requirement responses and
    re-run the job matcher.

    The original resume profile is never modified.

    Returns:
        {
            "before": matcher result,
            "after": matcher result,
            "updated_profile": updated candidate profile,
            "score_change": ...,
            "requirement_changes": ...
        }
    """

    original_profile = deepcopy(resume_profile)

    before_result = _run_match(
        original_profile,
        job_profile,
        semantic_evidence_by_requirement,
    )

    before = _result_to_dict(before_result)

    updated_profile = deepcopy(original_profile)

    for requirement_update in requirement_updates:
        updated_profile = apply_requirement_update(
            requirement_update,
            updated_profile,
        )

    after_result = _run_match(
        updated_profile,
        job_profile,
        semantic_evidence_by_requirement,
    )

    after = _result_to_dict(after_result)

    return {
        "before": before,
        "after": after,
        "updated_profile": updated_profile,
        "score_change": calculate_score_change(
            before,
            after,
        ),
        "requirement_changes": get_requirement_changes(
            before,
            after,
        ),
    }