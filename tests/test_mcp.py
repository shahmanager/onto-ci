import os
import json

ROOT = os.path.dirname(os.path.dirname(__file__))
ONTO = os.path.join(ROOT, "examples", "northstar", "northstar.ossie.yaml")
DB = os.path.join(ROOT, "examples", "northstar", "northstar.sqlite")


def test_mcp_initialize():
    from onto_ci.mcp_server import OntoCIMCPServer
    srv = OntoCIMCPServer(ONTO, DB)
    try:
        resp = srv.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        assert resp["result"]["serverInfo"]["name"] == "onto-ci"
    finally:
        srv.close()


def test_mcp_tools_list():
    from onto_ci.mcp_server import OntoCIMCPServer
    srv = OntoCIMCPServer(ONTO, DB)
    try:
        resp = srv.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        names = [t["name"] for t in resp["result"]["tools"]]
        assert set(names) == {"search_terms", "get_metric", "list_dimensions", "ontology_health", "ask_question"}
    finally:
        srv.close()


def test_mcp_ask_question():
    from onto_ci.mcp_server import OntoCIMCPServer
    srv = OntoCIMCPServer(ONTO, DB)
    try:
        resp = srv.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "ask_question", "arguments": {"question": "What is total revenue?"}}})
        content = resp["result"]["structuredContent"]
        assert content["supported"] is True
    finally:
        srv.close()


def test_mcp_ontology_health():
    from onto_ci.mcp_server import OntoCIMCPServer
    srv = OntoCIMCPServer(ONTO, DB)
    try:
        resp = srv.handle({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "ontology_health", "arguments": {}}})
        hc = resp["result"]["structuredContent"]
        assert hc["errors"] == 0
        assert hc["warnings"] == 0
    finally:
        srv.close()


def test_mcp_get_metric():
    from onto_ci.mcp_server import OntoCIMCPServer
    srv = OntoCIMCPServer(ONTO, DB)
    try:
        resp = srv.handle({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "get_metric", "arguments": {"name": "net_revenue"}}})
        assert resp["result"]["structuredContent"]["name"] == "net_revenue"
    finally:
        srv.close()


def test_mcp_search_terms():
    from onto_ci.mcp_server import OntoCIMCPServer
    srv = OntoCIMCPServer(ONTO, DB)
    try:
        resp = srv.handle({"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "search_terms", "arguments": {"query": "revenue"}}})
        assert resp["result"]["structuredContent"]["results"]
    finally:
        srv.close()


def test_mcp_list_dimensions():
    from onto_ci.mcp_server import OntoCIMCPServer
    srv = OntoCIMCPServer(ONTO, DB)
    try:
        resp = srv.handle({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "list_dimensions", "arguments": {}}})
        dims = resp["result"]["structuredContent"]["dimensions"]
        assert len(dims) > 0
    finally:
        srv.close()