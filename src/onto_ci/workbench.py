"""Deterministic workbench query engine for OntoCI ontologies."""

from __future__ import annotations

import json
import re
import sqlite3
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .loaders import load_file
from .model import Field as OntoField, Metric as OntoMetric, Model, Relationship
from .utils import norm_name, norm_text, table_name_from_source

UNSUPPORTED_CONCEPTS = [
    "profit", "refund", "churn", "ad spend", "active customers", "active",
    "revenue", "valuation", "burn rate", "burn", "headcount", "employee",
    "employees", "ebitda", "margin",
]

STRUCTURAL_WORDS = {
    "what", "which", "who", "whom", "whose", "where", "when", "why", "is", "are",
    "was", "were", "be", "been", "being", "the", "a", "an", "of", "in", "for",
    "by", "per", "across", "show", "me", "give", "list", "how", "many", "much",
    "total", "top", "bottom", "lowest", "highest", "most", "least", "largest",
    "biggest", "and", "or", "to", "with", "all", "do", "does", "did", "has",
    "have", "had", "we", "there", "number", "get", "gets", "got", "from",
    "about", "over", "under", "during", "announced", "raised", "received",
    "attracted", "backed", "led", "went", "go", "goes", "into", "tell",
}


class _MedianAggregate:
    def __init__(self):
        self.values: List[float] = []

    def step(self, value: Any):
        if value is not None:
            self.values.append(float(value))

    def finalize(self) -> Optional[float]:
        if not self.values:
            return None
        values = sorted(self.values)
        n = len(values)
        mid = n // 2
        if n % 2:
            return values[mid]
        return (values[mid - 1] + values[mid]) / 2.0


def connect_sqlite(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.create_aggregate("MEDIAN", 1, _MedianAggregate)
    return conn


@dataclass
class WorkbenchResult:
    supported: bool
    answer_text: str
    rows: List[Dict[str, Any]] = field(default_factory=list)
    columns: List[str] = field(default_factory=list)
    generated_sql: str = ""
    matched_terms: List[Dict[str, Any]] = field(default_factory=list)
    join_path: List[str] = field(default_factory=list)
    filters: List[Dict[str, Any]] = field(default_factory=list)
    refusal_reason: Optional[str] = None
    metric: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "supported": self.supported,
            "answer_text": self.answer_text,
            "rows": self.rows,
            "columns": self.columns,
            "generated_sql": self.generated_sql,
            "matched_terms": self.matched_terms,
            "join_path": self.join_path,
            "filters": self.filters,
            "refusal_reason": self.refusal_reason,
            "metric": self.metric,
        }


def _sqlite_datatype(decl: Optional[str]) -> Optional[str]:
    if not decl:
        return None
    d = str(decl).lower()
    if "int" in d:
        return "Integer"
    if "real" in d or "float" in d or "double" in d or "decimal" in d or "numeric" in d:
        return "Decimal"
    if "date" in d or "time" in d:
        return "Date"
    if "bool" in d:
        return "Boolean"
    return "String"


def build_schema_only_model(db_path: str) -> Model:
    from .model import Dataset, Field, Model, SourceFile

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    ).fetchall()]
    datasets = []
    fields = []
    relationships = []
    for t in tables:
        cols_info = conn.execute(f"PRAGMA table_info({t})").fetchall()
        pk_cols = [ci[1] for ci in cols_info if ci[5] and ci[5] > 0]
        if not pk_cols and cols_info:
            pk_cols = [cols_info[0][1]]
        datasets.append(Dataset(name=t, source=t, primary_key=pk_cols, description=None, synonyms=[]))
        for ci in cols_info:
            col = ci[1]
            typ = ci[2]
            fields.append(Field(
                dataset=t,
                name=col,
                expression_sql=col,
                expression_nonportable=[],
                dimension=None,
                datatype=_sqlite_datatype(typ),
                description=None,
                synonyms=[],
            ))
        for fk in conn.execute(f"PRAGMA foreign_key_list({t})").fetchall():
            # fk: id, seq, table, from, to, on_update, on_delete, match
            target = fk[2]
            from_col = fk[3]
            to_col = fk[4] if fk[4] else from_col
            relationships.append(Relationship(
                name=f"{t}_{target}",
                from_dataset=t,
                to_dataset=target,
                from_fields=[from_col],
                to_fields=[to_col],
                description=None,
                cardinality=None,
                synonyms=[],
            ))
    conn.close()
    source = SourceFile(path=db_path, format="schema_only", model_name="schema_only", version=None)
    return Model(source=source, concepts=[], datasets=datasets, fields=fields, metrics=[], relationships=relationships)


