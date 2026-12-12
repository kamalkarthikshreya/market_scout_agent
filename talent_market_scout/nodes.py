"""Graph node implementations and routing decisions."""

import json
import os
import time
from datetime import date, timedelta
from typing import Any

from langchain_core.language_models import BaseChatModel
from openai import APIError
from pydantic import ValidationError
from langgraph.types import interrupt

from talent_market_scout.analysis import analyse_postings, deduplicate_postings, parse_fx_rates
from talent_market_scout.jobs_tool import search_adzuna_jobs
from talent_market_scout.schemas import (
    ClarificationAnswer,
    HiringRequestInput,
    HiringOutlook,
    Insight,
    MarketBrief,
    Recommendations,
    RunNotes,
)
from talent_market_scout.state import HiringRequest, ScoutState, SearchPlan


_GENERIC_ROLES = {
    "analyst", "architect", "consultant", "designer", "developer", "engineer",
    "manager", "scientist", "specialist", "technician",
}
_BROAD_LOCATIONS = {
    "africa", "asia", "australia", "canada", "europe", "india", "north america",
    "united kingdom", "united states", "usa", "texas", "california", "florida",
    "new york", "ontario", "british columbia",
}
_REQUEST_FIELDS = {"role", "location", "seniority", "workplace", "currency", "details"}


def _is_vague_role(role: str) -> bool:
    normalized = " ".join(role.lower().replace("-", " ").split())
    return normalized in _GENERIC_ROLES


def _is_vague_location(location: str) -> bool:
    normalized = " ".join(location.lower().replace(",", " ").split())
    if normalized in _BROAD_LOCATIONS or normalized.startswith("state of "):
        return True
    return False


def _clarifying_questions(request: HiringRequest) -> list[dict[str, str]]:
    questions = []
    if not request.get("role", "").strip():
        questions.append({"field": "role", "question": "What specific job title or job family are you hiring for?"})
    elif _is_vague_role(request["role"]):
        questions.append({
            "field": "role",
            "question": f"What kind of {request['role']} do you need (for example, backend, data, or platform)?",
        })
    if not request.get("location", "").strip():
        questions.append({"field": "location", "question": "Which city or metro area should I use?"})
    elif _is_vague_location(request["location"]):
        questions.append({
            "field": "location",
            "question": f"Which city or metro area in {request['location']} should I use, or should I search the whole region?",
        })
    if len(questions) < 3 and _is_vague_role(request.get("role", "")) and not request.get("seniority"):
        questions.append({
            "field": "seniority",
            "question": "Is there a target seniority level, or should I include all levels?",
        })
    return questions[:3]


def intake_node(state: ScoutState) -> dict[str, Any]:
    request = HiringRequestInput.model_validate(state.get("request", {})).model_dump(exclude_none=True)
    questions = _clarifying_questions(request)
    return {
        "request": request,
        "clarification_questions": questions,
        "clarification_round": 0,
        "clarification_qa": [],
        "assumptions": [],
        "postings": [],
        "retry_count": 0,
        "search_errors": [],
        "run_notes": [],
    }


def route_after_intake(state: ScoutState) -> str:
    return "clarify" if state.get("clarification_questions") else "plan"


def clarification_node(state: ScoutState) -> dict[str, Any]:
    questions = state.get("clarification_questions", [])
    resumed = interrupt({
        "message": "Please answer the questions below to refine the hiring-market search.",
        "questions": questions,
        "round": state.get("clarification_round", 0) + 1,
    })
    answers = resumed.get("answers", resumed) if isinstance(resumed, dict) else {}
    if not isinstance(answers, dict):
        answers = {}
    request: HiringRequest = dict(state.get("request", {}))
    clean_answers = {str(key): str(value).strip() for key, value in answers.items() if value is not None}
    for field in _REQUEST_FIELDS:
        if field in clean_answers and clean_answers[field]:
            request[field] = clean_answers[field]
    qa = list(state.get("clarification_qa", []))
    qa.append({
        "questions": questions,
        "answers": clean_answers,
    })
    next_questions = _clarifying_questions(request)
    round_number = state.get("clarification_round", 0) + 1
    assumptions = list(state.get("assumptions", []))
    if next_questions and round_number >= 2:
        assumptions.append("The role or location remained broad after two clarification rounds; the search uses the supplied wording.")
        next_questions = []
    return {
        "request": request,
        "clarification_qa": qa,
        "clarification_questions": next_questions,
        "clarification_round": round_number,
        "assumptions": assumptions,
    }


def route_after_clarification(state: ScoutState) -> str:
    return "clarify" if state.get("clarification_questions") else "plan"


def _title_variants(role: str) -> list[str]:
    role = role.strip()
    variants = [role]
    normalized = role.lower()
    if "engineer" in normalized and role.lower() != "software engineer":
        variants.append(f"{role} engineer")
    elif "developer" in normalized:
        variants.append(role.replace("developer", "engineer").replace("Developer", "Engineer"))
    elif "data scientist" in normalized:
        variants.append("machine learning scientist")
    return list(dict.fromkeys(variants))


