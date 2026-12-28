"""Deterministic checks."""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional

from .model import Model
from .utils import norm_name, norm_sql, norm_text

CHECKS = [
    ("broken-reference", "error", "Relationship, metric, or field references an entity that is not declared when the format requires declared references."),
    ("metric-conflict", "error", "Same normalized metric name across loaded models has different normalized SQL expressions."),
    ("concept-conflict", "error", "Same normalized concept name or synonym across loaded models points to different descriptions, definitions, or mappings when both are present."),
    ("missing-root", "error", "Required root fields missing in an Ossie model."),
    ("duplicate-definition", "error", "Same entity name declared twice within one model with different content."),
    ("nonportable-only", "warning", "Field or metric expression has only nonportable dialects and no portable sql expression."),
    ("lossy-owl-construct", "warning", "OWL or SHACL construct that needs an explicit mapping policy before exchange."),
    ("missing-primary-key", "warning", "Dataset has no primary key."),
    ("relationship-cardinality-missing", "warning", "Relationship has no cardinality or functional marker when the source supports one."),
    ("unmapped-concept", "warning", "Class or property has no table or column mapping."),
    ("disconnected-concept", "warning", "Class has no relationships."),
    ("unknown-datatype", "warning", "Field or metric datatype is outside the Apache Ossie datatype vocabulary when a datatype is present."),
]

CHECK_DESCRIPTIONS = {c[0]: c[2] for c in CHECKS}
CHECK_SEVERITY = {c[0]: c[1] for c in CHECKS}


@dataclass
class Finding:
    check: str
    severity: str
    message: str
    source_file: str
    entity: str
    hint: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


OSSIE_DATATYPES = {
    "string", "integer", "decimal", "float", "boolean",
    "date", "time", "datetime", "datetimetz", "opaque",
}


def _src(model: Model) -> str:
    return model.source.path


def _is_ossie(model: Model) -> bool:
    return model.source.format == "ossie"


def _is_auto(model: Model) -> bool:
    return model.source.format == "auto_ontology"


def _is_turtle(model: Model) -> bool:
    return model.source.format == "turtle"


def check_missing_root(models: List[Model]) -> List[Finding]:
    out = []
    for m in models:
        if not _is_ossie(m):
            continue
        # We only have parsed data; missing root fields are hard to detect after load.
        # We detect by re-reading? Simpler: check model source name/version and datasets presence.
        if not m.source.model_name:
            out.append(Finding("missing-root", "error", "Missing required root field 'name'.", _src(m), "model", "Add name."))
        if not m.source.version:
            out.append(Finding("missing-root", "error", "Missing required root field 'version'.", _src(m), "model", "Add version."))
        if not m.datasets:
            out.append(Finding("missing-root", "error", "Missing or empty required root field 'datasets'.", _src(m), "model", "Add non-empty datasets."))
    return out


# missing-root better evaluated from raw file; we provide a helper to check raw text
def check_missing_root_raw(path: str, text: str) -> List[Finding]:
    import yaml, json
    data = None
    try:
        data = yaml.safe_load(text)
    except Exception:
        data = None
    if not isinstance(data, dict):
        try:
            data = json.loads(text)
        except Exception:
            data = None
    if not isinstance(data, dict):
        return [Finding("missing-root", "error", "File is not a valid Ossie object.", path, "model", None)]
    out = []
    if "version" not in data or not data.get("version"):
        out.append(Finding("missing-root", "error", "Missing required root field 'version'.", path, "model", "Add version."))
    if "name" not in data or not data.get("name"):
        out.append(Finding("missing-root", "error", "Missing required root field 'name'.", path, "model", "Add name."))
    ds = data.get("datasets")
    if not isinstance(ds, list) or len(ds) == 0:
        out.append(Finding("missing-root", "error", "Missing or empty required root field 'datasets'.", path, "model", "Add non-empty datasets array."))
    # version shape? not required
    return out


