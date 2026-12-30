import json
import os
import subprocess
import sys
import threading
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(__file__))
BASE = os.path.join(ROOT, "examples", "startup_capital")
DB = os.path.join(BASE, "startup_capital.sqlite")
ONTO = os.path.join(BASE, "startup_capital.ossie.yaml")


def test_build_memo_uses_live_queries():
    from onto_ci.memo import build_memo
    memo = build_memo(ONTO, DB)
    md = memo["markdown"]
    assert "# Indian startup capital in 2025" in md
    assert "Fintech" in md
    assert "5,006" in md
    assert "70.9%" in md
    assert "Enrission India Capital" in md
    assert "Rainmatter" in md
    assert "384 announced rounds" in md
    assert "CC BY-NC 4.0" in md
    assert "Evidence appendix" in md
    assert "SQL" in md
    assert "\u2014" not in md
    assert len(memo["queries"]) >= 10
    assert all(q["supported"] for q in memo["queries"])
    assert all(q["generated_sql"] for q in memo["queries"])


def test_memo_cli_writes_outputs(tmp_path):
    r = subprocess.run(
        [sys.executable, "-m", "onto_ci", "memo", "--ontology", ONTO, "--db", DB, "--out", str(tmp_path)],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "memo.md").exists()
    assert (tmp_path / "memo.json").exists()
    data = json.loads((tmp_path / "memo.json").read_text(encoding="utf-8"))
    assert data["markdown"] == (tmp_path / "memo.md").read_text(encoding="utf-8")


def _get(url):
    with urllib.request.urlopen(url, timeout=10) as resp:
        return resp.status, resp.read().decode("utf-8")


def _post(url, payload):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def test_web_server_endpoints(tmp_path):
    from onto_ci.web import make_server
    eval_path = tmp_path / "eval.json"
    eval_path.write_text(json.dumps({"model": "fake", "arms": {}, "cases": []}), encoding="utf-8")
    server = make_server(ONTO, DB, eval_path=str(eval_path), host="127.0.0.1", port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        status, html = _get(base + "/")
        assert status == 200
        assert "Startup Capital Workbench" in html
        assert "schema_only" in html or "Eval" in html

        status, body = _get(base + "/api/ontology")
        ont = json.loads(body)
        assert any(m["name"] == "verified_capital_usd" for m in ont["metrics"])
        assert any(d["name"] == "sector_name" for d in ont["dimensions"])
        assert len(ont["suggested_questions"]) >= 5

        status, body = _post(base + "/api/ask", {"question": "What was verified capital in 2025?"})
        assert status == 200
        assert body["supported"] is True
        assert body["rows"][0]["verified_capital_usd"] == 7137634000.0
        assert body["metric"]["name"] == "verified_capital_usd"
        assert body["generated_sql"]

        status, body = _post(base + "/api/ask", {"question": ""})
        assert status == 400

        status, body = _get(base + "/api/eval")
        assert json.loads(body)["model"] == "fake"

        status, body = _get(base + "/api/memo")
        memo = json.loads(body)
        assert "Indian startup capital in 2025" in memo["markdown"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_web_eval_endpoint_handles_missing_file():
    from onto_ci.web import make_server
    server = make_server(ONTO, DB, eval_path=None, host="127.0.0.1", port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, body = _get(f"http://127.0.0.1:{server.server_port}/api/eval")
        assert status == 200
        assert json.loads(body)["available"] is False
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