def search_plan_node(state: ScoutState) -> dict[str, Any]:
    request = state["request"]
    role = request.get("role") or "unspecified role"
    location = request.get("location") or "unspecified location"
    today = date.today()
    plan: SearchPlan = {
        "title_variants": _title_variants(role),
        "location": location,
        "country": (request.get("country") or os.getenv("ADZUNA_COUNTRY", "us")).lower(),
        "from_date": (today - timedelta(days=30)).isoformat(),
        "to_date": today.isoformat(),
        "target_count": 40,
    }
    return {"search_plan": plan, "search_error": "", "search_retryable": False}


def _search_arguments(plan: SearchPlan, retry_count: int) -> dict[str, Any]:
    days_back = 30 * (retry_count + 1)
    return {
        "query": " OR ".join(plan["title_variants"]) if retry_count else plan["title_variants"][0],
        "location": plan["location"],
        "from_date": (date.today() - timedelta(days=days_back)).isoformat(),
        "to_date": date.today().isoformat(),
        "page": 1,
        "results_per_page": 50,
        "country": plan.get("country", ""),
    }


def search_node(state: ScoutState, llm: BaseChatModel | None = None) -> dict[str, Any]:
    plan = state["search_plan"]
    fallback_args = _search_arguments(plan, state.get("retry_count", 0))
    errors = list(state.get("search_errors", []))
    arguments = fallback_args
    if llm is not None:
        prompt = (
            "Use the search_adzuna_jobs tool exactly once. Choose tool arguments for this search plan. "
            "For a broadened retry, prefer the supplied title variants and wider date window. "
            f"Plan and preferred arguments: {json.dumps(fallback_args)}. "
            f"Attempt number: {state.get('retry_count', 0) + 1}."
        )
        try:
            response = llm.bind_tools([search_adzuna_jobs], tool_choice="required").invoke(prompt)
            calls = getattr(response, "tool_calls", [])
            if calls and calls[0].get("name") == search_adzuna_jobs.name:
                candidate = calls[0].get("args", {})
                required_text = ("query", "location", "from_date", "to_date")
                if (
                    isinstance(candidate, dict)
                    and all(isinstance(candidate.get(key), str) and candidate[key].strip() for key in required_text)
                ):
                    arguments = dict(candidate)
                    arguments["country"] = plan.get("country", "")
                else:
                    errors.append("The model returned invalid search arguments; used the planned search arguments.")
            else:
                errors.append("The model did not return a usable jobs-tool call; used the planned search arguments.")
        except (APIError, ValueError):
            errors.append("Model tool-call failed; used planned search arguments instead.")

    result = search_adzuna_jobs.invoke(arguments)
    if not isinstance(result, dict):
        return {
            "search_error": "Jobs tool returned an unexpected response type.",
            "search_retryable": False,
            "search_errors": errors + ["Jobs tool returned an unexpected response type."],
        }
    postings = deduplicate_postings(state.get("postings", []) + result.get("postings", []))
    error = str(result.get("error") or "")
    if error:
        errors.append(error)
    return {
        "postings": postings,
        "search_error": error,
        "search_retryable": bool(result.get("retryable", False)),
        "search_errors": errors,
    }


def route_after_search(state: ScoutState) -> str:
    retries = state.get("retry_count", 0)
    if retries >= 2:
        return "analyse"
    if state.get("search_error"):
        return "retry" if state.get("search_retryable") else "analyse"
    target = state.get("search_plan", {}).get("target_count", 40)
    return "retry" if len(state.get("postings", [])) < target else "analyse"


def broaden_search_node(state: ScoutState) -> dict[str, Any]:
    retry_count = state.get("retry_count", 0)
    if state.get("search_retryable"):
        time.sleep(min(2 ** retry_count, 4))
    notes = list(state.get("run_notes", []))
    if not state.get("search_error"):
        notes.append(f"Broadened the search after a sparse result set ({len(state.get('postings', []))} unique postings).")
    return {
        "retry_count": retry_count + 1,
        "search_error": "",
        "search_retryable": False,
        "run_notes": notes,
    }


def analyse_node(state: ScoutState) -> dict[str, Any]:
    target_currency = state["request"].get("currency", "USD").upper()
    rates, rate_warning = parse_fx_rates(os.getenv("FX_TO_USD"))
    metrics = analyse_postings(
        state.get("postings", []),
        target_currency=target_currency,
        fx_rates=rates,
    )
    return {
        "metrics": metrics,
        "run_notes": list(state.get("run_notes", []))
        + ([rate_warning] if rate_warning else []),
    }


def _confidence(posting_count: int) -> str:
    if posting_count >= 30:
        return "High"
    if posting_count >= 10:
        return "Medium"
    return "Low"


def _salary_label(salary: dict[str, Any] | None) -> str:
    if not salary:
        return "Insufficient comparable disclosed pay data"
    currency = salary["currency"]
    return f"{currency} {salary['q1']:,}–{salary['q3']:,} annually (middle 50%)"