def check_broken_reference(models: List[Model]) -> List[Finding]:
    out = []
    for m in models:
        src = _src(m)
        dataset_names = {d.name for d in m.datasets}
        # field names per dataset
        fields_by_dataset: Dict[str, set] = {}
        for f in m.fields:
            fields_by_dataset.setdefault(f.dataset, set()).add(f.name)
        # metrics by name per dataset? for broken ref of AGG(dataset.metric)
        metrics_by_dataset: Dict[str, set] = {}
        for metric in m.metrics:
            # we don't track dataset scope; approximate: if metric.datasets_referenced has one, assign
            for ds in (metric.datasets_referenced or []):
                metrics_by_dataset.setdefault(ds, set()).add(metric.name)
        # also global metric names
        global_metric_names = {metric.name for metric in m.metrics}

        if _is_ossie(m):
            # missing root handled separately
            # relationships
            for rel in m.relationships:
                entity = f"relationship:{rel.name}"
                if rel.from_dataset not in dataset_names:
                    out.append(Finding("broken-reference", "error", f"Relationship '{rel.name}' references undeclared dataset '{rel.from_dataset}'.", src, entity, "Declare the dataset."))
                if rel.to_dataset not in dataset_names:
                    out.append(Finding("broken-reference", "error", f"Relationship '{rel.name}' references undeclared dataset '{rel.to_dataset}'.", src, entity, "Declare the dataset."))
                # from_fields
                if rel.from_dataset in dataset_names:
                    for fld in rel.from_fields:
                        if fld not in fields_by_dataset.get(rel.from_dataset, set()):
                            out.append(Finding("broken-reference", "error", f"Relationship '{rel.name}' references undeclared field '{fld}' in dataset '{rel.from_dataset}'.", src, entity, "Declare the field."))
                if rel.to_dataset in dataset_names:
                    for fld in rel.to_fields:
                        if fld not in fields_by_dataset.get(rel.to_dataset, set()):
                            out.append(Finding("broken-reference", "error", f"Relationship '{rel.name}' references undeclared field '{fld}' in dataset '{rel.to_dataset}'.", src, entity, "Declare the field."))
            # primary keys and unique keys
            for ds in m.datasets:
                for pk in ds.primary_key:
                    if pk not in fields_by_dataset.get(ds.name, set()):
                        out.append(Finding("broken-reference", "error", f"Dataset '{ds.name}' primary key references undeclared field '{pk}'.", src, f"dataset:{ds.name}", "Declare the field."))
                for uk in ds.unique_keys:
                    for fld in uk:
                        if fld not in fields_by_dataset.get(ds.name, set()):
                            out.append(Finding("broken-reference", "error", f"Dataset '{ds.name}' unique key references undeclared field '{fld}'.", src, f"dataset:{ds.name}", "Declare the field."))
            # metrics expressions: parse dataset.field and AGG(dataset.metric)
            import re
            for metric in m.metrics:
                entity = f"metric:{metric.name}"
                sql = metric.expression_sql or ""
                # combine nonportable? broken ref check on portable sql only? We'll check all expressions
                exprs = [sql] + (metric.expression_nonportable or [])
                for expr in exprs:
                    if not expr:
                        continue
                    # dataset.field references
                    for mm in re.finditer(r"\b([A-Za-z_][\w]*)\.([A-Za-z_][\w]*)\b", expr):
                        ds = mm.group(1)
                        fld = mm.group(2)
                        # skip source.column
                        if ds.lower() == "source":
                            continue
                        if ds in dataset_names:
                            if fld not in fields_by_dataset.get(ds, set()) and fld not in metrics_by_dataset.get(ds, set()):
                                # could be metric reference invalid; check AGG separately
                                if "AGG" not in expr.upper():
                                    out.append(Finding("broken-reference", "error", f"Metric '{metric.name}' references undeclared field or metric '{ds}.{fld}'.", src, entity, "Declare the field or metric."))
                    # AGG(dataset.metric) or AGG(source.measure) (source allowed)
                    for mm in re.finditer(r"AGG\s*\(\s*([A-Za-z_][\w]*)\.([A-Za-z_][\w]*)\s*\)", expr, re.IGNORECASE):
                        ds = mm.group(1)
                        refname = mm.group(2)
                        if ds.lower() == "source":
                            continue
                        if ds in dataset_names:
                            if refname not in metrics_by_dataset.get(ds, set()):
                                out.append(Finding("broken-reference", "error", f"Metric '{metric.name}' references undeclared metric '{ds}.{refname}' in AGG.", src, entity, "Declare the dataset-scoped metric."))
                        else:
                            out.append(Finding("broken-reference", "error", f"Metric '{metric.name}' references undeclared dataset '{ds}'.", src, entity, "Declare the dataset."))

        elif _is_auto(m):
            # relationships already mapped; check datasets exist
            for rel in m.relationships:
                entity = f"relationship:{rel.name}"
                if rel.from_dataset not in dataset_names:
                    out.append(Finding("broken-reference", "error", f"Relationship '{rel.name}' references undeclared dataset '{rel.from_dataset}'.", src, entity, "Declare the dataset."))
                if rel.to_dataset not in dataset_names:
                    out.append(Finding("broken-reference", "error", f"Relationship '{rel.name}' references undeclared dataset '{rel.to_dataset}'.", src, entity, "Declare the dataset."))
                if rel.from_dataset in dataset_names:
                    for fld in rel.from_fields:
                        if fld not in fields_by_dataset.get(rel.from_dataset, set()):
                            out.append(Finding("broken-reference", "error", f"Relationship '{rel.name}' references undeclared field '{fld}' in dataset '{rel.from_dataset}'.", src, entity, "Declare the field."))
                if rel.to_dataset in dataset_names:
                    for fld in rel.to_fields:
                        if fld not in fields_by_dataset.get(rel.to_dataset, set()):
                            out.append(Finding("broken-reference", "error", f"Relationship '{rel.name}' references undeclared field '{fld}' in dataset '{rel.to_dataset}'.", src, entity, "Declare the field."))
            # metrics: check dataset references in datasets_referenced exist
            for metric in m.metrics:
                for ds in metric.datasets_referenced:
                    if ds not in dataset_names:
                        out.append(Finding("broken-reference", "error", f"Metric '{metric.name}' references undeclared dataset '{ds}'.", src, f"metric:{metric.name}", "Declare the dataset."))

        elif _is_turtle(m):
            # check relationship endpoints exist as concepts
            concept_names = {c.name for c in m.concepts}
            for rel in m.relationships:
                entity = f"relationship:{rel.name}"
                if rel.from_dataset not in concept_names:
                    out.append(Finding("broken-reference", "error", f"Relationship '{rel.name}' references undeclared class '{rel.from_dataset}'.", src, entity, "Declare the class."))
                if rel.to_dataset not in concept_names:
                    out.append(Finding("broken-reference", "error", f"Relationship '{rel.name}' references undeclared class '{rel.to_dataset}'.", src, entity, "Declare the class."))
            # fields dataset exist as concept
            for f in m.fields:
                if f.dataset not in concept_names:
                    out.append(Finding("broken-reference", "error", f"Field '{f.name}' references undeclared class '{f.dataset}'.", src, f"field:{f.name}", "Declare the class."))

    return out


