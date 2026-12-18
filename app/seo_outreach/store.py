"""Relational SQLite store for Stage 3: AI Backlink Intelligence & Acquisition Engine."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
from typing import Optional

import aiosqlite

from app.seo_outreach.models import (
    AnchorStrategyItem,
    BacklinkCampaignProfile,
    BacklinkDashboardSummary,
    BacklinkProspect,
    BacklinkRecord,
    CompetitorIntelRecord,
    ContentAssetRecord,
    MonitoringHistoryEntry,
    OutreachLifecycleStatus,
    OutreachPublishRecord,
    VerificationCheckLog,
    VerificationResultStatus,
    WebsiteQualityAssessment,
)

logger = logging.getLogger(__name__)


async def ensure_stage3_tables(db: aiosqlite.Connection) -> None:
    """Create all Stage 3 tables cleanly with agency_id & client_id separation."""
    await db.executescript(
        """
        CREATE TABLE IF NOT EXISTS backlink_campaigns (
            campaign_id TEXT PRIMARY KEY,
            agency_id TEXT NOT NULL,
            client_id TEXT NOT NULL,
            run_id TEXT,
            website_id TEXT,
            is_demo INTEGER NOT NULL DEFAULT 0,
            business_name TEXT NOT NULL,
            website_url TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS backlink_prospects (
            prospect_id TEXT PRIMARY KEY,
            campaign_id TEXT NOT NULL,
            agency_id TEXT NOT NULL,
            client_id TEXT NOT NULL,
            website_name TEXT NOT NULL,
            website_url TEXT NOT NULL,
            opportunity_category TEXT NOT NULL,
            status TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_prospects_campaign ON backlink_prospects(campaign_id, status);

        CREATE TABLE IF NOT EXISTS website_assessments (
            assessment_id TEXT PRIMARY KEY,
            prospect_id TEXT NOT NULL UNIQUE,
            campaign_id TEXT NOT NULL,
            total_score INTEGER NOT NULL,
            classification TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            assessed_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS competitor_intel (
            competitor_id TEXT PRIMARY KEY,
            campaign_id TEXT NOT NULL,
            agency_id TEXT NOT NULL,
            client_id TEXT NOT NULL,
            competitor_url TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS anchor_strategies (
            anchor_id TEXT PRIMARY KEY,
            campaign_id TEXT NOT NULL,
            agency_id TEXT NOT NULL,
            client_id TEXT NOT NULL,
            target_landing_page TEXT NOT NULL,
            anchor_type TEXT NOT NULL,
            anchor_text TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS content_assets (
            asset_id TEXT PRIMARY KEY,
            campaign_id TEXT NOT NULL,
            prospect_id TEXT NOT NULL,
            agency_id TEXT NOT NULL,
            client_id TEXT NOT NULL,
            content_format TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS outreach_records (
            outreach_id TEXT PRIMARY KEY,
            campaign_id TEXT NOT NULL,
            prospect_id TEXT NOT NULL,
            agency_id TEXT NOT NULL,
            client_id TEXT NOT NULL,
            status TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS backlink_records (
            backlink_id TEXT PRIMARY KEY,
            campaign_id TEXT NOT NULL,
            prospect_id TEXT,
            agency_id TEXT NOT NULL,
            client_id TEXT NOT NULL,
            published_url TEXT NOT NULL,
            verification_status TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            last_checked_at TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS verification_logs (
            log_id TEXT PRIMARY KEY,
            backlink_id TEXT NOT NULL,
            campaign_id TEXT NOT NULL,
            published_url TEXT NOT NULL,
            verification_status TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            checked_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS monitoring_history (
            history_id TEXT PRIMARY KEY,
            backlink_id TEXT NOT NULL,
            campaign_id TEXT NOT NULL,
            change_detected INTEGER NOT NULL DEFAULT 0,
            current_status TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            checked_at TEXT NOT NULL
        );
        """
    )


class Stage3Store:
    """Async SQLite repository operating on shared DatabaseStore path."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path

    # -- Campaigns / Business Profiles ----------------------------------------

    async def save_campaign(self, campaign: BacklinkCampaignProfile) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_stage3_tables(db)
            await db.execute(
                """
                INSERT INTO backlink_campaigns (
                    campaign_id, agency_id, client_id, run_id, website_id, is_demo,
                    business_name, website_url, payload_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(campaign_id) DO UPDATE SET
                    business_name = excluded.business_name,
                    website_url = excluded.website_url,
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at
                """,
                (
                    str(campaign.campaign_id),
                    campaign.agency_id,
                    campaign.client_id,
                    str(campaign.run_id) if campaign.run_id else None,
                    str(campaign.website_id) if campaign.website_id else None,
                    1 if campaign.is_demo else 0,
                    campaign.business_name,
                    campaign.website_url,
                    campaign.model_dump_json(),
                    campaign.created_at.isoformat(),
                    campaign.updated_at.isoformat(),
                ),
            )
            await db.commit()

    async def get_campaign(
        self,
        campaign_id: str,
        *,
        agency_id: Optional[str] = None,
        client_id: Optional[str] = None,
    ) -> Optional[BacklinkCampaignProfile]:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_stage3_tables(db)
            query = "SELECT payload_json FROM backlink_campaigns WHERE campaign_id = ?"
            params: list[object] = [campaign_id]
            if agency_id:
                query += " AND agency_id = ?"
                params.append(agency_id)
            if client_id:
                query += " AND client_id = ?"
                params.append(client_id)
            async with db.execute(query, tuple(params)) as cursor:
                row = await cursor.fetchone()
                return BacklinkCampaignProfile.model_validate_json(row[0]) if row else None

    async def list_campaigns(
        self,
        *,
        run_id: Optional[str] = None,
        agency_id: Optional[str] = None,
        client_id: Optional[str] = None,
        limit: int = 50,
    ) -> list[BacklinkCampaignProfile]:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_stage3_tables(db)
            clauses: list[str] = []
            params: list[object] = []
            if run_id:
                clauses.append("run_id = ?")
                params.append(run_id)
            if agency_id:
                clauses.append("agency_id = ?")
                params.append(agency_id)
            if client_id:
                clauses.append("client_id = ?")
                params.append(client_id)
            where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            params.append(limit)
            items: list[BacklinkCampaignProfile] = []
            async with db.execute(
                f"SELECT payload_json FROM backlink_campaigns {where} ORDER BY updated_at DESC LIMIT ?",
                tuple(params),
            ) as cursor:
                async for (payload_json,) in cursor:
                    items.append(BacklinkCampaignProfile.model_validate_json(payload_json))
            return items

    # -- Prospects & Assessments ---------------------------------------------

    async def save_prospects(self, prospects: list[BacklinkProspect]) -> None:
        if not prospects:
            return
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_stage3_tables(db)
            rows = [
                (
                    str(p.prospect_id),
                    str(p.campaign_id),
                    p.agency_id,
                    p.client_id,
                    p.website_name,
                    p.website_url,
                    p.opportunity_category,
                    p.status.value,
                    p.model_dump_json(),
                    p.created_at.isoformat(),
                    p.updated_at.isoformat(),
                )
                for p in prospects
            ]
            await db.executemany(
                """
                INSERT INTO backlink_prospects (
                    prospect_id, campaign_id, agency_id, client_id, website_name, website_url,
                    opportunity_category, status, payload_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(prospect_id) DO UPDATE SET
                    status = excluded.status,
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at
                """,
                rows,
            )
            assess_rows = [
                (
                    str(p.assessment.assessment_id),
                    str(p.prospect_id),
                    str(p.campaign_id),
                    p.assessment.total_score,
                    p.assessment.classification,
                    p.assessment.model_dump_json(),
                    p.assessment.assessed_at.isoformat(),
                )
                for p in prospects
                if p.assessment is not None
            ]
            if assess_rows:
                await db.executemany(
                    """
                    INSERT INTO website_assessments (
                        assessment_id, prospect_id, campaign_id, total_score, classification, payload_json, assessed_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(prospect_id) DO UPDATE SET
                        assessment_id = excluded.assessment_id,
                        total_score = excluded.total_score,
                        classification = excluded.classification,
                        payload_json = excluded.payload_json,
                        assessed_at = excluded.assessed_at
                    """,
                    assess_rows,
                )
            await db.commit()

    async def list_prospects(
        self,
        campaign_id: str,
        *,
        category: Optional[str] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
    ) -> list[BacklinkProspect]:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_stage3_tables(db)
            clauses = ["campaign_id = ?"]
            params: list[object] = [campaign_id]
            if category and category != "ALL":
                clauses.append("opportunity_category = ?")
                params.append(category)
            if status and status != "ALL":
                clauses.append("status = ?")
                params.append(status)
            items: list[BacklinkProspect] = []
            async with db.execute(
                f"SELECT payload_json FROM backlink_prospects WHERE {' AND '.join(clauses)} ORDER BY created_at DESC",
                tuple(params),
            ) as cursor:
                async for (payload_json,) in cursor:
                    p = BacklinkProspect.model_validate_json(payload_json)
                    if search:
                        q = search.strip().lower()
                        hay = f"{p.website_name} {p.website_url} {p.description} {p.opportunity_category}".lower()
                        if q not in hay:
                            continue
                    items.append(p)
            return items

    async def get_prospect(self, prospect_id: str) -> Optional[BacklinkProspect]:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_stage3_tables(db)
            async with db.execute(
                "SELECT payload_json FROM backlink_prospects WHERE prospect_id = ?",
                (prospect_id,),
            ) as cursor:
                row = await cursor.fetchone()
                return BacklinkProspect.model_validate_json(row[0]) if row else None

    # -- Competitors ---------------------------------------------------------

    async def save_competitors(self, records: list[CompetitorIntelRecord]) -> None:
        if not records:
            return
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_stage3_tables(db)
            await db.executemany(
                """
                INSERT INTO competitor_intel (
                    competitor_id, campaign_id, agency_id, client_id, competitor_url, payload_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(competitor_id) DO UPDATE SET payload_json = excluded.payload_json
                """,
                [
                    (
                        str(r.competitor_id),
                        str(r.campaign_id),
                        r.agency_id,
                        r.client_id,
                        r.competitor_url,
                        r.model_dump_json(),
                        r.created_at.isoformat(),
                    )
                    for r in records
                ],
            )
            await db.commit()

    async def list_competitors(self, campaign_id: str) -> list[CompetitorIntelRecord]:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_stage3_tables(db)
            items: list[CompetitorIntelRecord] = []
            async with db.execute(
                "SELECT payload_json FROM competitor_intel WHERE campaign_id = ? ORDER BY created_at DESC",
                (campaign_id,),
            ) as cursor:
                async for (payload_json,) in cursor:
                    items.append(CompetitorIntelRecord.model_validate_json(payload_json))
            return items

    # -- Anchor Strategies ---------------------------------------------------

    async def save_anchors(self, anchors: list[AnchorStrategyItem]) -> None:
        if not anchors:
            return
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_stage3_tables(db)
            await db.executemany(
                """
                INSERT INTO anchor_strategies (
                    anchor_id, campaign_id, agency_id, client_id, target_landing_page,
                    anchor_type, anchor_text, payload_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(anchor_id) DO UPDATE SET
                    anchor_text = excluded.anchor_text,
                    anchor_type = excluded.anchor_type,
                    target_landing_page = excluded.target_landing_page,
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at
                """,
                [
                    (
                        str(a.anchor_id),
                        str(a.campaign_id),
                        a.agency_id,
                        a.client_id,
                        a.target_landing_page,
                        a.anchor_type,
                        a.anchor_text,
                        a.model_dump_json(),
                        a.created_at.isoformat(),
                        a.updated_at.isoformat(),
                    )
                    for a in anchors
                ],
            )
            await db.commit()

    async def list_anchors(self, campaign_id: str) -> list[AnchorStrategyItem]:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_stage3_tables(db)
            items: list[AnchorStrategyItem] = []
            async with db.execute(
                "SELECT payload_json FROM anchor_strategies WHERE campaign_id = ? ORDER BY created_at ASC",
                (campaign_id,),
            ) as cursor:
                async for (payload_json,) in cursor:
                    items.append(AnchorStrategyItem.model_validate_json(payload_json))
            return items

    async def get_anchor(self, anchor_id: str) -> Optional[AnchorStrategyItem]:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_stage3_tables(db)
            async with db.execute(
                "SELECT payload_json FROM anchor_strategies WHERE anchor_id = ?",
                (anchor_id,),
            ) as cursor:
                row = await cursor.fetchone()
                return AnchorStrategyItem.model_validate_json(row[0]) if row else None

    # -- Content Assets ------------------------------------------------------

    async def save_content_assets(self, assets: list[ContentAssetRecord]) -> None:
        if not assets:
            return
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_stage3_tables(db)
            await db.executemany(
                """
                INSERT INTO content_assets (
                    asset_id, campaign_id, prospect_id, agency_id, client_id,
                    content_format, payload_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(asset_id) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at
                """,
                [
                    (
                        str(a.asset_id),
                        str(a.campaign_id),
                        str(a.prospect_id),
                        a.agency_id,
                        a.client_id,
                        a.content_format,
                        a.model_dump_json(),
                        a.created_at.isoformat(),
                        a.updated_at.isoformat(),
                    )
                    for a in assets
                ],
            )
            await db.commit()

    async def list_content_assets(self, campaign_id: str) -> list[ContentAssetRecord]:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_stage3_tables(db)
            items: list[ContentAssetRecord] = []
            async with db.execute(
                "SELECT payload_json FROM content_assets WHERE campaign_id = ? ORDER BY updated_at DESC",
                (campaign_id,),
            ) as cursor:
                async for (payload_json,) in cursor:
                    items.append(ContentAssetRecord.model_validate_json(payload_json))
            return items

    async def get_content_asset(self, asset_id: str) -> Optional[ContentAssetRecord]:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_stage3_tables(db)
            async with db.execute(
                "SELECT payload_json FROM content_assets WHERE asset_id = ?",
                (asset_id,),
            ) as cursor:
                row = await cursor.fetchone()
                return ContentAssetRecord.model_validate_json(row[0]) if row else None

    # -- Outreach & Publishing Records ---------------------------------------

    async def save_outreach_records(self, records: list[OutreachPublishRecord]) -> None:
        if not records:
            return
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_stage3_tables(db)
            await db.executemany(
                """
                INSERT INTO outreach_records (
                    outreach_id, campaign_id, prospect_id, agency_id, client_id,
                    status, payload_json, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(outreach_id) DO UPDATE SET
                    status = excluded.status,
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at
                """,
                [
                    (
                        str(r.outreach_id),
                        str(r.campaign_id),
                        str(r.prospect_id),
                        r.agency_id,
                        r.client_id,
                        r.status.value,
                        r.model_dump_json(),
                        r.updated_at.isoformat(),
                    )
                    for r in records
                ],
            )
            await db.commit()

    async def list_outreach_records(self, campaign_id: str) -> list[OutreachPublishRecord]:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_stage3_tables(db)
            items: list[OutreachPublishRecord] = []
            async with db.execute(
                "SELECT payload_json FROM outreach_records WHERE campaign_id = ? ORDER BY updated_at DESC",
                (campaign_id,),
            ) as cursor:
                async for (payload_json,) in cursor:
                    items.append(OutreachPublishRecord.model_validate_json(payload_json))
            return items

    async def get_outreach_record(self, outreach_id: str) -> Optional[OutreachPublishRecord]:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_stage3_tables(db)
            async with db.execute(
                "SELECT payload_json FROM outreach_records WHERE outreach_id = ?",
                (outreach_id,),
            ) as cursor:
                row = await cursor.fetchone()
                return OutreachPublishRecord.model_validate_json(row[0]) if row else None

    # -- Backlinks, Verification Logs & Immutable Monitoring History ---------

    async def save_backlink_record(self, record: BacklinkRecord) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_stage3_tables(db)
            await db.execute(
                """
                INSERT INTO backlink_records (
                    backlink_id, campaign_id, prospect_id, agency_id, client_id,
                    published_url, verification_status, payload_json, last_checked_at, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(backlink_id) DO UPDATE SET
                    verification_status = excluded.verification_status,
                    payload_json = excluded.payload_json,
                    last_checked_at = excluded.last_checked_at
                """,
                (
                    str(record.backlink_id),
                    str(record.campaign_id),
                    str(record.prospect_id) if record.prospect_id else None,
                    record.agency_id,
                    record.client_id,
                    record.published_url,
                    record.verification_status.value,
                    record.model_dump_json(),
                    record.last_checked_at.isoformat(),
                    record.created_at.isoformat(),
                ),
            )
            await db.commit()

    async def append_verification_log(self, log: VerificationCheckLog) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_stage3_tables(db)
            await db.execute(
                """
                INSERT INTO verification_logs (
                    log_id, backlink_id, campaign_id, published_url, verification_status, payload_json, checked_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(log.log_id),
                    str(log.backlink_id),
                    str(log.campaign_id),
                    log.published_url,
                    log.verification_status.value,
                    log.model_dump_json(),
                    log.checked_at.isoformat(),
                ),
            )
            await db.commit()

    async def append_monitoring_history(self, entry: MonitoringHistoryEntry) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_stage3_tables(db)
            await db.execute(
                """
                INSERT INTO monitoring_history (
                    history_id, backlink_id, campaign_id, change_detected, current_status, payload_json, checked_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(entry.history_id),
                    str(entry.backlink_id),
                    str(entry.campaign_id),
                    1 if entry.change_detected else 0,
                    entry.current_status.value,
                    entry.model_dump_json(),
                    entry.checked_at.isoformat(),
                ),
            )
            await db.commit()

    async def list_backlinks(self, campaign_id: str) -> list[BacklinkRecord]:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_stage3_tables(db)
            items: list[BacklinkRecord] = []
            async with db.execute(
                "SELECT payload_json FROM backlink_records WHERE campaign_id = ? ORDER BY last_checked_at DESC",
                (campaign_id,),
            ) as cursor:
                async for (payload_json,) in cursor:
                    items.append(BacklinkRecord.model_validate_json(payload_json))
            return items

    async def get_backlink(self, backlink_id: str) -> Optional[BacklinkRecord]:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_stage3_tables(db)
            async with db.execute(
                "SELECT payload_json FROM backlink_records WHERE backlink_id = ?",
                (backlink_id,),
            ) as cursor:
                row = await cursor.fetchone()
                return BacklinkRecord.model_validate_json(row[0]) if row else None

    async def list_verification_logs(self, campaign_id: str, limit: int = 100) -> list[VerificationCheckLog]:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_stage3_tables(db)
            items: list[VerificationCheckLog] = []
            async with db.execute(
                "SELECT payload_json FROM verification_logs WHERE campaign_id = ? ORDER BY checked_at DESC LIMIT ?",
                (campaign_id, limit),
            ) as cursor:
                async for (payload_json,) in cursor:
                    items.append(VerificationCheckLog.model_validate_json(payload_json))
            return items

    async def list_monitoring_history(self, campaign_id: str, limit: int = 200) -> list[MonitoringHistoryEntry]:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_stage3_tables(db)
            items: list[MonitoringHistoryEntry] = []
            async with db.execute(
                "SELECT payload_json FROM monitoring_history WHERE campaign_id = ? ORDER BY checked_at DESC LIMIT ?",
                (campaign_id, limit),
            ) as cursor:
                async for (payload_json,) in cursor:
                    items.append(MonitoringHistoryEntry.model_validate_json(payload_json))
            return items

    # -- Dynamic Dashboard Computation ---------------------------------------

    async def build_dashboard_summary(self, campaign: BacklinkCampaignProfile) -> BacklinkDashboardSummary:
        cid = str(campaign.campaign_id)
        prospects = await self.list_prospects(cid)
        assets = await self.list_content_assets(cid)
        outreach = await self.list_outreach_records(cid)
        backlinks = await self.list_backlinks(cid)
        logs = await self.list_verification_logs(cid, limit=15)

        qualified = sum(
            1
            for p in prospects
            if p.status != OutreachLifecycleStatus.REJECTED
            and (
                p.status != OutreachLifecycleStatus.DISCOVERED
                or (p.assessment and p.assessment.total_score >= 60)
            )
        )
        scores = [
            p.assessment.total_score if p.assessment else p.estimated_opportunity_score
            for p in prospects
        ]
        avg_score = round(sum(scores) / len(scores), 1) if scores else 0.0

        verified_count = sum(1 for b in backlinks if b.verification_status == VerificationResultStatus.VERIFIED_LIVE)
        lost_count = sum(1 for b in backlinks if b.verification_status == VerificationResultStatus.LOST)
        changed_count = sum(1 for b in backlinks if b.has_changed)
        published_outreach = sum(
            1
            for o in outreach
            if o.status in (OutreachLifecycleStatus.PUBLISHED, OutreachLifecycleStatus.VERIFIED)
        )
        pending_verif = max(
            0,
            sum(1 for o in outreach if o.published_url and o.status != OutreachLifecycleStatus.VERIFIED)
            + sum(
                1
                for b in backlinks
                if b.verification_status
                not in (VerificationResultStatus.VERIFIED_LIVE, VerificationResultStatus.LOST)
            ),
        )

        # Quality Tiers Chart
        tiers = {"High priority": 0, "Potential": 0, "Review required": 0, "Low priority": 0}
        for p in prospects:
            if p.assessment:
                tiers[p.assessment.classification] = tiers.get(p.assessment.classification, 0) + 1
            elif p.estimated_opportunity_score >= 80:
                tiers["High priority"] += 1
            elif p.estimated_opportunity_score >= 60:
                tiers["Potential"] += 1
            elif p.estimated_opportunity_score >= 40:
                tiers["Review required"] += 1
            else:
                tiers["Low priority"] += 1
        quality_chart = [{"label": k, "count": v} for k, v in tiers.items()]

        # Backlink Status Chart
        status_counts: dict[str, int] = {}
        for b in backlinks:
            s = b.verification_status.value
            status_counts[s] = status_counts.get(s, 0) + 1
        status_chart = [{"label": k, "count": v} for k, v in status_counts.items()]

        # Category Chart
        cat_counts: dict[str, int] = {}
        for p in prospects:
            cat_counts[p.opportunity_category] = cat_counts.get(p.opportunity_category, 0) + 1
        category_chart = [
            {"label": k, "count": v}
            for k, v in sorted(cat_counts.items(), key=lambda kv: kv[1], reverse=True)
        ]

        activities: list[str] = []
        for lg in logs[:6]:
            activities.append(
                f"[{lg.checked_at.strftime('%Y-%m-%d %H:%M')}] Verification on {lg.published_url} -> {lg.verification_status.value}"
            )
        for o in outreach[:4]:
            activities.append(
                f"[{o.updated_at.strftime('%Y-%m-%d %H:%M')}] {o.website_name}: {o.status.value} ({o.publishing_method})"
            )

        return BacklinkDashboardSummary(
            campaign_id=campaign.campaign_id,
            is_demo=campaign.is_demo,
            total_prospects=len(prospects),
            qualified_prospects=qualified,
            ai_content_kits_generated=len(assets),
            outreach_campaigns_active=len(outreach),
            published_backlinks=max(published_outreach, len(backlinks)),
            verified_backlinks=verified_count,
            lost_backlinks=lost_count,
            changed_backlinks=changed_count,
            pending_verification=pending_verif,
            avg_opportunity_score=avg_score,
            quality_chart=quality_chart,
            status_chart=status_chart,
            category_chart=category_chart,
            recent_activities=activities[:10],
        )
