# OntoCI Report

Files: 3
Errors: 2, Warnings: 20, Total: 22

## Findings

- [error] broken-reference: Metric 'revenue_per_customer' references undeclared field or metric 'orders.subtotal'. (file: fixtures/upstream/sales.ossie.yaml, entity: metric:revenue_per_customer)
- [error] metric-conflict: Metric 'revenue_per_customer' has differing normalized SQL expressions across models. (file: fixtures/upstream/sales.auto_ontology.yaml, fixtures/upstream/sales.ossie.yaml, entity: metric:revenue_per_customer)
- [warning] nonportable-only: Field 'orders.order_id' has only nonportable dialects. (file: fixtures/upstream/sales.ossie.yaml, entity: field:orders.order_id)
- [warning] nonportable-only: Field 'orders.customer_id' has only nonportable dialects. (file: fixtures/upstream/sales.ossie.yaml, entity: field:orders.customer_id)
- [warning] nonportable-only: Field 'orders.order_date' has only nonportable dialects. (file: fixtures/upstream/sales.ossie.yaml, entity: field:orders.order_date)
- [warning] nonportable-only: Field 'orders.net_total' has only nonportable dialects. (file: fixtures/upstream/sales.ossie.yaml, entity: field:orders.net_total)
- [warning] nonportable-only: Field 'customers.customer_id' has only nonportable dialects. (file: fixtures/upstream/sales.ossie.yaml, entity: field:customers.customer_id)
- [warning] nonportable-only: Field 'customers.customer_name' has only nonportable dialects. (file: fixtures/upstream/sales.ossie.yaml, entity: field:customers.customer_name)
- [warning] nonportable-only: Metric 'revenue_per_customer' has only nonportable dialects. (file: fixtures/upstream/sales.ossie.yaml, entity: metric:revenue_per_customer)
- [warning] lossy-owl-construct: owl:Restriction on concept 'Customer'. (file: fixtures/upstream/acme-enterprise.ttl, entity: concept:Customer)
- [warning] lossy-owl-construct: owl:FunctionalProperty on concept 'placedBy'. (file: fixtures/upstream/acme-enterprise.ttl, entity: concept:placedBy)
- [warning] lossy-owl-construct: owl:inverseOf on concept 'placedBy'. (file: fixtures/upstream/acme-enterprise.ttl, entity: concept:placedBy)
- [warning] lossy-owl-construct: owl:InverseFunctionalProperty on concept 'supplies'. (file: fixtures/upstream/acme-enterprise.ttl, entity: concept:supplies)
- [warning] lossy-owl-construct: sh:maxCount on concept 'featuredOn'. (file: fixtures/upstream/acme-enterprise.ttl, entity: concept:featuredOn)
- [warning] lossy-owl-construct: rdfs:subPropertyOf on concept 'orderedBy'. (file: fixtures/upstream/acme-enterprise.ttl, entity: concept:orderedBy)
- [warning] lossy-owl-construct: owl:equivalentProperty on concept 'boughtBy'. (file: fixtures/upstream/acme-enterprise.ttl, entity: concept:boughtBy)
- [warning] relationship-cardinality-missing: Relationship 'orders_to_customers' has no cardinality or functional marker. (file: fixtures/upstream/sales.ossie.yaml, entity: relationship:orders_to_customers)
- [warning] relationship-cardinality-missing: Relationship 'orderedBy' has no cardinality or functional marker. (file: fixtures/upstream/acme-enterprise.ttl, entity: relationship:orderedBy)
- [warning] relationship-cardinality-missing: Relationship 'boughtBy' has no cardinality or functional marker. (file: fixtures/upstream/acme-enterprise.ttl, entity: relationship:boughtBy)
- [warning] unmapped-concept: Concept 'RetailCustomer' has no table or column mapping. (file: fixtures/upstream/acme-enterprise.ttl, entity: concept:RetailCustomer)
- [warning] unmapped-concept: Concept 'Churn' has no table or column mapping. (file: fixtures/upstream/acme-enterprise.ttl, entity: concept:Churn)
- [warning] disconnected-concept: Class 'RetailCustomer' has no relationships. (file: fixtures/upstream/acme-enterprise.ttl, entity: concept:RetailCustomer)
