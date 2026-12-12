import pytest


@pytest.fixture(autouse=True)
def disable_live_adzuna_credentials(monkeypatch):
    monkeypatch.setenv("ADZUNA_APP_ID", "")
    monkeypatch.setenv("ADZUNA_APP_KEY", "")
    monkeypatch.setattr("talent_market_scout.cli.load_dotenv", lambda: None)
