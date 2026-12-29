"""Loaders for the three supported input formats."""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional, Tuple

import yaml
from rdflib import Graph, Namespace, RDF, RDFS, OWL, SKOS, SH, DCTERMS, XSD

from .model import (
    Concept,
    Dataset,
    Field,
    Metric,
    Model,
    Relationship,
    SourceFile,
)
from .utils import (
    flatten_nonportable,
    last_ident,
    norm_name,
    safe_str,
    table_name_from_source,
)


OSSIE_DATATYPES = {
    "String", "Integer", "Decimal", "Float", "Boolean",
    "Date", "Time", "DateTime", "DateTimeTz", "Opaque",
}

XSD_TO_OSSIE = {
    "string": "String",
    "boolean": "Boolean",
    "integer": "Integer",
    "int": "Integer",
    "long": "Integer",
    "decimal": "Decimal",
    "float": "Float",
    "double": "Float",
    "date": "Date",
    "time": "Time",
    "datetime": "DateTime",
    "anyuri": "String",
}


def detect_format(path: str, text: Optional[str] = None) -> str:
    if text is None:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
    low = text.lower()
    # Turtle / OWL
    if "@prefix" in low or "turtle" in low or "owl:class" in low or "skos:concept" in low:
        # ensure not yaml with prefix word
        if "uc:mapsto" in low or "owl:class" in low or "@prefix" in text:
            return "turtle"
    # Auto-Ontology native
    if "data_layer:" in low and "semantic_layer:" in low:
        return "auto_ontology"
    # Ossie YAML/JSON
    try:
        data = yaml.safe_load(text)
    except Exception:
        data = None
    if isinstance(data, dict):
        if "version" in data and "datasets" in data:
            return "ossie"
        if "data_layer" in data and "semantic_layer" in data:
            return "auto_ontology"
    # JSON
    try:
        data = json.loads(text)
    except Exception:
        data = None
    if isinstance(data, dict):
        if "version" in data and "datasets" in data:
            return "ossie"
        if "data_layer" in data and "semantic_layer" in data:
            return "auto_ontology"
    # extension fallback
    ext = os.path.splitext(path)[1].lower()
    if ext in (".ttl", ".turtle", ".owl"):
        return "turtle"
    if ext in (".json",):
        return "ossie"
    if ext in (".yaml", ".yml"):
        # default ossie if has version/datasets not caught? try
        return "ossie"
    return "ossie"


def load_file(path: str) -> Model:
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    fmt = detect_format(path, text)
    if fmt == "ossie":
        return load_ossie(path, text)
    if fmt == "auto_ontology":
        return load_auto(path, text)
    if fmt == "turtle":
        return load_turtle(path, text)
    raise ValueError(f"Unknown format for {path}")


def _ossie_nonportable_list(expr_obj: Any) -> List[str]:
    if not isinstance(expr_obj, dict):
        return []
    np = expr_obj.get("nonportable_dialects")
    return flatten_nonportable(np)


def _ossie_expr_sql(expr_obj: Any) -> Optional[str]:
    if not isinstance(expr_obj, dict):
        return None
    sql = expr_obj.get("sql")
    if sql is None:
        return None
    return str(sql)


