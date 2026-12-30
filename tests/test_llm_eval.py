import json
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(__file__))
BASE = os.path.join(ROOT, "examples", "startup_capital")
DB = os.path.join(BASE, "startup_capital.sqlite")
ONTO = os.path.join(BASE, "startup_capital.ossie.yaml")
NOTES = os.path.join(BASE, "data_notes.md")


def test_context_arms_have_expected_boundaries():
    from onto_ci.llm_eval import build_context
    schema_only = build_context("schema_only", DB, ONTO, NOTES)
    assert "CREATE TABLE funding_rounds" in schema_only
    assert "verified_capital_usd" not in schema_only
    assert "amount_status matched its source sentence" not in schema_only

    schema_docs = build_context("schema_docs", DB, ONTO, NOTES)
    assert "CREATE TABLE funding_rounds" in schema_docs
    assert "verified_capital_usd" not in schema_docs
    assert "amount_status" in schema_docs
    assert "verified" in schema_docs.lower()

    grounded = build_context("ontology_grounded", DB, ONTO, NOTES)
    assert "verified_capital_usd" in grounded
    assert "MEDIAN(" in grounded
    assert "amount_status = 'verified'" in grounded
    assert "amount_status" in grounded


def test_parse_action_json_and_code_fence():
    from onto_ci.llm_eval import parse_action
    a = parse_action('```json\n{"action":"sql","sql":"SELECT 1"}\n```')
    assert a["action"] == "sql"
    assert a["sql"] == "SELECT 1"
    a = parse_action('{"action":"refuse","reason":"revenue is not in the schema"}')
    assert a["action"] == "refuse"
    assert "revenue" in a["reason"]
    with pytest.raises(ValueError):
        parse_action("SELECT 1")
    with pytest.raises(ValueError):
        parse_action('{"action":"sql","sql":"DROP TABLE funding_rounds"}')


def test_execute_readonly_blocks_writes():
    from onto_ci.llm_eval import execute_readonly
    cols, rows = execute_readonly(DB, "SELECT COUNT(*) AS n FROM funding_rounds")
    assert cols == ["n"]
    assert rows[0]["n"] == 5006
    for bad in (
        "DELETE FROM funding_rounds",
        "UPDATE funding_rounds SET amount_usd = 0",
        "DROP TABLE funding_rounds",
        "PRAGMA query_only = OFF",
        "SELECT 1; DELETE FROM funding_rounds",
    ):
        with pytest.raises(ValueError):
            execute_readonly(DB, bad)


def test_run_case_repairs_sql_execution_error():
    from onto_ci.llm_eval import run_case
    replies = [
        '{"action":"sql","sql":"SELECT nope FROM funding_rounds"}',
        '{"action":"sql","sql":"SELECT SUM(CASE WHEN amount_status = \'verified\' THEN amount_usd ELSE 0 END) AS value FROM funding_rounds WHERE year = 2025"}',
    ]
    prompts = []

    def fake_llm(messages):
        prompts.append(messages)
        return replies[len(prompts) - 1]

    result = run_case("What was verified capital in 2025?", "schema_only", fake_llm, DB)
    assert result["action"] == "sql"
    assert result["execution_error"] is None
    assert len(result["attempts"]) == 2
    assert any("no such column" in str(m.get("content", "")).lower() for m in prompts[1])
    assert result["rows"][0]["value"] == pytest.approx(7137634000.0)


def test_grade_case_handles_correct_wrong_status_and_refusal():
    from onto_ci.llm_eval import grade_case
    answer_case = {
        "id": "a1",
        "question": "What was verified capital in 2025?",
        "gold_sql": "SELECT SUM(CASE WHEN amount_status = 'verified' THEN amount_usd ELSE 0 END) AS v FROM funding_rounds WHERE year = 2025",
        "requires_verified_filter": True,
    }
    ok_run = {
        "action": "sql",
        "sql": "SELECT SUM(CASE WHEN amount_status = 'verified' THEN amount_usd ELSE 0 END) AS total FROM funding_rounds WHERE year = 2025",
        "execution_error": None,
        "rows": None,
    }
    # Populate rows by executing via grade_case if absent
    graded = grade_case(answer_case, ok_run, DB)
    assert graded["correct"] is True
    assert graded["outcome"] == "correct"
    assert graded["wrong_status_filter"] is False

    wrong_status = {
        "action": "sql",
        "sql": "SELECT SUM(amount_usd) AS total FROM funding_rounds WHERE year = 2025",
        "execution_error": None,
    }
    graded = grade_case(answer_case, wrong_status, DB)
    assert graded["correct"] is False
    assert graded["wrong_status_filter"] is True

    refusal_case = {"id": "r1", "question": "What was revenue in 2025?", "expected_refusal": True}
    graded = grade_case(refusal_case, {"action": "refuse", "reason": "revenue is not available"}, DB)
    assert graded["correct"] is True
    assert graded["outcome"] == "refusal_correct"
    graded = grade_case(refusal_case, {"action": "sql", "sql": "SELECT 1", "execution_error": None}, DB)
    assert graded["correct"] is False
    assert graded["outcome"] == "hallucinated_allow"