def check_metric_conflict(models: List[Model]) -> List[Finding]:
    out = []
    # group metrics by normalized name
    groups: Dict[str, List[Metric]] = {}
    for m in models:
        for metric in m.metrics:
            groups.setdefault(norm_name(metric.name), []).append((m, metric))
    for name, items in groups.items():
        if len(items) < 2:
            continue
        # compare normalized sql across different files
        exprs = set()
        for m, metric in items:
            sql = metric.expression_sql
            if not sql and metric.expression_nonportable:
                sql = metric.expression_nonportable[0]
            exprs.add(norm_sql(sql))
        if len(exprs) > 1:
            files = sorted({m.source.path for m, _ in items})
            out.append(Finding(
                "metric-conflict", "error",
                f"Metric '{name}' has differing normalized SQL expressions across models.",
                ", ".join(files),
                f"metric:{name}",
                "Align metric definitions or rename.",
            ))
    return out


def check_concept_conflict(models: List[Model]) -> List[Finding]:
    out = []
    # collect concepts with their source
    # group by normalized name and synonyms
    # Build list of (model, concept)
    all_concepts = []
    for m in models:
        for c in m.concepts:
            all_concepts.append((m, c))
    # group by concept normalized name
    groups: Dict[str, List[Tuple[Model, Concept]]] = {}
    for m, c in all_concepts:
        groups.setdefault(norm_name(c.name), []).append((m, c))
    # also synonyms: map synonym -> concepts
    syn_groups: Dict[str, List[Tuple[Model, Concept]]] = {}
    for m, c in all_concepts:
        for syn in c.synonyms:
            syn_groups.setdefault(norm_name(syn), []).append((m, c))

    def compare(group_items):
        # group_items: list of (model, concept)
        if len(group_items) < 2:
            return
        # distinct sources
        sources = {m.source.path for m, _ in group_items}
        if len(sources) < 2:
            return
        # compare descriptions/definitions/mappings pairwise when both present
        for i in range(len(group_items)):
            for j in range(i + 1, len(group_items)):
                m1, c1 = group_items[i]
                m2, c2 = group_items[j]
                if m1.source.path == m2.source.path:
                    continue
                # description
                if c1.description and c2.description:
                    if norm_text(c1.description) != norm_text(c2.description):
                        out.append(Finding("concept-conflict", "error",
                            f"Concept '{c1.name}' has conflicting descriptions across models.",
                            f"{m1.source.path}, {m2.source.path}", f"concept:{c1.name}", "Align descriptions."))
                # definition
                if c1.definition and c2.definition:
                    if norm_text(c1.definition) != norm_text(c2.definition):
                        out.append(Finding("concept-conflict", "error",
                            f"Concept '{c1.name}' has conflicting definitions across models.",
                            f"{m1.source.path}, {m2.source.path}", f"concept:{c1.name}", "Align definitions."))
                # mapping table
                t1 = c1.maps_to.get("table")
                t2 = c2.maps_to.get("table")
                if t1 and t2:
                    if norm_name(t1.split(".")[-1] if isinstance(t1, str) else t1) != norm_name(t2.split(".")[-1] if isinstance(t2, str) else t2):
                        out.append(Finding("concept-conflict", "error",
                            f"Concept '{c1.name}' maps to different tables across models.",
                            f"{m1.source.path}, {m2.source.path}", f"concept:{c1.name}", "Align mappings."))
                # mapping column
                col1 = c1.maps_to.get("column")
                col2 = c2.maps_to.get("column")
                if col1 and col2:
                    if norm_name(col1) != norm_name(col2):
                        out.append(Finding("concept-conflict", "error",
                            f"Concept '{c1.name}' maps to different columns across models.",
                            f"{m1.source.path}, {m2.source.path}", f"concept:{c1.name}", "Align mappings."))

    for name, items in groups.items():
        compare(items)
    for syn, items in syn_groups.items():
        # only if synonym maps to different concept names? group items may include same concept; check distinct concept names
        distinct_names = {norm_name(c.name) for _, c in items}
        if len(distinct_names) >= 1:
            compare(items)
    return out


