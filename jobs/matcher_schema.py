from typing import List
from pydantic import BaseModel, Field


class MatchItem(BaseModel):
    requirement_id: str = ""
    requirement: str = ""
    category: str = ""
    status: str = ""
    evidence: List[str] = Field(default_factory=list)
    explanation: str = ""
    importance: str = ""


class MatchSummary(BaseModel):
    overall_match_score: float = 0
    required_match_score: float = 0
    preferred_match_score: float = 0

    matched_count: int = 0
    partial_count: int = 0
    missing_count: int = 0
    unknown_count: int = 0

    matched_required_count: int = 0
    partial_required_count: int = 0
    missing_required_count: int = 0
    unknown_required_count: int = 0


class JobMatchResult(BaseModel):
    summary: MatchSummary = Field(
        default_factory=MatchSummary
    )

    matched: List[MatchItem] = Field(
        default_factory=list
    )

    partial: List[MatchItem] = Field(
        default_factory=list
    )

    missing: List[MatchItem] = Field(
        default_factory=list
    )

    unknown: List[MatchItem] = Field(
        default_factory=list
    )

    # Personality/attitude items from the posting ("motivated
    # self-starter"). Shown separately; never part of any score or count.
    personal_qualities: List[MatchItem] = Field(
        default_factory=list
    )

    strengths: List[str] = Field(
        default_factory=list
    )

    concerns: List[str] = Field(
        default_factory=list
    )

    recommendations: List[str] = Field(
        default_factory=list
    )