"""Automatic, advisory semantic review for resume-to-job matching."""

import os
from typing import Any

import ollama

from resume.section_parser import additional_section_lines

from jobs.semantic_similarity import (
    EMBEDDING_KEEP_ALIVE,
    EMBEDDING_TIMEOUT,
    cosine_similarity,
)


OLLAMA_HOST = os.getenv(
    "JOBMATCH_OLLAMA_HOST",
    "http://127.0.0.1:12000",
)
EMBEDDING_MODEL = os.getenv(
    "JOBMATCH_EMBEDDING_MODEL",
    "nomic-embed-text",
)


def _resume_evidence(profile: dict[str, Any]) -> list[str]:
    """Extract meaningful text snippets from a resume profile."""
    snippets: list[str] = []

    def add(value: Any, label: str) -> None:
        if isinstance(value, str):
            value = value.strip()
            if value:
                snippets.append(f"{label}: {value}")
        elif isinstance(value, list):
            for item in value:
                add(item, label)
        elif isinstance(value, dict):
            for key, item in value.items():
                if key in {"email", "phone", "contact"}:
                    continue
                if isinstance(item, (str, int, float)):
                    add(item, f"{label} {key}")
                elif isinstance(item, (list, dict)):
                    add(item, f"{label} {key}")

    add(profile.get("summary", ""), "Summary")
    add(profile.get("skills", []), "Skill")
    add(profile.get("experience", []), "Experience")
    add(profile.get("education", []), "Education")
    add(profile.get("projects", []), "Project")
    add(profile.get("certifications", []), "Certification")
    add(profile.get("languages", []), "Language")
    add(additional_section_lines(profile, include_headings=False), "Additional")

    # Deduplicate while preserving order.
    return list(dict.fromkeys(snippets))


def review_requirements(
    match_result: dict[str, Any],
    resume_profile: dict[str, Any],
) -> dict[str, Any]:
    """
    Rank resume evidence against every matched, partial, missing,
    and unknown requirement. Does not modify match_result.
    """
    requirements = []

    for status in ("matched", "partial", "missing", "unknown"):
        for item in match_result.get(status, []):
            text = str(item.get("requirement", "")).strip()
            if text:
                requirements.append({
                    "requirement_id": item.get("requirement_id", ""),
                    "requirement": text,
                    "status": str(item.get("status", status)).upper(),
                    "importance": item.get("importance", ""),
                })

    evidence = _resume_evidence(resume_profile)

    if not requirements:
        return {"available": True, "items": [], "message": "No requirements to review."}

    if not evidence:
        return {
            "available": True,
            "items": [],
            "message": "No usable resume evidence was extracted.",
        }

    # One embedding request for all unique requirement and evidence texts.
    texts = list(dict.fromkeys(
        [item["requirement"] for item in requirements] + evidence
    ))
    client = ollama.Client(host=OLLAMA_HOST, timeout=EMBEDDING_TIMEOUT)
    response = client.embed(
        model=EMBEDDING_MODEL,
        input=texts,
        keep_alive=EMBEDDING_KEEP_ALIVE,
    )
    vectors = response.embeddings

    if len(vectors) != len(texts) or any(not vector for vector in vectors):
        raise RuntimeError("Ollama returned incomplete or empty embeddings.")

    vector_by_text = dict(zip(texts, vectors))
    reviewed = []

    for item in requirements:
        requirement_vector = vector_by_text[item["requirement"]]
        ranked = []

        for snippet in evidence:
            score = cosine_similarity(
                requirement_vector,
                vector_by_text[snippet],
            )
            ranked.append({
                "evidence": snippet,
                "similarity": round(max(0.0, min(1.0, score)), 4),
            })

        ranked.sort(key=lambda entry: entry["similarity"], reverse=True)

        reviewed.append({
            **item,
            "top_evidence": ranked[:3],
        })

    return {
        "available": True,
        "items": reviewed,
        "message": (
            "Similarity ranks related wording. It does not verify "
            "qualifications or override deterministic match statuses."
        ),
    }
