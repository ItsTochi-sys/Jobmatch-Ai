import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from jobs.parser import (
    parse_job_description,
    validate_job_description,
)
from jobs.analyzer import analyze_job_description


def print_section(title: str):
    print()
    print("=" * 60)
    print(title)
    print("=" * 60)


def main():

    print()
    print("=" * 60)
    print("JOBMATCH AI — JOB DESCRIPTION TEST")
    print("=" * 60)

    if len(sys.argv) < 2:

        print()
        print("No job description file supplied.")
        print()
        print("Usage:")
        print(
            'python .\\tests\\test_job.py '
            '"C:\\path\\to\\job.txt"'
        )
        print()

        return

    job_path = Path(
        sys.argv[1]
    ).expanduser().resolve()

    print()
    print("Job description file:")
    print(job_path)

    if not job_path.exists():

        raise FileNotFoundError(
            f"Job description file does not exist:\n{job_path}"
        )

    if not job_path.is_file():

        raise ValueError(
            f"The supplied path is not a file:\n{job_path}"
        )

    print()
    print(
        f"File size: "
        f"{job_path.stat().st_size:,} bytes"
    )

    print()
    print("[1/3] Reading job description...")

    job_text = job_path.read_text(
        encoding="utf-8",
        errors="replace",
    ).strip()

    if not job_text:

        raise RuntimeError(
            "The job description file is empty."
        )

    print(
        f"Characters: {len(job_text):,}"
    )

    print(
        f"Lines: {len(job_text.splitlines()):,}"
    )

    print()
    print("[2/3] Validating job description...")

    validation = validate_job_description(
        job_text
    )

    print(
        f"Status: "
        f"{validation['status']}"
    )

    if validation["warnings"]:

        print()
        print("Warnings:")

        for warning in validation["warnings"]:

            print(
                f"  ⚠ {warning}"
            )

    else:

        print(
            "No validation warnings."
        )

    parsed_job = parse_job_description(
        job_text
    )

    print()
    print(
        "[3/3] Analyzing job description with Qwen..."
    )

    job = analyze_job_description(
        parsed_job["raw_text"]
    )

    print_section(
        "JOB INFORMATION"
    )

    print(
        f"Job title:       "
        f"{job.job_title or 'Not detected'}"
    )

    print(
        f"Company:         "
        f"{job.company or 'Not detected'}"
    )

    print(
        f"Location:        "
        f"{job.location or 'Not detected'}"
    )

    print(
        f"Employment type: "
        f"{job.employment_type or 'Not detected'}"
    )

    print()
    print("SUMMARY")

    print(
        job.summary
        or "No summary detected."
    )

    print_section(
        "REQUIRED SKILLS"
    )

    if job.required_skills:

        for skill in job.required_skills:

            print(
                f"  • {skill}"
            )

    else:

        print(
            "  No required skills detected."
        )

    print_section(
        "PREFERRED SKILLS"
    )

    if job.preferred_skills:

        for skill in job.preferred_skills:

            print(
                f"  • {skill}"
            )

    else:

        print(
            "  No preferred skills detected."
        )

    print_section(
        "REQUIRED EXPERIENCE"
    )

    if job.required_experience:

        for item in job.required_experience:

            print(
                f"  • {item}"
            )

    else:

        print(
            "  No experience requirements detected."
        )

    print_section(
        "EDUCATION REQUIREMENTS"
    )

    if job.education_requirements:

        for item in job.education_requirements:

            print(
                f"  • {item}"
            )

    else:

        print(
            "  No education requirements detected."
        )

    print_section(
        "CERTIFICATIONS"
    )

    if job.certifications:

        for item in job.certifications:

            print(
                f"  • {item}"
            )

    else:

        print(
            "  No certifications detected."
        )

    print_section(
        "RESPONSIBILITIES"
    )

    if job.responsibilities:

        for item in job.responsibilities:

            print(
                f"  • {item}"
            )

    else:

        print(
            "  No responsibilities detected."
        )

    print_section(
        "ATS KEYWORDS"
    )

    if job.keywords:

        for keyword in job.keywords:

            print(
                f"  • {keyword}"
            )

    else:

        print(
            "  No keywords detected."
        )

    print_section(
        "IMPORTANT REQUIREMENTS"
    )

    if job.requirements:

        for index, requirement in enumerate(
            job.requirements,
            start=1,
        ):

            print()
            print(
                f"[{index}] "
                f"{requirement.requirement}"
            )

            print(
                f"    Category: "
                f"{requirement.category}"
            )

            print(
                f"    Importance: "
                f"{requirement.importance}"
            )

            print(
                f"    Explicitly required: "
                f"{requirement.explicitly_required}"
            )

    else:

        print(
            "  No structured requirements detected."
        )

    # ---------------------------------------------------------
    # Save results
    # ---------------------------------------------------------

    output_dir = (
        PROJECT_ROOT / "data"
    )

    output_dir.mkdir(
        exist_ok=True
    )

    output_file = (
        output_dir /
        "job_profile.json"
    )

    validation_file = (
        output_dir /
        "job_validation.json"
    )

    job_dict = job.model_dump()

    output_file.write_text(
        json.dumps(
            job_dict,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    validation_file.write_text(
        json.dumps(
            validation,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print_section(
        "COMPLETE"
    )

    print()
    print(
        "Job profile saved:"
    )

    print(
        output_file
    )

    print()
    print(
        "Validation saved:"
    )

    print(
        validation_file
    )


if __name__ == "__main__":

    main()