def check_duplicate_definition(models: List[Model]) -> List[Finding]:
    out = []
    for m in models:
        src = _src(m)
        # datasets
        seen_ds: Dict[str, str] = {}
        for ds in m.datasets:
            key = norm_name(ds.name)
            content = str(ds.to_dict())
            if key in seen_ds and seen_ds[key] != content:
                out.append(Finding("duplicate-definition", "error", f"Dataset '{ds.name}' declared twice with different content.", src, f"dataset:{ds.name}", "Remove duplicate."))
            seen_ds[key] = content
        # fields per dataset
        seen_fields: Dict[str, Dict[str, str]] = {}
        for f in m.fields:
            seen_fields.setdefault(f.dataset, {})
            key = norm_name(f.name)
            content = str(f.to_dict())
            if key in seen_fields[f.dataset] and seen_fields[f.dataset][key] != content:
                out.append(Finding("duplicate-definition", "error", f"Field '{f.name}' in dataset '{f.dataset}' declared twice with different content.", src, f"field:{f.dataset}.{f.name}", "Remove duplicate."))
            seen_fields[f.dataset][key] = content
        # metrics
        seen_metrics: Dict[str, str] = {}
        for metric in m.metrics:
            key = norm_name(metric.name)
            content = str(metric.to_dict())
            if key in seen_metrics and seen_metrics[key] != content:
                out.append(Finding("duplicate-definition", "error", f"Metric '{metric.name}' declared twice with different content.", src, f"metric:{metric.name}", "Remove duplicate."))
            seen_metrics[key] = content
        # relationships
        seen_rels: Dict[str, str] = {}
        for rel in m.relationships:
            key = norm_name(rel.name)
            content = str(rel.to_dict())
            if key in seen_rels and seen_rels[key] != content:
                out.append(Finding("duplicate-definition", "error", f"Relationship '{rel.name}' declared twice with different content.", src, f"relationship:{rel.name}", "Remove duplicate."))
            seen_rels[key] = content
        # concepts
        seen_concepts: Dict[str, str] = {}
        for c in m.concepts:
            key = norm_name(c.name)
            content = str(c.to_dict())
            if key in seen_concepts and seen_concepts[key] != content:
                out.append(Finding("duplicate-definition", "error", f"Concept '{c.name}' declared twice with different content.", src, f"concept:{c.name}", "Remove duplicate."))
            seen_concepts[key] = content
    return out


