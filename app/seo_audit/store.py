"""Async SQLite persistence for SEO Audit runs."""

from __future__ import annotations

from typing import Optional

import aiosqlite

from app.seo_audit.models import SeoAuditResult, SeoAuditSummaryItem


async def ensure_seo_audit_table(db: aiosqlite.Connection) -> None:
    await db.execute(
        """
        CREATE TABLE IF NOT EXISTS seo_audits (
            audit_id TEXT PRIMARY KEY,
            run_id TEXT,
            domain TEXT NOT NULL,
            url TEXT NOT NULL,
            health_score INTEGER NOT NULL,
            health_grade TEXT NOT NULL,
            business_type TEXT NOT NULL,
            pages_crawled INTEGER NOT NULL,
            output_json TEXT NOT NULL,
            audited_at TEXT NOT NULL
        )
        """
    )


class SeoAuditStore:
    """Async SQLite persistence wrapper for SEO Audits."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path

    async def save_audit(self, result: SeoAuditResult) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_seo_audit_table(db)
            await db.execute(
                """
                INSERT OR REPLACE INTO seo_audits (
                    audit_id, run_id, domain, url, health_score, health_grade,
                    business_type, pages_crawled, output_json, audited_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    result.audit_id,
                    result.run_id,
                    result.domain,
                    result.url,
                    result.health_score,
                    result.health_grade,
                    result.business_type,
                    result.pages_crawled,
                    result.model_dump_json(),
                    result.audited_at,
                ),
            )
            await db.commit()

    async def get_audit(self, audit_id: str) -> Optional[SeoAuditResult]:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_seo_audit_table(db)
            async with db.execute(
                "SELECT output_json FROM seo_audits WHERE audit_id = ?",
                (audit_id,),
            ) as cursor:
                row = await cursor.fetchone()
        if not row:
            return None
        return SeoAuditResult.model_validate_json(row[0])

    async def list_audits(
        self, run_id: Optional[str] = None, limit: int = 30
    ) -> list[SeoAuditSummaryItem]:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_seo_audit_table(db)
            if run_id:
                query = (
                    "SELECT audit_id, run_id, domain, url, health_score, health_grade, "
                    "business_type, pages_crawled, audited_at FROM seo_audits "
                    "WHERE run_id = ? ORDER BY audited_at DESC LIMIT ?"
                )
                params = (run_id, limit)
            else:
                query = (
                    "SELECT audit_id, run_id, domain, url, health_score, health_grade, "
                    "business_type, pages_crawled, audited_at FROM seo_audits "
                    "ORDER BY audited_at DESC LIMIT ?"
                )
                params = (limit,)
            async with db.execute(query, params) as cursor:
                rows = await cursor.fetchall()
        return [
            SeoAuditSummaryItem(
                audit_id=r[0],
                run_id=r[1],
                domain=r[2],
                url=r[3],
                health_score=r[4],
                health_grade=r[5],
                business_type=r[6],
                pages_crawled=r[7],
                audited_at=r[8],
            )
            for r in rows
        ]

    async def delete_audit(self, audit_id: str) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_seo_audit_table(db)
            cursor = await db.execute(
                "DELETE FROM seo_audits WHERE audit_id = ?",
                (audit_id,),
            )
            await db.commit()
            return cursor.rowcount > 0
