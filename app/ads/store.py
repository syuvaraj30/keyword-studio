"""Async SQLite persistence for Ads accounts, campaigns, and generated media metadata."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

import aiosqlite

from app.ads.models import (
    AdCampaignSummary,
    AdCampaignWorkspace,
    AdAccountsStatusResponse,
    ConnectedAdAccountPublic,
)


async def ensure_ads_tables(db: aiosqlite.Connection) -> None:
    await db.execute(
        """
        CREATE TABLE IF NOT EXISTS ads_accounts (
            platform TEXT PRIMARY KEY,
            account_name TEXT NOT NULL,
            account_identifier TEXT NOT NULL,
            secondary_identifier TEXT NOT NULL,
            currency TEXT NOT NULL,
            verified INTEGER NOT NULL,
            verification_message TEXT NOT NULL,
            access_token TEXT NOT NULL,
            developer_token TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    await db.execute(
        """
        CREATE TABLE IF NOT EXISTS ads_campaigns (
            campaign_id TEXT PRIMARY KEY,
            business_name TEXT NOT NULL,
            platforms TEXT NOT NULL,
            objective TEXT NOT NULL,
            stage TEXT NOT NULL,
            daily_budget REAL NOT NULL,
            currency TEXT NOT NULL,
            output_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )


def _mask_token(tok: str) -> str:
    t = tok.strip()
    if not t:
        return ""
    if len(t) <= 8:
        return "••••"
    return f"{t[:4]}••••{t[-4:]}"


class AdsStore:
    """SQLite store for connected ad accounts and automated ad campaigns."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path

    async def save_account(
        self,
        *,
        platform: str,
        account_name: str,
        account_identifier: str,
        secondary_identifier: str,
        currency: str,
        verified: bool,
        verification_message: str,
        access_token: str,
        developer_token: str = "",
    ) -> ConnectedAdAccountPublic:
        now = datetime.now(timezone.utc).isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_ads_tables(db)
            await db.execute(
                """
                INSERT OR REPLACE INTO ads_accounts (
                    platform, account_name, account_identifier, secondary_identifier,
                    currency, verified, verification_message, access_token,
                    developer_token, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    platform,
                    account_name,
                    account_identifier,
                    secondary_identifier,
                    currency,
                    1 if verified else 0,
                    verification_message,
                    access_token,
                    developer_token,
                    now,
                ),
            )
            await db.commit()

        return ConnectedAdAccountPublic(
            platform=platform,  # type: ignore[arg-type]
            connected=True,
            account_name=account_name,
            account_identifier=account_identifier,
            secondary_identifier=secondary_identifier,
            currency=currency,
            verified=verified,
            verification_message=verification_message,
            token_masked=_mask_token(access_token),
            updated_at=now,
        )

    async def get_account_credentials(self, platform: str) -> Optional[dict[str, Any]]:
        """Internal-only credential fetch for server-side API dispatch."""
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_ads_tables(db)
            async with db.execute(
                "SELECT platform, account_name, account_identifier, secondary_identifier, "
                "currency, verified, verification_message, access_token, developer_token, updated_at "
                "FROM ads_accounts WHERE platform = ?",
                (platform,),
            ) as cursor:
                row = await cursor.fetchone()
        if not row:
            return None
        return {
            "platform": row[0],
            "account_name": row[1],
            "account_identifier": row[2],
            "secondary_identifier": row[3],
            "currency": row[4],
            "verified": bool(row[5]),
            "verification_message": row[6],
            "access_token": row[7],
            "developer_token": row[8],
            "updated_at": row[9],
        }

    async def get_accounts_status(self) -> AdAccountsStatusResponse:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_ads_tables(db)
            async with db.execute(
                "SELECT platform, account_name, account_identifier, secondary_identifier, "
                "currency, verified, verification_message, access_token, updated_at FROM ads_accounts"
            ) as cursor:
                rows = await cursor.fetchall()

        by_plat = {r[0]: r for r in rows}

        def _to_public(plat: str) -> ConnectedAdAccountPublic:
            r = by_plat.get(plat)
            if not r:
                return ConnectedAdAccountPublic(platform=plat, connected=False)  # type: ignore[arg-type]
            return ConnectedAdAccountPublic(
                platform=plat,  # type: ignore[arg-type]
                connected=True,
                account_name=r[1],
                account_identifier=r[2],
                secondary_identifier=r[3],
                currency=r[4],
                verified=bool(r[5]),
                verification_message=r[6],
                token_masked=_mask_token(r[7]),
                updated_at=r[8],
            )

        return AdAccountsStatusResponse(
            meta=_to_public("meta"),
            google=_to_public("google"),
        )

    async def disconnect_account(self, platform: str) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_ads_tables(db)
            cur = await db.execute("DELETE FROM ads_accounts WHERE platform = ?", (platform,))
            await db.commit()
            return cur.rowcount > 0

    async def save_campaign(self, campaign: AdCampaignWorkspace) -> None:
        campaign.updated_at = datetime.now(timezone.utc).isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_ads_tables(db)
            await db.execute(
                """
                INSERT OR REPLACE INTO ads_campaigns (
                    campaign_id, business_name, platforms, objective, stage,
                    daily_budget, currency, output_json, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    campaign.campaign_id,
                    campaign.request.business_name,
                    campaign.request.platforms,
                    campaign.request.objective,
                    campaign.stage,
                    campaign.request.daily_budget,
                    campaign.request.currency,
                    campaign.model_dump_json(),
                    campaign.updated_at,
                ),
            )
            await db.commit()

    async def get_campaign(self, campaign_id: str) -> Optional[AdCampaignWorkspace]:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_ads_tables(db)
            async with db.execute(
                "SELECT output_json FROM ads_campaigns WHERE campaign_id = ?",
                (campaign_id,),
            ) as cursor:
                row = await cursor.fetchone()
        if not row:
            return None
        return AdCampaignWorkspace.model_validate_json(row[0])

    async def list_campaigns(self, limit: int = 30) -> list[AdCampaignSummary]:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_ads_tables(db)
            async with db.execute(
                "SELECT output_json FROM ads_campaigns ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ) as cursor:
                rows = await cursor.fetchall()
        summaries: list[AdCampaignSummary] = []
        for (raw_json,) in rows:
            try:
                c = AdCampaignWorkspace.model_validate_json(raw_json)
                summaries.append(
                    AdCampaignSummary(
                        campaign_id=c.campaign_id,
                        business_name=c.request.business_name,
                        platforms=c.request.platforms,
                        objective=c.request.objective,
                        stage=c.stage,
                        daily_budget=c.request.daily_budget,
                        currency=c.request.currency,
                        assets_count=len(c.assets),
                        published_platforms=[
                            r.platform for r in c.publish_receipts if r.status == "published"
                        ],
                        monitoring_enabled=c.monitoring.enabled,
                        monitoring_interval_minutes=c.monitoring.interval_minutes,
                        last_checked_at=c.monitoring.last_checked_at,
                        alerts_count=len(c.monitoring_alerts),
                        meta_health_score=c.results_analysis.meta_health_score if c.results_analysis else None,
                        google_health_score=c.results_analysis.google_health_score if c.results_analysis else None,
                        updated_at=c.updated_at,
                    )
                )
            except Exception:
                continue
        return summaries

    async def list_campaigns_full(self, limit: int = 50) -> list[AdCampaignWorkspace]:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_ads_tables(db)
            async with db.execute(
                "SELECT output_json FROM ads_campaigns ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ) as cursor:
                rows = await cursor.fetchall()
        out: list[AdCampaignWorkspace] = []
        for (raw_json,) in rows:
            try:
                out.append(AdCampaignWorkspace.model_validate_json(raw_json))
            except Exception:
                continue
        return out

    async def delete_campaign(self, campaign_id: str) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            await ensure_ads_tables(db)
            cur = await db.execute("DELETE FROM ads_campaigns WHERE campaign_id = ?", (campaign_id,))
            await db.commit()
            return cur.rowcount > 0
