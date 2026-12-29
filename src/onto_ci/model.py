"""Canonical model for OntoCI."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional


@dataclass
class SourceFile:
    path: str
    format: str
    model_name: Optional[str] = None
    version: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Concept:
    id: str
    kind: str
    name: str
    labels: List[str] = field(default_factory=list)
    synonyms: List[str] = field(default_factory=list)
    description: Optional[str] = None
    definition: Optional[str] = None
    maps_to: Dict[str, Optional[str]] = field(default_factory=lambda: {"table": None, "column": None})
    source: Optional[str] = None
    raw_constructs: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Dataset:
    name: str
    source: Optional[str] = None
    primary_key: List[str] = field(default_factory=list)
    unique_keys: List[List[str]] = field(default_factory=list)
    description: Optional[str] = None
    synonyms: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Field:
    dataset: str
    name: str
    expression_sql: Optional[str] = None
    expression_nonportable: List[str] = field(default_factory=list)
    dimension: Optional[Any] = None
    datatype: Optional[str] = None
    description: Optional[str] = None
    synonyms: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Metric:
    name: str
    description: Optional[str] = None
    expression_sql: Optional[str] = None
    expression_nonportable: List[str] = field(default_factory=list)
    datasets_referenced: List[str] = field(default_factory=list)
    datatype: Optional[str] = None
    synonyms: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Relationship:
    name: str
    from_dataset: str
    to_dataset: str
    from_fields: List[str] = field(default_factory=list)
    to_fields: List[str] = field(default_factory=list)
    description: Optional[str] = None
    cardinality: Optional[str] = None
    synonyms: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Model:
    source: SourceFile
    concepts: List[Concept] = field(default_factory=list)
    datasets: List[Dataset] = field(default_factory=list)
    fields: List[Field] = field(default_factory=list)
    metrics: List[Metric] = field(default_factory=list)
    relationships: List[Relationship] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source": self.source.to_dict(),
            "concepts": [c.to_dict() for c in self.concepts],
            "datasets": [d.to_dict() for d in self.datasets],
            "fields": [f.to_dict() for f in self.fields],
            "metrics": [m.to_dict() for m in self.metrics],
            "relationships": [r.to_dict() for r in self.relationships],
        }
