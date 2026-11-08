from typing import List, Optional

from pydantic import BaseModel, Field


class CandidateUpdate(BaseModel):
    """
    Information explicitly provided or corrected by the candidate.

    This is separate from information extracted from the original
    resume so the system can preserve the original evidence.
    """

    field: str = ""

    value: str = ""

    source: str = "candidate"

    reason: str = ""

    verified_by_candidate: bool = True


class CandidateExperienceUpdate(BaseModel):
    """
    Additional experience supplied by the candidate.
    """

    title: str = ""

    company: str = ""

    location: str = ""

    dates: str = ""

    responsibilities: List[str] = Field(
        default_factory=list
    )

    achievements: List[str] = Field(
        default_factory=list
    )

    tools: List[str] = Field(
        default_factory=list
    )

    verified_by_candidate: bool = True


class CandidateProjectUpdate(BaseModel):
    """
    Additional project information supplied by the candidate.
    """

    name: str = ""

    description: str = ""

    skills: List[str] = Field(
        default_factory=list
    )

    tools: List[str] = Field(
        default_factory=list
    )

    link: str = ""

    verified_by_candidate: bool = True


class CandidateProfileUpdate(BaseModel):
    """
    All information the candidate adds or corrects after the
    initial resume analysis.
    """

    corrections: List[CandidateUpdate] = Field(
        default_factory=list
    )

    additions: List[CandidateUpdate] = Field(
        default_factory=list
    )

    experience: List[CandidateExperienceUpdate] = Field(
        default_factory=list
    )

    projects: List[CandidateProjectUpdate] = Field(
        default_factory=list
    )

    additional_skills: List[str] = Field(
        default_factory=list
    )

    additional_certifications: List[str] = Field(
        default_factory=list
    )

    additional_education: List[str] = Field(
        default_factory=list
    )

    notes: List[str] = Field(
        default_factory=list
    )