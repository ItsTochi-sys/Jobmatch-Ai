import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from resume.parser import extract_resume_text
from resume.extractor import (
    extract_resume_profile,
    analyze_extraction_quality,
)
from resume.analyzer import analyze_resume


def print_section(title: str):
    print()
    print("=" * 60)
    print(title)
    print("=" * 60)


def main():
    print()
    print("=" * 60)
    print("JOBMATCH AI — RESUME TEST")
    print("=" * 60)

    # ---------------------------------------------------------
    # Check command-line argument
    # ---------------------------------------------------------

    if len(sys.argv) < 2:
        print()
        print("No resume path supplied.")
        print()
        print("Usage:")
        print(
            'python .\\tests\\test_resume.py '
            '"C:\\path\\to\\resume.pdf"'
        )
        print()
        return

    raw_path = sys.argv[1]
    resume_path = Path(raw_path).expanduser().resolve()

    print()
    print("Resume path:")
    print(resume_path)

    # ---------------------------------------------------------
    # Validate file
    # ---------------------------------------------------------

    if not resume_path.exists():
        raise FileNotFoundError(
            f"Resume file does not exist:\n{resume_path}"
        )

    if not resume_path.is_file():
        raise ValueError(
            f"The supplied path is not a file:\n{resume_path}"
        )

    print()
    print(f"File type: {resume_path.suffix.lower()}")
    print(f"File size: {resume_path.stat().st_size:,} bytes")

    # ---------------------------------------------------------
    # STEP 1 — Extract resume text
    # ---------------------------------------------------------

    print()
    print("[1/3] Extracting resume text...")

    text = extract_resume_text(
        str(resume_path)
    )

    print(
        f"Extracted characters: {len(text):,}"
    )

    if not text:
        raise RuntimeError(
            "The resume file was opened successfully, "
            "but no text could be extracted."
        )

    # ---------------------------------------------------------
    # STEP 2 — Extract candidate profile
    # ---------------------------------------------------------

    print()
    print(
        "[2/3] Extracting candidate profile with Qwen..."
    )

    profile = extract_resume_profile(text)

    print("Candidate profile extracted.")

    print(
        f"Name: "
        f"{profile.contact.name or 'Not detected'}"
    )

    print(
        f"Email: "
        f"{profile.contact.email or 'Not detected'}"
    )

    print(
        f"Phone: "
        f"{profile.contact.phone or 'Not detected'}"
    )

    print(
        f"Location: "
        f"{profile.contact.location or 'Not detected'}"
    )

    print(
        f"LinkedIn: "
        f"{profile.contact.linkedin or 'Not detected'}"
    )

    print(
        f"Portfolio: "
        f"{profile.contact.portfolio or 'Not detected'}"
    )

    print(
        f"Skills detected: "
        f"{len(profile.skills)}"
    )

    print(
        f"Experience entries: "
        f"{len(profile.experience)}"
    )

    print(
        f"Education entries: "
        f"{len(profile.education)}"
    )

    print(
        f"Projects: "
        f"{len(profile.projects)}"
    )

    print(
        f"Certifications: "
        f"{len(profile.certifications)}"
    )

    print(
        f"Languages: "
        f"{len(profile.languages)}"
    )

    print(
        f"Portfolio links: "
        f"{len(profile.portfolio_links)}"
    )

    # ---------------------------------------------------------
    # Show extracted skills
    # ---------------------------------------------------------

    print()
    print("EXTRACTED SKILLS")

    if profile.skills:
        for skill in profile.skills:
            print(f"  • {skill}")
    else:
        print("  No skills detected.")

    # ---------------------------------------------------------
    # Show extracted keywords
    # ---------------------------------------------------------

    print()
    print("EXTRACTED KEYWORDS")

    if profile.extracted_keywords:
        for keyword in profile.extracted_keywords:
            print(f"  • {keyword}")
    else:
        print("  No keywords detected.")

    # ---------------------------------------------------------
    # Show experience
    # ---------------------------------------------------------

    print()
    print("EXTRACTED EXPERIENCE")

    if profile.experience:

        for index, experience in enumerate(
            profile.experience,
            start=1,
        ):
            print()
            print(
                f"  [{index}] "
                f"{experience.role or 'Role not detected'}"
            )

            print(
                f"      Company: "
                f"{experience.company or 'Not detected'}"
            )

            print(
                f"      Location: "
                f"{experience.location or 'Not detected'}"
            )

            print(
                f"      Dates: "
                f"{experience.dates or 'Not detected'}"
            )

            if experience.responsibilities:
                print("      Responsibilities:")

                for item in experience.responsibilities:
                    print(f"        • {item}")

            if experience.achievements:
                print("      Achievements:")

                for item in experience.achievements:
                    print(f"        ★ {item}")

    else:
        print("  No experience detected.")

    # ---------------------------------------------------------
    # Show education
    # ---------------------------------------------------------

    print()
    print("EXTRACTED EDUCATION")

    if profile.education:

        for index, education in enumerate(
            profile.education,
            start=1,
        ):
            print()
            print(
                f"  [{index}] "
                f"{education.program or 'Program not detected'}"
            )

            print(
                f"      Institution: "
                f"{education.institution or 'Not detected'}"
            )

            print(
                f"      Location: "
                f"{education.location or 'Not detected'}"
            )

            print(
                f"      Dates: "
                f"{education.dates or 'Not detected'}"
            )

            if education.details:
                print("      Details:")

                for item in education.details:
                    print(f"        • {item}")

    else:
        print("  No education detected.")

    # ---------------------------------------------------------
    # Show projects
    # ---------------------------------------------------------

    print()
    print("EXTRACTED PROJECTS")

    if profile.projects:

        for index, project in enumerate(
            profile.projects,
            start=1,
        ):
            print()
            print(
                f"  [{index}] "
                f"{project.name or 'Unnamed project'}"
            )

            if project.description:
                print(
                    f"      Description: "
                    f"{project.description}"
                )

            if project.skills:
                print(
                    f"      Skills: "
                    f"{', '.join(project.skills)}"
                )

            if project.tools:
                print(
                    f"      Tools: "
                    f"{', '.join(project.tools)}"
                )

            if project.link:
                print(
                    f"      Link: "
                    f"{project.link}"
                )

    else:
        print(
            "  No projects detected."
        )

    # ---------------------------------------------------------
    # EXTRACTION QUALITY CHECK
    # ---------------------------------------------------------

    quality = analyze_extraction_quality(
        profile,
        text,
    )

    print_section("EXTRACTION QUALITY")

    print(
        f"Status: {quality['status']}"
    )

    print()
    print("QUALITY CHECKS")

    if quality["checks"]:

        for check in quality["checks"]:
            print(f"  ✓ {check}")

    else:
        print("  No checks available.")

    print()
    print("WARNINGS")

    if quality["warnings"]:

        for warning in quality["warnings"]:
            print(f"  ⚠ {warning}")

    else:
        print("  None")

    # ---------------------------------------------------------
    # Convert profile to dictionary
    # ---------------------------------------------------------

    profile_dict = profile.model_dump()

    # ---------------------------------------------------------
    # STEP 3 — Analyze resume
    # ---------------------------------------------------------

    print()
    print(
        "[3/3] Analyzing resume with Qwen..."
    )

    analysis = analyze_resume(
        profile_dict
    )

    # ---------------------------------------------------------
    # Display analysis
    # ---------------------------------------------------------

    print_section("RESUME ANALYSIS")

    print(
        f"Overall:       "
        f"{analysis.get('overall_score', 'N/A')}/100"
    )

    print(
        f"ATS:           "
        f"{analysis.get('ats_score', 'N/A')}/100"
    )

    print(
        f"Skills:        "
        f"{analysis.get('skills_score', 'N/A')}/100"
    )

    print(
        f"Experience:    "
        f"{analysis.get('experience_score', 'N/A')}/100"
    )

    print(
        f"Projects:      "
        f"{analysis.get('projects_score', 'N/A')}/100"
    )

    print(
        f"Education:     "
        f"{analysis.get('education_score', 'N/A')}/100"
    )

    print(
        f"Clarity:       "
        f"{analysis.get('clarity_score', 'N/A')}/100"
    )

    # ---------------------------------------------------------
    # Strengths
    # ---------------------------------------------------------

    print()
    print("STRENGTHS")

    strengths = analysis.get(
        "strengths",
        [],
    )

    if strengths:

        for item in strengths:
            print(f"  + {item}")

    else:
        print("  None detected.")

    # ---------------------------------------------------------
    # Weaknesses
    # ---------------------------------------------------------

    print()
    print("WEAKNESSES")

    weaknesses = analysis.get(
        "weaknesses",
        [],
    )

    if weaknesses:

        for item in weaknesses:
            print(f"  - {item}")

    else:
        print("  None detected.")

    # ---------------------------------------------------------
    # Missing information
    # ---------------------------------------------------------

    print()
    print("MISSING INFORMATION")

    missing_information = analysis.get(
        "missing_information",
        [],
    )

    if missing_information:

        for item in missing_information:
            print(f"  ? {item}")

    else:
        print("  None detected.")

    # ---------------------------------------------------------
    # ATS recommendations
    # ---------------------------------------------------------

    print()
    print("ATS RECOMMENDATIONS")

    ats_recommendations = analysis.get(
        "ats_recommendations",
        [],
    )

    if ats_recommendations:

        for item in ats_recommendations:
            print(f"  → {item}")

    else:
        print("  None.")

    # ---------------------------------------------------------
    # Resume recommendations
    # ---------------------------------------------------------

    print()
    print("RESUME RECOMMENDATIONS")

    resume_recommendations = analysis.get(
        "resume_recommendations",
        [],
    )

    if resume_recommendations:

        for item in resume_recommendations:
            print(f"  → {item}")

    else:
        print("  None.")

    # ---------------------------------------------------------
    # Save results
    # ---------------------------------------------------------

    output_dir = PROJECT_ROOT / "data"

    output_dir.mkdir(
        exist_ok=True
    )

    profile_file = (
        output_dir /
        "resume_profile.json"
    )

    analysis_file = (
        output_dir /
        "resume_analysis.json"
    )

    quality_file = (
        output_dir /
        "resume_extraction_quality.json"
    )

    profile_file.write_text(
        json.dumps(
            profile_dict,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    analysis_file.write_text(
        json.dumps(
            analysis,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    quality_file.write_text(
        json.dumps(
            quality,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    # ---------------------------------------------------------
    # Complete
    # ---------------------------------------------------------

    print_section("COMPLETE")

    print()
    print("Profile saved:")
    print(profile_file)

    print()
    print("Analysis saved:")
    print(analysis_file)

    print()
    print("Extraction quality saved:")
    print(quality_file)


if __name__ == "__main__":
    main()