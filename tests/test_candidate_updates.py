import json
from pathlib import Path

from candidate.schema import (
    CandidateExperienceUpdate,
    CandidateProfileUpdate,
)
from candidate.updater import apply_candidate_updates


PROFILE_PATH = Path(
    "data/resume_profile.json"
)

OUTPUT_PATH = Path(
    "data/updated_resume_profile.json"
)


def main():

    print("=" * 60)
    print(
        "JOBMATCH AI — CANDIDATE UPDATE TEST"
    )
    print("=" * 60)

    if not PROFILE_PATH.exists():

        raise FileNotFoundError(
            f"Resume profile not found: {PROFILE_PATH}"
        )

    with PROFILE_PATH.open(
        "r",
        encoding="utf-8",
    ) as file:

        resume_profile = json.load(
            file
        )

    print()
    print(
        "Original experience count:",
        len(
            resume_profile.get(
                "experience",
                [],
            )
        ),
    )

    print(
        "Original skills count:",
        len(
            resume_profile.get(
                "skills",
                [],
            )
        ),
    )

    # ---------------------------------------------------------
    # Simulated candidate updates
    #
    # These represent information the USER explicitly provides.
    # They are NOT information invented by Qwen.
    # ---------------------------------------------------------

    updates = CandidateProfileUpdate(

        additional_skills=[
            "QuickBooks Online",
            "Payroll Processing",
        ],

        experience=[
            CandidateExperienceUpdate(
                title="Bookkeeping Assistant",
                company="Example Company",
                location="Burnaby, BC",
                dates="2021 – 2024",
                responsibilities=[
                    "Maintained accounts payable and accounts receivable records.",
                    "Processed payroll information.",
                    "Used QuickBooks Online for bookkeeping tasks.",
                ],
                achievements=[
                    "Maintained accurate financial records.",
                ],
                tools=[
                    "QuickBooks Online",
                ],
            )
        ],

        notes=[
            "Candidate explicitly confirmed this experience."
        ],
    )

    updated_profile = apply_candidate_updates(
        resume_profile,
        updates,
    )

    print()
    print(
        "Updated experience count:",
        len(
            updated_profile.get(
                "experience",
                [],
            )
        ),
    )

    print(
        "Updated skills count:",
        len(
            updated_profile.get(
                "skills",
                [],
            )
        ),
    )

    print()
    print("=" * 60)
    print(
        "CANDIDATE-PROVIDED EXPERIENCE"
    )
    print("=" * 60)

    for experience in (
        updated_profile.get(
            "experience",
            []
        )
    ):

        print()
        print(
            f"Role: {experience.get('role', '')}"
        )

        print(
            f"Company: {experience.get('company', '')}"
        )

        print(
            f"Dates: {experience.get('dates', '')}"
        )

    print()
    print("=" * 60)
    print(
        "CANDIDATE-PROVIDED EVIDENCE"
    )
    print("=" * 60)

    for evidence in (
        updated_profile.get(
            "candidate_provided_evidence",
            [],
        )
    ):

        print(
            json.dumps(
                evidence,
                indent=2,
                ensure_ascii=False,
            )
        )

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with OUTPUT_PATH.open(
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            updated_profile,
            file,
            indent=2,
            ensure_ascii=False,
        )

    print()
    print("=" * 60)
    print(
        "Saved updated profile to:"
    )
    print(
        OUTPUT_PATH.resolve()
    )
    print("=" * 60)


if __name__ == "__main__":

    main()