from typing import List, Optional
from pydantic import BaseModel, Field


class ContactInfo(BaseModel):
    name: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    linkedin: str = ""
    portfolio: str = ""


class Experience(BaseModel):
    company: str = ""
    role: str = ""
    location: str = ""
    dates: str = ""
    responsibilities: List[str] = Field(default_factory=list)
    achievements: List[str] = Field(default_factory=list)


class Education(BaseModel):
    institution: str = ""
    program: str = ""
    location: str = ""
    dates: str = ""
    details: List[str] = Field(default_factory=list)


class Project(BaseModel):
    name: str = ""
    description: str = ""
    skills: List[str] = Field(default_factory=list)
    tools: List[str] = Field(default_factory=list)
    link: str = ""


class Certification(BaseModel):
    name: str = ""
    issuer: str = ""
    date: str = ""


class AdditionalSection(BaseModel):
    """A resume section the extractor does not structure, kept word for
    word (e.g. "Franchise & Community Engagement", "Awards")."""
    heading: str = ""
    lines: List[str] = Field(default_factory=list)


class ResumeProfile(BaseModel):
    contact: ContactInfo = Field(default_factory=ContactInfo)
    summary: str = ""

    skills: List[str] = Field(default_factory=list)

    experience: List[Experience] = Field(default_factory=list)
    education: List[Education] = Field(default_factory=list)
    projects: List[Project] = Field(default_factory=list)
    certifications: List[Certification] = Field(default_factory=list)

    languages: List[str] = Field(default_factory=list)
    portfolio_links: List[str] = Field(default_factory=list)

    extracted_keywords: List[str] = Field(default_factory=list)

    additional_sections: List[AdditionalSection] = Field(default_factory=list)
