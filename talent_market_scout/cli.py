"""Interactive CLI for live assessment runs and illustrative sample generation."""

import argparse
import os
from datetime import date
from pathlib import Path
from typing import Any
from uuid import uuid4

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langgraph.types import Command

from talent_market_scout.analysis import analyse_postings
from talent_market_scout.graph import build_graph
from talent_market_scout.nodes import build_market_brief
from talent_market_scout.render import render_json, render_markdown


def _sample_postings() -> list[dict[str, Any]]:
    today = date.today().isoformat()
    examples = [
        ("Backend Engineer", "Northstar Labs", "Python PostgreSQL AWS Docker", 145000, 185000),
        ("Software Engineer", "Pinecone Systems", "Python Postgres Kubernetes SQL", 135000, 175000),
        ("Senior Backend Engineer", "Cedar Analytics", "Python AWS Terraform PostgreSQL", 160000, 205000),
        ("Platform Engineer", "Northstar Labs", "Kubernetes Docker AWS Terraform", 150000, 190000),
        ("Backend Developer", "River Data", "Python SQL PostgreSQL", 125000, 165000),
        ("Data Engineer", "Cedar Analytics", "Python Spark SQL Snowflake", 140000, 180000),
        ("Backend Engineer", "Juniper Cloud", "Python Java AWS Docker", 138000, 178000),
        ("Software Engineer", "River Data", "JavaScript TypeScript Node.js React", 130000, 170000),
        ("Infrastructure Engineer", "Juniper Cloud", "Terraform Kubernetes Azure", 148000, 188000),
        ("Senior Software Engineer", "Pinecone Systems", "Python Java PostgreSQL", 155000, 200000),
        ("Data Platform Engineer", "Northstar Labs", "Python Spark AWS Snowflake", 142000, 182000),
        ("Backend Engineer", "Cedar Analytics", "Python PostgreSQL Docker", 132000, 172000),
    ]
    return [
        {
            "id": f"sample-{index}",
            "title": title,
            "employer": employer,
            "location": "Austin, TX",
            "description": skills,
            "url": f"https://example.invalid/jobs/sample-{index}",
            "posted_at": today,
            "salary_min": low,
            "salary_max": high,
            "currency": "USD",
            "salary_period": "annual",
        }
        for index, (title, employer, skills, low, high) in enumerate(examples, start=1)
    ]


def _sample_brief(request: dict[str, str], qa: list[dict[str, str]]) -> dict[str, Any]:
    postings = _sample_postings()
    metrics = analyse_postings(postings, target_currency="USD", fx_rates={"USD": 1.0})
    state = {
        "request": request,
        "search_plan": {
            "title_variants": [request["role"]],
            "location": request["location"],
            "from_date": "",
            "to_date": "",
            "target_count": 10,
        },
        "postings": postings,
        "retry_count": 0,
        "metrics": metrics,
        "assumptions": ["Illustrative synthetic data; this is not a live market report."],
        "run_notes": [],
        "search_errors": [],
        "clarification_qa": qa,
    }
    brief = build_market_brief(state).model_dump(mode="json")
    brief["run_notes"]["limitations"].insert(0, "Illustrative synthetic data; not sourced from a live jobs API.")
    return brief


def _write_sample(
    output_dir: Path,
    brief: dict[str, Any],
    provenance: str,
) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "market_brief.json"
    markdown_path = output_dir / "market_brief.md"
    questions_path = output_dir / "questions.md"
    json_path.write_text(render_json(brief) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(brief), encoding="utf-8")
    qa = brief["run_notes"]["clarifying_qa"]
    question_lines = ["# Clarifying questions and answers", ""]
    if qa:
        question_lines.extend(
            f"- **Q:** {item['question']}\n  **A:** {item['answer']}"
            for item in qa
        )
    else:
        question_lines.append("No clarification questions; the request was clear.")
    questions_path.write_text("\n".join(question_lines) + "\n", encoding="utf-8")
    (output_dir / "provenance.md").write_text(f"# Sample provenance\n\n{provenance}\n", encoding="utf-8")
    return json_path, markdown_path


def generate_sample_outputs(output_dir: Path) -> list[tuple[Path, Path]]:
    ambiguous_questions = [
        {"field": "role", "question": "What kind of Engineer do you need (for example, backend, data, or platform)?"},
        {"field": "location", "question": "Which city or metro area in Texas should I use, or should I search the whole region?"},
        {"field": "seniority", "question": "Is there a target seniority level, or should I include all levels?"},
    ]
    ambiguous_answers = {
        "role": "Backend Engineer",
        "location": "Austin, TX",
        "seniority": "Senior",
    }
    clear_request = {"role": "Senior Backend Engineer", "location": "Austin, TX", "currency": "USD"}
    clarified_request = {
        "role": "Backend Engineer",
        "location": "Austin, TX",
        "seniority": "Senior",
        "currency": "USD",
    }
    return [
        _write_sample(
            output_dir / "clear_request",
            _sample_brief(clear_request, []),
            "Synthetic fixture generated offline; no API calls were made. The illustrative postings are for Austin, TX backend/software engineering and are not market evidence.",
        ),
        _write_sample(
            output_dir / "ambiguous_request",
            _sample_brief(
                clarified_request,
                [{
                    "questions": ambiguous_questions,
                    "answers": ambiguous_answers,
                }],
            ),
            "Synthetic fixture generated offline; no API calls were made. The illustrative postings are for Austin, TX backend/software engineering and are not market evidence.",
        ),
    ]


