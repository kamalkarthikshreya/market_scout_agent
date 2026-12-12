# Talent Market Scout Agent

A Python hiring-market research assistant built with LangGraph and LangChain. It can pause for human clarification, search Adzuna job listings, normalize salary and skill signals, and produce a validated market brief as JSON and Markdown.

## Project structure

```text
talent_market_scout/
  analysis.py     Posting deduplication, pay normalization, demand and skill metrics
  cli.py          Interactive runner, live assessment samples, and offline fixtures
  graph.py        StateGraph wiring and MemorySaver checkpointer
  jobs_tool.py    Adzuna search exposed as a LangChain @tool
  nodes.py        Intake, clarification, search/retry, analysis and report nodes
  render.py       JSON and Markdown output formatting
  schemas.py      Pydantic request and structured report models
  state.py        Typed graph state
tests/
samples/          Generated sample market brief files
WRITE_UP.md       One-page architecture and limitations write-up
DEMO_WALKTHROUGH.md  Suggested 2–3 minute demo outline
```

## Setup

Requires Python 3.11 or newer.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

Add your Adzuna credentials to `.env` for live job search. Add `OPENAI_API_KEY` to enable model-selected tool arguments and LangChain Pydantic structured output. Without an OpenAI key, the graph uses its planned search arguments directly; without Adzuna credentials, a normal run completes with an explicit limitation instead of failing. No keys are committed.

`FX_TO_USD` is an optional JSON object of currency-to-USD conversion factors, such as `{"USD":1,"EUR":1.08,"GBP":1.27}`. Keep the rates current for your reporting needs. Salary figures with an unknown currency or unsupported period are excluded from normalized statistics; same-currency amounts do not require a conversion rate. All reported pay is annualized.

## Run

Run an interactive live search (the CLI asks for missing role/location and any clarification questions):

```powershell
talent-market-scout
```

Or supply the request:

```powershell
talent-market-scout --role "Backend Engineer" --location "Austin, TX" --seniority Senior --currency USD
```

For the assessment's two live scenarios, configure Adzuna keys and run:

```powershell
talent-market-scout --live-samples
```

This runs the clear `Data Analyst, Bangalore` search with Adzuna country `in`, then the ambiguous `Engineer, Texas` search with country `us`; it pauses for your answers and resumes through the graph. Each output folder records the questions and answers plus a `provenance.md` identifying the live API attempt. The command requires both Adzuna credentials and replaces the corresponding sample folders; back up synthetic fixtures first if you want to keep them. OpenAI is optional; when absent, the jobs-tool arguments are taken from the plan rather than chosen by the model. For a single live request, use `--country in` or `--country us`; otherwise `ADZUNA_COUNTRY` from `.env` is used.

The checked-in `samples/clear_request/` and `samples/ambiguous_request/` currently contain live Adzuna run outputs; provenance and run notes preserve API errors and limitations. A live API attempt does not guarantee every search call succeeded. Use `--sample` to replace these folders with explicitly synthetic offline fixtures.

The run pauses for vague requests (for example, `Engineer` in `Texas`) and resumes with `Command(resume=...)` on the same in-memory `thread_id`. The CLI prints the thread ID and saves `samples/market_brief.json` and `samples/market_brief.md`. The checkpointer retains paused state only for the lifetime of the CLI process; it is not persistent across process restarts.

Generate a clearly marked, synthetic sample without network access or credentials:

```powershell
python -m talent_market_scout.cli --sample
```

This writes both example runs under `samples/clear_request/` and `samples/ambiguous_request/`; each contains JSON, Markdown, `questions.md` with Q&A, and `provenance.md`. They use synthetic Austin backend-engineering fixtures and are clearly marked as non-live. Use `--live-samples` to replace them with live API attempts. Change the output folder with `--output-dir`. Run tests with `python -m pytest`; tests explicitly disable Adzuna credentials so they never make live API calls.

## Analysis and confidence

- **High:** at least 30 postings support the insight.
- **Medium:** 10–29 postings support the insight.
- **Low:** fewer than 10 postings support the insight.

Compensation confidence uses the count of postings whose pay could be normalized; demand and skills use the unique posting count. Duplicate ads are removed by posting ID, URL, or title/employer/location. Skill aliases are canonicalized and each skill is counted at most once per posting. Analysis processes postings in batches of no more than 200 and merges the resulting counts and salary samples.

The search targets 40 postings and makes at most two broadened retries after the initial search. Retries expand the posting date window and title query; sparse results are still reported with a limitation. Adzuna availability, rate limits, credentials, the configured country, and supplied FX rates affect results. Adzuna search is a sample of advertised jobs, not a census of hiring or salary offers. A small sample is not enough to conclude that a role is intrinsically hard to fill.
