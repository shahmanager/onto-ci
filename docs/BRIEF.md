# OntoCI build brief

## Why

Databricks open-sourced an initial Unity Ontology implementation inside Unity Catalog OSS on the `ontology` branch in December 2026. NVIDIA open-sourced Auto-Ontology, which drafts an ontology from database metadata and serves it to agents, and exchanges definitions through Apache Ossie YAML. The pitch for both is portable, governed business context for AI agents.

Portability claims need verification. Enterprise ontology files carry conflicting terms, metrics with only vendor-specific SQL, broken references, and OWL constructs that may not survive exchange. There is no simple CI check for these files. OntoCI is that check.

## What

A Python 3.10+ CLI and package that loads ontology files, normalizes them into one small canonical model, runs deterministic checks, and emits console, JSON, Markdown, and Mermaid reports. It exits non-zero on error-level findings so it can run in CI.

## Inputs and loaders

1. Apache Ossie YAML or JSON (`version: 0.3.0.dev0` shape, flat root: `name`, `datasets`, `relationships`, `metrics`). Use real spec details from https://github.com/apache/ossie/blob/main/core-spec/spec.md and the example files.
2. NVIDIA Auto-Ontology native export YAML (`data_layer.databases[].schemas[].tables[]`, `semantic_layer.terms[]`, `sql_attributes`, `custom_analysis`, etc.). Use the real upstream fixture from https://github.com/apache/ossie-converters/blob/main/nvidia/tests/fixtures/sales.auto_ontology.yaml.
3. Unity Ontology Turtle / OWL export (classes, datatype properties, object properties, SKOS concepts, `uc:mapsTo`, `uc:mapsToColumn`, `skos:prefLabel`, `skos:definition`, `skos:altLabel`, `rdfs:subClassOf`, `owl:Restriction`, `owl:equivalentProperty`, `owl:inverseOf`, `rdfs:subPropertyOf`, SHACL constraints). Use the real upstream demo fixture from https://github.com/unitycatalog/unitycatalog/blob/ontology/examples/knowledge-demo/ontology/acme-enterprise.ttl.
4. Auto-detect input format by content, not only extension.

Vendor fixtures may be vendored under `fixtures/upstream/` with their license headers and a short attribution note. Do not strip license comments.

## Canonical model (suggested)

- SourceFile: path, format, model_name, version
- Concept: id, kind, name, labels, synonyms, description, definition, maps_to (table/column), source, raw_constructs
- Field: dataset, name, expression_sql, expression_nonportable, dimension
- Metric: name, description, expression_sql, expression_nonportable, datasets_referenced
- Relationship: name, from_dataset, to_dataset, from_fields, to_fields, description
- Model: source info plus concepts, datasets, fields, metrics, relationships

Keep it small and JSON-serializable. Do not build a general ontology database.

## Checks

Implement clear deterministic rules. At least these:

Error level:
- `broken-reference`: relationship, metric, or field references an entity that is not declared when the format requires declared references. Ground the rule in the spec. Do not flag source columns when the format allows them.
- `metric-conflict`: same normalized metric name across loaded models has different normalized SQL expressions.
- `concept-conflict`: same normalized concept name or synonym across loaded models points to different descriptions/definitions or mappings when both are present.
- `missing-root`: required root fields missing in Ossie.
- `duplicate-definition`: same entity name declared twice within one model with different content.

Warning level:
- `nonportable-only`: a field or metric expression has only `nonportable_dialects` and no portable `sql` expression.
- `lossy-owl-construct`: OWL or SHACL constructs that need an explicit mapping policy before exchange (for example `owl:Restriction`, `owl:equivalentProperty`, `owl:inverseOf`, `sh:maxCount`, `owl:FunctionalProperty`, `owl:InverseFunctionalProperty`, `rdfs:subPropertyOf`). Report the exact construct and entity. Cite the upstream fixture comment about the restriction as evidence, not as a claim about every converter.
- `missing-primary-key`: dataset has no primary_key.
- `relationship-cardinality-missing`: relationship has no cardinality or functional marker when the source supports one.
- `unmapped-concept`: class or property has no table or column mapping.
- `disconnected-concept`: class has no relationships.
- `unknown-datatype`: field/metric datatype is outside the Apache Ossie datatype vocabulary when a datatype is present.

Add a `--list-checks` command that prints every check with severity and description. Each finding must include check id, severity, message, source file, entity, and where useful a hint. No invented scores. A simple counts summary is enough.

## Commands

- `onto-ci check <files...>`: load all files, run checks, print summary, optional `--format json|markdown|mermaid|table`, `--out path`, exit 1 on errors.
- `onto-ci diff <old> <new>`: compare two files and show added, removed, and changed concepts, fields, metrics, relationships.
- `onto-ci report <files...> --out-dir examples/out`: write `report.json`, `report.md`, `graph.mmd`.
- `onto-ci list-checks`: print all checks and severities.

## Demo and real evidence

- Run the tool against the three real upstream fixtures and save outputs under `examples/out/`.
- Create one clearly labeled drift scenario under `fixtures/scenarios/` that pairs two Ossie models or a TTL and Ossie export with the same term names but a changed metric definition and a conflicting concept definition, to demonstrate cross-model checks.
- README must show the real measured output from the real upstream files. State exact counts and findings. No invented metrics.
- Explain clearly that OntoCI is a linter and portability check, not an OWL reasoner and not a converter.

## Tests

Aim for 30 or more tests covering:
- each loader on real upstream fixtures and small inline fixtures
- format autodetection and malformed files
- each check with positive and negative cases (avoid false positives)
- diff behavior for added, removed, changed
- report formats and graph output
- CLI exit codes and argument handling
- regression test against the real upstream files

## Dependencies and style

- Python 3.10+, PyYAML, rdflib, pytest. Use argparse. No network at runtime.
- No em dashes or dash punctuation in docs, comments, or output strings. No "not X but Y" phrasing.
- README sharp and concrete. Include: problem, what it checks, one-command demo, sample real output, supported inputs, what it does not do, CI usage, attribution and license notes for upstream fixtures.

## Acceptance

- `python -m pytest -q` passes.
- `python -m onto_ci check fixtures/upstream/...` works on all three real fixtures.
- `python -m onto_ci report ... --out-dir examples/out` writes the three outputs.
- `onto-ci list-checks` prints all checks.
- README has exact real output and limitations.
