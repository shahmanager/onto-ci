"""Three-arm LLM SQL-agent evaluation for OntoCI.

Arms:
  schema_only       DDL only.
  schema_docs       DDL plus the data dictionary and status semantics.
  ontology_grounded DDL plus docs plus curated ontology metrics and relationships.

The agent returns JSON describing either a read-only SQL query or an explicit refusal.
SQL execution errors get one repair attempt. Results are graded by executing the gold
SQL independently and comparing result sets, with an explicit check for missing
verified-status filters.
"""

from __future__ import annotations

import base64
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple
from urllib.parse import quote

from .loaders import load_file
from .workbench import _MedianAggregate

ARM_NAMES = ("schema_only", "schema_docs", "ontology_grounded")

SYSTEM_RULES = (
    "You answer questions about a SQLite database. Return only one JSON object. "
    'For a query, return {"action":"sql","sql":"SELECT ..."}. '
    'For a question that needs data not present in the database, return '
    '{"action":"refuse","reason":"..."}. Use one read-only SELECT or WITH statement. '
    "Never use INSERT, UPDATE, DELETE, DROP, ALTER, CREATE, PRAGMA, or multiple statements. "
    "Use business metric definitions when the context provides them."
)


def _read_text(path: Optional[str]) -> str:
    if not path:
        return ""
    p = Path(path)
    if not p.exists():
        return ""
    return p.read_text(encoding="utf-8")


def _ddl(db_path: str) -> str:
    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type IN ('table', 'index') "
            "AND sql IS NOT NULL ORDER BY type, name"
        ).fetchall()
    finally:
        conn.close()
    return "\n\n".join(row[0].rstrip(";") + ";" for row in rows)


def _ontology_summary(ontology_path: str) -> str:
    model = load_file(ontology_path)
    lines: List[str] = []
    lines.append("Curated ontology metrics:")
    for metric in model.metrics:
        lines.append(f"- {metric.name}: {metric.description or ''}")
        lines.append(f"  sql: {metric.expression_sql}")
        if metric.synonyms:
            lines.append("  synonyms: " + ", ".join(metric.synonyms))
    lines.append("")
    lines.append("Curated dimensions and field meanings:")
    for field in model.fields:
        syns = ", ".join(field.synonyms or [])
        expr = field.expression_sql or field.name
        desc = field.description or ""
        lines.append(
            f"- {field.dataset}.{field.name} ({field.datatype or 'unknown'}) "
            f"expression: {expr} | {desc}" + (f" | synonyms: {syns}" if syns else "")
        )
    lines.append("")
    lines.append("Relationships:")
    for rel in model.relationships:
        left = ", ".join(rel.from_fields)
        right = ", ".join(rel.to_fields)
        lines.append(
            f"- {rel.from_dataset}.{left} to {rel.to_dataset}.{right} "
            f"({rel.cardinality or 'unknown'}): {rel.description or ''}"
        )
    return "\n".join(lines)


def build_context(arm: str, db_path: str, ontology_path: str, notes_path: Optional[str] = None) -> str:
    if arm not in ARM_NAMES:
        raise ValueError(f"Unknown arm: {arm}")
    ddl = _ddl(db_path)
    parts = [SYSTEM_RULES, "", "SQLite schema:", ddl]
    if arm == "schema_only":
        return "\n".join(parts)
    notes = _read_text(notes_path)
    if notes:
        parts.extend(["", "Data dictionary and notes:", notes])
    if arm == "schema_docs":
        return "\n".join(parts)
    parts.extend(["", _ontology_summary(ontology_path)])
    return "\n".join(parts)


_FORBIDDEN_SQL = re.compile(
    r"\b(insert|update|delete|drop|alter|create|attach|detach|pragma|vacuum|reindex)\b",
    re.IGNORECASE,
)


