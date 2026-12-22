"""Durable LangGraph SQLite checkpoint manager (secret-free)."""

from pathlib import Path
from typing import Any

import aiosqlite
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver


class CheckpointManager:
    """Manages an async SQLite connection and AsyncSqliteSaver for LangGraph workflows."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: aiosqlite.Connection | None = None
        self._saver: AsyncSqliteSaver | None = None

    async def start(self) -> AsyncSqliteSaver:
        """Open connection, enable WAL mode, and initialize LangGraph checkpoint tables."""
        if self._saver is not None:
            return self._saver
        conn = await aiosqlite.connect(str(self.db_path))
        await conn.execute("PRAGMA journal_mode=WAL;")
        await conn.execute("PRAGMA synchronous=NORMAL;")
        saver = AsyncSqliteSaver(conn)
        await saver.setup()
        self._conn = conn
        self._saver = saver
        return saver

    @property
    def saver(self) -> AsyncSqliteSaver:
        if self._saver is None:
            raise RuntimeError("CheckpointManager has not been started yet.")
        return self._saver

    async def get_latest_checkpoint(self, run_id: str) -> dict[str, Any] | None:
        """Inspect persisted checkpoint metadata/state for a run_id without mutating it."""
        if self._saver is None:
            return None
        tup = await self._saver.aget_tuple({"configurable": {"thread_id": run_id}})
        if not tup:
            return None
        return {
            "thread_id": run_id,
            "checkpoint_id": tup.checkpoint.get("id"),
            "channel_values": tup.checkpoint.get("channel_values", {}),
        }

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None
            self._saver = None
