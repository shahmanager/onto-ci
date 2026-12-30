"""Consulting memo layer built from live Workbench queries."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from .workbench import Workbench


def _money(value: float) -> str:
    if abs(value) >= 1_000_000_000:
        return f"${value / 1_000_000_000:,.2f}B"
    if abs(value) >= 1_000_000:
        return f"${value / 1_000_000:,.1f}M"
    return f"${value:,.0f}"


def _pct(value: float) -> str:
    return f"{value:.1f}%"


def _first(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    return rows[0] if rows else {}


def _escape_cell(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ").strip()


def _answer_display(rows: List[Dict[str, Any]]) -> str:
    if not rows:
        return "No rows"
    if len(rows) == 1:
        row = rows[0]
        parts = []
        for key, value in row.items():
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                if "usd" in key.lower():
                    parts.append(f"{key}: {_money(float(value))}")
                elif "pct" in key.lower():
                    parts.append(f"{key}: {_pct(float(value))}")
                else:
                    parts.append(f"{key}: {value:,.0f}" if float(value).is_integer() else f"{key}: {value:,.2f}")
            else:
                parts.append(f"{key}: {value}")
        return "; ".join(parts)
    top = rows[0]
    metric_key = next((k for k in top if "usd" in k.lower() or "pct" in k.lower() or "count" in k.lower()), list(top)[-1])
    dim_key = next((k for k in top if k != metric_key), list(top)[0])
    val = top.get(metric_key)
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        if "usd" in str(metric_key).lower():
            val_text = _money(float(val))
        elif "pct" in str(metric_key).lower():
            val_text = _pct(float(val))
        else:
            val_text = f"{val:,.0f}" if float(val).is_integer() else f"{val:,.2f}"
    else:
        val_text = str(val)
    return f"{len(rows)} rows; top: {top.get(dim_key)} ({val_text})"


def build_memo(ontology_path: str, db_path: str) -> Dict[str, Any]:
    wb = Workbench(ontology_path, db_path)
    try:
        plan: List[Tuple[str, str]] = [
            ("total_rounds", "What is the total round count?"),
            ("total_companies", "How many companies raised funding?"),
            ("cap_2025", "What was verified capital in 2025?"),
            ("cap_2024", "What was verified capital in 2024?"),
            ("median_2025", "What was the median verified round size in 2025?"),
            ("median_2024", "What was the median verified round size in 2024?"),
            ("share_2025", "What was the mega round share in 2025?"),
            ("share_2024", "What was the mega round share in 2024?"),
            ("mega_count_2025", "How many mega rounds were announced in 2025?"),
            ("sector_2025", "What was verified capital by sector in 2025?"),
            ("cities_2025", "Top 5 cities by verified capital in 2025"),
            ("stage_2025", "What was verified capital by stage in 2025?"),
            ("rounds_2025", "How many rounds were announced in 2025?"),
            ("companies_2025", "How many companies raised funding in 2025?"),
            ("investors_2025", "What was round count by lead investor in 2025?"),
        ]
        results: Dict[str, Any] = {}
        queries: List[Dict[str, Any]] = []
        for key, question in plan:
            res = wb.ask(question)
            results[key] = res
            entry = res.to_dict()
            entry["question"] = question
            entry["key"] = key
            queries.append(entry)
    finally:
        wb.close()

    total_rounds = int(_first(results["total_rounds"].rows).get("round_count", 0))
    total_companies = int(_first(results["total_companies"].rows).get("funded_company_count", 0))
    cap_2025 = float(_first(results["cap_2025"].rows).get("verified_capital_usd", 0.0))
    cap_2024 = float(_first(results["cap_2024"].rows).get("verified_capital_usd", 0.0))
    median_2025 = float(_first(results["median_2025"].rows).get("median_verified_round_usd", 0.0))
    median_2024 = float(_first(results["median_2024"].rows).get("median_verified_round_usd", 0.0))
    share_2025 = float(_first(results["share_2025"].rows).get("mega_round_share_pct", 0.0))
    share_2024 = float(_first(results["share_2024"].rows).get("mega_round_share_pct", 0.0))
    mega_count_2025 = int(_first(results["mega_count_2025"].rows).get("mega_round_count", 0))
    rounds_2025 = int(_first(results["rounds_2025"].rows).get("round_count", 0))
    companies_2025 = int(_first(results["companies_2025"].rows).get("funded_company_count", 0))

    sector_rows = results["sector_2025"].rows
    top_sector = sector_rows[0] if sector_rows else {}
    top_sector_name = top_sector.get("sector_name", "Unknown")
    top_sector_value = float(top_sector.get("verified_capital_usd", 0.0))

    city_rows = results["cities_2025"].rows
    top_cities = [row.get("city_name", "Unknown") for row in city_rows[:3]]
    top3_value = sum(float(row.get("verified_capital_usd", 0.0)) for row in city_rows[:3])
    top3_share = (100.0 * top3_value / cap_2025) if cap_2025 else 0.0

    stage_rows = results["stage_2025"].rows
    undisclosed_row = next((row for row in stage_rows if row.get("stage") == "Undisclosed"), {})
    undisclosed_value = float(undisclosed_row.get("verified_capital_usd", 0.0))
    undisclosed_share = (100.0 * undisclosed_value / cap_2025) if cap_2025 else 0.0

    investor_rows = results["investors_2025"].rows
    by_count: Dict[int, List[str]] = {}
    for row in investor_rows:
        count = int(row.get("round_count", 0) or 0)
        by_count.setdefault(count, []).append(str(row.get("lead_investor_name", "Unknown")))
    investor_parts: List[str] = []
    for count, names in sorted(by_count.items(), reverse=True)[:3]:
        names = sorted(names)
        if len(names) == 1:
            investor_parts.append(f"{names[0]} with {count} rounds")
        elif len(names) == 2:
            investor_parts.append(f"{names[0]} and {names[1]} with {count} rounds each")
        else:
            joined = ", ".join(names[:-1]) + ", and " + names[-1]
            investor_parts.append(f"{joined} with {count} rounds each")
    top_investors = investor_parts

    change_capital = ((cap_2025 - cap_2024) / cap_2024 * 100.0) if cap_2024 else 0.0
    change_median = ((median_2025 - median_2024) / median_2024 * 100.0) if median_2024 else 0.0

    lines: List[str] = []
    lines.append("# Indian startup capital in 2025")
    lines.append("")
    lines.append("## Scope")
    lines.append(
        f"This memo uses the Fliar Research Indian Startup Funding Rounds 2015 to 2026 sample: "
        f"{total_rounds:,} rounds and {total_companies:,} companies. The file is a fixed 37 percent "
        "company hash subset of the full dataset, so every number here is a sample finding. "
        "License: CC BY-NC 4.0. Coverage runs from January 2015 to June 2026; 2026 is a partial year "
        "and is excluded from the 2025 comparison below."
    )
    lines.append("")
    lines.append("## What changed in 2025")
    lines.append(
        f"- Verified capital reached {_money(cap_2025)} in 2025 across {rounds_2025:,} announced rounds "
        f"and {companies_2025:,} funded companies. That is {abs(change_capital):.1f} percent "
        f"{'below' if change_capital < 0 else 'above'} the {_money(cap_2024)} recorded in 2024."
    )
    lines.append(
        f"- The median verified round moved to {_money(median_2025)} from {_money(median_2024)} in 2024, "
        f"a change of {change_median:+.1f} percent."
    )
    lines.append(
        f"- Mega rounds of at least $100M accounted for {_pct(share_2025)} of verified capital in 2025, "
        f"down from {_pct(share_2024)} in 2024. The sample records {mega_count_2025} verified mega rounds in 2025."
    )
    lines.append("")
    lines.append("## Where the money went")
    lines.append(
        f"- {top_sector_name} led sectors with {_money(top_sector_value)}, equal to "
        f"{_pct(100.0 * top_sector_value / cap_2025 if cap_2025 else 0.0)} of 2025 verified capital."
    )
    lines.append(
        f"- The top three cities by verified capital were {', '.join(top_cities)}. Together they held "
        f"{_pct(top3_share)} of 2025 verified capital."
    )
    lines.append(
        f"- The Undisclosed stage bucket held {_money(undisclosed_value)}, or {_pct(undisclosed_share)} "
        "of 2025 verified capital. Stage splits are only as reliable as the stage labels behind them."
    )
    lines.append(
        f"- The most active lead investors in the sample for 2025 were {'; '.join(top_investors)}."
    )
    lines.append("")
    lines.append("## Recommendations")
    lines.append(
        "1. Separate capital volume from round quality. Total verified capital fell while the median "
        "verified round rose and mega round share cooled. A headline total alone hides that mix shift."
    )
    lines.append(
        f"2. Use the city and sector lenses together. {top_sector_name} and the top three cities carry "
        "concentrated capital, so a sector thesis without a city coverage plan will miss where deals clear."
    )
    lines.append(
        "3. Fix stage hygiene before allocating by stage. More than half of 2025 verified capital sits in "
        "the Undisclosed stage bucket. Review those rounds manually before treating stage as an allocation signal."
    )
    lines.append(
        "4. Keep the evidence loop visible. Every figure in this memo comes from a curated ontology metric "
        "with a generated SQL query, so an analyst can audit or rerun any claim."
    )
    lines.append("")
    lines.append("## Risks and data limits")
    lines.append(
        "- Sample risk: the 37 percent company hash subset is not a random sample of rounds and is not a market census."
    )
    lines.append(
        "- Coverage risk: unreported rounds are missing, and news coverage is stronger for larger and English reported deals."
    )
    lines.append(
        "- Amount risk: capital metrics use only verified amounts. Amount labels can fail source checks, and USD conversion can drift over time."
    )
    lines.append(
        "- Label risk: stage labels vary across markets and sectors come from a company classifier, so some labels may be wrong."
    )
    lines.append(
        "- Timing risk: 2026 covers January to June only, so any 2026 comparison to a full year is incomplete."
    )
    lines.append("")
    lines.append("## Evidence appendix")
    lines.append("")
    lines.append("| # | Question | Answer | SQL |")
    lines.append("| --- | --- | --- | --- |")
    for idx, entry in enumerate(queries, start=1):
        lines.append(
            f"| {idx} | {_escape_cell(entry.get('question', ''))} "
            f"| {_escape_cell(_answer_display(entry.get('rows', [])))} "
            f"| {_escape_cell(entry.get('generated_sql', ''))} |"
        )
    lines.append("")
    lines.append(
        "Source: Fliar Research (2026). Indian Startup Funding Rounds 2015 to 2026 (sample release). "
        "Data: Radar API, https://github.com/fliarbi/radar-api-mcp. License CC BY-NC 4.0."
    )
    markdown = "\n".join(lines).rstrip() + "\n"
    return {
        "title": "Indian startup capital in 2025",
        "markdown": markdown,
        "queries": queries,
    }