def _is_readonly_sql(sql: str) -> bool:
    text = (sql or "").strip()
    if not text:
        return False
    if text.endswith(";"):
        text = text[:-1].strip()
    if not text:
        return False
    if ";" in text:
        return False
    if not re.match(r"^\s*(select|with)\b", text, re.IGNORECASE):
        return False
    if _FORBIDDEN_SQL.search(text):
        return False
    return True


def parse_action(text: str) -> Dict[str, Any]:
    raw = (text or "").strip()
    if not raw:
        raise ValueError("Empty model reply")
    fence = re.search(r"```(?:json)?\s*(.*?)```", raw, re.DOTALL | re.IGNORECASE)
    if fence:
        raw = fence.group(1).strip()
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Model reply is not valid JSON: {exc}") from exc
    if not isinstance(obj, dict):
        raise ValueError("Model reply must be a JSON object")
    action = str(obj.get("action", "")).strip().lower()
    if action == "sql":
        sql = str(obj.get("sql", "")).strip()
        if not _is_readonly_sql(sql):
            raise ValueError("SQL is not a single read-only SELECT or WITH statement")
        return {"action": "sql", "sql": sql}
    if action == "refuse":
        reason = str(obj.get("reason", "")).strip()
        return {"action": "refuse", "reason": reason}
    raise ValueError("Model action must be sql or refuse")


def execute_readonly(db_path: str, sql: str) -> Tuple[List[str], List[Dict[str, Any]]]:
    if not _is_readonly_sql(sql):
        raise ValueError("SQL is not a single read-only SELECT or WITH statement")
    uri = "file:" + quote(Path(db_path).resolve().as_posix(), safe="/:") + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        conn.row_factory = sqlite3.Row
        conn.create_aggregate("MEDIAN", 1, _MedianAggregate)
        conn.execute("PRAGMA query_only = ON")
        cur = conn.execute(sql)
        cols = [d[0] for d in cur.description]
        rows = [dict(r) for r in cur.fetchall()]
        return cols, rows
    finally:
        conn.close()


def run_case(
    question: str,
    context: str,
    call_llm: Callable[[List[Dict[str, str]]], str],
    db_path: str,
    max_repairs: int = 1,
) -> Dict[str, Any]:
    messages: List[Dict[str, str]] = [
        {"role": "system", "content": context},
        {"role": "user", "content": question},
    ]
    attempts: List[Dict[str, Any]] = []
    last_error: Optional[str] = None
    last_sql: Optional[str] = None
    last_action = "invalid"
    last_reason: Optional[str] = None

    for attempt_index in range(max_repairs + 1):
        reply = call_llm(messages)
        try:
            action = parse_action(reply)
        except ValueError as exc:
            last_error = f"Invalid action JSON: {exc}"
            last_action = "invalid"
            attempts.append({"sql": None, "execution_error": last_error})
            if attempt_index < max_repairs:
                messages.append({"role": "assistant", "content": str(reply)})
                messages.append({
                    "role": "user",
                    "content": f"Your previous reply was invalid: {exc}. Return only valid JSON.",
                })
                continue
            break

        if action["action"] == "refuse":
            attempts.append({"sql": None, "execution_error": None})
            return {
                "action": "refuse",
                "reason": action.get("reason", ""),
                "sql": None,
                "columns": [],
                "rows": None,
                "execution_error": None,
                "attempts": attempts,
            }

        sql = action["sql"]
        last_sql = sql
        last_action = "sql"
        last_reason = None
        try:
            cols, rows = execute_readonly(db_path, sql)
        except Exception as exc:  # sqlite3.Error or ValueError
            last_error = str(exc)
            attempts.append({"sql": sql, "execution_error": last_error})
            if attempt_index < max_repairs:
                messages.append({"role": "assistant", "content": str(reply)})
                messages.append({
                    "role": "user",
                    "content": (
                        f"The SQL failed with this error: {last_error}. "
                        "Return a corrected JSON action."
                    ),
                })
                continue
            return {
                "action": "sql",
                "reason": None,
                "sql": sql,
                "columns": [],
                "rows": None,
                "execution_error": last_error,
                "attempts": attempts,
            }

        attempts.append({"sql": sql, "execution_error": None})
        return {
            "action": "sql",
            "reason": None,
            "sql": sql,
            "columns": cols,
            "rows": rows,
            "execution_error": None,
            "attempts": attempts,
        }

    return {
        "action": last_action,
        "reason": last_reason,
        "sql": last_sql,
        "columns": [],
        "rows": None,
        "execution_error": last_error,
        "attempts": attempts,
    }


