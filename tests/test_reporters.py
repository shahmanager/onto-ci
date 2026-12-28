import os

from onto_ci.loaders import load_file
from onto_ci.checks import run_all_checks
from onto_ci.reporters import to_json, to_markdown, to_table, to_mermaid

ROOT = os.path.dirname(os.path.dirname(__file__))
UP = os.path.join(ROOT, "fixtures", "upstream")


def test_reporters_basic():
    models = [load_file(os.path.join(UP, "acme-enterprise.ttl"))]
    raw = {os.path.join(UP, "acme-enterprise.ttl"): open(os.path.join(UP, "acme-enterprise.ttl"), encoding="utf-8").read()}
    findings = run_all_checks(models, raw_texts=raw)
    j = to_json(models, findings)
    assert "findings" in j
    m = to_markdown(models, findings)
    assert "# OntoCI Report" in m
    t = to_table(models, findings)
    assert "OntoCI:" in t
    g = to_mermaid(models)
    assert "graph TD" in g
    assert "-->" in g