class Workbench:
    def __init__(self, ontology_path: str, db_path: str, mode: str = "ontology"):
        self.mode = mode
        if mode == "schema_only":
            self.model = build_schema_only_model(db_path)
        else:
            self.model = load_file(ontology_path)
        self.db_path = db_path
        self.conn = connect_sqlite(db_path)

        # dataset -> table name
        self.dataset_table: Dict[str, str] = {}
        for d in self.model.datasets:
            self.dataset_table[d.name] = table_name_from_source(d.source) or d.name

        # field index
        self.fields: List[OntoField] = list(self.model.fields)
        self.metrics: List[OntoMetric] = list(self.model.metrics)
        self.relationships: List[Relationship] = list(self.model.relationships)

        # distinct values cache
        self._distinct_cache: Dict[Tuple[str, str], List[Any]] = {}
        self._clean_values_cache: Dict[Tuple[str, str], List[Tuple[Any, str]]] = {}

        # phrase maps
        self.metric_phrases: Dict[str, Dict[str, Any]] = {}
        self.dimension_phrases: Dict[str, Dict[str, Any]] = {}
        self._build_phrases()

    def _build_phrases(self):
        for m in self.metrics:
            phrases = set()
            phrases.add(norm_text(m.name))
            phrases.add(norm_text(m.name.replace("_", " ")))
            for syn in (m.synonyms or []):
                phrases.add(norm_text(syn))
            for ph in phrases:
                if ph and ph not in self.metric_phrases:
                    self.metric_phrases[ph] = {"kind": "metric", "name": m.name, "obj": m, "evidence": "name/synonym"}
        # fields as dimensions
        for f in self.fields:
            phrases = set()
            phrases.add(norm_text(f.name))
            phrases.add(norm_text(f.name.replace("_", " ")))
            for syn in (f.synonyms or []):
                phrases.add(norm_text(syn))
            for ph in phrases:
                if ph and ph not in self.dimension_phrases:
                    self.dimension_phrases[ph] = {"kind": "dimension", "name": f.name, "obj": f, "evidence": "name/synonym"}

    def _find_phrases(self, text: str, phrase_map: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
        words = text.split()
        n = len(words)
        candidates = []
        for phrase, target in phrase_map.items():
            pw = phrase.split()
            L = len(pw)
            if L == 0 or L > n:
                continue
            i = 0
            while i <= n - L:
                if words[i:i + L] == pw:
                    candidates.append((i, i + L, phrase, target))
                    i += 1
                else:
                    i += 1
        # greedy longest
        candidates.sort(key=lambda c: (-(c[1] - c[0]), c[0]))
        selected = []
        used = set()
        for start, end, phrase, target in candidates:
            if any(pos in used for pos in range(start, end)):
                continue
            used.update(range(start, end))
            selected.append({"phrase": phrase, "target": target, "start": start, "end": end})
        return selected

    def _is_filterable(self, f: OntoField) -> bool:
        if isinstance(f.dimension, dict) and f.dimension.get("filterable") is False:
            return False
        return True

    def _is_time_field(self, f: OntoField) -> bool:
        return isinstance(f.dimension, dict) and bool(f.dimension.get("is_time"))

    def _clean_values(self, f: OntoField) -> List[Tuple[Any, str]]:
        key = (f.dataset, f.name)
        cached = self._clean_values_cache.get(key)
        if cached is not None:
            return cached
        out = []
        for v in self._distinct_values(f):
            if v is None:
                continue
            nv = re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", norm_text(str(v)))).strip()
            if nv:
                out.append((v, nv))
        self._clean_values_cache[key] = out
        return out

    def _distinct_values(self, f: OntoField) -> List[Any]:
        key = (f.dataset, f.name)
        if key in self._distinct_cache:
            return self._distinct_cache[key]
        table = self.dataset_table[f.dataset]
        expr = self._qualify_simple(f.expression_sql or f.name, f.dataset)
        # for function expressions, query distinct expression
        sql = f"SELECT DISTINCT {expr} AS v FROM {table} AS {f.dataset}"
        try:
            vals = [r[0] for r in self.conn.execute(sql).fetchall()]
        except Exception:
            vals = []
        self._distinct_cache[key] = vals
        return vals

    def _qualify_simple(self, expr: str, dataset: str) -> str:
        expr = expr.strip()
        if "." in expr:
            return expr
        cols = {fld.name for fld in self.fields if fld.dataset == dataset}
        # replace bare column identifiers
        def repl(m):
            ident = m.group(0)
            if ident in cols:
                return f"{dataset}.{ident}"
            return ident
        # only if contains function or spaces; regex replace identifiers not already qualified
        return re.sub(r"\b[a-zA-Z_][\w]*\b", repl, expr)

    def _qualify_field(self, f: OntoField) -> str:
        expr = f.expression_sql or f.name
        return self._qualify_simple(expr, f.dataset)

    def _bfs_path(self, start: str, target: str) -> Optional[List[str]]:
        if start == target:
            return [start]
        adj: Dict[str, List[str]] = {}
        for r in self.relationships:
            adj.setdefault(r.from_dataset, []).append(r.to_dataset)
            adj.setdefault(r.to_dataset, []).append(r.from_dataset)
        q = deque()
        q.append((start, [start]))
        seen = {start}
        while q:
            node, path = q.popleft()
            for nb in adj.get(node, []):
                if nb in seen:
                    continue
                if nb == target:
                    return path + [nb]
                seen.add(nb)
                q.append((nb, path + [nb]))
        return None

    def _find_relationship(self, a: str, b: str) -> Optional[Relationship]:
        for r in self.relationships:
            if {r.from_dataset, r.to_dataset} == {a, b}:
                return r
        return None

    def _format_number(self, value: Any, datatype: Optional[str]) -> str:
        if isinstance(value, bool):
            return str(value)
        if isinstance(value, int):
            return f"{value:,}"
        if isinstance(value, float):
            if datatype and datatype.lower() in ("integer",):
                return f"{int(round(value)):,}"
            return f"{value:,.2f}"
        return str(value)

    def ask(self, question: str) -> WorkbenchResult:
        q_norm = re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", norm_text(question))).strip()

        # metric resolution
        metric_matches = self._find_phrases(q_norm, self.metric_phrases)
        dim_matches = self._find_phrases(q_norm, self.dimension_phrases)

        metric_info = None
        multiple_metrics: List[str] = []
        if metric_matches:
            def overlaps_dim(mm):
                for dm in dim_matches:
                    if not (mm["end"] <= dm["start"] or dm["end"] <= mm["start"]):
                        return True
                return False
            pool = [mm for mm in metric_matches if not overlaps_dim(mm)]
            if not pool:
                pool = metric_matches
            chosen = max(pool, key=lambda m: (len(m["phrase"].split()), m["start"]))
            best_len = len(chosen["phrase"].split())
            tied = sorted({m["target"]["name"] for m in pool if len(m["phrase"].split()) == best_len})
            if len(tied) > 1:
                multiple_metrics = tied
            else:
                metric_info = chosen["target"]
        metric = metric_info["obj"] if metric_info else None
        if multiple_metrics:
            reason = (
                "Question asks for multiple metrics: " + ", ".join(multiple_metrics) + ". "
                "Ask for one metric at a time. Supported metrics: "
                + ", ".join(m.name for m in self.metrics) + "."
            )
            return WorkbenchResult(supported=False, answer_text="Unsupported question.", refusal_reason=reason)

        # unsupported concept detection
        # remove matched phrase words and structural words
        matched_phrases = [m["phrase"] for m in metric_matches] + [d["phrase"] for d in dim_matches]
        tokens = q_norm.split()
        # remove matched phrases
        remaining_tokens = list(tokens)
        for ph in matched_phrases:
            pw = ph.split()
            # remove all occurrences
            i = 0
            while i <= len(remaining_tokens) - len(pw):
                if remaining_tokens[i:i + len(pw)] == pw:
                    del remaining_tokens[i:i + len(pw)]
                else:
                    i += 1
        # remove numeric tokens
        remaining_tokens = [t for t in remaining_tokens if not re.fullmatch(r"\d+", t)]
        # remove structural words
        remaining_tokens = [t for t in remaining_tokens if t not in STRUCTURAL_WORDS]
        # remove distinct values that appear
        all_values = set()
        for f in self.fields:
            if "id" in f.name.lower() or not self._is_filterable(f):
                continue
            for _, nv in self._clean_values(f):
                all_values.add(nv)
        known_words = set(STRUCTURAL_WORDS) | all_values
        for v in all_values:
            if v and v in q_norm and re.search(r"(?<!\w)" + re.escape(v) + r"(?!\w)", q_norm):
                known_words.update(v.split())
        for m in self.metrics:
            for txt in [m.name] + (m.synonyms or []):
                known_words.update(norm_text(txt).split())
        for f in self.fields:
            for txt in [f.name] + (f.synonyms or []):
                known_words.update(norm_text(txt).split())
        # remove value and known words
        filtered_remaining = []
        for t in remaining_tokens:
            if t in all_values or t in known_words:
                continue
            filtered_remaining.append(t)
        unknown_concept = " ".join(filtered_remaining).strip()

        # explicit unsupported concept check
        explicit_unsupported = None
        for uc in UNSUPPORTED_CONCEPTS:
            if re.search(r"(?<!\w)" + re.escape(uc) + r"(?!\w)", q_norm):
                if any(uc in phrase for phrase in matched_phrases):
                    continue
                explicit_unsupported = uc
                break

        supported_terms = [m.name for m in self.metrics] + [f.name for f in self.fields]

        if metric is None:
            # refusal
            missing = unknown_concept if unknown_concept else "metric"
            # if explicit unsupported, use it
            if explicit_unsupported:
                missing = explicit_unsupported
            reason = f"Unsupported or unrecognized concept: {missing}. Supported metrics: {', '.join(m.name for m in self.metrics)}. Supported dimensions: {', '.join(sorted(set(f.name for f in self.fields)))}."
            return WorkbenchResult(supported=False, answer_text="Unsupported question.", refusal_reason=reason, matched_terms=[])

        if explicit_unsupported:
            reason = f"Unsupported or unrecognized concept: {explicit_unsupported}. Supported metrics: {', '.join(m.name for m in self.metrics)}. Supported dimensions: {', '.join(sorted(set(f.name for f in self.fields)))}."
            return WorkbenchResult(supported=False, answer_text="Unsupported question.", refusal_reason=reason, matched_terms=[])

        if unknown_concept:
            # essential unknown term remains
            reason = f"Unsupported or unrecognized concept: {unknown_concept}. Supported metrics: {', '.join(m.name for m in self.metrics)}. Supported dimensions: {', '.join(sorted(set(f.name for f in self.fields)))}."
            return WorkbenchResult(supported=False, answer_text="Unsupported question.", refusal_reason=reason, matched_terms=[])

        # parse top/bottom N
        top_n = None
        lowest = False
        m_top = re.search(r"\btop\s+(\d+)\b", q_norm)
        m_low = re.search(r"\b(lowest|bottom)\s+(\d+)\b", q_norm)
        if m_top:
            top_n = int(m_top.group(1))
        if m_low:
            lowest = True
            top_n = int(m_low.group(2))

        # group dimension detection
        group_field = None
        # top/bottom pattern: dimension phrase between number and "by"
        if top_n is not None:
            # find phrase after number before by
            m = re.search(r"(?:top|lowest|bottom)\s+\d+\s+(.+?)\s+by\b", q_norm)
            if m:
                seg = m.group(1).strip()
                # find dimension phrase contained
                for dm in dim_matches:
                    if dm["phrase"] in seg or seg in dm["phrase"]:
                        group_field = dm["target"]["obj"]
                        break
        if group_field is None:
            # after by/per/across
            for kw in [" by ", " per ", " across "]:
                if kw in " " + q_norm + " ":
                    idx = q_norm.find(kw.strip())
                    # search dimension matches whose phrase occurs after idx
                    for dm in dim_matches:
                        pos = q_norm.find(dm["phrase"])
                        if pos >= idx:
                            group_field = dm["target"]["obj"]
                            break
                    if group_field:
                        break
        if group_field is None and dim_matches and q_norm.startswith("which "):
            group_field = dim_matches[0]["target"]["obj"]
        if group_field is None and len(dim_matches) == 1:
            # if only one dimension matched and question has no metric-only scalar? allow
            # but scalar questions should not group. Only group if "by" present.
            if " by " in q_norm or " per " in q_norm:
                group_field = dim_matches[0]["target"]["obj"]

        # filter detection
        filters = []
        # general value matching, one longest matched value per field
        for f in self.fields:
            if "id" in f.name.lower():
                continue
            if not self._is_filterable(f):
                continue
            best = None
            is_time = self._is_time_field(f)
            for v, nv in self._clean_values(f):
                if nv not in q_norm:
                    continue
                if nv.isdigit():
                    if len(nv) != 4 or not is_time:
                        continue
                match = re.search(r"(?<!\w)" + re.escape(nv) + r"(?!\w)", q_norm)
                if match:
                    key = (len(nv), -match.start())
                    if best is None or key > best[0]:
                        best = (key, v)
            if best is not None:
                filters.append({"field": f, "value": best[1]})

        # remove filter if it is the group dimension's value? none
        # matched_terms
        matched_terms = []
        for mm in metric_matches:
            matched_terms.append({"term": mm["phrase"], "kind": "metric", "name": mm["target"]["name"], "evidence": mm["target"]["evidence"]})
        for dm in dim_matches:
            matched_terms.append({"term": dm["phrase"], "kind": "dimension", "name": dm["target"]["name"], "evidence": dm["target"]["evidence"]})

        # required datasets
        metric_core = set(metric.datasets_referenced or [])
        # ensure metric datasets; if empty parse from expression
        if not metric_core:
            for d in self.model.datasets:
                if d.name in (metric.expression_sql or ""):
                    metric_core.add(d.name)
        required = set(metric_core)
        if group_field is not None:
            required.add(group_field.dataset)
        for fl in filters:
            required.add(fl["field"].dataset)

        # if required empty, default to first dataset
        if not required:
            required = {self.model.datasets[0].name} if self.model.datasets else set()

        # join paths
        root = sorted(required)[0]
        if group_field is not None:
            gd = group_field.dataset
            if gd not in metric_core:
                best_path = None
                for core in sorted(metric_core):
                    p = self._bfs_path(gd, core)
                    if p is not None and (best_path is None or len(p) < len(best_path)):
                        best_path = p
                if best_path is not None:
                    if len(best_path) == 2:
                        root = best_path[1]
                    elif len(best_path) >= 3:
                        root = best_path[1]
                    else:
                        root = gd
                else:
                    root = gd
            elif gd in required:
                root = gd
        # union BFS paths
        path_nodes = [root]
        paths_by_target = {}
        for target in sorted(required):
            if target == root:
                continue
            p = self._bfs_path(root, target)
            if p is None:
                found = None
                for node in list(path_nodes):
                    pp = self._bfs_path(node, target)
                    if pp is not None:
                        found = pp
                        break
                if found is None:
                    reason = f"Unsupported or unrecognized concept: join path missing. Supported metrics: {', '.join(m.name for m in self.metrics)}. Supported dimensions: {', '.join(sorted(set(f.name for f in self.fields)))}."
                    return WorkbenchResult(supported=False, answer_text="Unsupported question.", refusal_reason=reason, matched_terms=matched_terms)
                p = found
            paths_by_target[target] = p
            for node in p[1:]:
                if node not in path_nodes:
                    path_nodes.append(node)

        # build filter SQL grouped by dataset
        filter_sql_by_dataset: Dict[str, List[str]] = {}
        for fl in filters:
            expr = self._qualify_field(fl["field"])
            v = fl["value"]
            if isinstance(v, str):
                if "-" in v and "'" not in v and '"' not in v:
                    val_sql = '"' + v + '"'
                else:
                    val_sql = "'" + v.replace("'", "''") + "'"
            else:
                val_sql = str(v)
            filter_sql_by_dataset.setdefault(fl["field"].dataset, []).append(f"{expr} = {val_sql}")

        use_left_joins = group_field is not None

        # build join SQL in path order
        table = lambda ds: self.dataset_table[ds]
        from_clause = f"{table(root)} AS {root}"
        join_clauses = []
        joined = {root}
        for target in sorted(required):
            if target == root:
                continue
            p = paths_by_target.get(target)
            if not p:
                continue
            for i in range(len(p) - 1):
                u, v = p[i], p[i + 1]
                if v in joined:
                    continue
                rel = self._find_relationship(u, v)
                if rel is None:
                    continue
                cond = " AND ".join(
                    f"{rel.from_dataset}.{fc} = {rel.to_dataset}.{tc}"
                    for fc, tc in zip(rel.from_fields, rel.to_fields)
                )
                if use_left_joins and v in filter_sql_by_dataset:
                    cond = cond + " AND " + " AND ".join(filter_sql_by_dataset[v])
                join_kw = "LEFT JOIN" if (use_left_joins and v in metric_core) else "JOIN"
                join_clauses.append(f"{join_kw} {table(v)} AS {v} ON {cond}")
                joined.add(v)

        # build expressions
        metric_expr = metric.expression_sql or ""
        if group_field is not None:
            dim_expr = self._qualify_field(group_field)
            select_cols = f"{dim_expr} AS {group_field.name}, {metric_expr} AS {metric.name}"
            group_by = f"GROUP BY {dim_expr}"
        else:
            select_cols = f"{metric_expr} AS {metric.name}"
            group_by = ""

        where_clauses = []
        for ds, clauses in filter_sql_by_dataset.items():
            if use_left_joins and ds != root:
                continue
            where_clauses.extend(clauses)

        order_by = ""
        if group_field is not None:
            if lowest:
                order_by = f"ORDER BY {metric_expr} ASC"
            else:
                order_by = f"ORDER BY {metric_expr} DESC"

        limit_clause = ""
        if top_n is not None:
            limit_clause = f"LIMIT {int(top_n)}"

        sql_parts = [f"SELECT {select_cols}", f"FROM {from_clause}"]
        sql_parts.extend(join_clauses)
        if where_clauses:
            sql_parts.append("WHERE " + " AND ".join(where_clauses))
        if group_by:
            sql_parts.append(group_by)
        if order_by:
            sql_parts.append(order_by)
        if limit_clause:
            sql_parts.append(limit_clause)
        generated_sql = " ".join(sql_parts)

        # execute
        try:
            cur = self.conn.execute(generated_sql)
            columns = [d[0] for d in cur.description]
            raw_rows = cur.fetchall()
        except Exception as e:
            reason = f"Unsupported or unrecognized concept: query execution failed ({e}). Supported metrics: {', '.join(m.name for m in self.metrics)}. Supported dimensions: {', '.join(sorted(set(f.name for f in self.fields)))}."
            return WorkbenchResult(supported=False, answer_text="Unsupported question.", refusal_reason=reason, generated_sql=generated_sql, matched_terms=matched_terms)

        rows = [dict(r) for r in raw_rows]

        # format answer text
        if group_field is None:
            val = rows[0][metric.name] if rows else None
            answer_text = f"{metric.name}: {self._format_number(val, metric.datatype)}"
        else:
            answer_text = f"Returned {len(rows)} row(s)."

        filter_out = [{"dimension": fl["field"].name, "value": fl["value"]} for fl in filters]
        metric_out = {
            "name": metric.name,
            "description": metric.description,
            "expression_sql": metric.expression_sql,
            "datatype": metric.datatype,
            "synonyms": metric.synonyms,
            "datasets_referenced": metric.datasets_referenced,
        }

        return WorkbenchResult(
            supported=True,
            answer_text=answer_text,
            rows=rows,
            columns=columns,
            generated_sql=generated_sql,
            matched_terms=matched_terms,
            join_path=path_nodes,
            filters=filter_out,
            refusal_reason=None,
            metric=metric_out,
        )

    def close(self):
        self.conn.close()


def run_eval(ontology_path: str, db_path: str, cases_path: str) -> Dict[str, Any]:
    cases = []
    with open(cases_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            cases.append(json.loads(line))

    def execute_sql(sql: str) -> Tuple[List[str], List[Dict[str, Any]]]:
        conn = connect_sqlite(db_path)
        cur = conn.execute(sql)
        cols = [d[0] for d in cur.description]
        rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        return cols, rows

    def norm_val(v):
        if isinstance(v, float):
            return round(v, 6)
        if isinstance(v, str):
            return v.strip()
        return v

    def row_signature(row: Dict[str, Any]) -> Tuple:
        vals = sorted((norm_val(v) for v in row.values()), key=lambda x: (str(type(x)), str(x)))
        return tuple(vals)

    def rows_equal(gen_rows, gold_rows):
        if len(gen_rows) != len(gold_rows):
            return False
        for gr, gdr in zip(gen_rows, gold_rows):
            if row_signature(gr) != row_signature(gdr):
                return False
        return True

    modes = {}
    all_case_results = []
    for mode in ("ontology", "schema_only"):
        wb = Workbench(ontology_path, db_path, mode=mode)
        correct = 0
        refusal_total = 0
        refusal_correct = 0
        category_stats: Dict[str, Dict[str, int]] = {}
        case_results = []
        for case in cases:
            cat = case.get("category", "unknown")
            category_stats.setdefault(cat, {"total": 0, "correct": 0})
            category_stats[cat]["total"] += 1
            res = wb.ask(case["question"])
            gold_refusal = bool(case.get("expected_refusal", False))
            if gold_refusal:
                refusal_total += 1
                ok = (not res.supported)
                if ok:
                    refusal_correct += 1
                    correct += 1
            else:
                _, gold_rows = execute_sql(case["gold_sql"])
                ok = res.supported and rows_equal(res.rows, gold_rows)
                if ok:
                    correct += 1
            if ok:
                category_stats[cat]["correct"] += 1
            case_results.append({
                "id": case.get("id"),
                "mode": mode,
                "supported": res.supported,
                "correct": ok,
                "generated_sql": res.generated_sql,
                "refusal_reason": res.refusal_reason,
            })
        wb.close()
        modes[mode] = {
            "total": len(cases),
            "correct": correct,
            "accuracy": round(correct / len(cases), 4) if cases else 0.0,
            "refusal_total": refusal_total,
            "refusal_correct": refusal_correct,
            "refusal_accuracy": round(refusal_correct / refusal_total, 4) if refusal_total else 0.0,
            "answer_total": len(cases) - refusal_total,
            "answer_correct": correct - refusal_correct,
            "answer_accuracy": round((correct - refusal_correct) / (len(cases) - refusal_total), 4) if (len(cases) - refusal_total) else 0.0,
            "by_category": category_stats,
        }
        all_case_results.extend(case_results)

    return {
        "ontology": modes["ontology"],
        "schema_only": modes["schema_only"],
        "cases": all_case_results,
    }
