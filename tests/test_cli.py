import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(__file__))
UP = os.path.join(ROOT, "fixtures", "upstream")
PY = os.path.join(ROOT, ".venv", "Scripts", "python.exe")


def run_cli(*args):
    return subprocess.run([PY, "-m", "onto_ci", *args], cwd=ROOT, capture_output=True, text=True)


def test_list_checks_exit():
    r = run_cli("list-checks")
    assert r.returncode == 0
    assert "broken-reference" in r.stdout


def test_check_exit_code_error():
    r = run_cli("check", os.path.join(UP, "sales.ossie.yaml"))
    assert r.returncode == 1


def test_check_auto_exit_code_zero():
    r = run_cli("check", os.path.join(UP, "sales.auto_ontology.yaml"))
    assert r.returncode == 0


def test_check_json_format():
    r = run_cli("check", os.path.join(UP, "sales.auto_ontology.yaml"), "--format", "json")
    assert r.returncode == 0
    import json
    data = json.loads(r.stdout)
    assert "findings" in data
    assert "summary" in data


def test_check_out_file(tmp_path):
    out = tmp_path / "out.txt"
    r = run_cli("check", os.path.join(UP, "sales.auto_ontology.yaml"), "--out", str(out))
    assert r.returncode == 0
    assert out.exists()


def test_diff_command():
    r = run_cli("diff", os.path.join(UP, "sales.ossie.yaml"), os.path.join(UP, "sales.ossie.yaml"))
    assert r.returncode == 0


def test_report_command(tmp_path):
    outdir = tmp_path / "out"
    r = run_cli("report", os.path.join(UP, "sales.ossie.yaml"), "--out-dir", str(outdir))
    assert r.returncode == 0
    assert (outdir / "report.json").exists()
    assert (outdir / "report.md").exists()
    assert (outdir / "graph.mmd").exists()
