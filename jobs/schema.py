from typing import List
from pydantic import BaseModel, Field


class JobRequirement(BaseModel):
    requirement: str = ""
    category: str = ""
    importance: str = ""
    explicitly_required: bool = False


class JobProfile(BaseModel):
    job_title: str = ""
    company: str = ""
    location: str = ""
    employment_type: str = ""

    summary: str = ""

    required_skills: List[str] = Field(
        default_factory=list
    )

    preferred_skills: List[str] = Field(
        default_factory=list
    )

    required_experience: List[str] = Field(
        default_factory=list
    )

    education_requirements: List[str] = Field(
        default_factory=list
    )

    certifications: List[str] = Field(
        default_factory=list
    )

    responsibilities: List[str] = Field(
        default_factory=list
    )

    benefits: List[str] = Field(
        default_factory=list
    )

    requirements: List[JobRequirement] = Field(
        default_factory=list
    )

    keywords: List[str] = Field(
        default_factory=list
    )