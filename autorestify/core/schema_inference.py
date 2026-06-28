from __future__ import annotations

from collections import defaultdict
from typing import Any


def _detect_type(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "float"
    if isinstance(value, dict):
        return "object"
    if isinstance(value, list):
        return "array"
    return "string"


class SchemaInferer:
    """Infers a unified column schema from a list of JSON documents."""

    def infer(self, documents: list[dict[str, Any]]) -> dict[str, Any]:
        if not documents:
            return {}

        field_types: dict[str, list[str]] = defaultdict(list)

        for doc in documents:
            if not isinstance(doc, dict):
                continue
            for field, value in doc.items():
                field_types[field].append(_detect_type(value))

        return self._resolve(field_types, documents)

    def _resolve(
        self,
        field_types: dict[str, list[str]],
        documents: list[dict[str, Any]],
    ) -> dict[str, Any]:
        schema: dict[str, Any] = {}

        for field, types in field_types.items():
            unique = set(types)
            if "object" in unique:
                nested = [doc[field] for doc in documents if isinstance(doc.get(field), dict)]
                schema[field] = self.infer(nested)
            else:
                schema[field] = self._merge(unique)

        return schema

    def _merge(self, types: set[str]) -> str:
        if len(types) == 1:
            return next(iter(types))
        if types.issubset({"integer", "float"}):
            return "float"
        if types == {"boolean", "integer"}:
            return "integer"
        return "string"
