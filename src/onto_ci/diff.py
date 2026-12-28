"""Diff two models."""

from __future__ import annotations

from typing import Any, Dict, List

from .model import Model
from .utils import norm_name


def _index(items, keyfunc):
    out = {}
    for it in items:
        out[keyfunc(it)] = it
    return out


def _to_dict(obj):
    return obj.to_dict() if hasattr(obj, "to_dict") else obj


def diff_models(old: Model, new: Model) -> Dict[str, Any]:
    result = {
        "concepts": {"added": [], "removed": [], "changed": []},
        "fields": {"added": [], "removed": [], "changed": []},
        "metrics": {"added": [], "removed": [], "changed": []},
        "relationships": {"added": [], "removed": [], "changed": []},
    }

    # concepts by name
    old_c = _index(old.concepts, lambda c: norm_name(c.name))
    new_c = _index(new.concepts, lambda c: norm_name(c.name))
    for k in new_c:
        if k not in old_c:
            result["concepts"]["added"].append(new_c[k].to_dict())
        elif old_c[k].to_dict() != new_c[k].to_dict():
            result["concepts"]["changed"].append({"name": new_c[k].name, "old": old_c[k].to_dict(), "new": new_c[k].to_dict()})
    for k in old_c:
        if k not in new_c:
            result["concepts"]["removed"].append(old_c[k].to_dict())

    # fields by dataset+name
    def fkey(f):
        return norm_name(f.dataset) + "::" + norm_name(f.name)
    old_f = _index(old.fields, fkey)
    new_f = _index(new.fields, fkey)
    for k in new_f:
        if k not in old_f:
            result["fields"]["added"].append(new_f[k].to_dict())
        elif old_f[k].to_dict() != new_f[k].to_dict():
            result["fields"]["changed"].append({"key": k, "old": old_f[k].to_dict(), "new": new_f[k].to_dict()})
    for k in old_f:
        if k not in new_f:
            result["fields"]["removed"].append(old_f[k].to_dict())

    # metrics by name
    old_m = _index(old.metrics, lambda m: norm_name(m.name))
    new_m = _index(new.metrics, lambda m: norm_name(m.name))
    for k in new_m:
        if k not in old_m:
            result["metrics"]["added"].append(new_m[k].to_dict())
        elif old_m[k].to_dict() != new_m[k].to_dict():
            result["metrics"]["changed"].append({"name": new_m[k].name, "old": old_m[k].to_dict(), "new": new_m[k].to_dict()})
    for k in old_m:
        if k not in new_m:
            result["metrics"]["removed"].append(old_m[k].to_dict())

    # relationships by name
    old_r = _index(old.relationships, lambda r: norm_name(r.name))
    new_r = _index(new.relationships, lambda r: norm_name(r.name))
    for k in new_r:
        if k not in old_r:
            result["relationships"]["added"].append(new_r[k].to_dict())
        elif old_r[k].to_dict() != new_r[k].to_dict():
            result["relationships"]["changed"].append({"name": new_r[k].name, "old": old_r[k].to_dict(), "new": new_r[k].to_dict()})
    for k in old_r:
        if k not in new_r:
            result["relationships"]["removed"].append(old_r[k].to_dict())

    return result
