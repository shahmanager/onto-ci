# OntoCI

OntoCI is a linter and portability check for enterprise ontology files. It loads Apache Ossie YAML or JSON, NVIDIA Auto-Ontology native YAML, and Unity Ontology Turtle/OWL exports, normalizes them into one small canonical model, runs deterministic checks, and emits console, JSON, Markdown, and Mermaid reports. It exits with status 1 when error-level findings exist, so it can run in CI.

OntoCI is a linter and portability check. It is not an OWL reasoner and not a converter.

## Problem

Enterprise ontology files carry conflicting terms, metrics with only vendor-specific SQL, broken references, and OWL constructs that may not survive exchange. There is no simple CI check for these files. OntoCI is that check.

## What it checks

Error level:
- broken-reference: a relationship, metric, or field references an entity that is not declared when the format requires declared references.
- metric-conflict: the same normalized metric name across loaded models has different normalized SQL expressions.
- concept-conflict: the same normalized concept name or synonym across loaded models points to different descriptions, definitions, or mappings when both are present.
- missing-root: required root fields missing in an Ossie model.
- duplicate-definition: the same entity name declared twice within one model with different content.

Warning level:
- nonportable-only: a field or metric expression has only nonportable dialects and no portable sql expression.
- lossy-owl-construct: OWL or SHACL constructs that need an explicit mapping policy before exchange, such as owl:Restriction, owl:equivalentProperty, owl:inverseOf, sh:maxCount, owl:FunctionalProperty, owl:InverseFunctionalProperty, and rdfs:subPropertyOf.
- missing-primary-key: a dataset has no primary key.
- relationship-cardinality-missing: a relationship has no cardinality or functional marker when the source supports one.
- unmapped-concept: a class or property has no table or column mapping.
- disconnected-concept: a class has no relationships.
- unknown-datatype: a field or metric datatype is outside the Apache Ossie datatype vocabulary when a datatype is present.

Run `onto-ci list-checks` to print every check with severity and description.

## Supported inputs

- Apache Ossie YAML or JSON, version 0.3.0.dev0 shape, flat root with name, datasets, relationships, and metrics.
- NVIDIA Auto-Ontology native export YAML with data_layer and semantic_layer sections.
- Unity Ontology Turtle/OWL exports with classes, datatype properties, object properties, SKOS concepts, uc:mapsTo, uc:mapsToColumn, SKOS labels, definitions, altLabels, rdfs:subClassOf, owl:Restriction, owl:equivalentProperty, owl:inverseOf, rdfs:subPropertyOf, and SHACL constraints.

Format is auto-detected from file content, not only extension.

## One-command demo

Create a virtual environment and install:

```bash
uv venv .venv --python 3.10
uv pip install -e ".[dev]" --python .venv\Scripts\python.exe
```

Run the check on the three real upstream fixtures:

```bash
.venv\Scripts\python.exe -m onto_ci check fixtures/upstream/sales.ossie.yaml fixtures/upstream/sales.auto_ontology.yaml fixtures/upstream/acme-enterprise.ttl
```

Write all three report files:

```bash
.venv\Scripts\python.exe -m onto_ci report fixtures/upstream/sales.ossie.yaml fixtures/upstream/sales.auto_ontology.yaml fixtures/upstream/acme-enterprise.ttl --out-dir examples/out
```

## Real measured output

Command:

```bash
.venv\Scripts\python.exe -m onto_ci check fixtures/upstream/sales.ossie.yaml fixtures/upstream/sales.auto_ontology.yaml fixtures/upstream/acme-enterprise.ttl
```

Result:

```
OntoCI: 3 file(s), errors=2, warnings=20, total=22
```

Findings:

- error broken-reference: Metric 'revenue_per_customer' references undeclared field or metric 'orders.subtotal'.
- error metric-conflict: Metric 'revenue_per_customer' has differing normalized SQL expressions across models.
- warning nonportable-only: Field 'orders.order_id' has only nonportable dialects.
- warning nonportable-only: Field 'orders.customer_id' has only nonportable dialects.
- warning nonportable-only: Field 'orders.order_date' has only nonportable dialects.
- warning nonportable-only: Field 'orders.net_total' has only nonportable dialects.
- warning nonportable-only: Field 'customers.customer_id' has only nonportable dialects.
- warning nonportable-only: Field 'customers.customer_name' has only nonportable dialects.
- warning nonportable-only: Metric 'revenue_per_customer' has only nonportable dialects.
- warning lossy-owl-construct: owl:Restriction on concept 'Customer'.
- warning lossy-owl-construct: owl:FunctionalProperty on concept 'placedBy'.
- warning lossy-owl-construct: owl:inverseOf on concept 'placedBy'.
- warning lossy-owl-construct: owl:InverseFunctionalProperty on concept 'supplies'.
- warning lossy-owl-construct: sh:maxCount on concept 'featuredOn'.
- warning lossy-owl-construct: rdfs:subPropertyOf on concept 'orderedBy'.
- warning lossy-owl-construct: owl:equivalentProperty on concept 'boughtBy'.
- warning relationship-cardinality-missing: Relationship 'orders_to_customers' has no cardinality or functional marker.
- warning relationship-cardinality-missing: Relationship 'orderedBy' has no cardinality or functional marker.
- warning relationship-cardinality-missing: Relationship 'boughtBy' has no cardinality or functional marker.
- warning unmapped-concept: Concept 'RetailCustomer' has no table or column mapping.
- warning unmapped-concept: Concept 'Churn' has no table or column mapping.
- warning disconnected-concept: Class 'RetailCustomer' has no relationships.

The report command writes report.json, report.md, and graph.mmd under examples/out.

## Drift scenario

The directory fixtures/scenarios contains ossie-base.yaml and ossie-drifted.yaml. They share the term orders and the metric revenue_per_customer, but the drifted file changes the metric SQL and the orders description and mapping. Running check on both files reports metric-conflict and concept-conflict.

## CI usage

```yaml
- name: Check ontologies
  run: .venv\Scripts\python.exe -m onto_ci check path/to/ontology.ttl path/to/model.yaml
```

The command exits with status 1 when error-level findings exist.

## Attribution and license notes

The files under fixtures/upstream are vendored from upstream open source projects. Their license headers are preserved. See fixtures/upstream/ATTRIBUTION.md for sources and licenses.

- sales.ossie.yaml and sales.auto_ontology.yaml come from apache/ossie-converters, Apache License 2.0.
- acme-enterprise.ttl comes from unitycatalog/unitycatalog, Apache License 2.0.

OntoCI itself is MIT licensed. See LICENSE.

## What it does not do

- It is not an OWL reasoner. It does not perform inference or consistency checking.
- It is not a converter. It does not convert between Ossie, Auto-Ontology, and Unity formats.
- It does not execute SQL or validate SQL syntax.
- It does not fetch data over the network at runtime.

## Tests

```bash
.venv\Scripts\python.exe -m pytest -q
```

## License

MIT. See LICENSE.
