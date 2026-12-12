from datetime import date

from talent_market_scout.analysis import analyse_postings, deduplicate_postings, parse_fx_rates


def _posting(identifier: str, description: str, **fields):
    return {
        "id": identifier,
        "title": "Engineer",
        "employer": "Example Co",
        "location": "Austin, TX",
        "description": description,
        "posted_at": "2026-12-10T12:00:00Z",
        **fields,
    }


def test_deduplicates_and_counts_skill_aliases_once_per_posting():
    postings = [
        _posting("1", "Postgres PostgreSQL and Python", salary_min=100000, salary_max=120000, currency="USD"),
        _posting("1", "Duplicate listing"),
        _posting("2", "PostgreSQL Python", salary_min=1000, salary_max=1000, currency="EUR", salary_period="monthly"),
    ]

    metrics = analyse_postings(
        postings,
        target_currency="USD",
        fx_rates={"USD": 1, "EUR": 1.1},
        today=date(2026, 12, 12),
    )

    assert metrics["posting_count"] == 2
    assert dict((item["name"], item["count"]) for item in metrics["skills"])["PostgreSQL"] == 2
    assert metrics["salary"]["normalized_postings"] == 2
    assert metrics["salary"]["minimum"] == 13200
    assert metrics["recent_postings_30d"] == 2


def test_normalizes_hourly_pay_and_reports_unknown_currency_rates():
    postings = [
        _posting("1", "Python", salary_min=50, salary_max=50, currency="USD", salary_period="hourly"),
        _posting("2", "SQL", salary_min=90000, salary_max=90000, currency="CAD"),
    ]

    metrics = analyse_postings(postings, target_currency="USD", fx_rates={"USD": 1})

    assert metrics["salary"]["median"] == 104000
    assert metrics["normalized_pay_count"] == 1
    assert metrics["pay_disclosed_count"] == 2


def test_analysis_batches_more_than_two_hundred_postings():
    postings = [_posting(str(index), "Python PostgreSQL") for index in range(205)]

    metrics = analyse_postings(postings)

    assert metrics["posting_count"] == 205
    assert {item["name"]: item["count"] for item in metrics["skills"]}["Python"] == 205


def test_invalid_fx_configuration_returns_a_clear_warning():
    rates, warning = parse_fx_rates("not-json")

    assert rates == {"USD": 1.0}
    assert warning is not None
    assert "FX_TO_USD" in warning


def test_deduplication_falls_back_to_title_employer_and_location():
    postings = [
        {"title": "Engineer", "employer": "Co", "location": "Austin"},
        {"title": "Engineer", "employer": "Co", "location": "Austin"},
    ]

    assert len(deduplicate_postings(postings)) == 1