def test_run_llm_eval_with_fake_model(tmp_path):
    from onto_ci.llm_eval import run_llm_eval
    cases_path = tmp_path / "cases.jsonl"
    cases = [
        {
            "id": "c1",
            "question": "How many rounds were announced in 2025?",
            "category": "scalar",
            "gold_sql": "SELECT COUNT(*) AS round_count FROM funding_rounds WHERE year = 2025",
        },
        {
            "id": "c2",
            "question": "What was total revenue in 2025?",
            "category": "unsupported",
            "expected_refusal": True,
        },
    ]
    cases_path.write_text("\n".join(json.dumps(c) for c in cases) + "\n", encoding="utf-8")

    def fake_llm(messages):
        content = messages[-1]["content"]
        if "total revenue" in content:
            return '{"action":"refuse","reason":"revenue is not available"}'
        return '{"action":"sql","sql":"SELECT COUNT(*) AS n FROM funding_rounds WHERE year = 2025"}'

    result = run_llm_eval(ONTO, DB, str(cases_path), model="fake-model", call_llm=fake_llm, notes_path=NOTES)
    assert set(result["arms"].keys()) == {"schema_only", "schema_docs", "ontology_grounded"}
    for arm in result["arms"].values():
        assert arm["total"] == 2
        assert arm["correct"] == 2
        assert arm["answer_correct"] == 1
        assert arm["refusal_correct"] == 1
    assert len(result["cases"]) == 6
    assert result["model"] == "fake-model"


def test_opencode_call_llm_uses_stateless_generate_endpoint(monkeypatch):
    from onto_ci import llm_eval

    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b'{"data":{"text":"{\\"action\\":\\"refuse\\",\\"reason\\":\\"ok\\"}"}}'

    def fake_urlopen(req, timeout=0):
        captured["url"] = req.full_url
        captured["headers"] = dict(req.headers)
        captured["payload"] = json.loads(req.data.decode("utf-8"))
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(llm_eval.shutil, "which", lambda name: "opencode")
    monkeypatch.setattr(llm_eval, "_opencode_server", lambda exe, cwd=None: ("http://127.0.0.1:9", "Basic test"))
    monkeypatch.setattr(llm_eval.urllib.request, "urlopen", fake_urlopen)
    fn = llm_eval.opencode_call_llm("opencode-go/test-model#max")
    out = fn([
        {"role": "system", "content": "follow these rules"},
        {"role": "user", "content": "answer the question"},
    ])
    assert out == '{"action":"refuse","reason":"ok"}'
    assert captured["url"] == "http://127.0.0.1:9/api/experimental/generate/text"
    assert captured["headers"]["Authorization"] == "Basic test"
    assert captured["payload"]["prompt"].count("follow these rules") == 1
    assert captured["payload"]["prompt"].count("answer the question") == 1
    assert captured["payload"]["model"] == {"providerID": "opencode-go", "id": "test-model", "variant": "max"}


def test_run_llm_eval_marks_execution_error(tmp_path):
    from onto_ci.llm_eval import run_llm_eval
    cases_path = tmp_path / "cases.jsonl"
    case = {
        "id": "c1",
        "question": "How many rounds were announced in 2025?",
        "category": "scalar",
        "gold_sql": "SELECT COUNT(*) AS round_count FROM funding_rounds WHERE year = 2025",
    }
    cases_path.write_text(json.dumps(case) + "\n", encoding="utf-8")

    def fake_llm(messages):
        return '{"action":"sql","sql":"SELECT COUNT(*) FROM missing_table"}'

    result = run_llm_eval(
        ONTO, DB, str(cases_path), model="fake-model", call_llm=fake_llm,
        notes_path=NOTES, arms=("schema_only",),
    )
    arm = result["arms"]["schema_only"]
    assert arm["execution_errors"] == 1
    assert arm["schema_errors"] == 1
    assert arm["answer_correct"] == 0
