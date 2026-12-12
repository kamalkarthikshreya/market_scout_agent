"""JSON and Markdown output formatting."""

import json
from typing import Any


def render_json(brief: dict[str, Any]) -> str:
    return json.dumps(brief, ensure_ascii=False, indent=2)


def render_markdown(brief: dict[str, Any]) -> str:
    lines = [
        "# Talent Market Brief",
        "",
        brief["summary"],
        "",
        "## Insights",
    ]
    for insight in brief["insights"]:
        lines.extend([
            "",
            f"### {insight['dimension']} — {insight['confidence']} confidence ({insight['posting_count']} postings)",
            insight["finding"],
        ])
    recommendation = brief["recommendations"]
    lines.extend([
        "",
        "## Recommendations",
        f"- **Suggested title:** {recommendation['suggested_job_title']}",
        f"- **Salary band:** {recommendation['salary_band']}",
        f"- **Lead skills:** {', '.join(recommendation['top_skills_to_lead_with']) or 'Not enough data'}",
        "",
        "## Hiring outlook",
        f"**{brief['hiring_outlook']['rating']}** — {brief['hiring_outlook']['reason']}",
        "",
        "## Run notes",
        f"- **Postings analysed:** {brief['run_notes']['postings_analysed']}",
    ])
    qa = brief["run_notes"]["clarifying_qa"]
    if qa:
        lines.append("- **Clarifications:**")
        lines.extend(f"  - Q: {item['question']} A: {item['answer']}" for item in qa)
    if brief["run_notes"]["assumptions"]:
        lines.append("- **Assumptions:**")
        lines.extend(f"  - {item}" for item in brief["run_notes"]["assumptions"])
    if brief["run_notes"]["limitations"]:
        lines.append("- **Limitations:**")
        lines.extend(f"  - {item}" for item in brief["run_notes"]["limitations"])
    return "\n".join(lines) + "\n"
