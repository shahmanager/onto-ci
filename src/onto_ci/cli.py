"""Command-line interface."""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import List

from .checks import run_all_checks, list_checks, Finding
from .diff import diff_models
from .loaders import load_file
from .model import Model
from .reporters import summary, to_json, to_markdown, to_table, to_mermaid
from .workbench import Workbench, run_eval


def _read_text(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def _load_models(paths: List[str]) -> List[Model]:
    return [load_file(p) for p in paths]


def cmd_check(args):
    models = _load_models(args.files)
    raw_texts = {p: _read_text(p) for p in args.files}
    findings = run_all_checks(models, raw_texts=raw_texts)
    fmt = args.format or "table"
    if fmt == "json":
        out = to_json(models, findings)
    elif fmt == "markdown":
        out = to_markdown(models, findings)
    elif fmt == "mermaid":
        out = to_mermaid(models)
    else:
        out = to_table(models, findings)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(out)
    else:
        print(out)
    s = summary(findings)
    if s["errors"] > 0:
        return 1
    return 0


def cmd_diff(args):
    old = load_file(args.old)
    new = load_file(args.new)
    result = diff_models(old, new)
    if getattr(args, "format", None) == "json":
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    # text
    for section in ("concepts", "fields", "metrics", "relationships"):
        print(f"== {section} ==")
        for kind in ("added", "removed", "changed"):
            items = result[section][kind]
            print(f"  {kind}: {len(items)}")
            for it in items:
                if kind == "changed":
                    name = it.get("name") or it.get("key")
                    print(f"    - {name}")
                else:
                    # try name
                    name = it.get("name")
                    if name is None and "dataset" in it and "name" in it:
                        name = f"{it['dataset']}.{it['name']}"
                    print(f"    - {name}")
    return 0


def cmd_report(args):
    models = _load_models(args.files)
    raw_texts = {p: _read_text(p) for p in args.files}
    findings = run_all_checks(models, raw_texts=raw_texts)
    out_dir = args.out_dir
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "report.json"), "w", encoding="utf-8") as f:
        f.write(to_json(models, findings))
    with open(os.path.join(out_dir, "report.md"), "w", encoding="utf-8") as f:
        f.write(to_markdown(models, findings))
    with open(os.path.join(out_dir, "graph.mmd"), "w", encoding="utf-8") as f:
        f.write(to_mermaid(models))
    print(f"Wrote report.json, report.md, graph.mmd to {out_dir}")
    return 0


def _format_cell(value):
    if isinstance(value, float):
        return f"{value:,.2f}"
    return str(value)


def cmd_ask(args):
    wb = Workbench(args.ontology, args.db)
    try:
        res = wb.ask(args.question)
    finally:
        wb.close()
    if args.json:
        print(json.dumps(res.to_dict(), indent=2, ensure_ascii=False))
    else:
        print(res.answer_text)
        if res.supported and len(res.rows) > 1:
            columns = res.columns
            print(" | ".join(columns))
            for row in res.rows[:10]:
                print(" | ".join(_format_cell(row.get(col, "")) for col in columns))
            if len(res.rows) > 10:
                print(f"... {len(res.rows) - 10} more row(s)")
        if res.generated_sql:
            print(f"SQL: {res.generated_sql}")
        if res.matched_terms:
            terms = ", ".join(f"{t['term']} -> {t['name']}" for t in res.matched_terms)
            print(f"Terms: {terms}")
        if res.refusal_reason:
            print(f"Refusal: {res.refusal_reason}")
    return 0 if res.supported else 1


def cmd_eval(args):
    result = run_eval(args.ontology, args.db, args.cases)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)
    if args.json or args.out:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        for mode in ("ontology", "schema_only"):
            m = result[mode]
            print(f"{mode}: {m['correct']}/{m['total']} accuracy={m['accuracy']}")
    return 0


def cmd_serve(args):
    from .mcp_server import serve_stdio
    serve_stdio(args.ontology, args.db)
    return 0


def cmd_memo(args):
    from .memo import build_memo
    memo = build_memo(args.ontology, args.db)
    out_dir = args.out
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "memo.md"), "w", encoding="utf-8") as f:
        f.write(memo["markdown"])
    with open(os.path.join(out_dir, "memo.json"), "w", encoding="utf-8") as f:
        json.dump(memo, f, indent=2, ensure_ascii=False)
    print(f"Wrote memo.md and memo.json to {out_dir}")
    return 0


