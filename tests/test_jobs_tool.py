from unittest.mock import Mock

from talent_market_scout.jobs_tool import search_adzuna_jobs


def test_rate_limit_is_returned_as_retryable(monkeypatch):
    monkeypatch.setenv("ADZUNA_APP_ID", "test-id")
    monkeypatch.setenv("ADZUNA_APP_KEY", "test-key")
    response = Mock(status_code=429)
    monkeypatch.setattr("talent_market_scout.jobs_tool.requests.get", Mock(return_value=response))

    result = search_adzuna_jobs.invoke({
        "query": "Engineer",
        "location": "Austin, TX",
        "from_date": "2026-11-12",
        "to_date": "2026-12-12",
    })

    assert result["retryable"] is True
    assert "429" in result["error"]


def test_non_object_api_json_is_reported_without_crashing(monkeypatch):
    monkeypatch.setenv("ADZUNA_APP_ID", "test-id")
    monkeypatch.setenv("ADZUNA_APP_KEY", "test-key")
    response = Mock(status_code=200)
    response.json.return_value = ["not", "an", "object"]
    response.raise_for_status.return_value = None
    monkeypatch.setattr("talent_market_scout.jobs_tool.requests.get", Mock(return_value=response))

    result = search_adzuna_jobs.invoke({
        "query": "Engineer",
        "location": "Austin, TX",
        "from_date": "2026-11-12",
        "to_date": "2026-12-12",
    })

    assert result["postings"] == []
    assert "JSON object" in result["error"]
    assert result["retryable"] is False


def test_explicit_country_selects_api_country(monkeypatch):
    monkeypatch.setenv("ADZUNA_APP_ID", "test-id")
    monkeypatch.setenv("ADZUNA_APP_KEY", "test-key")
    response = Mock(status_code=200)
    response.json.return_value = {"results": [], "count": 0}
    response.raise_for_status.return_value = None
    request = Mock(return_value=response)
    monkeypatch.setattr("talent_market_scout.jobs_tool.requests.get", request)

    search_adzuna_jobs.invoke({
        "query": "Data Analyst",
        "location": "Bangalore",
        "from_date": "2026-11-12",
        "to_date": "2026-12-12",
        "country": "in",
    })

    assert "/jobs/in/search/" in request.call_args.args[0]