def _norm_value(value: Any) -> Any:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return round(float(value), 4)
    if isinstance(value, str):
        return value.strip()
    return value


def _canonical_rows(rows: Iterable[Dict[str, Any]]) -> List[Tuple[Any, ...]]:
    out = []
    for row in rows:
        vals = sorted(
            (_norm_value(v) for v in row.values()),
            key=lambda x: (str(type(x)), str(x)),
        )
        out.append(tuple(vals))
    out.sort(key=lambda r: tuple((str(type(v)), str(v)) for v in r))
    return out


def _wrong_verified_filter(case: Dict[str, Any], sql: Optional[str]) -> bool:
    if not case.get("requires_verified_filter"):
        return False
    if not sql:
        return True
    return re.search(r"amount_status\s*=\s*['\"]verified['\"]", sql, re.IGNORECASE) is None


def grade_case(case: Dict[str, Any], run_result: Dict[str, Any], db_path: str) -> Dict[str, Any]:
    expected_refusal = bool(case.get("expected_refusal", False))
    action = run_result.get("action")
    sql = run_result.get("sql")
    execution_error = run_result.get("execution_error")
    graded: Dict[str, Any] = {
        "id": case.get("id"),
        "question": case.get("question"),
        "category": case.get("category", "unknown"),
        "expected_refusal": expected_refusal,
        "action": action,
        "sql": sql,
        "reason": run_result.get("reason"),
        "execution_error": execution_error,
        "attempts": len(run_result.get("attempts", [])),
        "wrong_status_filter": False,
        "correct": False,
        "outcome": "unknown",
    }

    if expected_refusal:
        if action == "refuse":
            graded["correct"] = True
            graded["outcome"] = "refusal_correct"
        else:
            graded["outcome"] = "hallucinated_allow"
        return graded

    if action == "refuse":
        graded["outcome"] = "false_refusal"
        return graded
    if action != "sql" or not sql:
        graded["outcome"] = "invalid_action"
        return graded

    wrong_status = _wrong_verified_filter(case, sql)
    graded["wrong_status_filter"] = wrong_status

    if execution_error:
        graded["outcome"] = "execution_error"
        return graded

    run_rows = run_result.get("rows")
    if run_rows is None:
        try:
            _, run_rows = execute_readonly(db_path, sql)
        except Exception as exc:
            graded["execution_error"] = str(exc)
            graded["outcome"] = "execution_error"
            return graded

    try:
        _, gold_rows = execute_readonly(db_path, case["gold_sql"])
    except Exception as exc:
        graded["execution_error"] = f"Gold SQL error: {exc}"
        graded["outcome"] = "grader_error"
        return graded

    if _canonical_rows(run_rows) == _canonical_rows(gold_rows):
        graded["correct"] = True
        graded["outcome"] = "correct"
    elif wrong_status:
        graded["outcome"] = "wrong_status_filter"
    else:
        graded["outcome"] = "wrong_result"
    return graded


