"""Minimal MCP style stdio JSON-RPC 2.0 server for OntoCI."""

from __future__ import annotations

import json
import sys
from typing import Any, Dict

from .checks import run_all_checks
from .loaders import load_file
from .workbench import Workbench


class OntoCIMCPServer:
    def __init__(self, ontology_path: str, db_path: str):
        self.ontology_path = ontology_path
        self.db_path = db_path
        self.wb = Workbench(ontology_path, db_path)
        self.model = load_file(ontology_path)
        with open(ontology_path, "r", encoding="utf-8") as f:
            self.raw_text = f.read()

    def close(self):
        self.wb.close()

    def handle(self, request: Dict[str, Any]) -> Dict[str, Any]:
        req_id = request.get("id")
        method = request.get("method")
        params = request.get("params") or {}

        if method == "initialize":
            result = {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "onto-ci", "version": "0.1.0"},
            }
            return self._response(req_id, result)

        if method == "tools/list":
            tools = [
                {"name": "search_terms", "description": "Search ontology terms by query", "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}},
                {"name": "get_metric", "description": "Get metric details by name", "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}},
                {"name": "list_dimensions", "description": "List available dimensions", "inputSchema": {"type": "object", "properties": {}}},
                {"name": "ontology_health", "description": "Ontology health and lint counts", "inputSchema": {"type": "object", "properties": {}}},
                {"name": "ask_question", "description": "Ask a business question", "inputSchema": {"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"]}},
            ]
            return self._response(req_id, {"tools": tools})

        if method == "tools/call":
            name = params.get("name")
            args = params.get("arguments") or {}
            try:
                content = self._call_tool(name, args)
                return self._response(req_id, {"content": [{"type": "text", "text": json.dumps(content, ensure_ascii=False)}], "structuredContent": content})
            except Exception as e:
                return self._error(req_id, -32000, str(e))

        return self._error(req_id, -32601, f"Method not found: {method}")

    def _call_tool(self, name: str, args: Dict[str, Any]) -> Any:
        if name == "search_terms":
            query = norm_text(args.get("query", ""))
            results = []
            # search metrics
            for m in self.model.metrics:
                haystack = " ".join([m.name] + (m.synonyms or []) + ([m.description] if m.description else []))
                if query and query in norm_text(haystack):
                    results.append({"kind": "metric", "name": m.name, "description": m.description, "synonyms": m.synonyms})
            # search fields/dimensions
            for f in self.model.fields:
                haystack = " ".join([f.name] + (f.synonyms or []) + ([f.description] if f.description else []))
                if query and query in norm_text(haystack):
                    results.append({"kind": "dimension", "name": f.name, "dataset": f.dataset, "description": f.description, "synonyms": f.synonyms})
            if not query:
                for m in self.model.metrics:
                    results.append({"kind": "metric", "name": m.name, "description": m.description, "synonyms": m.synonyms})
            return {"query": args.get("query", ""), "results": results}

        if name == "get_metric":
            mname = args.get("name")
            for m in self.model.metrics:
                if m.name == mname:
                    return {
                        "name": m.name,
                        "description": m.description,
                        "expression_sql": m.expression_sql,
                        "datatype": m.datatype,
                        "synonyms": m.synonyms,
                        "datasets_referenced": m.datasets_referenced,
                    }
            raise ValueError(f"Metric not found: {mname}")

        if name == "list_dimensions":
            dims = []
            for f in self.model.fields:
                dims.append({
                    "name": f.name,
                    "dataset": f.dataset,
                    "description": f.description,
                    "datatype": f.datatype,
                    "synonyms": f.synonyms,
                    "expression_sql": f.expression_sql,
                })
            return {"dimensions": dims}

        if name == "ontology_health":
            from .checks import run_all_checks
            findings = run_all_checks([self.model], raw_texts={self.ontology_path: self.raw_text})
            errors = sum(1 for fd in findings if fd.severity == "error")
            warnings = sum(1 for fd in findings if fd.severity == "warning")
            return {
                "datasets": len(self.model.datasets),
                "fields": len(self.model.fields),
                "metrics": len(self.model.metrics),
                "relationships": len(self.model.relationships),
                "errors": errors,
                "warnings": warnings,
                "total_findings": len(findings),
            }

        if name == "ask_question":
            res = self.wb.ask(args.get("question", ""))
            return res.to_dict()

        raise ValueError(f"Unknown tool: {name}")

    def _response(self, req_id, result):
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    def _error(self, req_id, code, message):
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def serve_stdio(ontology_path: str, db_path: str):
    server = OntoCIMCPServer(ontology_path, db_path)
    try:
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                request = json.loads(line)
            except json.JSONDecodeError:
                resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
                sys.stdout.write(json.dumps(resp) + "\n")
                sys.stdout.flush()
                continue
            response = server.handle(request)
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    finally:
        server.close()


# helper norm_text import
from .utils import norm_text
