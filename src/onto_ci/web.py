"""Local stdlib web UI for the OntoCI Startup Capital Workbench."""

from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional

from .loaders import load_file
from .memo import build_memo
from .workbench import Workbench


SUGGESTED_QUESTIONS = [
    "What was verified capital in 2025?",
    "What was the median verified round size in 2025?",
    "What was the mega round share in 2025?",
    "What was verified capital by sector in 2025?",
    "Top 5 cities by verified capital in 2025",
    "What was verified capital by stage in 2025?",
    "Top 5 lead investors by round count in 2025",
    "What was revenue by sector in 2025?",
]


def _ontology_payload(ontology_path: str) -> Dict[str, Any]:
    model = load_file(ontology_path)
    metrics = [
        {
            "name": m.name,
            "description": m.description,
            "sql": m.expression_sql,
            "datatype": m.datatype,
            "synonyms": m.synonyms or [],
        }
        for m in model.metrics
    ]
    dimensions = [
        {
            "name": f.name,
            "dataset": f.dataset,
            "description": f.description,
            "expression_sql": f.expression_sql,
            "datatype": f.datatype,
            "synonyms": f.synonyms or [],
        }
        for f in model.fields
    ]
    relationships = [
        {
            "name": r.name,
            "from": r.from_dataset,
            "to": r.to_dataset,
            "cardinality": r.cardinality,
            "description": r.description,
        }
        for r in model.relationships
    ]

    suggested: List[str] = []
    sibling = Path(ontology_path).resolve().parent / "questions.jsonl"
    if sibling.exists():
        try:
            with open(sibling, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    case = json.loads(line)
                    if not case.get("expected_refusal"):
                        suggested.append(case["question"])
                    if len(suggested) >= 8:
                        break
        except Exception:
            suggested = []
    if not suggested:
        suggested = list(SUGGESTED_QUESTIONS)
    return {
        "metrics": metrics,
        "dimensions": dimensions,
        "relationships": relationships,
        "suggested_questions": suggested,
    }


INDEX_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>OntoCI Startup Capital Workbench</title>
<style>
  :root { --ink:#151515; --muted:#5d5d5d; --line:#d9d4c8; --paper:#f5f0e5; --card:#fffdf8; --accent:#174a3d; --accent2:#9a4a1d; }
  * { box-sizing:border-box; }
  body { margin:0; font-family: Georgia, 'Times New Roman', serif; color:var(--ink); background:var(--paper); }
  header { padding:28px 32px 18px; border-bottom:1px solid var(--line); background:linear-gradient(120deg,#e8f0e8,#f7efe2); }
  h1 { margin:0 0 6px; font-size:30px; letter-spacing:-0.02em; }
  header p { margin:0; color:var(--muted); font-size:15px; max-width:900px; }
  nav { display:flex; gap:8px; padding:14px 32px 0; flex-wrap:wrap; }
  nav button { font:inherit; border:1px solid var(--line); background:var(--card); padding:9px 16px; border-radius:999px; cursor:pointer; }
  nav button.active { background:var(--accent); color:#fff; border-color:var(--accent); }
  main { padding:20px 32px 48px; max-width:1280px; }
  .panel { display:none; }
  .panel.active { display:block; }
  .card { background:var(--card); border:1px solid var(--line); border-radius:14px; padding:18px; margin-bottom:16px; }
  .ask-row { display:flex; gap:10px; flex-wrap:wrap; }
  input[type=text] { flex:1 1 420px; font:inherit; padding:12px 14px; border:1px solid var(--line); border-radius:10px; background:#fff; }
  button.go { font:inherit; background:var(--accent); color:#fff; border:0; border-radius:10px; padding:12px 20px; cursor:pointer; }
  .chips { display:flex; flex-wrap:wrap; gap:8px; margin-top:12px; }
  .chip { border:1px solid var(--line); background:#fbf7ee; border-radius:999px; padding:6px 11px; font-size:13px; cursor:pointer; }
  pre { white-space:pre-wrap; word-break:break-word; background:#f8f5ed; border:1px solid var(--line); border-radius:10px; padding:12px; overflow:auto; font-size:13px; }
  table { border-collapse:collapse; width:100%; font-size:14px; background:#fff; }
  th, td { border-bottom:1px solid var(--line); padding:8px 10px; text-align:left; vertical-align:top; }
  th { background:#f0ebdf; }
  .muted { color:var(--muted); font-size:14px; }
  .metric { font-size:28px; font-weight:bold; color:var(--accent); margin:8px 0; }
  .grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(280px,1fr)); gap:14px; }
  code { background:#f0ebdf; padding:2px 5px; border-radius:5px; }
  .error { color:#9a1d1d; }
</style>
</head>
<body>
<header>
  <h1>Startup Capital Workbench</h1>
  <p>Curated ontology, deterministic SQL, three-arm LLM eval, and a sourced consulting memo built on a 5,006 round sample of Indian startup funding.</p>
</header>
<nav>
  <button class="active" data-tab="ask">Ask</button>
  <button data-tab="ontology">Ontology</button>
  <button data-tab="eval">Eval</button>
  <button data-tab="memo">Memo</button>
</nav>
<main>
  <section id="ask" class="panel active">
    <div class="card">
      <div class="ask-row">
        <input id="question" type="text" placeholder="Ask a supported question, for example: What was verified capital in 2025?">
        <button id="askBtn" class="go">Ask</button>
      </div>
      <div id="chips" class="chips"></div>
    </div>
    <div id="answer" class="card muted">Submit a question to see the grounded result, metric definition, filters, and SQL.</div>
  </section>
  <section id="ontology" class="panel">
    <div id="ontologyBody" class="card muted">Loading ontology...</div>
  </section>
  <section id="eval" class="panel">
    <div id="evalBody" class="card muted">Loading eval...</div>
  </section>
  <section id="memo" class="panel">
    <div id="memoBody" class="card muted">Loading memo...</div>
  </section>
</main>
<script>
const $ = (id) => document.getElementById(id);
document.querySelectorAll('nav button').forEach((btn) => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('nav button').forEach((b) => b.classList.remove('active'));
    document.querySelectorAll('.panel').forEach((p) => p.classList.remove('active'));
    btn.classList.add('active');
    $(btn.dataset.tab).classList.add('active');
    if (btn.dataset.tab === 'ontology') loadOntology();
    if (btn.dataset.tab === 'eval') loadEval();
    if (btn.dataset.tab === 'memo') loadMemo();
  });
});
function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
function fmt(v) {
  if (typeof v === 'number') return v.toLocaleString(undefined, {maximumFractionDigits: 2});
  return v;
}
async function loadOntology() {
  const box = $('ontologyBody');
  if (box.dataset.loaded) return;
  const res = await fetch('/api/ontology');
  const data = await res.json();
  const metrics = data.metrics.map((m) => `<tr><td><code>${esc(m.name)}</code></td><td>${esc(m.description)}</td><td><pre>${esc(m.sql)}</pre></td></tr>`).join('');
  const dims = data.dimensions.map((d) => `<tr><td>${esc(d.dataset)}</td><td><code>${esc(d.name)}</code></td><td>${esc(d.description)}</td><td>${esc((d.synonyms || []).join(', '))}</td></tr>`).join('');
  box.className = 'card';
  box.innerHTML = `<h2>Curated metrics</h2><table><tr><th>Metric</th><th>Definition</th><th>SQL</th></tr>${metrics}</table>
    <h2>Dimensions</h2><table><tr><th>Dataset</th><th>Field</th><th>Description</th><th>Synonyms</th></tr>${dims}</table>`;
  box.dataset.loaded = '1';
}
async function loadEval() {
  const box = $('evalBody');
  const res = await fetch('/api/eval');
  const data = await res.json();
  if (!data.available && data.model === undefined) {
    box.className = 'card muted';
    box.innerHTML = 'No LLM eval file is available yet. Run the startup eval script to generate one.';
    return;
  }
  const arms = Object.entries(data.arms || {}).map(([name, s]) =>
    `<tr><td>${esc(name)}</td><td>${s.correct}/${s.total}</td><td>${s.answer_correct}/${s.answer_total}</td><td>${s.refusal_correct}/${s.refusal_total}</td><td>${s.execution_errors}</td><td>${s.wrong_status_filter}</td></tr>`
  ).join('');
  box.className = 'card';
  box.innerHTML = `<h2>Three arm eval</h2><p class="muted">Model: <code>${esc(data.model)}</code></p>
    <table><tr><th>Arm</th><th>Correct</th><th>Answers</th><th>Refusals</th><th>Execution errors</th><th>Wrong status filter</th></tr>${arms}</table>
    <p class="muted">The same questions run through schema_only, schema_docs, and ontology_grounded prompts. Answer grading compares result sets. Refusals are graded separately.</p>`;
}
async function loadMemo() {
  const box = $('memoBody');
  if (box.dataset.loaded) return;
  box.className = 'card muted';
  box.textContent = 'Building memo from live ontology queries...';
  const res = await fetch('/api/memo');
  const data = await res.json();
  box.className = 'card';
  box.innerHTML = `<pre>${esc(data.markdown)}</pre>`;
  box.dataset.loaded = '1';
}
async function ask(q) {
  const question = (q || $('question').value || '').trim();
  if (!question) return;
  $('question').value = question;
  const box = $('answer');
  box.className = 'card muted';
  box.textContent = 'Running grounded query...';
  const res = await fetch('/api/ask', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({question})});
  const data = await res.json();
  if (!res.ok) {
    box.className = 'card error';
    box.textContent = data.error || 'Request failed';
    return;
  }
  box.className = 'card';
  if (!data.supported) {
    box.innerHTML = `<h2>Unsupported question</h2><p>${esc(data.refusal_reason || data.answer_text)}</p>`;
    return;
  }
  const metric = data.metric || {};
  let head = `<div class="metric">${esc(data.answer_text)}</div>`;
  if (metric.name) head += `<p class="muted"><code>${esc(metric.name)}</code>: ${esc(metric.description)}</p><pre>${esc(metric.expression_sql)}</pre>`;
  const filters = (data.filters || []).map((f) => `<code>${esc(f.dimension)} = ${esc(f.value)}</code>`).join(' ');
  let rowsHtml = '';
  if (data.rows && data.rows.length) {
    const cols = Object.keys(data.rows[0]);
    rowsHtml = `<table><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join('')}</tr>` +
      data.rows.map((r) => `<tr>${cols.map((c) => `<td>${esc(fmt(r[c]))}</td>`).join('')}</tr>`).join('') + '</table>';
  }
  box.innerHTML = head + (filters ? `<p>Filters: ${filters}</p>` : '') + `<h3>Rows</h3>${rowsHtml}<h3>Generated SQL</h3><pre>${esc(data.generated_sql)}</pre>`;
}
$('askBtn').addEventListener('click', () => ask());
$('question').addEventListener('keydown', (e) => { if (e.key === 'Enter') ask(); });
fetch('/api/ontology').then((r) => r.json()).then((data) => {
  $('chips').innerHTML = (data.suggested_questions || []).map((q) => `<button class="chip">${esc(q)}</button>`).join('');
  document.querySelectorAll('.chip').forEach((c) => c.addEventListener('click', () => ask(c.textContent)));
});
</script>
</body>
</html>
"""


class WorkbenchHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, server_address, handler_class, ontology_path: str, db_path: str, eval_path: Optional[str]):
        self.ontology_path = ontology_path
        self.db_path = db_path
        self.eval_path = eval_path
        super().__init__(server_address, handler_class)


class WorkbenchHandler(BaseHTTPRequestHandler):
    server: WorkbenchHTTPServer

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, status: int, html: str) -> None:
        body = html.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path == "/":
            self._send_html(200, INDEX_HTML)
            return
        if path == "/api/ontology":
            try:
                self._send_json(200, _ontology_payload(self.server.ontology_path))
            except Exception as exc:
                self._send_json(500, {"error": str(exc)})
            return
        if path == "/api/eval":
            eval_path = self.server.eval_path
            if not eval_path or not os.path.exists(eval_path):
                self._send_json(200, {"available": False})
                return
            try:
                with open(eval_path, "r", encoding="utf-8") as f:
                    payload = json.load(f)
                self._send_json(200, payload)
            except Exception as exc:
                self._send_json(500, {"available": False, "error": str(exc)})
            return
        if path == "/api/memo":
            try:
                self._send_json(200, build_memo(self.server.ontology_path, self.server.db_path))
            except Exception as exc:
                self._send_json(500, {"error": str(exc)})
            return
        self._send_json(404, {"error": "Not found"})

    def do_POST(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path != "/api/ask":
            self._send_json(404, {"error": "Not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b""
            payload = json.loads(raw.decode("utf-8")) if raw else {}
        except Exception:
            self._send_json(400, {"error": "Invalid JSON body"})
            return
        if not isinstance(payload, dict):
            self._send_json(400, {"error": "JSON body must be an object"})
            return
        question = str(payload.get("question", "")).strip()
        if not question:
            self._send_json(400, {"error": "Question is required"})
            return
        wb = Workbench(self.server.ontology_path, self.server.db_path)
        try:
            result = wb.ask(question).to_dict()
        except Exception as exc:
            self._send_json(500, {"error": str(exc)})
            return
        finally:
            wb.close()
        self._send_json(200, result)


def make_server(
    ontology_path: str,
    db_path: str,
    eval_path: Optional[str] = None,
    host: str = "127.0.0.1",
    port: int = 8765,
) -> WorkbenchHTTPServer:
    return WorkbenchHTTPServer((host, port), WorkbenchHandler, ontology_path, db_path, eval_path)
