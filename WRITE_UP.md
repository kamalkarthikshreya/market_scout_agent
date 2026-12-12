# Talent Market Scout Agent — Design Notes

## Architecture

`graph.py` defines a LangGraph `StateGraph` over typed `ScoutState`: request, clarification questions/answers, assumptions, search plan, postings, retry count, API errors, computed metrics and final brief. Intake routes to clarification only for missing/broad role or location; otherwise it skips straight to the search plan. Search routes to a broaden node only when results are sparse or a transient API error is retryable, and caps retries at two before analysis. Keeping these as nodes and conditional edges makes the decisions inspectable and the retry bound explicit.

Adzuna is exposed as a LangChain `@tool` bound to the model when an OpenAI key is configured; planned arguments are the fallback. Analysis is deterministic Python: IDs/URLs (or title-employer-location) deduplicate results, known skill aliases count once per posting, and salary is annualized/converted only with supported periods and configured FX rates. Postings are processed in batches of at most 200. `MarketBrief` is a Pydantic schema; optional model structured output can improve wording without changing evidence.

## Human-in-the-loop

`interrupt()` pauses before planning and the CLI displays up to three targeted questions. `MemorySaver` checkpoints state by `thread_id`; `Command(resume=...)` on that same ID resumes the paused node, adds answers and records the Q&A. A still-broad answer receives one further clarification round; then the agent proceeds with an explicit assumption. This checkpointer is in-memory and scoped to the process.

## Failure modes and limitations

Adzuna credentials and network access are required for live postings; API errors are recorded and transient failures receive at most two retries. The API returns a partial, time-sensitive sample; relevance matching is title/search-query based, and descriptions may be missing or noisy. Pay periods are inferred as annual for Adzuna results; unsupported currencies/periods or absent FX rates are excluded, and manually configured rates can be stale. Small samples and the outlook heuristic are directional—not measures of talent supply or time-to-hire. The checked-in sample folders currently contain live API attempts, with errors and limitations retained in provenance/run notes; `--sample` generates synthetic, non-evidence fixtures. MemorySaver does not survive process restart.

## What's next

Priorities: (1) add an evaluation set and richer skill/title normalization with source-level evidence links; (2) build a small UI and persistent checkpointer so HITL can resume after restart; (3) use LangGraph `Send` for parallel batch analysis once measured volume warrants it; (4) add a LangGraph `Store` for opt-in cross-run preferences such as currency; and (5) refresh FX rates from a trusted source.
