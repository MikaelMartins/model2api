from __future__ import annotations

import json
import re
from typing import Any, Optional

from .base import Database

# Fields the user is never allowed to overwrite via PUT.
_PROTECTED = frozenset({"id", "tenant_id", "created_at"})

# Schema type → SQLite column type.
_SQL_TYPE: dict[str, str] = {
    "string": "TEXT",
    "integer": "INTEGER",
    "float": "REAL",
    "boolean": "INTEGER",
    "array": "TEXT",
    "object": "TEXT",
    "null": "TEXT",
}


def _sanitize(name: str) -> str:
    return re.sub(r"[^0-9a-zA-Z]+", "_", name).strip("_").lower()


def _encode(value: Any) -> Any:
    return json.dumps(value) if isinstance(value, (dict, list)) else value


def _coerce(field_type: str, value: Any) -> Any:
    if field_type == "integer":
        try:
            return int(value)
        except (ValueError, TypeError):
            return value
    if field_type == "float":
        try:
            return float(value)
        except (ValueError, TypeError):
            return value
    if field_type == "boolean":
        return 1 if str(value).lower() in ("true", "1", "yes") else 0
    return value


def _decode_row(row: dict[str, Any], schema: dict[str, str]) -> dict[str, Any]:
    """Deserialize JSON-stored object/array columns back to Python types."""
    out = dict(row)
    for field, ftype in schema.items():
        if ftype in ("object", "array") and isinstance(out.get(field), str):
            try:
                out[field] = json.loads(out[field])
            except (json.JSONDecodeError, TypeError):
                pass
    return out


class Repository:
    """Raw-SQL async CRUD with built-in multi-tenant isolation and O(1) table lookup."""

    def __init__(self, db: Database) -> None:
        self._db = db
        # Per-instance caches — each create_router() call gets fresh state.
        self._tables: set[str] = set()            # registered collection names
        self._schemas: dict[str, dict[str, str]] = {}  # table → {field: type}

    # ------------------------------------------------------------------
    # Schema / table management
    # ------------------------------------------------------------------

    async def create_tables_from_schema(
        self,
        table_name: str,
        schema: dict[str, Any],
    ) -> None:
        table = _sanitize(table_name)
        flat: dict[str, str] = {}

        col_defs = [
            "id INTEGER PRIMARY KEY AUTOINCREMENT",
            "tenant_id TEXT NOT NULL DEFAULT 'default'",
            "created_at TEXT DEFAULT (datetime('now'))",
        ]

        for field, ftype in schema.items():
            safe = _sanitize(field)
            if isinstance(ftype, dict):
                # Nested object → store as JSON text.
                col_defs.append(f"{safe} TEXT")
                flat[safe] = "object"
            else:
                col_defs.append(f"{safe} {_SQL_TYPE.get(ftype, 'TEXT')}")
                flat[safe] = ftype

        await self._db.execute(
            f"CREATE TABLE IF NOT EXISTS {table} ({', '.join(col_defs)})"
        )
        await self._db.execute(
            f"CREATE INDEX IF NOT EXISTS _idx_{table}_tenant ON {table}(tenant_id)"
        )
        await self._db.commit()

        self._tables.add(table)
        self._schemas[table] = flat

    def table_exists(self, table_name: str) -> bool:
        """O(1) in-memory lookup — zero DB round-trips."""
        return _sanitize(table_name) in self._tables

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    async def insert(
        self,
        table_name: str,
        data: dict[str, Any],
        tenant_id: str = "default",
    ) -> int:
        table = _sanitize(table_name)
        schema = self._schemas.get(table, {})

        cols = ["tenant_id"]
        vals: list[Any] = [tenant_id]

        for field, value in data.items():
            safe = _sanitize(field)
            if safe in schema:
                cols.append(safe)
                vals.append(_encode(value))

        placeholders = ",".join("?" * len(cols))
        cur = await self._db.execute(
            f"INSERT INTO {table} ({','.join(cols)}) VALUES ({placeholders})",
            tuple(vals),
        )
        await self._db.commit()
        return cur.lastrowid

    async def list(
        self,
        table_name: str,
        filters: Optional[dict[str, Any]] = None,
        page: int = 1,
        page_size: int = 20,
        order_by: Optional[str] = None,
        order: str = "asc",
        tenant_id: str = "default",
    ) -> dict[str, Any]:
        table = _sanitize(table_name)
        schema = self._schemas.get(table, {})

        where_parts = ["tenant_id = ?"]
        params: list[Any] = [tenant_id]

        if filters:
            for field, value in filters.items():
                safe = _sanitize(field)
                if safe in schema:
                    where_parts.append(f"{safe} = ?")
                    params.append(_coerce(schema[safe], value))

        where = " AND ".join(where_parts)
        total = await self._db.scalar(
            f"SELECT COUNT(*) FROM {table} WHERE {where}", tuple(params)
        ) or 0

        order_clause = ""
        if order_by:
            safe_col = _sanitize(order_by)
            allowed = set(schema) | {"id", "created_at"}
            if safe_col in allowed:
                direction = "ASC" if order == "asc" else "DESC"
                order_clause = f" ORDER BY {safe_col} {direction}"

        offset = (page - 1) * page_size
        rows = await self._db.fetchall(
            f"SELECT * FROM {table} WHERE {where}{order_clause} LIMIT ? OFFSET ?",
            tuple(params) + (page_size, offset),
        )

        pages = max(1, (total + page_size - 1) // page_size)
        return {
            "data": [_decode_row(r, schema) for r in rows],
            "total": total,
            "page": page,
            "page_size": page_size,
            "pages": pages,
        }

    async def get(
        self,
        table_name: str,
        item_id: int,
        tenant_id: str = "default",
    ) -> Optional[dict[str, Any]]:
        table = _sanitize(table_name)
        row = await self._db.fetchone(
            f"SELECT * FROM {table} WHERE id = ? AND tenant_id = ?",
            (item_id, tenant_id),
        )
        return _decode_row(row, self._schemas.get(table, {})) if row else None

    async def update(
        self,
        table_name: str,
        item_id: int,
        data: dict[str, Any],
        tenant_id: str = "default",
    ) -> bool:
        table = _sanitize(table_name)
        schema = self._schemas.get(table, {})

        updates = {
            _sanitize(k): _encode(v)
            for k, v in data.items()
            if _sanitize(k) in schema and k not in _PROTECTED
        }

        if not updates:
            exists = await self.get(table_name, item_id, tenant_id)
            return exists is not None

        set_clause = ", ".join(f"{k} = ?" for k in updates)
        cur = await self._db.execute(
            f"UPDATE {table} SET {set_clause} WHERE id = ? AND tenant_id = ?",
            tuple(updates.values()) + (item_id, tenant_id),
        )
        await self._db.commit()
        return cur.rowcount > 0

    async def delete(
        self,
        table_name: str,
        item_id: int,
        tenant_id: str = "default",
    ) -> bool:
        table = _sanitize(table_name)
        cur = await self._db.execute(
            f"DELETE FROM {table} WHERE id = ? AND tenant_id = ?",
            (item_id, tenant_id),
        )
        await self._db.commit()
        return cur.rowcount > 0
