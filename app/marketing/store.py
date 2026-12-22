"""Async SQLite persistence for AI Digital Marketing workspaces."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import aiosqlite

from app.marketing.models import MarketingWorkspace, MarketingWorkspaceSummary


class MarketingStore:
    """Async SQLite store sharing the main database file."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path

    async def _ensure_tables(self, db: aiosqlite.Connection) -> None:
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS marketing_workspaces (
                workspace_id TEXT PRIMARY KEY,
                business_name TEXT NOT NULL,
                industry TEXT NOT NULL,
                business_model TEXT NOT NULL,
                workspace_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        await db.commit()

    async def init(self) -> None:
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(self.db_path) as db:
            await self._ensure_tables(db)

    async def save_workspace(self, ws: MarketingWorkspace) -> None:
        now = datetime.now(timezone.utc).isoformat()
        ws.updated_at = now
        async with aiosqlite.connect(self.db_path) as db:
            await self._ensure_tables(db)
            await db.execute(
                """
                INSERT INTO marketing_workspaces
                    (workspace_id, business_name, industry, business_model, workspace_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(workspace_id) DO UPDATE SET
                    business_name = excluded.business_name,
                    industry = excluded.industry,
                    business_model = excluded.business_model,
                    workspace_json = excluded.workspace_json,
                    updated_at = excluded.updated_at
                """,
                (
                    ws.workspace_id,
                    ws.context.business_name,
                    ws.context.industry,
                    ws.context.business_model,
                    ws.model_dump_json(),
                    now,
                ),
            )
            await db.commit()

    async def get_workspace(self, workspace_id: str) -> Optional[MarketingWorkspace]:
        async with aiosqlite.connect(self.db_path) as db:
            await self._ensure_tables(db)
            async with db.execute(
                "SELECT workspace_json FROM marketing_workspaces WHERE workspace_id = ?",
                (workspace_id,),
            ) as cursor:
                row = await cursor.fetchone()
        if not row:
            return None
        return MarketingWorkspace.model_validate_json(row[0])

    async def list_workspaces(self, limit: int = 40) -> list[MarketingWorkspaceSummary]:
        async with aiosqlite.connect(self.db_path) as db:
            await self._ensure_tables(db)
            async with db.execute(
                "SELECT workspace_json FROM marketing_workspaces ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ) as cursor:
                rows = await cursor.fetchall()

        summaries: list[MarketingWorkspaceSummary] = []
        for (raw,) in rows:
            ws = MarketingWorkspace.model_validate_json(raw)
            tasks_done = sum(1 for t in ws.funnel_tasks if t.status == "done")
            summaries.append(
                MarketingWorkspaceSummary(
                    workspace_id=ws.workspace_id,
                    business_name=ws.context.business_name,
                    industry=ws.context.industry,
                    business_model=ws.context.business_model,
                    deliverables_count=len(ws.deliverables),
                    tasks_done=tasks_done,
                    tasks_total=len(ws.funnel_tasks),
                    has_plan=ws.plan is not None,
                    internet_analyzed=ws.internet_intel is not None,
                    updated_at=ws.updated_at,
                )
            )
        return summaries

    async def delete_workspace(self, workspace_id: str) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            await self._ensure_tables(db)
            cursor = await db.execute(
                "DELETE FROM marketing_workspaces WHERE workspace_id = ?",
                (workspace_id,),
            )
            await db.commit()
            return cursor.rowcount > 0