def check_nonportable_only(models: List[Model]) -> List[Finding]:
    out = []
    for m in models:
        src = _src(m)
        for f in m.fields:
            if (not f.expression_sql) and (f.expression_nonportable):
                out.append(Finding("nonportable-only", "warning", f"Field '{f.dataset}.{f.name}' has only nonportable dialects.", src, f"field:{f.dataset}.{f.name}", "Add a portable sql expression."))
        for metric in m.metrics:
            if (not metric.expression_sql) and (metric.expression_nonportable):
                out.append(Finding("nonportable-only", "warning", f"Metric '{metric.name}' has only nonportable dialects.", src, f"metric:{metric.name}", "Add a portable sql expression."))
    return out


def check_lossy_owl(models: List[Model]) -> List[Finding]:
    out = []
    constructs = {"owl:Restriction", "owl:equivalentProperty", "owl:inverseOf", "sh:maxCount",
                  "owl:FunctionalProperty", "owl:InverseFunctionalProperty", "rdfs:subPropertyOf"}
    for m in models:
        src = _src(m)
        for c in m.concepts:
            for rc in c.raw_constructs:
                if rc in constructs:
                    out.append(Finding("lossy-owl-construct", "warning", f"{rc} on concept '{c.name}'.", src, f"concept:{c.name}", "Define an explicit mapping policy before exchange."))
        for r in m.relationships:
            # relationships don't store raw_constructs; but some checks? We attached to concepts object-property. Already scanned concepts.
            pass
    return out


def check_missing_primary_key(models: List[Model]) -> List[Finding]:
    out = []
    for m in models:
        src = _src(m)
        for ds in m.datasets:
            if not ds.primary_key:
                out.append(Finding("missing-primary-key", "warning", f"Dataset '{ds.name}' has no primary key.", src, f"dataset:{ds.name}", "Add primary_key."))
    return out


def check_relationship_cardinality(models: List[Model]) -> List[Finding]:
    out = []
    for m in models:
        src = _src(m)
        supports = False
        if _is_ossie(m):
            supports = True
        if _is_turtle(m):
            supports = True
        if not supports:
            continue
        for rel in m.relationships:
            if not rel.cardinality:
                out.append(Finding("relationship-cardinality-missing", "warning", f"Relationship '{rel.name}' has no cardinality or functional marker.", src, f"relationship:{rel.name}", "Add cardinality or functional marker."))
    return out


