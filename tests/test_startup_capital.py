import csv
import json
import os
import sqlite3
import statistics
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(__file__))
PY = sys.executable
BASE = os.path.join(ROOT, "examples", "startup_capital")
CSV_PATH = os.path.join(BASE, "india_startup_funding_sample.csv")
DB_PATH = os.path.join(BASE, "startup_capital.sqlite")
ONTO = os.path.join(BASE, "startup_capital.ossie.yaml")
CASES = os.path.join(BASE, "questions.jsonl")
NOTES = os.path.join(BASE, "data_notes.md")
ATTR = os.path.join(BASE, "ATTRIBUTION.md")


def _rows():
    with open(CSV_PATH, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _verified(year=None, stage=None):
    out = []
    for r in _rows():
        if r["amount_status"] != "verified" or not r["amount_usd"]:
            continue
        if year is not None and r["year"] != str(year):
            continue
        if stage is not None and r["stage"] != stage:
            continue
        out.append(float(r["amount_usd"]))
    return out


def _logical_dump(path):
    conn = sqlite3.connect(path)
    try:
        schema = conn.execute(
            "SELECT type, name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type, name"
        ).fetchall()
        tables = [row[1] for row in schema if row[0] == "table"]
        rows = {}
        for table in tables:
            rows[table] = conn.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()
        return schema, rows
    finally:
        conn.close()


def test_real_dataset_files_exist():
    for path in (CSV_PATH, DB_PATH, ONTO, CASES, NOTES, ATTR):
        assert os.path.exists(path), path
    assert len(_rows()) == 5006
    text = open(ATTR, encoding="utf-8").read()
    assert "CC BY-NC 4.0" in text
    assert "Fliar Research" in text


def test_database_is_normalized_and_real():
    conn = sqlite3.connect(DB_PATH)
    try:
        counts = {}
        for table, expected in (
            ("funding_rounds", 5006),
            ("companies", 2163),
            ("investors", 1857),
            ("cities", 128),
            ("sectors", 49),
        ):
            counts[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            assert counts[table] == expected, table
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        statuses = dict(conn.execute("SELECT amount_status, COUNT(*) FROM funding_rounds GROUP BY amount_status").fetchall())
        assert statuses == {"verified": 3960, "not_disclosed": 838, "failed_check": 137, "unchecked": 71}
    finally:
        conn.close()


def test_build_script_is_deterministic():
    before = _logical_dump(DB_PATH)
    subprocess.run([PY, os.path.join(ROOT, "scripts", "build_startup_capital_db.py")], cwd=ROOT, check=True)
    after = _logical_dump(DB_PATH)
    assert before == after


def test_startup_ontology_lints_clean():
    r = subprocess.run([PY, "-m", "onto_ci", "check", ONTO], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0
    assert "errors=0" in r.stdout
    assert "warnings=0" in r.stdout


def _ask(question):
    from onto_ci.workbench import Workbench
    wb = Workbench(ONTO, DB_PATH)
    try:
        return wb.ask(question)
    finally:
        wb.close()


def test_verified_capital_2025_matches_csv():
    expected = sum(_verified(2025))
    r = _ask("What was verified capital in 2025?")
    assert r.supported is True
    assert r.rows[0]["verified_capital_usd"] == pytest.approx(expected)
    assert r.rows[0]["verified_capital_usd"] == pytest.approx(7137634000.0)
    assert "amount_status = 'verified'" in r.generated_sql
    assert r.metric and r.metric["name"] == "verified_capital_usd"


def test_disclosed_capital_2025_matches_csv():
    expected = sum(float(r["amount_usd"]) for r in _rows() if r["year"] == "2025" and r["amount_usd"])
    r = _ask("What was disclosed capital in 2025?")
    assert r.supported is True
    assert r.rows[0]["disclosed_capital_usd"] == pytest.approx(expected)


def test_median_round_size_2025_matches_csv():
    expected = statistics.median(_verified(2025))
    r = _ask("What was the median verified round size in 2025?")
    assert r.supported is True
    assert r.rows[0]["median_verified_round_usd"] == pytest.approx(expected)
    assert r.rows[0]["median_verified_round_usd"] == pytest.approx(7000000.0)
    assert "MEDIAN(" in r.generated_sql


def test_mega_round_metrics_2025_match_csv():
    vals = _verified(2025)
    mega = [v for v in vals if v >= 100_000_000]
    share = 100.0 * sum(mega) / sum(vals)
    r = _ask("How many mega rounds were announced in 2025?")
    assert r.supported is True
    assert r.rows[0]["mega_round_count"] == len(mega) == 18
    r = _ask("What was the mega round share in 2025?")
    assert r.supported is True
    assert r.rows[0]["mega_round_share_pct"] == pytest.approx(share)
    r = _ask("What share of verified capital went to mega rounds in 2025?")
    assert r.supported is True
    assert r.rows[0]["mega_round_share_pct"] == pytest.approx(share)
    r = _ask("What was mega round capital in 2025?")
    assert r.supported is True
    assert r.rows[0]["mega_round_capital_usd"] == pytest.approx(sum(mega))


def test_grouped_sector_and_city_questions():
    r = _ask("What was verified capital by sector in 2025?")
    assert r.supported is True
    assert r.columns == ["sector_name", "verified_capital_usd"]
    assert r.rows[0]["sector_name"] == "Fintech"
    assert len(r.rows) == 49
    assert "JOIN sectors" in r.generated_sql

    r = _ask("Which sectors got the most verified capital in 2025?")
    assert r.supported is True
    assert r.rows[0]["sector_name"] == "Fintech"

    r = _ask("Top 5 cities by verified capital in 2025")
    assert r.supported is True
    assert len(r.rows) == 5
    assert r.rows[0]["city_name"] == "Bengaluru"
    assert "JOIN cities" in r.generated_sql


def test_filters_choose_longest_value_and_ignore_founded_year():
    r = _ask("What was verified capital by stage for Pre-Series A in 2025?")
    assert r.supported is True
    assert "Pre-Series A" in r.generated_sql
    assert "Series A'" not in r.generated_sql
    assert "founded_year" not in r.generated_sql

    r = _ask("What was the median round size for Seed in 2025?")
    expected = statistics.median(_verified(2025, "Seed"))
    assert r.supported is True
    assert r.rows[0]["median_verified_round_usd"] == pytest.approx(expected)
    assert "stage = 'Seed'" in r.generated_sql


def test_active_investor_question_is_supported():
    r = _ask("Which lead investors were most active in 2025?")
    assert r.supported is True
    assert r.rows[0]["lead_investor_name"] == "Accel"
    assert "JOIN investors" in r.generated_sql

    r = _ask("Top 5 lead investors by round count in 2025")
    assert r.supported is True
    assert len(r.rows) == 5
    assert r.rows[0]["lead_investor_name"] == "Accel"


def test_mega_share_by_year_grouped():
    r = _ask("What was the mega round share by year?")
    assert r.supported is True
    assert len(r.rows) == 12
    row_2025 = next(x for x in r.rows if x["round_year"] == 2025 or x["round_year"] == "2025")
    vals = _verified(2025)
    mega = [v for v in vals if v >= 100_000_000]
    assert row_2025["mega_round_share_pct"] == pytest.approx(100.0 * sum(mega) / sum(vals))


def test_refusals_for_unsupported_concepts():
    for q, concept in (
        ("What was revenue by sector in 2025?", "revenue"),
        ("Which startups reached unicorn valuation in 2025?", "valuation"),
        ("What is average employee headcount by sector?", "headcount"),
        ("What is the burn rate by stage?", "burn"),
        ("Which companies are profitable?", "profit"),
    ):
        r = _ask(q)
        assert r.supported is False, q
        assert concept in (r.refusal_reason or "").lower()


def test_eval_question_count_and_gold_sql():
    cases = [json.loads(line) for line in open(CASES, encoding="utf-8") if line.strip()]
    assert len(cases) == 30
    answerable = [c for c in cases if not c.get("expected_refusal")]
    refusals = [c for c in cases if c.get("expected_refusal")]
    assert len(answerable) == 24
    assert len(refusals) == 6
    conn = sqlite3.connect(DB_PATH)
    try:
        for case in answerable:
            rows = conn.execute(case["gold_sql"]).fetchall()
            assert rows, case["id"]
    finally:
        conn.close()


def test_deterministic_eval_runs():
    from onto_ci.workbench import run_eval
    result = run_eval(ONTO, DB_PATH, CASES)
    assert result["ontology"]["total"] == 30
    assert result["ontology"]["correct"] == 30
    assert result["schema_only"]["refusal_correct"] == 6


def test_schema_only_refuses_startup_metric_question():
    from onto_ci.workbench import Workbench
    wb = Workbench(ONTO, DB_PATH, mode="schema_only")
    try:
        r = wb.ask("What was verified capital in 2025?")
        assert r.supported is False
    finally:
        wb.close()


def test_mcp_answers_startup_question():
    from onto_ci.mcp_server import OntoCIMCPServer
    srv = OntoCIMCPServer(ONTO, DB_PATH)
    try:
        resp = srv.handle({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "ask_question", "arguments": {"question": "What was verified capital in 2025?"}},
        })
        content = resp["result"]["structuredContent"]
        assert content["supported"] is True
        assert content["rows"][0]["verified_capital_usd"] == pytest.approx(7137634000.0)
        assert content["metric"]["name"] == "verified_capital_usd"
    finally:
        srv.close()
