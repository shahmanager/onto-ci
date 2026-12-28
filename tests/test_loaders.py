import json
import os

import pytest

from onto_ci.loaders import detect_format, load_file

ROOT = os.path.dirname(os.path.dirname(__file__))
UP = os.path.join(ROOT, "fixtures", "upstream")


def test_detect_ossie_yaml():
    p = os.path.join(UP, "sales.ossie.yaml")
    assert detect_format(p) == "ossie"


def test_detect_auto_yaml():
    p = os.path.join(UP, "sales.auto_ontology.yaml")
    assert detect_format(p) == "auto_ontology"


def test_detect_turtle():
    p = os.path.join(UP, "acme-enterprise.ttl")
    assert detect_format(p) == "turtle"


def test_load_ossie_real():
    m = load_file(os.path.join(UP, "sales.ossie.yaml"))
    assert m.source.format == "ossie"
    assert m.source.model_name == "sales"
    assert len(m.datasets) == 2
    assert len(m.fields) == 6
    assert len(m.metrics) == 1
    assert len(m.relationships) == 1
    assert len(m.concepts) == 2


def test_load_auto_real():
    m = load_file(os.path.join(UP, "sales.auto_ontology.yaml"))
    assert m.source.format == "auto_ontology"
    assert len(m.datasets) == 2
    assert len(m.concepts) == 2
    assert len(m.metrics) == 1
    assert m.metrics[0].name == "revenue_per_customer"


def test_load_turtle_real():
    m = load_file(os.path.join(UP, "acme-enterprise.ttl"))
    assert m.source.format == "turtle"
    kinds = [c.kind for c in m.concepts]
    assert "class" in kinds
    assert "property" in kinds
    assert "object-property" in kinds
    assert "concept" in kinds
    assert len(m.relationships) >= 5


def test_autodetect_by_content(tmp_path):
    # ossie json
    p = tmp_path / "x.json"
    p.write_text(json.dumps({"version": "0.3.0.dev0", "name": "m", "datasets": [{"name": "d", "source": "t"}]}))
    assert detect_format(str(p)) == "ossie"
    m = load_file(str(p))
    assert m.source.format == "ossie"


def test_malformed_ossie_does_not_crash(tmp_path):
    p = tmp_path / "bad.yaml"
    p.write_text("not: [valid\n  broken")
    m = load_file(str(p))
    # detect may be ossie; load returns model with no datasets
    assert m is not None


def test_load_ossie_missing_fields(tmp_path):
    p = tmp_path / "m.yaml"
    p.write_text("version: 0.3.0.dev0\nname: m\ndatasets:\n- name: d\n  source: t\n")
    m = load_file(str(p))
    assert len(m.datasets) == 1
    assert m.datasets[0].primary_key == []
