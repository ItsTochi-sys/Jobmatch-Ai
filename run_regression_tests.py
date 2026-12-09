from pathlib import Path
import subprocess
import sys


TESTS = [
    "tests.test_rematch_after_update",
    "tests.test_evidence_attribution",
    "tests.test_matcher",
    "tests.test_requirement_update",
    "tests.test_candidate_workflow",
    "tests.test_requirement_cleanup",
    "tests.test_organization_anchor",
    "tests.test_time_management",
    "tests.test_time_management_candidate",
    "tests.test_pdf_name_title_split",
    "tests.test_resume_sections",
    "tests.test_creative_matching",
    "tests.test_feedback",
    "tests.test_candidate_evidence_polarity",
    "tests.test_generation_validator_wording",
    "tests.test_cover_letter_validator",
    "tests.test_resume_claim_validation_safe",
    "tests.test_resume_generation_fixes",
    "tests.test_review_bug_fixes",
    "tests.test_cover_letter_strictness",
    "tests.test_download_filenames",
    "tests.test_additional_sections",
    "tests.test_related_evidence",
    "tests.test_personal_qualities",
    "tests.test_one_page_resume",
    "tests.test_answer_lines",
    "tests.test_intact_resume",
    "tests.test_posting_sections",
    "tests.test_spaced_headings_and_list_items",
    "tests.test_upload_guard",
]

# Tests that check results against the owner's own parsed resume. Those
# files hold personal details, so they are git-ignored and do not exist in
# a fresh clone or on GitHub; there these tests are skipped, not failed.
PRIVATE_DATA = {
    "tests.test_rematch_after_update": ["data/resume_profile.json"],
    "tests.test_evidence_attribution": ["data/resume_profile.json"],
    "tests.test_matcher": ["data/resume_profile.json"],
    "tests.test_candidate_workflow": ["data/resume_profile.json"],
    "tests.test_cover_letter_validator": [
        "data/resume_profile.json",
        "data/rematch_result.json",
    ],
    "tests.test_review_bug_fixes": [
        "data/resume_profile.json",
        "data/rematch_result.json",
    ],
    "tests.test_related_evidence": ["data/resume_profile.json"],
}

PROJECT_DIR = Path(__file__).resolve().parent


def missing_private_files(test_module):
    return [
        name
        for name in PRIVATE_DATA.get(test_module, [])
        if not (PROJECT_DIR / name).exists()
    ]


def main():
    print("=" * 72)
    print("JOBMATCH-AI — FULL REGRESSION TEST SUITE")
    print("=" * 72)

    skipped = []

    for number, test_module in enumerate(TESTS, start=1):
        print()
        print("-" * 72)
        print(f"TEST {number}/{len(TESTS)}: {test_module}")
        print("-" * 72, flush=True)

        missing = missing_private_files(test_module)
        if missing:
            print(f"SKIPPED: needs private file(s) {', '.join(missing)}")
            skipped.append(test_module)
            continue

        result = subprocess.run(
            [sys.executable, "-m", test_module],
            check=False,
        )

        if result.returncode != 0:
            print()
            print(f"FAILED: {test_module}")
            print(f"Exit code: {result.returncode}")
            print("Remaining tests were not run.")
            return result.returncode

    print()
    print("=" * 72)
    if skipped:
        ran = len(TESTS) - len(skipped)
        print(
            f"ALL {ran} RUN REGRESSION TESTS PASSED "
            f"({len(skipped)} skipped: private resume data not present)"
        )
    else:
        print(f"ALL {len(TESTS)} REGRESSION TESTS PASSED")
    print("=" * 72)
    print("Note: tests may print results without saving them.")
    print("This runner does not itself write project JSON files.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
