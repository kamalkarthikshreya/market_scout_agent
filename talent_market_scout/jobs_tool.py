"""Adzuna search exposed as a LangChain tool."""

import os
from datetime import date
from typing import Any

import requests
from langchain_core.tools import tool


_CURRENCY_BY_COUNTRY = {
    "au": "AUD",
    "ca": "CAD",
    "de": "EUR",
    "fr": "EUR",
    "gb": "GBP",
    "ie": "EUR",
    "in": "INR",
    "nl": "EUR",
    "nz": "NZD",
    "sg": "SGD",
    "us": "USD",
}


@tool
def search_adzuna_jobs(
    query: str,
    location: str,
    from_date: str,
    to_date: str,
    page: int = 1,
    results_per_page: int = 50,
    country: str = "",
) -> dict[str, Any]:
    """Search Adzuna for job postings matching a title and location."""
    app_id = os.getenv("ADZUNA_APP_ID")
    app_key = os.getenv("ADZUNA_APP_KEY")
    country = (country or os.getenv("ADZUNA_COUNTRY", "us")).lower()
    if not country.isalpha() or not 2 <= len(country) <= 3:
        return {
            "postings": [],
            "total_count": 0,
            "error": "Adzuna country must be a 2- or 3-letter country code.",
            "retryable": False,
        }
    if not app_id or not app_key:
        return {
            "postings": [],
            "total_count": 0,
            "error": "ADZUNA_APP_ID and ADZUNA_APP_KEY are required for live job search.",
            "retryable": False,
        }

    try:
        start = date.fromisoformat(from_date)
        end = date.fromisoformat(to_date)
        max_days_old = max(1, (end - start).days)
    except ValueError as exc:
        return {"postings": [], "total_count": 0, "error": f"Invalid search date: {exc}", "retryable": False}

    url = f"https://api.adzuna.com/v1/api/jobs/{country}/search/{max(1, page)}"
    try:
        response = requests.get(
            url,
            params={
                "app_id": app_id,
                "app_key": app_key,
                "what": query,
                "where": location,
                "results_per_page": min(max(results_per_page, 1), 50),
                "max_days_old": max_days_old,
                "sort_by": "date",
                "content-type": "application/json",
            },
            timeout=15,
        )
        if response.status_code == 429:
            return {
                "postings": [],
                "total_count": 0,
                "error": "Adzuna rate limit reached (HTTP 429).",
                "retryable": True,
            }
        response.raise_for_status()
        payload = response.json()
    except requests.Timeout:
        return {"postings": [], "total_count": 0, "error": "Adzuna request timed out.", "retryable": True}
    except requests.ConnectionError:
        return {"postings": [], "total_count": 0, "error": "Adzuna connection failed.", "retryable": True}
    except requests.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else "unknown"
        return {
            "postings": [],
            "total_count": 0,
            "error": f"Adzuna returned HTTP {status}.",
            "retryable": bool(exc.response is not None and exc.response.status_code >= 500),
        }
    except (requests.exceptions.JSONDecodeError, ValueError) as exc:
        return {"postings": [], "total_count": 0, "error": f"Adzuna returned invalid JSON: {exc}", "retryable": False}
    except requests.RequestException as exc:
        return {
            "postings": [],
            "total_count": 0,
            "error": f"Adzuna request failed ({type(exc).__name__}).",
            "retryable": True,
        }

    if not isinstance(payload, dict):
        return {"postings": [], "total_count": 0, "error": "Adzuna response must be a JSON object.", "retryable": False}
    results = payload.get("results", [])
    if not isinstance(results, list):
        return {"postings": [], "total_count": 0, "error": "Adzuna response has no valid results list.", "retryable": False}

    default_currency = _CURRENCY_BY_COUNTRY.get(country, "")
    postings = []
    for item in results:
        if not isinstance(item, dict):
            continue
        company = item.get("company")
        job_location = item.get("location")
        postings.append({
            "id": item.get("id"),
            "title": item.get("title", ""),
            "employer": company.get("display_name", "") if isinstance(company, dict) else "",
            "location": job_location.get("display_name", location) if isinstance(job_location, dict) else location,
            "description": item.get("description", ""),
            "url": item.get("redirect_url", ""),
            "posted_at": item.get("created", ""),
            "salary_min": item.get("salary_min"),
            "salary_max": item.get("salary_max"),
            "currency": default_currency,
            "salary_period": "annual",
        })
    return {
        "postings": postings,
        "total_count": payload.get("count", len(postings)),
        "error": None,
        "retryable": False,
    }
