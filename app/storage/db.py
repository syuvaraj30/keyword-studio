"""Async SQLite persistence for research runs and verified keyword metric cache."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
from uuid import UUID

import aiosqlite

from app.models import (
    BusinessInfoInput,
    KeywordSearchOutput,
    KeywordSelectionUpdate,
    RawKeywordIdea,
    RunSummaryItem,
    SeoSiteSubmissionItem,
    SerpInsightsSummary,
    WebsiteBuildOutput,
    WebsiteSummaryItem,
)
from app.providers.serp import merge_serp_insights


class DatabaseStore:
    """Async SQLite store for saved keyword research runs and provider metric cache."""

    def __init__(self, db_path: str, cache_ttl_hours: int = 168) -> None:
        self.db_path = db_path
        self.cache_ttl_hours = cache_ttl_hours

    async def init(self) -> None:
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS research_runs (
                    run_id TEXT PRIMARY KEY,
                    business_name TEXT NOT NULL,
                    industry TEXT NOT NULL,
                    country_code TEXT NOT NULL,
                    city_region TEXT NOT NULL,
                    metrics_provider TEXT NOT NULL,
                    metrics_verified INTEGER NOT NULL,
                    keyword_count INTEGER NOT NULL,
                    verified_keyword_count INTEGER NOT NULL,
                    output_json TEXT NOT NULL,
                    business_info_json TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )
            # Safe migration for existing SQLite databases created before business_info_json
            try:
                await db.execute("ALTER TABLE research_runs ADD COLUMN business_info_json TEXT")
            except Exception:
                pass
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS keyword_cache (
                    cache_key TEXT PRIMARY KEY,
                    provider TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS websites (
                    website_id TEXT PRIMARY KEY,
                    run_id TEXT,
                    client_id TEXT,
                    agency_id TEXT,
                    business_name TEXT NOT NULL,
                    website_mode TEXT NOT NULL,
                    cms_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    base_url TEXT NOT NULL,
                    privacy_policy_url TEXT NOT NULL,
                    page_count INTEGER NOT NULL,
                    output_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS seo_submissions (
                    submission_id TEXT PRIMARY KEY,
                    run_id TEXT,
                    website_id TEXT,
                    business_name TEXT NOT NULL,
                    target_site_url TEXT NOT NULL,
                    status TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            from app.ads.store import ensure_ads_tables
            from app.seo_audit.store import ensure_seo_audit_table
            from app.seo_outreach.store import ensure_stage3_tables

            await ensure_stage3_tables(db)
            await ensure_seo_audit_table(db)
            await ensure_ads_tables(db)
            await db.commit()

    @staticmethod
    def _make_cache_key(
        provider: str, country_code: str, language_code: str, keyword: str
    ) -> str:
        norm_kw = " ".join(keyword.lower().split())
        return f"{provider.lower()}:{country_code.upper()}:{language_code.lower()}:{norm_kw}"

    async def get_cached_metrics(
        self,
        provider: str,
        country_code: str,
        language_code: str,
        keywords: list[str],
    ) -> dict[str, RawKeywordIdea]:
        if not keywords or provider == "none":
            return {}
        cutoff = datetime.now(timezone.utc) - timedelta(hours=self.cache_ttl_hours)
        keys = [
            self._make_cache_key(provider, country_code, language_code, kw)
            for kw in keywords
        ]
        placeholders = ",".join("?" for _ in keys)
        results: dict[str, RawKeywordIdea] = {}
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                f"SELECT payload_json, updated_at FROM keyword_cache WHERE cache_key IN ({placeholders})",
                keys,
            ) as cursor:
                async for payload_json, updated_at_str in cursor:
                    try:
                        updated_at = datetime.fromisoformat(updated_at_str)
                        if updated_at.tzinfo is None:
                            updated_at = updated_at.replace(tzinfo=timezone.utc)
                        if updated_at < cutoff:
                            continue
                        idea = RawKeywordIdea.model_validate_json(payload_json)
                        results[idea.keyword_text.lower()] = idea
                    except Exception:
                        continue
        return results

    async def put_cached_metrics(
        self,
        provider: str,
        country_code: str,
        language_code: str,
        ideas: list[RawKeywordIdea],
    ) -> None:
        if provider == "none" or not ideas:
            return
        now_iso = datetime.now(timezone.utc).isoformat()
        rows = [
            (
                self._make_cache_key(provider, country_code, language_code, idea.keyword_text),
                provider,
                idea.model_dump_json(),
                now_iso,
            )
            for idea in ideas
            if idea.metrics_verified
        ]
        if not rows:
            return
        async with aiosqlite.connect(self.db_path) as db:
            await db.executemany(
                """
                INSERT INTO keyword_cache (cache_key, provider, payload_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at
                """,
                rows,
            )
            await db.commit()

    async def save_run(
        self, output: KeywordSearchOutput, business_info: BusinessInfoInput
    ) -> None:
        meta = output.metadata
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO research_runs (
                    run_id, business_name, industry, country_code, city_region,
                    metrics_provider, metrics_verified, keyword_count,
                    verified_keyword_count, output_json, business_info_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id) DO UPDATE SET
                    output_json = excluded.output_json,
                    business_info_json = excluded.business_info_json,
                    keyword_count = excluded.keyword_count,
                    verified_keyword_count = excluded.verified_keyword_count
                """,
                (
                    str(meta.run_id),
                    output.business_name,
                    business_info.industry,
                    business_info.location_country_code,
                    business_info.location_city_region,
                    meta.metrics_provider,
                    1 if meta.metrics_verified else 0,
                    len(output.keywords),
                    meta.verified_keyword_count,
                    output.model_dump_json(),
                    business_info.model_dump_json(),
                    meta.created_at.isoformat(),
                ),
            )
            await db.commit()

    async def list_runs(self, limit: int = 50) -> list[RunSummaryItem]:
        items: list[RunSummaryItem] = []
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                """
                SELECT run_id, business_name, industry, country_code, city_region,
                       keyword_count, verified_keyword_count, metrics_provider,
                       metrics_verified, created_at
                FROM research_runs
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ) as cursor:
                async for row in cursor:
                    items.append(
                        RunSummaryItem(
                            run_id=UUID(row[0]),
                            business_name=row[1],
                            industry=row[2],
                            country_code=row[3],
                            city_region=row[4],
                            keyword_count=row[5],
                            verified_keyword_count=row[6],
                            metrics_provider=row[7],
                            metrics_verified=bool(row[8]),
                            created_at=datetime.fromisoformat(row[9]),
                        )
                    )
        return items

    async def get_run(self, run_id: str) -> Optional[KeywordSearchOutput]:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT output_json FROM research_runs WHERE run_id = ?",
                (run_id,),
            ) as cursor:
                row = await cursor.fetchone()
                if not row:
                    return None
                return KeywordSearchOutput.model_validate_json(row[0])

    async def update_keyword_in_run(
        self, run_id: str, keyword_id: str, patch: KeywordSelectionUpdate
    ) -> Optional[KeywordSearchOutput]:
        run = await self.get_run(run_id)
        if run is None:
            return None

        target_kw_text: Optional[str] = None
        for kw in run.keywords:
            if str(kw.keyword_id) == keyword_id:
                target_kw_text = kw.keyword_text
                if patch.is_selected is not None:
                    kw.is_selected = patch.is_selected
                if patch.cluster_name is not None:
                    kw.cluster_name = patch.cluster_name
                if patch.search_intent is not None:
                    kw.search_intent = patch.search_intent
                if patch.recommended_channel is not None:
                    kw.recommended_channel = patch.recommended_channel
                break

        if target_kw_text is None:
            return None

        # Keep cluster keyword entries in sync
        for cluster in run.clusters:
            for c_kw in cluster.keywords:
                if c_kw.keyword_text == target_kw_text:
                    if patch.is_selected is not None:
                        c_kw.is_selected = patch.is_selected
                    if patch.search_intent is not None:
                        c_kw.search_intent = patch.search_intent

        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE research_runs SET output_json = ? WHERE run_id = ?",
                (run.model_dump_json(), run_id),
            )
            await db.commit()
        return run

    async def get_run_business_info(self, run_id: str) -> Optional[BusinessInfoInput]:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT business_info_json FROM research_runs WHERE run_id = ?",
                (run_id,),
            ) as cursor:
                row = await cursor.fetchone()
                if not row or not row[0]:
                    return None
                return BusinessInfoInput.model_validate_json(row[0])

    async def delete_run(self, run_id: str) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "DELETE FROM research_runs WHERE run_id = ?",
                (run_id,),
            )
            await db.commit()
            return cursor.rowcount > 0

    @staticmethod
    def _make_serp_cache_key(
        provider: str, country_code: str, language_code: str, query: str
    ) -> str:
        norm_q = " ".join(query.lower().split())
        return f"serp:{provider.lower()}:{country_code.upper()}:{language_code.lower()}:{norm_q}"

    async def get_cached_serp(
        self,
        provider: str,
        country_code: str,
        language_code: str,
        queries: list[str],
    ) -> dict[str, SerpInsightsSummary]:
        if not queries or provider == "none":
            return {}
        cutoff = datetime.now(timezone.utc) - timedelta(hours=self.cache_ttl_hours)
        keys = [
            self._make_serp_cache_key(provider, country_code, language_code, q)
            for q in queries
        ]
        placeholders = ",".join("?" for _ in keys)
        results: dict[str, SerpInsightsSummary] = {}
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                f"SELECT payload_json, updated_at FROM keyword_cache WHERE cache_key IN ({placeholders})",
                keys,
            ) as cursor:
                async for payload_json, updated_at_str in cursor:
                    try:
                        updated_at = datetime.fromisoformat(updated_at_str)
                        if updated_at.tzinfo is None:
                            updated_at = updated_at.replace(tzinfo=timezone.utc)
                        if updated_at < cutoff:
                            continue
                        summary = SerpInsightsSummary.model_validate_json(payload_json)
                        for seed in summary.queried_seeds:
                            results[seed.lower()] = summary
                    except Exception:
                        continue
        return results

    async def put_cached_serp(
        self,
        provider: str,
        country_code: str,
        language_code: str,
        summary: SerpInsightsSummary,
    ) -> None:
        if provider == "none" or not summary.verified or not summary.queried_seeds:
            return
        now_iso = datetime.now(timezone.utc).isoformat()
        rows = []
        for seed in summary.queried_seeds:
            seed_paa = [
                p for p in summary.people_also_ask if p.source_query.lower() == seed.lower()
            ]
            seed_pasf = [
                r for r in summary.people_also_search_for if r.source_query.lower() == seed.lower()
            ]
            # Do not cache empty responses so users can retry or refresh
            if not seed_paa and not seed_pasf:
                continue
            per_seed = SerpInsightsSummary(
                provider=summary.provider,
                verified=True,
                queried_seeds=[seed],
                people_also_ask=seed_paa,
                people_also_search_for=seed_pasf,
                warnings=summary.warnings,
            )
            rows.append(
                (
                    self._make_serp_cache_key(provider, country_code, language_code, seed),
                    f"serp:{provider}",
                    per_seed.model_dump_json(),
                    now_iso,
                )
            )
        if not rows:
            return
        async with aiosqlite.connect(self.db_path) as db:
            await db.executemany(
                """
                INSERT INTO keyword_cache (cache_key, provider, payload_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at
                """,
                rows,
            )
            await db.commit()

    async def merge_serp_into_run(
        self, run_id: str, new_insights: SerpInsightsSummary
    ) -> Optional[KeywordSearchOutput]:
        run = await self.get_run(run_id)
        if run is None:
            return None
        existing = run.serp_insights
        merged = merge_serp_insights(
            [existing, new_insights],
            provider_name=new_insights.provider if new_insights.verified else existing.provider,
            verified=existing.verified or new_insights.verified,
        )
        run.serp_insights = merged
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE research_runs SET output_json = ? WHERE run_id = ?",
                (run.model_dump_json(), run_id),
            )
            await db.commit()
        return run

    # -----------------------------------------------------------------------
    # Stage 2: Website Creation (`websites` table)
    # -----------------------------------------------------------------------

    async def save_website(self, website: WebsiteBuildOutput) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO websites (
                    website_id, run_id, client_id, agency_id, business_name,
                    website_mode, cms_type, status, base_url, privacy_policy_url,
                    page_count, output_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(website_id) DO UPDATE SET
                    status = excluded.status,
                    base_url = excluded.base_url,
                    privacy_policy_url = excluded.privacy_policy_url,
                    page_count = excluded.page_count,
                    output_json = excluded.output_json
                """,
                (
                    str(website.website_id),
                    str(website.run_id) if website.run_id else None,
                    str(website.client_id) if website.client_id else None,
                    str(website.agency_id) if website.agency_id else None,
                    website.business_name,
                    website.website_mode,
                    website.cms_type,
                    website.status,
                    website.base_url,
                    website.privacy_policy_url,
                    len(website.pages),
                    website.model_dump_json(),
                    website.created_at.isoformat(),
                ),
            )
            await db.commit()

    async def list_websites(
        self, run_id: Optional[str] = None, limit: int = 50
    ) -> list[WebsiteSummaryItem]:
        items: list[WebsiteSummaryItem] = []
        async with aiosqlite.connect(self.db_path) as db:
            if run_id:
                query = (
                    "SELECT website_id, run_id, client_id, agency_id, business_name, "
                    "website_mode, cms_type, status, base_url, privacy_policy_url, page_count, created_at "
                    "FROM websites WHERE run_id = ? ORDER BY created_at DESC LIMIT ?"
                )
                params: tuple[object, ...] = (run_id, limit)
            else:
                query = (
                    "SELECT website_id, run_id, client_id, agency_id, business_name, "
                    "website_mode, cms_type, status, base_url, privacy_policy_url, page_count, created_at "
                    "FROM websites ORDER BY created_at DESC LIMIT ?"
                )
                params = (limit,)

            async with db.execute(query, params) as cursor:
                async for row in cursor:
                    items.append(
                        WebsiteSummaryItem(
                            website_id=UUID(row[0]),
                            run_id=UUID(row[1]) if row[1] else None,
                            client_id=UUID(row[2]) if row[2] else None,
                            agency_id=UUID(row[3]) if row[3] else None,
                            business_name=row[4],
                            website_mode=row[5],
                            cms_type=row[6],
                            status=row[7],
                            base_url=row[8],
                            privacy_policy_url=row[9],
                            page_count=row[10],
                            created_at=datetime.fromisoformat(row[11]),
                        )
                    )
        return items

    async def get_website(self, website_id: str) -> Optional[WebsiteBuildOutput]:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT output_json FROM websites WHERE website_id = ?",
                (website_id,),
            ) as cursor:
                row = await cursor.fetchone()
                if not row:
                    return None
                return WebsiteBuildOutput.model_validate_json(row[0])

    async def delete_website(self, website_id: str) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "DELETE FROM websites WHERE website_id = ?",
                (website_id,),
            )
            await db.commit()
            return cursor.rowcount > 0

    async def get_run_with_business(
        self, run_id: str
    ) -> Optional[KeywordSearchOutput]:
        return await self.get_run(run_id)

    # -----------------------------------------------------------------------
    # Stage 3: Off-Page SEO & Backlink Submissions (`seo_submissions` table)
    # -----------------------------------------------------------------------

    async def save_seo_submissions(self, items: list[SeoSiteSubmissionItem]) -> None:
        if not items:
            return
        rows = [
            (
                str(item.submission_id),
                str(item.run_id) if item.run_id else None,
                str(item.website_id) if item.website_id else None,
                item.business_name,
                item.target_site_url,
                item.status.value,
                item.model_dump_json(),
                item.created_at.isoformat(),
                item.updated_at.isoformat(),
            )
            for item in items
        ]
        async with aiosqlite.connect(self.db_path) as db:
            await db.executemany(
                """
                INSERT INTO seo_submissions (
                    submission_id, run_id, website_id, business_name,
                    target_site_url, status, payload_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(submission_id) DO UPDATE SET
                    status = excluded.status,
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at
                """,
                rows,
            )
            await db.commit()

    async def list_seo_submissions(
        self, run_id: Optional[str] = None, limit: int = 100
    ) -> list[SeoSiteSubmissionItem]:
        items: list[SeoSiteSubmissionItem] = []
        async with aiosqlite.connect(self.db_path) as db:
            if run_id:
                query = "SELECT payload_json FROM seo_submissions WHERE run_id = ? ORDER BY created_at DESC LIMIT ?"
                params: tuple[object, ...] = (run_id, limit)
            else:
                query = "SELECT payload_json FROM seo_submissions ORDER BY created_at DESC LIMIT ?"
                params = (limit,)
            async with db.execute(query, params) as cursor:
                async for (payload_json,) in cursor:
                    items.append(SeoSiteSubmissionItem.model_validate_json(payload_json))
        return items

    async def get_seo_submission(self, submission_id: str) -> Optional[SeoSiteSubmissionItem]:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT payload_json FROM seo_submissions WHERE submission_id = ?",
                (submission_id,),
            ) as cursor:
                row = await cursor.fetchone()
                if not row:
                    return None
                return SeoSiteSubmissionItem.model_validate_json(row[0])

    async def delete_seo_submission(self, submission_id: str) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "DELETE FROM seo_submissions WHERE submission_id = ?",
                (submission_id,),
            )
            await db.commit()
            return cursor.rowcount > 0
