"""Validated input and report schemas."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class HiringRequestInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    role: str | None = Field(default=None, description="Role or job family to hire")
    location: str | None = Field(default=None, description="City, region, or remote market")
    country: str | None = Field(default=None, description="Adzuna country code, for example us or in")
    seniority: str | None = None
    workplace: str | None = None
    currency: str = "USD"
    details: str | None = None


class Insight(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dimension: Literal["Demand & volume", "Compensation", "Skills"]
    finding: str
    confidence: Literal["High", "Medium", "Low"]
    posting_count: int = Field(ge=0)


class Recommendations(BaseModel):
    model_config = ConfigDict(extra="forbid")

    suggested_job_title: str
    salary_band: str
    top_skills_to_lead_with: list[str]


class HiringOutlook(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rating: Literal["Favourable", "Competitive", "Hard to fill"]
    reason: str


class ClarificationAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str
    answer: str


class RunNotes(BaseModel):
    model_config = ConfigDict(extra="forbid")

    clarifying_qa: list[ClarificationAnswer] = Field(default_factory=list)
    postings_analysed: int = Field(ge=0)
    assumptions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class MarketBrief(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str
    insights: list[Insight]
    recommendations: Recommendations
    hiring_outlook: HiringOutlook
    run_notes: RunNotes

    @field_validator("summary")
    @classmethod
    def summary_has_two_or_three_sentences(cls, value: str) -> str:
        sentences = [part for part in value.replace("!", ".").replace("?", ".").split(".") if part.strip()]
        if not 2 <= len(sentences) <= 3:
            raise ValueError("summary must contain 2 or 3 sentences")
        return value
