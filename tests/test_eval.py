import os

ROOT = os.path.dirname(os.path.dirname(__file__))
ONTO = os.path.join(ROOT, "examples", "northstar", "northstar.ossie.yaml")
DB = os.path.join(ROOT, "examples", "northstar", "northstar.sqlite")
CASES = os.path.join(ROOT, "examples", "northstar", "questions.jsonl")


def test_eval_accuracy():
    from onto_ci.workbench import run_eval
    result = run_eval(ONTO, DB, CASES)
    assert result["ontology"]["total"] == 30
    assert result["ontology"]["correct"] == 30
    assert result["ontology"]["accuracy"] == 1.0
    assert result["schema_only"]["correct"] == 4
    assert result["schema_only"]["refusal_correct"] == 4


def test_eval_cases_count():
    import json
    cases = [json.loads(l) for l in open(CASES, encoding="utf-8") if l.strip()]
    assert len(cases) == 30
    answerable = [c for c in cases if not c.get("expected_refusal")]
    refusals = [c for c in cases if c.get("expected_refusal")]
    assert len(answerable) == 26
    assert len(refusals) == 4