def load_ossie(path: str, text: str) -> Model:
    data = None
    try:
        data = yaml.safe_load(text)
    except Exception:
        data = None
    if not isinstance(data, dict):
        try:
            data = json.loads(text)
        except Exception:
            data = {}
    if not isinstance(data, dict):
        data = {}

    version = data.get("version")
    model_name = data.get("name")

    # datasets
    datasets: List[Dataset] = []
    fields: List[Field] = []
    metrics: List[Metric] = []
    concepts: List[Concept] = []

    raw_datasets = data.get("datasets") or []
    for ds in raw_datasets:
        if not isinstance(ds, dict):
            continue
        dname = ds.get("name")
        source = ds.get("source")
        # source may be dict
        if isinstance(source, dict):
            kind = source.get("kind")
            ident = source.get("identifier")
            if isinstance(ident, list):
                source = ".".join(str(x) for x in ident)
            else:
                source = str(source)
        source_str = safe_str(source)
        pk = ds.get("primary_key") or []
        if not isinstance(pk, list):
            pk = [pk]
        pk = [str(x) for x in pk]
        uk = ds.get("unique_keys") or []
        if not isinstance(uk, list):
            uk = []
        uk_norm = []
        for k in uk:
            if isinstance(k, list):
                uk_norm.append([str(x) for x in k])
            else:
                uk_norm.append([str(k)])
        desc = ds.get("description")
        ds_synonyms = []
        ai = ds.get("ai_context")
        if isinstance(ai, dict):
            syn = ai.get("synonyms")
            if isinstance(syn, list):
                ds_synonyms = [str(x) for x in syn]
        datasets.append(Dataset(name=str(dname), source=source_str, primary_key=pk, unique_keys=uk_norm, description=safe_str(desc), synonyms=ds_synonyms))

        # concept per dataset
        synonyms = ds_synonyms
        if not isinstance(ai, dict):
            ai = ds.get("ai_context")
        if isinstance(ai, dict):
            syn = ai.get("synonyms")
            if isinstance(syn, list):
                synonyms = [str(x) for x in syn]
        concepts.append(Concept(
            id=f"dataset:{dname}",
            kind="dataset",
            name=str(dname),
            labels=[str(dname)],
            synonyms=synonyms,
            description=safe_str(desc),
            definition=None,
            maps_to={"table": table_name_from_source(source_str), "column": None},
            source=path,
            raw_constructs=[],
        ))

        # fields
        for fld in (ds.get("fields") or []):
            if not isinstance(fld, dict):
                continue
            fname = fld.get("name")
            expr = fld.get("expression")
            sql = _ossie_expr_sql(expr)
            np_list = _ossie_nonportable_list(expr)
            dim = fld.get("dimension")
            datatype = fld.get("datatype")
            fdesc = fld.get("description")
            fai = fld.get("ai_context")
            fsyn = []
            if isinstance(fai, dict):
                fs = fai.get("synonyms")
                if isinstance(fs, list):
                    fsyn = [str(x) for x in fs]
            fields.append(Field(
                dataset=str(dname),
                name=str(fname),
                expression_sql=sql,
                expression_nonportable=np_list,
                dimension=dim,
                datatype=safe_str(datatype),
                description=safe_str(fdesc),
                synonyms=fsyn,
            ))

        # dataset-scoped metrics
        for m in (ds.get("metrics") or []):
            if not isinstance(m, dict):
                continue
            mname = m.get("name")
            expr = m.get("expression")
            sql = _ossie_expr_sql(expr)
            np_list = _ossie_nonportable_list(expr)
            desc_m = m.get("description")
            datatype = m.get("datatype")
            mai = m.get("ai_context")
            msyn = []
            if isinstance(mai, dict):
                ms = mai.get("synonyms")
                if isinstance(ms, list):
                    msyn = [str(x) for x in ms]
            # datasets referenced: this dataset
            metrics.append(Metric(
                name=str(mname),
                description=safe_str(desc_m),
                expression_sql=sql,
                expression_nonportable=np_list,
                datasets_referenced=[str(dname)],
                datatype=safe_str(datatype),
                synonyms=msyn,
            ))

    # model-scoped metrics (root)
    for m in (data.get("metrics") or []):
        if not isinstance(m, dict):
            continue
        mname = m.get("name")
        expr = m.get("expression")
        sql = _ossie_expr_sql(expr)
        np_list = _ossie_nonportable_list(expr)
        desc_m = m.get("description")
        datatype = m.get("datatype")
        mai = m.get("ai_context")
        msyn = []
        if isinstance(mai, dict):
            ms = mai.get("synonyms")
            if isinstance(ms, list):
                msyn = [str(x) for x in ms]
        # parse datasets referenced from sql
        referenced = _parse_ossie_metric_refs(sql, [d.name for d in datasets])
        metrics.append(Metric(
            name=str(mname),
            description=safe_str(desc_m),
            expression_sql=sql,
            expression_nonportable=np_list,
            datasets_referenced=referenced,
            datatype=safe_str(datatype),
            synonyms=msyn,
        ))

    # relationships
    relationships: List[Relationship] = []
    for rel in (data.get("relationships") or []):
        if not isinstance(rel, dict):
            continue
        rname = rel.get("name")
        from_ds = rel.get("from")
        to_ds = rel.get("to")
        from_cols = rel.get("from_columns") or []
        to_cols = rel.get("to_columns") or []
        if not isinstance(from_cols, list):
            from_cols = [from_cols]
        if not isinstance(to_cols, list):
            to_cols = [to_cols]
        from_cols = [str(x) for x in from_cols]
        to_cols = [str(x) for x in to_cols]
        card = rel.get("cardinality")
        rdesc = rel.get("description")
        rai = rel.get("ai_context")
        rsyn = []
        if isinstance(rai, dict):
            rs = rai.get("synonyms")
            if isinstance(rs, list):
                rsyn = [str(x) for x in rs]
        relationships.append(Relationship(
            name=str(rname),
            from_dataset=str(from_ds),
            to_dataset=str(to_ds),
            from_fields=from_cols,
            to_fields=to_cols,
            description=safe_str(rdesc),
            cardinality=safe_str(card),
            synonyms=rsyn,
        ))

    source = SourceFile(path=path, format="ossie", model_name=model_name, version=safe_str(version))
    return Model(source=source, concepts=concepts, datasets=datasets, fields=fields, metrics=metrics, relationships=relationships)


