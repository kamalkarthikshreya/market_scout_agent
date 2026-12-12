# Talent Market Scout Agent — 2:30 Demo Script

**Target length:** 2 minutes 30 seconds. The spoken lines are conversational prompts, not words to read verbatim; pause briefly for the clarification input and screen transitions.

## Before recording

- Install the project and run `python -m pytest`.
- Add Adzuna credentials to `.env`; optionally add `OPENAI_API_KEY` to demonstrate model-selected tool arguments and model-backed structured output.
- From the project folder, start `talent-market-scout --live-samples`. It runs the clear Bangalore request first, then pauses on the ambiguous Texas request. Record the live run, or have the terminal ready at that pause so network latency does not derail the timing.
- Answer the questions with a specific role, city, and seniority. Confirm both sample folders have current JSON and Markdown outputs.
- Keep `.env`, keys, and the assessment PDF off-screen. The checked-in sample folders are live Adzuna API attempts; inspect their provenance and run notes, including any API errors. If you generate examples with `--sample`, call those Austin fixtures synthetic, never live results.

## Timed recording script

### 0:00–0:20 — What it does

**Screen:** Show the project title, then the graph.

**Say:** “This is the Talent Market Scout Agent. It takes a hiring request and turns job postings into an evidence-backed snapshot of demand, compensation, and skills—so a hiring team has a useful starting point for a job description and salary discussion.”

### 0:20–0:48 — Graph and state

**Screen:** Trace the nodes in `talent_market_scout/graph.py`; briefly show `ScoutState` in `state.py`.

**Say:** “The workflow is an explicit LangGraph `StateGraph`: intake, clarify or plan, search, broaden or analyse, then report. The typed state carries the request, Q&A, search plan, postings, retry count, metrics, and brief. Conditional edges make both decisions visible, and `MemorySaver` checkpoints the run under its thread ID.”

### 0:48–1:20 — Clarify and resume

**Screen:** Show the prepared `--live-samples` terminal paused on the `Engineer, Texas` questions. Type answers for role, location, and seniority.

**Say:** “The first request—Data Analyst in Bangalore—is clear, so it skips clarification. Engineer in Texas is broad, so `interrupt()` pauses for targeted details. I’ll answer with Software Engineer, Austin, and Senior. The CLI resumes the same thread with `Command(resume=...)`; the answers are recorded in the run notes. `MemorySaver` is process-local, not long-term storage.”

### 1:20–1:51 — Search and analysis

**Screen:** Show `jobs_tool.py`, then the search/analysis output or `analysis.py`.

**Say:** “Adzuna is exposed as a LangChain `@tool`. With an OpenAI key, the model chooses the tool arguments; without one, the planned search runs directly. Results are deduplicated. Sparse results can broaden and retry at most twice. Analysis processes chunks of up to 200 postings, counts recognized skills once per posting, and annualizes pay; currency conversion depends on configured FX rates.”

### 1:51–2:20 — Structured brief

**Screen:** Open `samples/clear_request/market_brief.json`, then its Markdown counterpart; show the ambiguous folder’s Q&A.

**Say:** “The report is validated against Pydantic models and saved as both JSON and readable Markdown. Here are the demand, salary, and skills findings, with confidence and posting counts, plus a suggested title, salary band, hiring outlook, and run notes. The notes preserve what was asked, answered, and any limitations.”

### 2:20–2:30 — Honest close

**Screen:** Show each folder’s `provenance.md`, then the test command/output.

**Say:** “Coverage, pay disclosure, and FX rates can shift results. These samples are live API attempts; offline Austin fixtures are synthetic. The test suite is isolated from live calls.”

## Recording safety

Do not open or show `.env`, API keys, or the assessment PDF. Use the `provenance.md` files to distinguish live API attempts from synthetic fixtures. Live results are only genuine if the Adzuna request returned postings; check each brief’s run notes and provenance before calling it a successful live search.
