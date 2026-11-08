import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from resume.parser import extract_resume_text
from resume.section_parser import parse_resume_sections


def main():

    print()
    print("=" * 60)
    print("JOBMATCH AI — RESUME SECTION TEST")
    print("=" * 60)

    if len(sys.argv) < 2:

        print()
        print("No resume path supplied.")
        print()
        print(
            'Usage: python .\\tests\\test_sections.py '
            '"C:\\path\\to\\resume.pdf"'
        )
        print()

        return

    resume_path = Path(
        sys.argv[1]
    ).expanduser().resolve()

    print()
    print("Resume path:")
    print(resume_path)

    if not resume_path.exists():
        raise FileNotFoundError(
            f"Resume file does not exist:\n{resume_path}"
        )

    print()
    print("[1/2] Extracting resume text...")

    text = extract_resume_text(
        str(resume_path)
    )

    print(
        f"Extracted characters: {len(text):,}"
    )

    print()
    print("[2/2] Detecting resume sections...")

    sections = parse_resume_sections(
        text
    )

    print()
    print("=" * 60)
    print("DETECTED SECTIONS")
    print("=" * 60)

    for section_name, content in sections.items():

        print()
        print(
            f"[{section_name.upper()}]"
        )

        print("-" * 60)

        print(content)

    print()
    print("=" * 60)
    print("SECTION SUMMARY")
    print("=" * 60)

    for section_name, content in sections.items():

        line_count = len(
            content.splitlines()
        )

        character_count = len(
            content
        )

        print(
            f"{section_name:<15} "
            f"{line_count:>3} lines   "
            f"{character_count:>5} chars"
        )

    print()
    print("COMPLETE")


if __name__ == "__main__":
    main()