def _parse_ossie_metric_refs(sql: Optional[str], dataset_names: List[str]) -> List[str]:
    if not sql:
        return []
    refs = set()
    # find dataset.field patterns
    for m in __import__("re").finditer(r"\b([A-Za-z_][\w]*)\.([A-Za-z_][\w]*)\b", sql):
        ds = m.group(1)
        if ds in dataset_names or ds.lower() in [d.lower() for d in dataset_names]:
            refs.add(ds)
    # AGG(dataset.metric)
    for m in __import__("re").finditer(r"AGG\s*\(\s*([A-Za-z_][\w]*)\.([A-Za-z_][\w]*)\s*\)", sql, __import__("re").IGNORECASE):
        ds = m.group(1)
        refs.add(ds)
    return sorted(refs)


def load_auto(path: str, text: str) -> Model:
    data = yaml.safe_load(text)
    if not isinstance(data, dict):
        data = {}
    dl = data.get("data_layer") or {}
    sl = data.get("semantic_layer") or {}

    # map table id -> (table name, dataset source, columns list)
    table_by_id: Dict[str, Dict[str, Any]] = {}
    datasets: List[Dataset] = []
    fields: List[Field] = []
    # tables
    for db in (dl.get("databases") or []):
        dbname = db.get("name") or db.get("database_name") or ""
        # database_name may be on schema
        for schema in (db.get("schemas") or []):
            sname = schema.get("name", "")
            dbname2 = schema.get("database_name") or dbname
            for table in (schema.get("tables") or []):
                tname = table.get("name")
                tid = table.get("id")
                source = f"{dbname2}.{sname}.{tname}" if dbname2 and sname else str(tname)
                pk = table.get("pk") or []
                if not isinstance(pk, list):
                    pk = [pk]
                pk = [str(x) for x in pk]
                datasets.append(Dataset(name=str(tname), source=source, primary_key=pk, description=safe_str(table.get("description"))))
                table_by_id[str(tid)] = {"name": str(tname), "source": source, "table": table}
                # fields from columns
                for col in (table.get("columns") or []):
                    cname = col.get("name")
                    fields.append(Field(
                        dataset=str(tname),
                        name=str(cname),
                        expression_sql=str(cname),
                        expression_nonportable=[],
                        dimension=None,
                        datatype=safe_str(col.get("type")) if col.get("type") else None,
                    ))

    # foreign keys -> map column id to (table, column name)
    col_owner: Dict[str, Tuple[str, str]] = {}
    for db in (dl.get("databases") or []):
        for schema in (db.get("schemas") or []):
            for table in (schema.get("tables") or []):
                tname = table.get("name")
                for col in (table.get("columns") or []):
                    col_owner[str(col.get("id"))] = (str(tname), str(col.get("name")))

    relationships: List[Relationship] = []
    for fk in (dl.get("foreign_keys") or []):
        src = col_owner.get(str(fk.get("source_column_id")))
        tgt = col_owner.get(str(fk.get("target_column_id")))
        if src and tgt:
            relationships.append(Relationship(
                name=f"fk_{src[0]}_{tgt[0]}",
                from_dataset=src[0],
                to_dataset=tgt[0],
                from_fields=[src[1]],
                to_fields=[tgt[1]],
                description=None,
                cardinality=None,
            ))
    for join in (dl.get("joins") or []):
        src_tid = str(join.get("source_table_id"))
        tgt_tid = str(join.get("target_table_id"))
        src_table = table_by_id.get(src_tid, {}).get("name")
        tgt_table = table_by_id.get(tgt_tid, {}).get("name")
        if not src_table or not tgt_table:
            continue
        for jc in (join.get("join_columns") or []):
            relationships.append(Relationship(
                name=f"join_{src_table}_{tgt_table}",
                from_dataset=src_table,
                to_dataset=tgt_table,
                from_fields=[str(jc.get("source"))],
                to_fields=[str(jc.get("target"))],
                description=None,
                cardinality=None,
            ))

    # semantic layer terms -> concepts
    concepts: List[Concept] = []
    term_to_tables: Dict[str, List[str]] = {}
    for term in (sl.get("terms") or []):
        tname = term.get("name")
        desc = term.get("description")
        represents = term.get("represents") or []
        table_names = []
        for rid in represents:
            tn = table_by_id.get(str(rid), {}).get("name")
            if tn:
                table_names.append(tn)
        term_to_tables[str(tname)] = table_names
        maps_table = table_names[0] if table_names else None
        concepts.append(Concept(
            id=f"term:{tname}",
            kind="term",
            name=str(tname),
            labels=[str(tname)],
            synonyms=[],
            description=safe_str(desc) if desc else None,
            definition=None,
            maps_to={"table": maps_table, "column": None},
            source=path,
            raw_constructs=[],
        ))
        # columns_attributes -> fields (ensure)
        for ca in (term.get("columns_attributes") or []):
            cname = ca.get("name")
            # find column by id
            cid = ca.get("column_id")
            owner = col_owner.get(str(cid))
            ds_name = owner[0] if owner else str(tname)
            col_name = owner[1] if owner else str(cname)
            # add field if not exists
            if not any(f.dataset == ds_name and f.name == str(cname) for f in fields):
                fields.append(Field(
                    dataset=ds_name,
                    name=str(cname),
                    expression_sql=col_name,
                    expression_nonportable=[],
                    dimension=None,
                    datatype=None,
                ))

    # sql_attributes manual -> fields + metrics? manual attributes are fields
    for sa in ((sl.get("sql_attributes") or {}).get("manual") or []):
        name = sa.get("name")
        sql = sa.get("sql")
        term_id = sa.get("term_id")
        # find term name for dataset
        term_name = None
        for term in (sl.get("terms") or []):
            if str(term.get("id")) == str(term_id):
                term_name = term.get("name")
        ds_name = str(term_name) if term_name else None
        # fields referenced
        sql_cols = sa.get("sql_column_is") or []
        # not adding as field? It is a derived field; add field
        if ds_name:
            fields.append(Field(
                dataset=ds_name,
                name=str(name),
                expression_sql=safe_str(sql),
                expression_nonportable=[],
                dimension=None,
                datatype=None,
            ))

    # custom_analyses -> metrics
    metrics: List[Metric] = []
    dataset_names = [d.name for d in datasets]
    for ca in (sl.get("custom_analyses") or []):
        name = ca.get("name")
        sql = ca.get("sql")
        desc = ca.get("description")
        referenced = []
        for dn in dataset_names:
            if str(dn).lower() in str(sql).lower():
                referenced.append(str(dn))
        # dedup
        referenced = sorted(set(referenced))
        metrics.append(Metric(
            name=str(name),
            description=safe_str(desc) if desc else None,
            expression_sql=safe_str(sql),
            expression_nonportable=[],
            datasets_referenced=referenced,
            datatype=None,
        ))

    # concepts from terms already; synonyms? none
    # ensure concept maps_to normalized? ok

    model_name = None  # auto has no top-level name
    # maybe use first db id? leave None
    source = SourceFile(path=path, format="auto_ontology", model_name=model_name, version=None)
    return Model(source=source, concepts=concepts, datasets=datasets, fields=fields, metrics=metrics, relationships=relationships)