def build_market_brief(state: ScoutState) -> MarketBrief:
    metrics = state["metrics"]
    count = metrics["posting_count"]
    base_confidence = _confidence(count)
    top_employers = metrics["top_employers"]
    employer_text = ", ".join(f"{row['name']} ({row['count']})" for row in top_employers[:3]) or "No employer names were available"
    insights = [
        Insight(
            dimension="Demand & volume",
            finding=(
                f"Found {count} unique postings; {metrics['recent_postings_30d']} were posted in the last 30 days. "
                f"Top employers by posting count: {employer_text}."
            ),
            confidence=base_confidence,
            posting_count=count,
        ),
        Insight(
            dimension="Compensation",
            finding=(
                f"{metrics['pay_disclosed_count']} of {count} postings disclosed pay "
                f"({metrics['pay_disclosure_share']:.0%}); {metrics['normalized_pay_count']} could be normalized to "
                f"{state['request'].get('currency', 'USD').upper()} annually. "
                + (
                    f"Median annual midpoint: {metrics['salary']['currency']} {metrics['salary']['median']:,}; "
                    f"middle 50%: {metrics['salary']['currency']} {metrics['salary']['q1']:,}–{metrics['salary']['q3']:,}."
                    if metrics["salary"]
                    else "There is not enough convertible salary data to estimate a range."
                )
            ),
            confidence=_confidence(metrics["normalized_pay_count"]),
            posting_count=metrics["normalized_pay_count"],
        ),
        Insight(
            dimension="Skills",
            finding=(
                "Most requested skills: "
                + (
                    ", ".join(f"{skill['name']} ({skill['count']})" for skill in metrics["skills"][:5])
                    if metrics["skills"]
                    else "no recognized skills were found in the sampled descriptions"
                )
                + "."
            ),
            confidence=base_confidence,
            posting_count=count,
        ),
    ]

    if count >= 30:
        outlook = HiringOutlook(rating="Competitive", reason="A large set of matching openings indicates active employer demand and likely competition for talent.")
    elif count >= 10:
        outlook = HiringOutlook(rating="Favourable", reason="The sample shows a measurable but moderate pool of matching openings.")
    else:
        outlook = HiringOutlook(rating="Hard to fill", reason="The small matching sample suggests a niche or limited market; treat this as a low-confidence signal.")

    summary = (
        f"The search found {count} unique postings for {state['request'].get('role', 'the requested role')} "
        f"in {state['request'].get('location', 'the requested location')}. "
        + (
            f"Pay was disclosed in {metrics['pay_disclosure_share']:.0%} of postings, with the normalized middle-50% "
            f"annual band at {metrics['salary']['currency']} {metrics['salary']['q1']:,}–{metrics['salary']['q3']:,}."
            if metrics["salary"]
            else "Comparable salary data was too sparse to establish a normalized market band."
        )
    )
    qa = [
        ClarificationAnswer(
            question=item["question"],
            answer=round_record["answers"].get(item["field"], "No direct answer recorded"),
        )
        for round_record in state.get("clarification_qa", [])
        for item in round_record["questions"]
    ]
    limitations = list(state.get("run_notes", []))
    if count < state.get("search_plan", {}).get("target_count", 40):
        limitations.append(
            f"Only {count} unique postings were available after {state.get('retry_count', 0)} broadened retry/retries; "
            "the sample may not represent the full market."
        )
    if metrics["pay_disclosed_count"] > metrics["normalized_pay_count"]:
        limitations.append(
            "Some disclosed salaries could not be normalized because currency conversion rates were unavailable or the pay period was unrecognized."
        )
    if state.get("search_errors"):
        limitations.extend(f"Search warning: {message}" for message in dict.fromkeys(state["search_errors"]))

    return MarketBrief(
        summary=summary,
        insights=insights,
        recommendations=Recommendations(
            suggested_job_title=state["search_plan"]["title_variants"][0],
            salary_band=_salary_label(metrics["salary"]),
            top_skills_to_lead_with=[skill["name"] for skill in metrics["skills"][:5]],
        ),
        hiring_outlook=outlook,
        run_notes=RunNotes(
            clarifying_qa=qa,
            postings_analysed=count,
            assumptions=state.get("assumptions", []),
            limitations=list(dict.fromkeys(limitations)),
        ),
    )


def report_node(state: ScoutState, llm: BaseChatModel | None = None) -> dict[str, Any]:
    brief = build_market_brief(state)
    if llm is not None:
        prompt = (
            "Return a MarketBrief with structured output. Preserve every numeric metric, confidence tag, "
            "recommendation and run note exactly; only improve concise wording. The summary must be 2–3 sentences. "
            f"Validated draft: {brief.model_dump_json()}"
        )
        try:
            structured = llm.with_structured_output(MarketBrief).invoke(prompt)
            brief = MarketBrief.model_validate(structured)
        except (APIError, ValidationError, ValueError):
            notes = brief.run_notes.model_copy(update={
                "limitations": brief.run_notes.limitations + ["Structured model formatting failed; used the validated local brief."]
            })
            brief = brief.model_copy(update={"run_notes": notes})
    return {"brief": brief.model_dump(mode="json")}
