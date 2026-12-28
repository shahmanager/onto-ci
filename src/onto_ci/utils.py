"""Shared helpers."""

from __future__ import annotations

import re
from typing import Any, List, Optional


def norm_name(value: Optional[str]) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).strip()).lower()


def norm_sql(value: Optional[str]) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).strip()).lower()


def norm_text(value: Optional[str]) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).strip()).lower()


def table_name_from_source(source: Optional[str]) -> Optional[str]:
    if not source:
        return None
    s = str(source).strip()
    if "." in s:
        return s.rsplit(".", 1)[-1]
    return s


def last_ident(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    s = str(value).strip()
    if "/" in s or "\\" in s:
        s = s.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    if "." in s:
        s = s.rsplit(".", 1)[-1]
    return s


def flatten_nonportable(expr: Any) -> List[str]:
    out = []
    if not expr:
        return out
    if isinstance(expr, list):
        for item in expr:
            if isinstance(item, dict):
                d = item.get("dialect")
                e = item.get("expression")
                if e is not None:
                    out.append(str(e))
            elif isinstance(item, str):
                out.append(item)
    return out


def safe_str(value: Any) -> Optional[str]:
    if value is None:
        return None
    return str(value)