def load_turtle(path: str, text: str) -> Model:
    g = Graph()
    g.parse(data=text, format="turtle")

    UC = Namespace("https://unitycatalog.io/ns/knowledge#")
    EX = None

    # helper to get local name
    def local(uri):
        u = str(uri)
        if "#" in u:
            return u.rsplit("#", 1)[-1]
        if "/" in u:
            return u.rsplit("/", 1)[-1]
        return u

    def get_values(subj, pred):
        return [o for o in g.objects(subj, pred)]

    def first_value(subj, pred):
        vals = get_values(subj, pred)
        return vals[0] if vals else None

    def literal_list(subj, pred):
        out = []
        for o in g.objects(subj, pred):
            out.append(str(o))
        return out

    # table map: uri -> full name
    table_fullname: Dict[str, str] = {}
    for s in g.subjects(RDF.type, UC.Table):
        fn = first_value(s, UC.fullName)
        if fn is None:
            fn = first_value(s, RDFS.label)
        table_fullname[str(s)] = str(fn) if fn is not None else local(s)

    concepts: List[Concept] = []
    relationships: List[Relationship] = []
    fields: List[Field] = []

    # classes
    classes = list(g.subjects(RDF.type, OWL.Class))
    class_names = set()
    class_maps: Dict[str, Dict[str, Optional[str]]] = {}
    for c in classes:
        cname = local(c)
        class_names.add(cname)
        labels = literal_list(c, RDFS.label) + literal_list(c, SKOS.prefLabel)
        # skos:prefLabel maybe
        alt = []
        for o in g.objects(c, SKOS.altLabel):
            alt.append(str(o))
        desc = first_value(c, DCTERMS.description)
        if desc is None:
            desc = first_value(c, RDFS.comment)
        definition = first_value(c, SKOS.definition)
        # mapsTo
        mt = first_value(c, UC.mapsTo)
        maps_table = None
        if mt is not None:
            maps_table = table_fullname.get(str(mt), local(mt))
        # raw constructs
        raw = []
        # restriction as subclass
        for o in g.objects(c, RDFS.subClassOf):
            if (o, RDF.type, OWL.Restriction) in g:
                raw.append("owl:Restriction")
                # maybe onProperty/someValuesFrom not needed
        # subClassOf class (not restriction) not lossy
        concepts.append(Concept(
            id=str(c),
            kind="class",
            name=cname,
            labels=labels,
            synonyms=alt,
            description=safe_str(desc),
            definition=safe_str(definition),
            maps_to={"table": maps_table, "column": None},
            source=path,
            raw_constructs=raw,
        ))
        class_maps[cname] = {"table": maps_table, "column": None}

    # datatype properties
    for p in g.subjects(RDF.type, OWL.DatatypeProperty):
        pname = local(p)
        labels = literal_list(p, RDFS.label) + literal_list(p, SKOS.prefLabel)
        alt = [str(o) for o in g.objects(p, SKOS.altLabel)]
        desc = first_value(p, DCTERMS.description)
        if desc is None:
            desc = first_value(p, RDFS.comment)
        definition = first_value(p, SKOS.definition)
        domain = first_value(p, RDFS.domain)
        domain_name = local(domain) if domain is not None else None
        rng = first_value(p, RDFS.range)
        rng_str = str(rng) if rng is not None else None
        datatype = None
        if rng_str:
            low = rng_str.lower()
            for k, v in XSD_TO_OSSIE.items():
                if k in low:
                    datatype = v
                    break
        mt = first_value(p, UC.mapsTo)
        maps_table = None
        if mt is not None:
            maps_table = table_fullname.get(str(mt), local(mt))
        mc = first_value(p, UC.mapsToColumn)
        maps_column = str(mc) if mc is not None else None
        # raw constructs
        raw = []
        if (p, RDF.type, OWL.FunctionalProperty) in g:
            raw.append("owl:FunctionalProperty")
        # check subPropertyOf
        for o in g.objects(p, RDFS.subPropertyOf):
            raw.append("rdfs:subPropertyOf")
        for o in g.objects(p, OWL.equivalentProperty):
            raw.append("owl:equivalentProperty")
        for o in g.objects(p, OWL.inverseOf):
            raw.append("owl:inverseOf")
        # sh:maxCount
        mc2 = first_value(p, SH.maxCount)
        if mc2 is not None:
            raw.append("sh:maxCount")
        concepts.append(Concept(
            id=str(p),
            kind="property",
            name=pname,
            labels=labels,
            synonyms=alt,
            description=safe_str(desc),
            definition=safe_str(definition),
            maps_to={"table": maps_table, "column": maps_column},
            source=path,
            raw_constructs=raw,
        ))
        # field
        if domain_name:
            fields.append(Field(
                dataset=domain_name,
                name=pname,
                expression_sql=None,
                expression_nonportable=[],
                dimension=None,
                datatype=datatype,
            ))

    # object properties -> relationships + concept maybe not concept
    for p in g.subjects(RDF.type, OWL.ObjectProperty):
        pname = local(p)
        labels = literal_list(p, RDFS.label) + literal_list(p, SKOS.prefLabel)
        alt = [str(o) for o in g.objects(p, SKOS.altLabel)]
        desc = first_value(p, DCTERMS.description)
        if desc is None:
            desc = first_value(p, RDFS.comment)
        definition = first_value(p, SKOS.definition)
        domain = first_value(p, RDFS.domain)
        rng = first_value(p, RDFS.range)
        domain_name = local(domain) if domain is not None else None
        range_name = local(rng) if rng is not None else None
        # raw constructs
        raw = []
        if (p, RDF.type, OWL.FunctionalProperty) in g:
            raw.append("owl:FunctionalProperty")
        if (p, RDF.type, OWL.InverseFunctionalProperty) in g:
            raw.append("owl:InverseFunctionalProperty")
        for o in g.objects(p, RDFS.subPropertyOf):
            raw.append("rdfs:subPropertyOf")
        for o in g.objects(p, OWL.equivalentProperty):
            raw.append("owl:equivalentProperty")
        for o in g.objects(p, OWL.inverseOf):
            raw.append("owl:inverseOf")
        mc2 = first_value(p, SH.maxCount)
        if mc2 is not None:
            raw.append("sh:maxCount")
        # cardinality string
        cardinality = None
        if (p, RDF.type, OWL.FunctionalProperty) in g:
            cardinality = "FunctionalProperty"
        if (p, RDF.type, OWL.InverseFunctionalProperty) in g:
            cardinality = "InverseFunctionalProperty" if cardinality is None else cardinality
        if mc2 is not None:
            cardinality = f"maxCount {mc2}" if cardinality is None else cardinality
        # We also create a concept for object property? No, to avoid unmapped noise. But raw constructs need be checked. 
        # Store raw constructs on a synthetic concept? Lossy check scans relationships too. We'll attach raw to relationship? Relationship has no raw_constructs field. 
        # Add a concept of kind "property" for object property to preserve raw constructs and unmapped? Object properties often unmapped; but we don't want unmapped noise.
        # Instead, attach raw constructs to relationship by adding field? Relationship has cardinality only. 
        # We'll create a parallel concept with kind "object-property" but mark mapped? Object property has no maps_to, so unmapped-concept would flag. To avoid, we can skip unmapped for kind object-property in checks.
        concepts.append(Concept(
            id=str(p),
            kind="object-property",
            name=pname,
            labels=labels,
            synonyms=alt,
            description=safe_str(desc),
            definition=safe_str(definition),
            maps_to={"table": None, "column": None},
            source=path,
            raw_constructs=raw,
        ))
        if domain_name and range_name:
            relationships.append(Relationship(
                name=pname,
                from_dataset=domain_name,
                to_dataset=range_name,
                from_fields=[],
                to_fields=[],
                description=safe_str(definition),
                cardinality=cardinality,
            ))

    # skos concepts
    for c in g.subjects(RDF.type, SKOS.Concept):
        cname_local = local(c)
        # use prefLabel as name if available
        pref = first_value(c, SKOS.prefLabel)
        name = str(pref) if pref is not None else cname_local
        alt = [str(o) for o in g.objects(c, SKOS.altLabel)]
        desc = first_value(c, SKOS.definition)
        if desc is None:
            desc = first_value(c, DCTERMS.description)
        # maps? none
        concepts.append(Concept(
            id=str(c),
            kind="concept",
            name=name,
            labels=[name],
            synonyms=alt,
            description=None,
            definition=safe_str(desc),
            maps_to={"table": None, "column": None},
            source=path,
            raw_constructs=[],
        ))

    # concepts raw_constructs for restriction already added to class.
    # For object-property raw constructs stored in concept kind object-property; lossy check will scan all concepts including object-property. Good.

    # disconnected/unmapped checks will consider kind. We'll handle in checks.

    source = SourceFile(path=path, format="turtle", model_name=None, version=None)
    return Model(source=source, concepts=concepts, datasets=[], fields=fields, metrics=[], relationships=relationships)
