import copy
from typing import Any, Dict

from candidate.schema import CandidateProfileUpdate


def _clean(value: Any) -> str:
    if value is None:
        return ""

    return str(value).strip()


def apply_candidate_updates(
    resume_profile: dict,
    updates: CandidateProfileUpdate,
) -> dict:
    """
    Create an updated candidate profile without modifying
    the original extracted resume profile.

    Candidate-provided information is treated as additional
    evidence and is clearly separated from the original
    extracted information.
    """

    if not isinstance(resume_profile, dict):
        raise ValueError(
            "Resume profile must be a dictionary."
        )

    updated_profile = copy.deepcopy(
        resume_profile
    )

    # ---------------------------------------------------------
    # Ensure expected profile sections exist
    # ---------------------------------------------------------

    updated_profile.setdefault(
        "skills",
        []
    )

    updated_profile.setdefault(
        "experience",
        []
    )

    updated_profile.setdefault(
        "projects",
        []
    )

    updated_profile.setdefault(
        "certifications",
        []
    )

    updated_profile.setdefault(
        "education",
        []
    )

    updated_profile.setdefault(
        "extracted_keywords",
        []
    )

    # ---------------------------------------------------------
    # Apply simple field corrections
    # ---------------------------------------------------------

    for correction in updates.corrections:

        field = _clean(
            correction.field
        )

        value = _clean(
            correction.value
        )

        if not field or not value:
            continue

        # Support nested fields such as:
        # contact.email
        # contact.phone
        # contact.location

        if "." in field:

            parts = field.split(".")

            if len(parts) == 2:

                section, key = parts

                if (
                    section in updated_profile
                    and isinstance(
                        updated_profile[section],
                        dict,
                    )
                ):

                    updated_profile[
                        section
                    ][key] = value

        elif field in updated_profile:

            existing = updated_profile[
                field
            ]

            if isinstance(
                existing,
                str,
            ):

                updated_profile[
                    field
                ] = value

    # ---------------------------------------------------------
    # Apply additional simple information
    # ---------------------------------------------------------

    for addition in updates.additions:

        field = _clean(
            addition.field
        )

        value = _clean(
            addition.value
        )

        if not field or not value:
            continue

        if field in {
            "summary",
        }:

            if not updated_profile.get(
                field
            ):

                updated_profile[
                    field
                ] = value

            else:

                updated_profile[
                    field
                ] = (
                    updated_profile[field]
                    + "\n"
                    + value
                )

    # ---------------------------------------------------------
    # Add candidate-provided skills
    # ---------------------------------------------------------

    for skill in updates.additional_skills:

        skill = _clean(skill)

        if (
            skill
            and skill not in updated_profile[
                "skills"
            ]
        ):

            updated_profile[
                "skills"
            ].append(skill)

    # ---------------------------------------------------------
    # Add candidate-provided certifications
    # ---------------------------------------------------------

    for certification in (
        updates.additional_certifications
    ):

        certification = _clean(
            certification
        )

        if not certification:
            continue

        updated_profile[
            "certifications"
        ].append(
            {
                "name": certification,
                "issuer": "",
                "date": "",
            }
        )

    # ---------------------------------------------------------
    # Add candidate-provided education
    # ---------------------------------------------------------

    for education in (
        updates.additional_education
    ):

        education = _clean(
            education
        )

        if not education:
            continue

        updated_profile[
            "education"
        ].append(
            {
                "institution": "",
                "program": education,
                "location": "",
                "dates": "",
                "details": [],
            }
        )

    # ---------------------------------------------------------
    # Add candidate-provided experience
    # ---------------------------------------------------------

    for experience in updates.experience:

        experience_data = {
            "company": _clean(
                experience.company
            ),
            "role": _clean(
                experience.title
            ),
            "location": _clean(
                experience.location
            ),
            "dates": _clean(
                experience.dates
            ),
            "responsibilities": [
                _clean(item)
                for item in experience.responsibilities
                if _clean(item)
            ],
            "achievements": [
                _clean(item)
                for item in experience.achievements
                if _clean(item)
            ],
        }

        # Store tools as responsibilities/evidence
        # rather than silently changing the original
        # extractor schema.

        if experience.tools:

            tool_text = (
                "Tools/software: "
                + ", ".join(
                    _clean(tool)
                    for tool in experience.tools
                    if _clean(tool)
                )
            )

            if tool_text != "Tools/software: ":

                experience_data[
                    "responsibilities"
                ].append(
                    tool_text
                )

        if any(
            value
            for value in experience_data.values()
            if value
        ):

            updated_profile[
                "experience"
            ].append(
                experience_data
            )

    # ---------------------------------------------------------
    # Add candidate-provided projects
    # ---------------------------------------------------------

    for project in updates.projects:

        project_data = {
            "name": _clean(
                project.name
            ),
            "description": _clean(
                project.description
            ),
            "skills": [
                _clean(skill)
                for skill in project.skills
                if _clean(skill)
            ],
            "tools": [
                _clean(tool)
                for tool in project.tools
                if _clean(tool)
            ],
            "link": _clean(
                project.link
            ),
        }

        if any(
            value
            for value in project_data.values()
            if value
        ):

            updated_profile[
                "projects"
            ].append(
                project_data
            )

    # ---------------------------------------------------------
    # Track candidate-provided evidence
    # ---------------------------------------------------------

    candidate_evidence = (
        updated_profile.setdefault(
            "candidate_provided_evidence",
            [],
        )
    )

    for correction in updates.corrections:

        if (
            correction.field.strip()
            and correction.value.strip()
        ):

            candidate_evidence.append(
                {
                    "type": "correction",
                    "field": correction.field.strip(),
                    "value": correction.value.strip(),
                    "source": "candidate",
                }
            )

    for addition in updates.additions:

        if (
            addition.field.strip()
            and addition.value.strip()
        ):

            candidate_evidence.append(
                {
                    "type": "addition",
                    "field": addition.field.strip(),
                    "value": addition.value.strip(),
                    "source": "candidate",
                }
            )

    for note in updates.notes:

        note = _clean(note)

        if note:

            candidate_evidence.append(
                {
                    "type": "candidate_note",
                    "value": note,
                    "source": "candidate",
                }
            )

    return updated_profile