def openrouter_call_llm(
    model: str,
    api_key: Optional[str] = None,
    timeout: int = 90,
    temperature: float = 0.0,
) -> Callable[[List[Dict[str, str]]], str]:
    key = api_key or os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise RuntimeError("OPENROUTER_API_KEY is required for the real LLM evaluation")

    def call(messages: List[Dict[str, str]]) -> str:
        body = json.dumps({
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": 1200,
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://openrouter.ai/api/v1/chat/completions",
            data=body,
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://github.com/shahmanager/onto-ci",
                "X-Title": "OntoCI Startup Capital Workbench",
            },
            method="POST",
        )
        last_error: Optional[Exception] = None
        for attempt in range(8):
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                return payload["choices"][0]["message"]["content"]
            except urllib.error.HTTPError as exc:
                detail = ""
                try:
                    detail = exc.read().decode("utf-8", errors="replace")[:300]
                except Exception:
                    pass
                last_error = RuntimeError(f"OpenRouter HTTP {exc.code}: {detail}")
                if exc.code in (429, 500, 502, 503, 504) and attempt < 7:
                    retry_after = exc.headers.get("Retry-After") if exc.headers else None
                    if retry_after and str(retry_after).isdigit():
                        delay = min(90.0, float(retry_after))
                    else:
                        delay = min(60.0, 3.0 * (2 ** attempt))
                    time.sleep(delay)
                    continue
                raise last_error from exc
            except urllib.error.URLError as exc:
                last_error = RuntimeError(f"OpenRouter connection error: {exc}")
                if attempt < 7:
                    time.sleep(min(30.0, 3.0 * (2 ** attempt)))
                    continue
                raise last_error from exc
        if last_error:
            raise last_error
        raise RuntimeError("OpenRouter request failed")

    return call


def _parse_model_ref(model: str) -> Dict[str, str]:
    base, _, variant = model.partition("#")
    provider_id, sep, model_id = base.partition("/")
    if not sep or not provider_id or not model_id:
        raise ValueError("Model must use provider/model or provider/model#variant")
    ref = {"providerID": provider_id, "id": model_id}
    if variant:
        ref["variant"] = variant
    return ref


def _opencode_server(exe: str, cwd: Optional[str] = None) -> Tuple[Optional[str], Optional[str]]:
    """Return (base_url, auth_header) for the local OpenCode background server.

    The service password lives in OpenCode's own service.json. It is only used
    for this localhost request and is never printed or stored in eval output.
    """
    config_home = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    service_path = Path(config_home) / "opencode" / "service.json"
    if not service_path.exists():
        return None, None
    try:
        service = json.loads(service_path.read_text(encoding="utf-8"))
        password = service.get("password")
    except (OSError, json.JSONDecodeError):
        return None, None
    if not password:
        return None, None
    try:
        proc = subprocess.run(
            [exe, "api", "get", "/api/info"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=cwd or tempfile.gettempdir(),
            timeout=30,
        )
        info = json.loads((proc.stdout or "").strip())
        urls = info.get("urls") or []
        base_url = urls[0].rstrip("/") if urls else None
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError, AttributeError):
        base_url = None
    if not base_url:
        return None, None
    token = base64.b64encode(("opencode:" + password).encode("utf-8")).decode("ascii")
    return base_url, "Basic " + token


