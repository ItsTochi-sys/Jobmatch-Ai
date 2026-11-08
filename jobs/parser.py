from typing import Dict


def parse_job_description(job_text: str) -> Dict[str, str]:
    """
    Prepare a job description for AI analysis.

    Unlike resume parsing, we do not assume that a job posting
    follows a standard section structure.

    The full job description is preserved and passed to Qwen.
    """

    if not job_text or not job_text.strip():
        raise ValueError(
            "Job description is empty."
        )

    text = job_text.strip()

    return {
        "raw_text": text,
        "character_count": len(text),
        "line_count": len(text.splitlines()),
    }


def validate_job_description(
    job_text: str,
) -> dict:
    """
    Perform basic deterministic validation before sending
    the job description to Qwen.
    """

    if not job_text or not job_text.strip():

        return {
            "valid": False,
            "status": "empty",
            "warnings": [
                "No job description was provided."
            ],
            "character_count": 0,
            "line_count": 0,
        }

    text = job_text.strip()

    warnings = []

    character_count = len(text)
    line_count = len(text.splitlines())

    if character_count < 300:

        warnings.append(
            "The job description is very short. "
            "Important requirements may be missing."
        )

    if character_count > 30000:

        warnings.append(
            "The job description is unusually long. "
            "Some information may need to be truncated "
            "or processed in sections."
        )

    if line_count < 5:

        warnings.append(
            "The job description contains very few lines."
        )

    if warnings:

        status = "review"

    else:

        status = "good"

    return {
        "valid": True,
        "status": status,
        "warnings": warnings,
        "character_count": character_count,
        "line_count": line_count,
    }


if __name__ == "__main__":

    print(
        "This module prepares job descriptions "
        "for AI analysis."
    )