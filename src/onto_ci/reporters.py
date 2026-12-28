"""Report rendering."""

from __future__ import annotations

import json
from typing import Any, Dict, List

from .checks import Finding


def summary(findings: List[Finding]) -> Dict[str, int]:
    errors = sum(1 for f in findings if f.severity == "error")
    warnings = sum(1 for f in findings if f.severity == "warning")
    return {"errors": errors, "warnings": warnings, "total": len(findings)}


def to_json(models, findings: List[Finding]) -> str:
    payload = {
        "files": [m.source.path for m in models],
        "models": [m.to_dict() for m in models],
        "findings": [f.to_dict() for f in findings],
        "summary": summary(findings),
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)


def to_markdown(models, findings: List[Finding]) -> str:
    lines = []
    lines.append("# OntoCI Report")
    lines.append("")
    s = summary(findings)
    lines.append(f"Files: {len(models)}")
    lines.append(f"Errors: {s['errors']}, Warnings: {s['warnings']}, Total: {s['total']}")
    lines.append("")
    lines.append("## Findings")
    lines.append("")
    if not findings:
        lines.append("No findings.")
    else:
        for f in findings:
            lines.append(f"- [{f.severity}] {f.check}: {f.message} (file: {f.source_file}, entity: {f.entity})")
    lines.append("")
    return "\n".join(lines)


def to_table(models, findings: List[Finding]) -> str:
    lines = []
    s = summary(findings)
    lines.append(f"OntoCI: {len(models)} file(s), errors={s['errors']}, warnings={s['warnings']}, total={s['total']}")
    lines.append("")
    if findings:
        lines.append(f"{'SEVERITY':<9} {'CHECK':<32} {'ENTITY':<40} MESSAGE")
        for f in findings:
            lines.append(f"{f.severity:<9} {f.check:<32} {f.entity:<40} {f.message}")
    else:
        lines.append("No findings.")
    return "\n".join(lines)


def to_mermaid(models) -> str:
    lines = ["graph TD"]
    node_ids = {}
    counter = [0]

    def node_id(name):
        if name in node_ids:
            return node_ids[name]
        counter[0] += 1
        nid = f"n{counter[0]}"
        node_ids[name] = nid
        return nid

    # collect concepts per model
    all_concepts = []
    for m in models:
        for c in m.concepts:
            all_concepts.append(c.name)
    for name in sorted(set(all_concepts)):
        nid = node_id(name)
        safe = name.replace('"', "'")
        lines.append(f'  {nid}["{safe}"]')

    for m in models:
        for rel in m.relationships:
            if rel.from_dataset not in node_ids and rel.from_dataset not in all_concepts:
                # add node
                nid = node_id(rel.from_dataset)
                lines.append(f'  {nid}["{rel.from_dataset}"]')
            if rel.to_dataset not in node_ids and rel.to_dataset not in all_concepts:
                nid = node_id(rel.to_dataset)
                lines.append(f'  {nid}["{rel.to_dataset}"]')
            a = node_id(rel.from_dataset)
            b = node_id(rel.to_dataset)
            label = rel.name.replace('"', "'")
            lines.append(f'  {a} -->|{label}| {b}')
    if len(lines) == 1:
        lines.append("  empty[\"no data\"]")
    return "\n".join(lines) + "\n"
