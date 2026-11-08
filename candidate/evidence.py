from typing import Any, Dict, List, Optional


def get_candidate_requirement_evidence(
    candidate_profile: Dict[str, Any],
    requirement_id: str,
) -> List[Dict[str, Any]]:
    """
    Return direct candidate-provided evidence associated with
    a specific requirement ID.

    Duplicate audit records are intentionally retained here
    because they represent the underlying audit trail.
    """

    results = []

    for item in candidate_profile.get(
        "candidate_provided_evidence",
        [],
    ):
        field = item.get("field", "")

        if (
            item.get("type") == "job_requirement_response"
            and item.get("requirement_id") == requirement_id
        ):
            results.append(item)

        elif field.endswith(
            f":{requirement_id}"
        ):
            results.append(item)

    return results


def get_candidate_evidence_summary(
    candidate_profile: Dict[str, Any],
    requirement_id: str,
) -> List[str]:
    """
    Return a deduplicated, human-readable list of candidate
    evidence for a requirement.

    This is intended for UI presentation rather than audit storage.
    """

    evidence = []

    for item in get_candidate_requirement_evidence(
        candidate_profile,
        requirement_id,
    ):
        candidate_response = item.get(
            "candidate_response",
            "",
        ).strip()

        if candidate_response:
            evidence.append(candidate_response)

        item_evidence = item.get(
            "evidence",
            [],
        )

        if isinstance(item_evidence, list):
            evidence.extend(
                value.strip()
                for value in item_evidence
                if isinstance(value, str)
                and value.strip()
            )

        value = item.get(
            "value",
            "",
        ).strip()

        if value:
            evidence.append(value)

    deduplicated = []

    for item in evidence:
        if item not in deduplicated:
            deduplicated.append(item)

    return deduplicated


def get_inferred_candidate_evidence(
    match: Dict[str, Any],
) -> List[str]:
    """
    Identify evidence in the matcher result that explicitly
    indicates candidate-provided information was used.

    This is separate from direct requirement evidence because
    the matcher may use one candidate statement to support
    another related requirement.
    """

    inferred = []

    for evidence in match.get(
        "evidence",
        [],
    ):
        if not isinstance(evidence, str):
            continue

        if evidence.lower().startswith(
            "candidate-provided evidence:"
        ):
            if evidence not in inferred:
                inferred.append(evidence)

    return inferred


def build_requirement_attribution(
    match_result: Dict[str, Any],
    candidate_profile: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """
    Build an explainable attribution record for every
    matcher result.

    Original resume evidence, direct candidate evidence,
    and matcher-inferred candidate evidence remain separate.
    """

    attributions = []

    for status in (
        "matched",
        "partial",
        "missing",
        "unknown",
    ):
        for match in match_result.get(
            status,
            [],
        ):
            requirement_id = match.get(
                "requirement_id",
                "",
            )

            direct_candidate_evidence = (
                get_candidate_requirement_evidence(
                    candidate_profile,
                    requirement_id,
                )
            )

            candidate_evidence_summary = (
                get_candidate_evidence_summary(
                    candidate_profile,
                    requirement_id,
                )
            )

            inferred_candidate_evidence = (
                get_inferred_candidate_evidence(
                    match
                )
            )

            attributions.append(
                {
                    "requirement_id": requirement_id,
                    "requirement": match.get(
                        "requirement",
                        "",
                    ),
                    "category": match.get(
                        "category",
                        "",
                    ),
                    "status": match.get(
                        "status",
                        "",
                    ),
                    "importance": match.get(
                        "importance",
                        "",
                    ),

                    # Original resume evidence.
                    "resume_evidence": match.get(
                        "evidence",
                        [],
                    ),

                    # Raw candidate audit records.
                    "candidate_evidence": (
                        direct_candidate_evidence
                    ),

                    # Clean evidence for UI display.
                    "candidate_evidence_summary": (
                        candidate_evidence_summary
                    ),

                    # Candidate information that the matcher
                    # explicitly used for this requirement.
                    "inferred_candidate_evidence": (
                        inferred_candidate_evidence
                    ),

                    "candidate_evidence_count": len(
                        direct_candidate_evidence
                    ),

                    "candidate_evidence_summary_count": len(
                        candidate_evidence_summary
                    ),

                    "inferred_candidate_evidence_count": len(
                        inferred_candidate_evidence
                    ),

                    "matcher_explanation": match.get(
                        "explanation",
                        "",
                    ),
                }
            )

    return attributions


def get_requirement_attribution(
    attributions: List[Dict[str, Any]],
    requirement_id: str,
) -> Optional[Dict[str, Any]]:
    """
    Find one requirement attribution by stable requirement ID.
    """

    for attribution in attributions:
        if attribution.get(
            "requirement_id"
        ) == requirement_id:
            return attribution

    return None