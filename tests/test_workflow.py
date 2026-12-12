from langgraph.types import Command

from talent_market_scout import nodes
from talent_market_scout.graph import build_graph


def _config(thread_id: str):
    return {"configurable": {"thread_id": thread_id}}


def test_clear_request_skips_human_interrupt_and_finishes():
    graph = build_graph()

    result = graph.invoke(
        {"request": {"role": "Senior Data Engineer", "location": "Austin, TX"}},
        config=_config("clear-request"),
    )

    assert "__interrupt__" not in result
    assert result["brief"]["run_notes"]["postings_analysed"] == 0
    assert any("ADZUNA_APP_ID" in warning for warning in result["brief"]["run_notes"]["limitations"])


def test_ambiguous_request_resumes_with_answers_on_same_thread():
    graph = build_graph()
    config = _config("ambiguous-request")
    paused = graph.invoke({"request": {"role": "Engineer", "location": "Texas"}}, config=config)

    assert paused["__interrupt__"][0].value["questions"]
    finished = graph.invoke(
        Command(resume={"answers": {
            "role": "Backend Engineer",
            "location": "Austin, TX",
            "seniority": "Senior",
        }}),
        config=config,
    )

    assert "__interrupt__" not in finished
    assert len(finished["brief"]["run_notes"]["clarifying_qa"]) == 3
    assert finished["brief"]["run_notes"]["clarifying_qa"][0]["answer"] == "Backend Engineer"


def test_still_vague_answer_gets_one_more_clarification_round():
    graph = build_graph()
    config = _config("vague-follow-up")
    paused = graph.invoke({"request": {"role": "Engineer", "location": "Texas"}}, config=config)
    paused_again = graph.invoke(
        Command(resume={"answers": {"role": "Engineer", "location": "Texas", "seniority": "Any"}}),
        config=config,
    )

    assert paused["__interrupt__"]
    assert paused_again["__interrupt__"][0].value["round"] == 2
    finished = graph.invoke(
        Command(resume={"answers": {"role": "Platform Engineer", "location": "Dallas, TX"}}),
        config=config,
    )
    assert "__interrupt__" not in finished


def test_assessment_clear_and_ambiguous_request_scenarios(monkeypatch):
    seen = []

    def fake_search(arguments):
        seen.append(arguments)
        return {
            "postings": [{
                "id": f"{arguments['country']}-sample",
                "title": arguments["query"],
                "employer": "Example",
                "location": arguments["location"],
                "description": "SQL Python",
            }],
            "total_count": 1,
            "error": None,
            "retryable": False,
        }

    class FakeTool:
        def invoke(self, arguments):
            return fake_search(arguments)

    monkeypatch.setattr(nodes, "search_adzuna_jobs", FakeTool())
    graph = build_graph()
    clear = graph.invoke(
        {"request": {
            "role": "Data Analyst",
            "location": "Bangalore",
            "country": "in",
            "currency": "INR",
        }},
        config=_config("assessment-clear"),
    )
    ambiguous_config = _config("assessment-ambiguous")
    paused = graph.invoke(
        {"request": {
            "role": "Engineer",
            "location": "Texas",
            "country": "us",
            "currency": "USD",
        }},
        config=ambiguous_config,
    )
    resumed = graph.invoke(
        Command(resume={"answers": {
            "role": "Software Engineer",
            "location": "Austin, TX",
            "seniority": "Senior",
        }}),
        config=ambiguous_config,
    )

    assert "__interrupt__" not in clear
    assert clear["search_plan"]["country"] == "in"
    assert len(paused["__interrupt__"][0].value["questions"]) == 3
    assert "__interrupt__" not in resumed
    assert resumed["brief"]["run_notes"]["clarifying_qa"][0]["answer"] == "Software Engineer"
    assert {call["country"] for call in seen} == {"in", "us"}


def test_sparse_search_retries_at_most_twice(monkeypatch):
    calls = []

    def fake_search(arguments):
        calls.append(arguments)
        return {
            "postings": [{
                "id": "only-one",
                "title": "Engineer",
                "employer": "Example",
                "location": "Austin",
                "description": "Python",
            }],
            "total_count": 1,
            "error": None,
            "retryable": False,
        }

    class FakeTool:
        def invoke(self, arguments):
            return fake_search(arguments)

    monkeypatch.setattr(nodes, "search_adzuna_jobs", FakeTool())
    graph = build_graph()
    result = graph.invoke(
        {"request": {"role": "Backend Engineer", "location": "Austin, TX"}},
        config=_config("retry-cap"),
    )

    assert len(calls) == 3
    assert result["retry_count"] == 2
    assert result["brief"]["run_notes"]["postings_analysed"] == 1
    assert any("broadened retry" in note for note in result["brief"]["run_notes"]["limitations"])