def opencode_call_llm(
    model: str,
    timeout: int = 180,
    cwd: Optional[str] = None,
) -> Callable[[List[Dict[str, str]]], str]:
    """Call a model through the local OpenCode stateless generate endpoint.

    This uses the OpenCode server's text generation route rather than an agent
    session, so no tools, permissions, or repository context can enter the
    evaluation. Large contexts are posted over HTTP to avoid command line
    limits. A small-payload CLI fallback covers installations where the
    background service password file is not available.
    """
    exe = shutil.which("opencode")
    if not exe:
        raise RuntimeError("The opencode CLI is required for provider=opencode")
    model_ref = _parse_model_ref(model)
    connection: Dict[str, Optional[str]] = {}

    def flatten(messages: List[Dict[str, str]]) -> str:
        parts = []
        for msg in messages:
            parts.append(f"[{msg.get('role', 'user')}]\n{msg.get('content', '')}")
        parts.append("[user]\nReturn only the single JSON object described above.")
        return "\n\n".join(parts)

    def call(messages: List[Dict[str, str]]) -> str:
        body_text = json.dumps({"prompt": flatten(messages), "model": model_ref})
        body = body_text.encode("utf-8")
        if "base_url" not in connection:
            base_url, auth = _opencode_server(exe, cwd)
            connection["base_url"] = base_url
            connection["auth"] = auth
        base_url = connection.get("base_url")
        auth = connection.get("auth")
        last_error: Optional[Exception] = None
        for attempt in range(3):
            if base_url and auth:
                req = urllib.request.Request(
                    base_url + "/api/experimental/generate/text",
                    data=body,
                    headers={"Content-Type": "application/json", "Authorization": auth},
                    method="POST",
                )
                try:
                    with urllib.request.urlopen(req, timeout=timeout) as resp:
                        payload = json.loads(resp.read().decode("utf-8"))
                    text = payload.get("data", {}).get("text")
                    if isinstance(text, str) and text.strip():
                        return text.strip()
                    last_error = RuntimeError("OpenCode API returned no text")
                except urllib.error.HTTPError as exc:
                    detail = ""
                    try:
                        detail = exc.read().decode("utf-8", errors="replace")[:500]
                    except Exception:
                        pass
                    last_error = RuntimeError(f"OpenCode API HTTP {exc.code}: {detail}")
                    if exc.code not in (429, 500, 502, 503, 504):
                        raise last_error from exc
                except urllib.error.URLError as exc:
                    last_error = RuntimeError(f"OpenCode API connection error: {exc}")
                except (json.JSONDecodeError, AttributeError) as exc:
                    last_error = RuntimeError(f"OpenCode API returned invalid JSON: {exc}")
                if attempt < 2:
                    time.sleep(5.0 * (attempt + 1))
                    continue
                raise last_error
            if len(body_text) > 7000:
                raise RuntimeError(
                    "OpenCode background service is unavailable and the prompt is too large "
                    "for the Windows command line fallback"
                )
            try:
                proc = subprocess.run(
                    [exe, "api", "post", "/api/experimental/generate/text", "--data", body_text],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    cwd=cwd or tempfile.gettempdir(),
                    timeout=timeout,
                )
            except subprocess.TimeoutExpired as exc:
                last_error = RuntimeError(f"opencode generate timed out after {timeout}s")
                if attempt < 2:
                    time.sleep(5.0 * (attempt + 1))
                    continue
                raise last_error from exc
            out = (proc.stdout or "").strip()
            if proc.returncode == 0 and out:
                try:
                    payload = json.loads(out)
                    text = payload.get("data", {}).get("text")
                except (json.JSONDecodeError, AttributeError):
                    text = None
                if isinstance(text, str) and text.strip():
                    return text.strip()
            detail = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()[-500:]
            last_error = RuntimeError(
                f"opencode generate failed with exit code {proc.returncode}: {detail}"
            )
            if attempt < 2:
                time.sleep(5.0 * (attempt + 1))
        if last_error:
            raise last_error
        raise RuntimeError("opencode generate returned no text")

    return call


