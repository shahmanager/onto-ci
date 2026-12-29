import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(__file__))
PY = sys.executable
ONTO = os.path.join(ROOT, "examples", "northstar", "northstar.ossie.yaml")


def test_ontology_lint_zero():
    r = subprocess.run([PY, "-m", "onto_ci", "check", ONTO], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0
    assert "errors=0" in r.stdout
    assert "warnings=0" in r.stdout


def test_ask_cli_runs():
    DB = os.path.join(ROOT, "examples", "northstar", "northstar.sqlite")
    r = subprocess.run([PY, "-m", "onto_ci", "ask", "What is total revenue?", "--ontology", ONTO, "--db", DB], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0
    assert "net_revenue" in r.stdout
    assert "SQL:" in r.stdout


def test_ask_cli_shows_grouped_rows():
    DB = os.path.join(ROOT, "examples", "northstar", "northstar.sqlite")
    r = subprocess.run(
        [PY, "-m", "onto_ci", "ask", "What was revenue by category in 2024?", "--ontology", ONTO, "--db", DB],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert r.returncode == 0
    assert "category_name | net_revenue" in r.stdout
    assert "Electronics" in r.stdout


def test_cli_eval_json():
    DB = os.path.join(ROOT, "examples", "northstar", "northstar.sqlite")
    CASES = os.path.join(ROOT, "examples", "northstar", "questions.jsonl")
    r = subprocess.run([PY, "-m", "onto_ci", "eval", "--ontology", ONTO, "--db", DB, "--cases", CASES, "--json"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0
    import json
    data = json.loads(r.stdout)
    assert data["ontology"]["correct"] == 30


def test_schema_only_mode():
    from onto_ci.workbench import Workbench
    DB = os.path.join(ROOT, "examples", "northstar", "northstar.sqlite")
    wb = Workbench(ONTO, DB, mode="schema_only")
    try:
        r = wb.ask("What is total revenue?")
        assert r.supported is False
    finally:
        wb.close()


def _logical_dump(path):
    import sqlite3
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


def test_generator_runs():
    DB = os.path.join(ROOT, "examples", "northstar", "northstar.sqlite")
    before = _logical_dump(DB)
    subprocess.run([PY, os.path.join(ROOT, "scripts", "generate_northstar.py")], cwd=ROOT, check=True)
    after = _logical_dump(DB)
    assert before == after