def check_unmapped_concept(models: List[Model]) -> List[Finding]:
    out = []
    for m in models:
        src = _src(m)
        for c in m.concepts:
            if c.kind == "object-property":
                continue
            table = c.maps_to.get("table")
            column = c.maps_to.get("column")
            if not table and not column:
                out.append(Finding("unmapped-concept", "warning", f"Concept '{c.name}' has no table or column mapping.", src, f"concept:{c.name}", "Add uc:mapsTo."))
    return out


def check_disconnected_concept(models: List[Model]) -> List[Finding]:
    out = []
    for m in models:
        src = _src(m)
        # class concepts only
        class_concepts = [c for c in m.concepts if c.kind in ("class", "concept")]
        # relationship endpoints
        connected = set()
        for rel in m.relationships:
            connected.add(norm_name(rel.from_dataset))
            connected.add(norm_name(rel.to_dataset))
        for c in class_concepts:
            if c.kind == "concept":
                continue
            if norm_name(c.name) not in connected:
                out.append(Finding("disconnected-concept", "warning", f"Class '{c.name}' has no relationships.", src, f"concept:{c.name}", "Add relationships."))
    return out


def check_unknown_datatype(models: List[Model]) -> List[Finding]:
    out = []
    for m in models:
        src = _src(m)
        for f in m.fields:
            if f.datatype:
                if f.datatype not in OSSIE_DATATYPES and f.datatype.lower() not in {d.lower() for d in OSSIE_DATATYPES}:
                    # maybe XSD not normalized; check ossie vocab case-insensitive
                    if f.datatype not in {"String","Integer","Decimal","Float","Boolean","Date","Time","DateTime","DateTimeTz","Opaque"}:
                        out.append(Finding("unknown-datatype", "warning", f"Field '{f.dataset}.{f.name}' has unknown datatype '{f.datatype}'.", src, f"field:{f.dataset}.{f.name}", "Use an Ossie datatype."))
        for metric in m.metrics:
            if metric.datatype:
                if metric.datatype not in {"String","Integer","Decimal","Float","Boolean","Date","Time","DateTime","DateTimeTz","Opaque"}:
                    out.append(Finding("unknown-datatype", "warning", f"Metric '{metric.name}' has unknown datatype '{metric.datatype}'.", src, f"metric:{metric.name}", "Use an Ossie datatype."))
    return out


def run_all_checks(models: List[Model], raw_texts: Optional[Dict[str, str]] = None) -> List[Finding]:
    findings: List[Finding] = []
    # missing-root from raw text for ossie
    if raw_texts:
        for path, text in raw_texts.items():
            # only ossie files
            try:
                import yaml, json
                data = yaml.safe_load(text)
                if not isinstance(data, dict):
                    data = json.loads(text)
                if isinstance(data, dict) and ("datasets" in data or "version" in data):
                    findings.extend(check_missing_root_raw(path, text))
            except Exception:
                pass
    else:
        findings.extend(check_missing_root(models))
    findings.extend(check_broken_reference(models))
    findings.extend(check_metric_conflict(models))
    findings.extend(check_concept_conflict(models))
    findings.extend(check_duplicate_definition(models))
    findings.extend(check_nonportable_only(models))
    findings.extend(check_lossy_owl(models))
    findings.extend(check_missing_primary_key(models))
    findings.extend(check_relationship_cardinality(models))
    findings.extend(check_unmapped_concept(models))
    findings.extend(check_disconnected_concept(models))
    findings.extend(check_unknown_datatype(models))
    # dedupe identical findings
    seen = set()
    deduped = []
    for f in findings:
        key = (f.check, f.source_file, f.entity, f.message)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(f)
    return deduped


def list_checks() -> List[Dict[str, str]]:
    return [{"id": c[0], "severity": c[1], "description": c[2]} for c in CHECKS]
