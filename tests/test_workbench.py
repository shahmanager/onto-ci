import os
import sqlite3

import pytest

ROOT = os.path.dirname(os.path.dirname(__file__))
ONTO = os.path.join(ROOT, "examples", "northstar", "northstar.ossie.yaml")
DB = os.path.join(ROOT, "examples", "northstar", "northstar.sqlite")
CASES = os.path.join(ROOT, "examples", "northstar", "questions.jsonl")


def test_db_exists():
    assert os.path.exists(DB)


def test_ask_scalar_revenue():
    from onto_ci.workbench import Workbench
    wb = Workbench(ONTO, DB)
    try:
        r = wb.ask("What is total revenue?")
        assert r.supported is True
        assert r.rows
        assert "SUM(order_items.quantity" in r.generated_sql
    finally:
        wb.close()


def test_ask_grouped_category():
    from onto_ci.workbench import Workbench
    wb = Workbench(ONTO, DB)
    try:
        r = wb.ask("Net revenue by category")
        assert r.supported is True
        assert len(r.rows) == 6
        assert r.columns[0] == "category_name"
    finally:
        wb.close()


def test_ask_top_n():
    from onto_ci.workbench import Workbench
    wb = Workbench(ONTO, DB)
    try:
        r = wb.ask("Top 3 products by units sold")
        assert r.supported is True
        assert len(r.rows) == 3
    finally:
        wb.close()


def test_ask_filter_two():
    from onto_ci.workbench import Workbench
    wb = Workbench(ONTO, DB)
    try:
        r = wb.ask("Revenue in 2024 for Enterprise customers in North region")
        assert r.supported is True
        assert "2024" in r.generated_sql
        assert "Enterprise" in r.generated_sql
        assert "North" in r.generated_sql
    finally:
        wb.close()


def test_ask_time_month():
    from onto_ci.workbench import Workbench
    wb = Workbench(ONTO, DB)
    try:
        r = wb.ask("Revenue by month in 2024")
        assert r.supported is True
        assert len(r.rows) == 12
    finally:
        wb.close()


def test_refusal_profit():
    from onto_ci.workbench import Workbench
    wb = Workbench(ONTO, DB)
    try:
        r = wb.ask("What is profit by category?")
        assert r.supported is False
        assert "profit" in (r.refusal_reason or "").lower()
    finally:
        wb.close()


def test_refusal_active_customers():
    from onto_ci.workbench import Workbench
    wb = Workbench(ONTO, DB)
    try:
        r = wb.ask("How many active customers by region?")
        assert r.supported is False
    finally:
        wb.close()


def test_result_to_dict():
    from onto_ci.workbench import Workbench
    wb = Workbench(ONTO, DB)
    try:
        r = wb.ask("What is total revenue?")
        d = r.to_dict()
        assert set(d.keys()) >= {"supported", "answer_text", "rows", "columns", "generated_sql", "matched_terms", "join_path", "filters", "refusal_reason"}
    finally:
        wb.close()


def test_join_path_present():
    from onto_ci.workbench import Workbench
    wb = Workbench(ONTO, DB)
    try:
        r = wb.ask("Net revenue by category")
        assert "order_items" in r.join_path
        assert "categories" in r.join_path
    finally:
        wb.close()


def test_filters_list():
    from onto_ci.workbench import Workbench
    wb = Workbench(ONTO, DB)
    try:
        r = wb.ask("Revenue in 2024 for Enterprise customers in North region")
        assert len(r.filters) == 3
    finally:
        wb.close()


def test_refusal_unknown_term():
    from onto_ci.workbench import Workbench
    wb = Workbench(ONTO, DB)
    try:
        r = wb.ask("Net revenue by frobnicator")
        assert r.supported is False
    finally:
        wb.close()


def test_schema_only_model_has_no_metrics():
    from onto_ci.workbench import build_schema_only_model
    m = build_schema_only_model(DB)
    assert m.metrics == []
    assert len(m.datasets) == 6
    assert any(f.name == "region_name" for f in m.fields)