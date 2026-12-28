import os

import pytest

from onto_ci.checks import run_all_checks, list_checks
from onto_ci.loaders import load_file

ROOT = os.path.dirname(os.path.dirname(__file__))
UP = os.path.join(ROOT, "fixtures", "upstream")
SCN = os.path.join(ROOT, "fixtures", "scenarios")


def _run(paths):
    models = [load_file(p) for p in paths]
    raw = {p: open(p, encoding="utf-8").read() for p in paths}
    return run_all_checks(models, raw_texts=raw)


def test_list_checks_count():
    checks = list_checks()
    assert len(checks) == 12
    ids = {c["id"] for c in checks}
    assert "broken-reference" in ids
    assert "metric-conflict" in ids


def test_real_ossie_findings():
    findings = _run([os.path.join(UP, "sales.ossie.yaml")])
    ids = [f.check for f in findings]
    assert "nonportable-only" in ids
    assert "relationship-cardinality-missing" in ids
    assert "broken-reference" in ids


def test_real_auto_no_findings():
    findings = _run([os.path.join(UP, "sales.auto_ontology.yaml")])
    assert findings == []


def test_real_ttl_findings():
    findings = _run([os.path.join(UP, "acme-enterprise.ttl")])
    ids = [f.check for f in findings]
    assert "lossy-owl-construct" in ids
    assert "unmapped-concept" in ids
    assert "disconnected-concept" in ids


def test_drift_scenario():
    findings = _run([os.path.join(SCN, "ossie-base.yaml"), os.path.join(SCN, "ossie-drifted.yaml")])
    ids = [f.check for f in findings]
    assert "metric-conflict" in ids
    assert "concept-conflict" in ids


def test_missing_root_raw(tmp_path):
    p = tmp_path / "m.yaml"
    p.write_text("datasets: []\n", encoding="utf-8")
    findings = _run([str(p)])
    ids = [f.check for f in findings]
    assert "missing-root" in ids


def test_duplicate_definition(tmp_path):
    p = tmp_path / "m.yaml"
    p.write_text(
        "version: 0.3.0.dev0\nname: m\ndatasets:\n"
        "- name: d\n  source: t\n  fields:\n  - name: x\n    expression:\n      sql: x\n  - name: x\n    expression:\n      sql: y\n",
        encoding="utf-8",
    )
    findings = _run([str(p)])
    ids = [f.check for f in findings]
    assert "duplicate-definition" in ids


def test_unknown_datatype(tmp_path):
    p = tmp_path / "m.yaml"
    p.write_text(
        "version: 0.3.0.dev0\nname: m\ndatasets:\n"
        "- name: d\n  source: t\n  fields:\n  - name: x\n    datatype: FooBar\n    expression:\n      sql: x\n",
        encoding="utf-8",
    )
    findings = _run([str(p)])
    ids = [f.check for f in findings]
    assert "unknown-datatype" in ids


def test_nonportable_only_positive(tmp_path):
    p = tmp_path / "m.yaml"
    p.write_text(
        "version: 0.3.0.dev0\nname: m\ndatasets:\n"
        "- name: d\n  source: t\n  fields:\n  - name: x\n    expression:\n      nonportable_dialects:\n      - dialect: X\n        expression: x\n",
        encoding="utf-8",
    )
    findings = _run([str(p)])
    ids = [f.check for f in findings]
    assert "nonportable-only" in ids


def test_nonportable_only_negative(tmp_path):
    p = tmp_path / "m.yaml"
    p.write_text(
        "version: 0.3.0.dev0\nname: m\ndatasets:\n"
        "- name: d\n  source: t\n  fields:\n  - name: x\n    expression:\n      sql: x\n",
        encoding="utf-8",
    )
    findings = _run([str(p)])
    ids = [f.check for f in findings]
    assert "nonportable-only" not in ids


def test_missing_primary_key(tmp_path):
    p = tmp_path / "m.yaml"
    p.write_text(
        "version: 0.3.0.dev0\nname: m\ndatasets:\n"
        "- name: d\n  source: t\n  fields:\n  - name: x\n    expression:\n      sql: x\n",
        encoding="utf-8",
    )
    findings = _run([str(p)])
    ids = [f.check for f in findings]
    assert "missing-primary-key" in ids


def test_broken_reference_relationship(tmp_path):
    p = tmp_path / "m.yaml"
    p.write_text(
        "version: 0.3.0.dev0\nname: m\ndatasets:\n"
        "- name: d\n  source: t\n  fields:\n  - name: x\n    expression:\n      sql: x\n"
        "relationships:\n- name: r\n  from: d\n  to: missing\n  from_columns: [x]\n  to_columns: [x]\n",
        encoding="utf-8",
    )
    findings = _run([str(p)])
    ids = [f.check for f in findings]
    assert "broken-reference" in ids


def test_metric_conflict_positive(tmp_path):
    p1 = tmp_path / "a.yaml"
    p2 = tmp_path / "b.yaml"
    base = "version: 0.3.0.dev0\nname: m\ndatasets:\n- name: d\n  source: t\n  fields:\n  - name: x\n    expression:\n      sql: x\nmetrics:\n- name: m1\n  expression:\n    sql: SUM(x)\n"
    p1.write_text(base, encoding="utf-8")
    p2.write_text(base.replace("SUM(x)", "AVG(x)"), encoding="utf-8")
    findings = _run([str(p1), str(p2)])
    ids = [f.check for f in findings]
    assert "metric-conflict" in ids


def test_concept_conflict_positive(tmp_path):
    p1 = tmp_path / "a.yaml"
    p2 = tmp_path / "b.yaml"
    p1.write_text(
        "version: 0.3.0.dev0\nname: m\ndatasets:\n- name: orders\n  source: analytics.orders\n  description: Orders\n",
        encoding="utf-8",
    )
    p2.write_text(
        "version: 0.3.0.dev0\nname: m2\ndatasets:\n- name: orders\n  source: analytics.orders_v2\n  description: Sales orders\n",
        encoding="utf-8",
    )
    findings = _run([str(p1), str(p2)])
    ids = [f.check for f in findings]
    assert "concept-conflict" in ids
