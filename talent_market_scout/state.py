"""Typed state shared by the graph nodes."""

from typing import Any, TypedDict


class HiringRequest(TypedDict, total=False):
    role: str
    location: str
    country: str
    seniority: str
    workplace: str
    currency: str
    details: str


class SearchPlan(TypedDict):
    title_variants: list[str]
    location: str
    country: str
    from_date: str
    to_date: str
    target_count: int


class ClarificationQA(TypedDict):
    questions: list[dict[str, str]]
    answers: dict[str, str]


class ScoutState(TypedDict, total=False):
    request: HiringRequest
    clarification_questions: list[dict[str, str]]
    clarification_round: int
    clarification_qa: list[ClarificationQA]
    assumptions: list[str]
    search_plan: SearchPlan
    postings: list[dict[str, Any]]
    retry_count: int
    search_error: str
    search_retryable: bool
    search_errors: list[str]
    metrics: dict[str, Any]
    brief: dict[str, Any]
    run_notes: list[str]