def cmd_web(args):
    from .web import make_server
    server = make_server(args.ontology, args.db, eval_path=args.eval, host=args.host, port=args.port)
    print(f"OntoCI Startup Capital Workbench at http://{args.host}:{server.server_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def cmd_llm_eval(args):
    from .llm_eval import render_eval_markdown, run_llm_eval
    result = run_llm_eval(
        args.ontology,
        args.db,
        args.cases,
        model=args.model,
        notes_path=args.notes,
        arms=tuple(args.arms) if args.arms else ("schema_only", "schema_docs", "ontology_grounded"),
        provider=args.provider,
    )
    md = render_eval_markdown(result)
    if args.out_dir:
        os.makedirs(args.out_dir, exist_ok=True)
        with open(os.path.join(args.out_dir, "llm_eval.json"), "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)
        with open(os.path.join(args.out_dir, "llm_eval.md"), "w", encoding="utf-8") as f:
            f.write(md)
        print(f"Wrote llm_eval.json and llm_eval.md to {args.out_dir}")
    for arm, stats in result["arms"].items():
        print(f"{arm}: {stats['correct']}/{stats['total']} accuracy={stats['accuracy']:.2f}")
    return 0


def cmd_list_checks(args):
    for c in list_checks():
        print(f"{c['id']:<32} {c['severity']:<9} {c['description']}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="onto-ci")
    sub = parser.add_subparsers(dest="command", required=True)

    p_check = sub.add_parser("check", help="Check ontology files")
    p_check.add_argument("files", nargs="+")
    p_check.add_argument("--format", choices=["table", "json", "markdown", "mermaid"], default="table")
    p_check.add_argument("--out", default=None)
    p_check.set_defaults(func=cmd_check)

    p_diff = sub.add_parser("diff", help="Diff two ontology files")
    p_diff.add_argument("old")
    p_diff.add_argument("new")
    p_diff.add_argument("--format", choices=["text", "json"], default="text")
    p_diff.set_defaults(func=cmd_diff)

    p_report = sub.add_parser("report", help="Write reports")
    p_report.add_argument("files", nargs="+")
    p_report.add_argument("--out-dir", required=True)
    p_report.set_defaults(func=cmd_report)

    p_list = sub.add_parser("list-checks", help="List checks")
    p_list.set_defaults(func=cmd_list_checks)

    p_ask = sub.add_parser("ask", help="Ask a question")
    p_ask.add_argument("question")
    p_ask.add_argument("--ontology", required=True)
    p_ask.add_argument("--db", required=True)
    p_ask.add_argument("--json", action="store_true")
    p_ask.set_defaults(func=cmd_ask)

    p_eval = sub.add_parser("eval", help="Run eval suite")
    p_eval.add_argument("--ontology", required=True)
    p_eval.add_argument("--db", required=True)
    p_eval.add_argument("--cases", required=True)
    p_eval.add_argument("--json", action="store_true")
    p_eval.add_argument("--out", default=None)
    p_eval.set_defaults(func=cmd_eval)

    p_serve = sub.add_parser("serve", help="Run MCP stdio server")
    p_serve.add_argument("--ontology", required=True)
    p_serve.add_argument("--db", required=True)
    p_serve.set_defaults(func=cmd_serve)

    p_memo = sub.add_parser("memo", help="Build a sourced consulting memo from live queries")
    p_memo.add_argument("--ontology", required=True)
    p_memo.add_argument("--db", required=True)
    p_memo.add_argument("--out", required=True)
    p_memo.set_defaults(func=cmd_memo)

    p_web = sub.add_parser("web", help="Run the local Startup Capital Workbench web UI")
    p_web.add_argument("--ontology", required=True)
    p_web.add_argument("--db", required=True)
    p_web.add_argument("--eval", default=None)
    p_web.add_argument("--host", default="127.0.0.1")
    p_web.add_argument("--port", type=int, default=8765)
    p_web.set_defaults(func=cmd_web)

    p_llm = sub.add_parser("llm-eval", help="Run the three-arm LLM SQL agent eval")
    p_llm.add_argument("--ontology", required=True)
    p_llm.add_argument("--db", required=True)
    p_llm.add_argument("--cases", required=True)
    p_llm.add_argument("--model", required=True)
    p_llm.add_argument("--provider", choices=["openrouter", "opencode"], default="openrouter")
    p_llm.add_argument("--notes", default=None)
    p_llm.add_argument("--arms", action="append", choices=["schema_only", "schema_docs", "ontology_grounded"], default=None)
    p_llm.add_argument("--out-dir", default=None)
    p_llm.set_defaults(func=cmd_llm_eval)

    args = parser.parse_args(argv)
    rc = args.func(args)
    sys.exit(rc)


if __name__ == "__main__":
    main()
