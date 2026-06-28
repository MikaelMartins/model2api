from __future__ import annotations

from typing import Any, Optional

import aiosqlite


def _sqlite_path(url: str) -> str:
    for prefix in ("sqlite+aiosqlite:///", "sqlite:///"):
        if url.startswith(prefix):
            rest = url[len(prefix):]
            return rest or ":memory:"
    return url  # raw path or :memory:


class Database:
    """
    Thin async wrapper around a single aiosqlite connection.

    A single persistent connection is used throughout the lifetime of
    the object — required for in-memory SQLite (each new connection
    gets a fresh empty database).
    """

    def __init__(self, database_url: str = "sqlite:///./autorestify.db") -> None:
        self._path = _sqlite_path(database_url)
        self._conn: Optional[aiosqlite.Connection] = None

    async def _get(self) -> aiosqlite.Connection:
        if self._conn is None:
            self._conn = await aiosqlite.connect(self._path)
        return self._conn

    async def execute(self, sql: str, params: tuple = ()) -> aiosqlite.Cursor:
        return await (await self._get()).execute(sql, params)

    async def commit(self) -> None:
        await (await self._get()).commit()

    async def scalar(self, sql: str, params: tuple = ()) -> Any:
        conn = await self._get()
        async with conn.execute(sql, params) as cur:
            row = await cur.fetchone()
            return row[0] if row else None

    async def fetchone(self, sql: str, params: tuple = ()) -> Optional[dict[str, Any]]:
        conn = await self._get()
        async with conn.execute(sql, params) as cur:
            row = await cur.fetchone()
            if row is None:
                return None
            cols = [d[0] for d in cur.description]
            return dict(zip(cols, row))

    async def fetchall(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        conn = await self._get()
        async with conn.execute(sql, params) as cur:
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, row)) for row in await cur.fetchall()]
