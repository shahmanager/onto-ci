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

    args = parser.parse_args(argv)
    rc = args.func(args)
    sys.exit(rc)


if __name__ == "__main__":
    main()
