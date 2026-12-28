import os

from onto_ci.diff import diff_models
from onto_ci.loaders import load_file

ROOT = os.path.dirname(os.path.dirname(__file__))
UP = os.path.join(ROOT, "fixtures", "upstream")
SCN = os.path.join(ROOT, "fixtures", "scenarios")


def test_diff_added_removed_changed():
    old = load_file(os.path.join(SCN, "ossie-base.yaml"))
    new = load_file(os.path.join(SCN, "ossie-drifted.yaml"))
    d = diff_models(old, new)
    # metric changed
    assert len(d["metrics"]["changed"]) == 1
    # concept orders changed (mapping/description)
    assert len(d["concepts"]["changed"]) >= 1
    # no added/removed metrics
    assert len(d["metrics"]["added"]) == 0
    assert len(d["metrics"]["removed"]) == 0


def test_diff_fields():
    # create small inline models via loader? use files
    old = load_file(os.path.join(UP, "sales.ossie.yaml"))
    new = load_file(os.path.join(UP, "sales.ossie.yaml"))
    d = diff_models(old, new)
    assert d["fields"]["added"] == []
    assert d["fields"]["removed"] == []
    assert d["fields"]["changed"] == []
