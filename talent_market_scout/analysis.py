"""Posting normalization, deduplication, and market metrics."""

import json
import re
from collections import Counter
from datetime import date, datetime, timezone
from statistics import median
from typing import Any


_SKILL_PATTERNS = {
    "AWS": (r"\baws\b", r"amazon web services"),
    "Azure": (r"\bazure\b", r"microsoft azure"),
    "Docker": (r"\bdocker\b",),
    "Excel": (r"\bexcel\b", r"microsoft excel"),
    "GCP": (r"\bgcp\b", r"google cloud"),
    "Java": (r"\bjava\b",),
    "JavaScript": (r"\bjavascript\b", r"\bjs\b"),
    "Kubernetes": (r"\bkubernetes\b", r"\bk8s\b"),
    "Node.js": (r"\bnode(?:\.js|js)\b", r"\bnode\b"),
    "PostgreSQL": (r"\bpostgres(?:ql)?\b", r"\bpostgresql\b"),
    "Python": (r"\bpython\b",),
    "React": (r"\breact(?:\.js|js)?\b",),
    "Snowflake": (r"\bsnowflake\b",),
    "Spark": (r"\bspark\b", r"\bapache spark\b"),
    "SQL": (r"\bsql\b",),
    "Terraform": (r"\bterraform\b",),
    "TypeScript": (r"\btypescript\b", r"\bts\b"),
}
_PERIODS_PER_YEAR = {"annual": 1, "year": 1, "yearly": 1, "monthly": 12, "month": 12,
                     "weekly": 52, "week": 52, "daily": 260, "day": 260, "hourly": 2080,
                     "hour": 2080}


def deduplicate_postings(postings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unique: list[dict[str, Any]] = []
    seen: set[str] = set()
    for posting in postings:
        identity = str(posting.get("id") or posting.get("url") or "").strip().lower()
        if not identity:
            identity = "|".join(
                str(posting.get(key, "")).strip().lower()
                for key in ("title", "employer", "location")
            )
        if identity and identity not in seen:
            seen.add(identity)
            unique.append(posting)
    return unique


def parse_fx_rates(raw: str | None) -> tuple[dict[str, float], str | None]:
    rates = {"USD": 1.0}
    if not raw or raw.strip() in ("", "{}"):
        return rates, None
    try:
        configured = json.loads(raw)
        if not isinstance(configured, dict):
            raise ValueError("expected a JSON object")
        for currency, rate in configured.items():
            numeric_rate = float(rate)
            if numeric_rate <= 0:
                raise ValueError(f"rate for {currency} must be positive")
            rates[str(currency).upper()] = numeric_rate
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        return rates, f"FX_TO_USD could not be used: {exc}"
    return rates, None


def _annual_amount(amount: Any, period: str) -> float | None:
    try:
        value = float(amount)
    except (TypeError, ValueError):
        return None
    multiplier = _PERIODS_PER_YEAR.get(period.strip().lower())
    return value * multiplier if multiplier is not None else None


def _normalized_salary(posting: dict[str, Any], target_currency: str, rates: dict[str, float]) -> tuple[float, float] | None:
    source_currency = str(posting.get("currency") or "").upper()
    target_currency = target_currency.upper()
    if not source_currency:
        return None
    period = str(posting.get("salary_period") or "annual")
    low = _annual_amount(posting.get("salary_min"), period)
    high = _annual_amount(posting.get("salary_max"), period)
    if low is None and high is None:
        return None
    if low is None:
        low = high
    if high is None:
        high = low
    if source_currency == target_currency:
        conversion = 1.0
    elif source_currency in rates and target_currency in rates:
        conversion = rates[source_currency] / rates[target_currency]
    else:
        return None
    return min(low, high) * conversion, max(low, high) * conversion


def _percentile(values: list[float], percentile: float) -> float:
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * percentile
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction


def _days_old(value: Any, today: date) -> int | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return max(0, (today - parsed.date()).days)
    except ValueError:
        return None


def analyse_postings(
    postings: list[dict[str, Any]],
    target_currency: str = "USD",
    fx_rates: dict[str, float] | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    unique = deduplicate_postings(postings)
    rates = {key.upper(): float(value) for key, value in (fx_rates or {"USD": 1.0}).items()}
    rates.setdefault("USD", 1.0)
    today = today or date.today()

    employers: Counter[str] = Counter()
    recent_count = 0
    salaries: list[tuple[float, float]] = []
    disclosed_count = 0
    skill_counts: Counter[str] = Counter()
    for batch_start in range(0, len(unique), 200):
        batch = unique[batch_start:batch_start + 200]
        employers.update(
            str(posting.get("employer", "")).strip()
            for posting in batch
            if str(posting.get("employer", "")).strip()
        )
        recent_count += sum(
            age is not None and age <= 30
            for age in (_days_old(posting.get("posted_at"), today) for posting in batch)
        )
        disclosed_count += sum(
            posting.get("salary_min") is not None or posting.get("salary_max") is not None
            for posting in batch
        )
        for posting in batch:
            normalized = _normalized_salary(posting, target_currency, rates)
            if normalized is not None:
                salaries.append(normalized)
            text = f"{posting.get('title', '')} {posting.get('description', '')}".lower()
            for skill, patterns in _SKILL_PATTERNS.items():
                if any(re.search(pattern, text) for pattern in patterns):
                    skill_counts[skill] += 1
    salary_midpoints = [(low + high) / 2 for low, high in salaries]

    salary_stats: dict[str, Any] | None = None
    if salary_midpoints:
        salary_stats = {
            "currency": target_currency.upper(),
            "period": "annual",
            "minimum": round(min(low for low, _ in salaries)),
            "maximum": round(max(high for _, high in salaries)),
            "median": round(median(salary_midpoints)),
            "q1": round(_percentile(salary_midpoints, 0.25)),
            "q3": round(_percentile(salary_midpoints, 0.75)),
            "normalized_postings": len(salaries),
        }

    return {
        "posting_count": len(unique),
        "recent_postings_30d": recent_count,
        "top_employers": [{"name": name, "count": count} for name, count in employers.most_common(5)],
        "pay_disclosed_count": disclosed_count,
        "pay_disclosure_share": round(disclosed_count / len(unique), 3) if unique else 0.0,
        "normalized_pay_count": len(salaries),
        "salary": salary_stats,
        "skills": [{"name": name, "count": count} for name, count in skill_counts.most_common()],
    }