def _create_model() -> ChatOpenAI | None:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return None
    return ChatOpenAI(model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"), api_key=api_key, temperature=0)


def _interactive_request(args: argparse.Namespace) -> dict[str, str]:
    role = args.role or input("Role: ").strip()
    location = args.location or input("Location: ").strip()
    request = {
        "role": role,
        "location": location,
        "currency": args.currency,
    }
    if args.country:
        request["country"] = args.country.lower()
    if args.seniority:
        request["seniority"] = args.seniority
    if args.workplace:
        request["workplace"] = args.workplace
    return request


def _resume_interrupts(graph: Any, result: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    while result.get("__interrupt__"):
        interrupt_value = result["__interrupt__"][0].value
        answers = {}
        for question in interrupt_value["questions"]:
            print(f"\n{question['question']}")
            answers[question["field"]] = input("> ").strip()
        result = graph.invoke(Command(resume={"answers": answers}), config=config)
    return result


def _run_scenario(
    graph: Any,
    request: dict[str, str],
    thread_id: str,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    config = {"configurable": {"thread_id": thread_id}}
    result = graph.invoke({"request": request}, config=config)
    interruptions = []
    while result.get("__interrupt__"):
        interrupt_value = result["__interrupt__"][0].value
        answers = {}
        for question in interrupt_value["questions"]:
            print(f"\n{question['question']}")
            answers[question["field"]] = input("> ").strip()
        interruptions.append({"questions": interrupt_value["questions"], "answers": answers})
        result = graph.invoke(Command(resume={"answers": answers}), config=config)
    return result, interruptions


def run_live_samples(output_dir: Path) -> list[tuple[Path, Path]]:
    load_dotenv()
    if not os.getenv("ADZUNA_APP_ID") or not os.getenv("ADZUNA_APP_KEY"):
        raise RuntimeError(
            "Live samples require ADZUNA_APP_ID and ADZUNA_APP_KEY in .env. "
            "No live sample files were written."
        )
    model = _create_model()
    graph = build_graph(model)
    scenarios = [
        (
            "clear_request",
            {
                "role": "Data Analyst",
                "location": "Bangalore",
                "country": "in",
                "currency": "INR",
            },
        ),
        (
            "ambiguous_request",
            {
                "role": "Engineer",
                "location": "Texas",
                "country": "us",
                "currency": "USD",
            },
        ),
    ]
    written = []
    for folder_name, request in scenarios:
        print(f"\nLive Adzuna sample: {request['role']} — {request['location']} ({request['country']})")
        result, interruptions = _run_scenario(graph, request, str(uuid4()))
        brief = result["brief"]
        sample_dir = output_dir / folder_name
        paths = _write_sample(
            sample_dir,
            brief,
            (
                f"Live Adzuna API attempt, country `{request['country']}`, captured {date.today().isoformat()}. "
                f"The graph returned {len(result.get('postings', []))} unique postings. "
                "See the brief's run notes for API errors, retries, and data limitations. "
                "This output is not synthetic."
            ),
        )
        written.append(paths)
        print(f"Saved {paths[0]} and {paths[1]}")
        if interruptions:
            print(f"Clarification rounds recorded: {len(interruptions)}")
    return written


def run_interactive(args: argparse.Namespace) -> tuple[dict[str, Any], str]:
    load_dotenv()
    model = _create_model()
    graph = build_graph(model)
    thread_id = args.thread_id or str(uuid4())
    config = {"configurable": {"thread_id": thread_id}}
    result = graph.invoke({"request": _interactive_request(args)}, config=config)
    return _resume_interrupts(graph, result, config), thread_id


def main() -> None:
    parser = argparse.ArgumentParser(description="Research hiring-market signals and produce a market brief.")
    parser.add_argument("--role", help="Target role; omit to enter it interactively")
    parser.add_argument("--location", help="Target location; omit to enter it interactively")
    parser.add_argument("--seniority", help="Optional seniority level")
    parser.add_argument("--workplace", choices=("remote", "hybrid", "on-site"), help="Workplace preference")
    parser.add_argument("--currency", default="USD", help="Salary reporting currency (default: USD)")
    parser.add_argument("--country", help="Adzuna country code (overrides ADZUNA_COUNTRY from .env)")
    parser.add_argument("--thread-id", help="Checkpoint thread ID to resume")
    parser.add_argument("--sample", action="store_true", help="Generate offline sample JSON and Markdown outputs")
    parser.add_argument(
        "--live-samples",
        action="store_true",
        help="Run the assessment's clear (Data Analyst, Bangalore) and ambiguous (Engineer, Texas) live searches",
    )
    parser.add_argument("--output-dir", default="samples", help="Output directory (default: samples)")
    args = parser.parse_args()

    if args.sample:
        for json_path, markdown_path in generate_sample_outputs(Path(args.output_dir)):
            print(f"Wrote {json_path} and {markdown_path}")
        return
    if args.live_samples:
        try:
            live_outputs = run_live_samples(Path(args.output_dir))
        except RuntimeError as exc:
            parser.error(str(exc))
        for json_path, markdown_path in live_outputs:
            print(f"Wrote {json_path} and {markdown_path}")
        return

    result, thread_id = run_interactive(args)
    brief = result["brief"]
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "market_brief.json"
    markdown_path = output_dir / "market_brief.md"
    json_path.write_text(render_json(brief) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(brief), encoding="utf-8")
    print(f"\nThread: {thread_id}")
    print(f"Wrote {json_path} and {markdown_path}")
    print(render_markdown(brief))


if __name__ == "__main__":
    main()