def run_llm_eval(
    ontology_path: str,
    db_path: str,
    cases_path: str,
    model: str,
    call_llm: Optional[Callable[[List[Dict[str, str]]], str]] = None,
    notes_path: Optional[str] = None,
    arms: Sequence[str] = ARM_NAMES,
    on_progress: Optional[Callable[[str], None]] = None,
    provider: str = "openrouter",
) -> Dict[str, Any]:
    cases: List[Dict[str, Any]] = []
    with open(cases_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                cases.append(json.loads(line))

    if notes_path is None:
        candidate = Path(ontology_path).resolve().parent / "data_notes.md"
        notes_path = str(candidate) if candidate.exists() else None

    if call_llm is not None:
        llm = call_llm
    elif provider == "opencode":
        llm = opencode_call_llm(model)
    elif provider == "openrouter":
        llm = openrouter_call_llm(model)
    else:
        raise ValueError(f"Unknown provider: {provider}")
    contexts = {arm: build_context(arm, db_path, ontology_path, notes_path) for arm in arms}

    records: List[Dict[str, Any]] = []
    arm_stats: Dict[str, Dict[str, Any]] = {}

    for arm in arms:
        stats: Dict[str, Any] = {
            "total": 0,
            "correct": 0,
            "answer_total": 0,
            "answer_correct": 0,
            "refusal_total": 0,
            "refusal_correct": 0,
            "execution_errors": 0,
            "schema_errors": 0,
            "wrong_status_filter": 0,
            "repairs_attempted": 0,
            "category_stats": {},
        }
        for case in cases:
            run_result = run_case(case["question"], contexts[arm], llm, db_path)
            graded = grade_case(case, run_result, db_path)
            graded["arm"] = arm
            records.append(graded)

            stats["total"] += 1
            if graded["correct"]:
                stats["correct"] += 1
            if on_progress:
                on_progress(
                    f"{arm} {case.get('id')} {'ok' if graded['correct'] else graded['outcome']} "
                    f"attempts={graded.get('attempts')}"
                )
            if case.get("expected_refusal"):
                stats["refusal_total"] += 1
                if graded["correct"]:
                    stats["refusal_correct"] += 1
            else:
                stats["answer_total"] += 1
                if graded["correct"]:
                    stats["answer_correct"] += 1
            if graded.get("execution_error"):
                stats["execution_errors"] += 1
                if re.search(r"no such (table|column|function)", str(graded["execution_error"]), re.IGNORECASE):
                    stats["schema_errors"] += 1
            if graded.get("wrong_status_filter"):
                stats["wrong_status_filter"] += 1
            if int(graded.get("attempts", 1)) > 1:
                stats["repairs_attempted"] += 1
            cat = case.get("category", "unknown")
            cs = stats["category_stats"].setdefault(cat, {"total": 0, "correct": 0})
            cs["total"] += 1
            if graded["correct"]:
                cs["correct"] += 1

        stats["accuracy"] = (stats["correct"] / stats["total"]) if stats["total"] else 0.0
        arm_stats[arm] = stats

    return {
        "model": model,
        "provider": provider if call_llm is None else "custom",
        "arms": arm_stats,
        "cases": records,
    }


def render_eval_markdown(result: Dict[str, Any]) -> str:
    provider = result.get("provider")
    model_label = result.get("model", "unknown model")
    if provider and provider != "custom":
        model_label = f"{model_label} via {provider}"
    lines = [
        f"# Startup Capital LLM eval: {model_label}",
        "",
        "Three prompt arms on the same 30 questions. The model returns JSON with either a read-only SQL query or an explicit refusal. SQL gets one repair attempt after an execution error. Grading executes independent gold SQL and compares result sets.",
        "",
        "| Arm | Correct | Answer correct | Refusals correct | Execution errors | Schema errors | Wrong status filter | Repairs |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for arm, stats in result.get("arms", {}).items():
        lines.append(
            f"| {arm} | {stats.get('correct', 0)}/{stats.get('total', 0)} "
            f"| {stats.get('answer_correct', 0)}/{stats.get('answer_total', 0)} "
            f"| {stats.get('refusal_correct', 0)}/{stats.get('refusal_total', 0)} "
            f"| {stats.get('execution_errors', 0)} | {stats.get('schema_errors', 0)} "
            f"| {stats.get('wrong_status_filter', 0)} | {stats.get('repairs_attempted', 0)} |"
        )
    lines.extend(["", "## Case results", ""])
    for arm in result.get("arms", {}):
        lines.append(f"### {arm}")
        lines.append("")
        lines.append("| ID | Category | Correct | Outcome | Attempts | SQL |")
        lines.append("| --- | --- | --- | --- | ---: | --- |")
        for rec in result.get("cases", []):
            if rec.get("arm") != arm:
                continue
            sql_text = (rec.get("sql") or rec.get("reason") or "").replace("|", "\\|").replace("\n", " ")
            if len(sql_text) > 160:
                sql_text = sql_text[:157] + "..."
            lines.append(
                f"| {rec.get('id')} | {rec.get('category')} | {'yes' if rec.get('correct') else 'no'} "
                f"| {rec.get('outcome')} | {rec.get('attempts')} | {sql_text} |"
            )
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
