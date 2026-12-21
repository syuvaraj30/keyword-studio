"""Regular Ads Monitoring scheduler, anomaly alert engine, and portfolio overview builder."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import logging
from typing import Literal, Optional

import httpx

from app.ads.analytics import analyze_campaign_results
from app.ads.models import (
    AdCampaignSummary,
    AdCampaignWorkspace,
    AdsMonitoringAlert,
    AdsMonitoringHistoryPoint,
    AdsPortfolioOverview,
    PlatformPerformanceSnapshot,
)
from app.ads.store import AdsStore
from app.config import Settings

logger = logging.getLogger(__name__)

SCHEDULER_TICK_SECONDS = 60


def _detect_monitoring_alerts(
    campaign: AdCampaignWorkspace,
    snapshots: list[PlatformPerformanceSnapshot],
    prev_point: Optional[AdsMonitoringHistoryPoint],
) -> list[AdsMonitoringAlert]:
    """Apply claude-ads ads-monitor rules (respecting minimum denominator guards)."""
    alerts: list[AdsMonitoringAlert] = []
    by_plat = {s.platform: s for s in snapshots}
    published_active = {
        r.platform
        for r in campaign.publish_receipts
        if r.status == "published" and r.launch_mode == "ACTIVE"
    }

    for plat in ("meta", "google"):
        snap = by_plat.get(plat)
        if plat in published_active and (snap is None or snap.impressions == 0):
            alerts.append(
                AdsMonitoringAlert(
                    campaign_id=campaign.campaign_id,
                    business_name=campaign.request.business_name,
                    platform=plat,  # type: ignore[arg-type]
                    severity="Warning",
                    category="Delivery",
                    title=f"Active {plat.title()} campaign has 0 impressions",
                    detail="Verify billing, ad review status, audience size, and bid competitiveness.",
                )
            )
        if snap is None:
            continue

        if plat == "meta" and snap.frequency is not None and snap.frequency > 3.5:
            alerts.append(
                AdsMonitoringAlert(
                    campaign_id=campaign.campaign_id,
                    business_name=campaign.request.business_name,
                    platform="meta",
                    severity="Warning",
                    category="Creative Fatigue",
                    title=f"Meta creative fatigue risk (frequency {snap.frequency:.1f})",
                    detail="Prospecting frequency exceeded 3.5. Generate a fresh hook or visual variant.",
                )
            )

        if snap.spend > 0 and snap.clicks >= 40 and snap.conversions == 0:
            alerts.append(
                AdsMonitoringAlert(
                    campaign_id=campaign.campaign_id,
                    business_name=campaign.request.business_name,
                    platform=plat,  # type: ignore[arg-type]
                    severity="Critical",
                    category="Tracking",
                    title=f"{plat.title()} recorded {snap.clicks} clicks & {campaign.request.currency} {snap.spend} spend with 0 conversions",
                    detail="Audit conversion pixel/CAPI or Google Ads conversion tag and landing page CTA.",
                )
            )

        if prev_point is not None and snap.impressions >= 500:
            prev_ctr = prev_point.meta_ctr_pct if plat == "meta" else prev_point.google_ctr_pct
            prev_impr = prev_point.meta_impressions if plat == "meta" else prev_point.google_impressions
            if prev_impr >= 500 and prev_ctr > 0 and snap.ctr_pct < prev_ctr * 0.75:
                alerts.append(
                    AdsMonitoringAlert(
                        campaign_id=campaign.campaign_id,
                        business_name=campaign.request.business_name,
                        platform=plat,  # type: ignore[arg-type]
                        severity="Warning",
                        category="Efficiency",
                        title=f"{plat.title()} CTR dropped >25% ({prev_ctr}% → {snap.ctr_pct}%)",
                        detail="Review ad relevance and refresh creative angles if sustained past reporting lag.",
                    )
                )

    return alerts


async def execute_campaign_monitoring_check(
    *,
    campaign: AdCampaignWorkspace,
    store: AdsStore,
    settings: Settings,
    http_client: httpx.AsyncClient,
    trigger: Literal["scheduled", "manual", "automation"] = "scheduled",
    manual_snapshots: Optional[list[PlatformPerformanceSnapshot]] = None,
) -> AdCampaignWorkspace:
    """Run one monitoring check, append history point, detect alerts, and persist schedule."""
    meta_creds = await store.get_account_credentials("meta")
    google_creds = await store.get_account_credentials("google")

    existing_snaps = (
        list(manual_snapshots)
        if manual_snapshots is not None
        else (list(campaign.results_analysis.snapshots) if campaign.results_analysis else [])
    )

    analysis = await analyze_campaign_results(
        campaign=campaign,
        meta_creds=meta_creds,
        google_creds=google_creds,
        manual_snapshots=existing_snaps,
        settings=settings,
        http_client=http_client,
    )
    campaign.results_analysis = analysis

    by_plat = {s.platform: s for s in analysis.snapshots}
    ms = by_plat.get("meta")
    gs = by_plat.get("google")

    prev_point = campaign.monitoring_history[-1] if campaign.monitoring_history else None
    point = AdsMonitoringHistoryPoint(
        meta_spend=ms.spend if ms else 0.0,
        meta_clicks=ms.clicks if ms else 0,
        meta_impressions=ms.impressions if ms else 0,
        meta_conversions=ms.conversions if ms else 0.0,
        meta_ctr_pct=ms.ctr_pct if ms else 0.0,
        google_spend=gs.spend if gs else 0.0,
        google_clicks=gs.clicks if gs else 0,
        google_impressions=gs.impressions if gs else 0,
        google_conversions=gs.conversions if gs else 0.0,
        google_ctr_pct=gs.ctr_pct if gs else 0.0,
        meta_health_score=analysis.meta_health_score,
        google_health_score=analysis.google_health_score,
        trigger=trigger,
    )
    campaign.monitoring_history = [*campaign.monitoring_history[-59:], point]

    new_alerts = _detect_monitoring_alerts(campaign, analysis.snapshots, prev_point)
    # Deduplicate same alert title within recent window
    existing_titles = {a.title for a in campaign.monitoring_alerts[:10]}
    fresh_alerts = [a for a in new_alerts if a.title not in existing_titles]
    campaign.monitoring_alerts = [*fresh_alerts, *campaign.monitoring_alerts][:30]

    now = datetime.now(timezone.utc)
    next_at = now + timedelta(minutes=campaign.monitoring.interval_minutes)
    campaign.monitoring.last_checked_at = now.isoformat()
    campaign.monitoring.next_check_at = next_at.isoformat()
    campaign.monitoring.checks_completed += 1
    campaign.monitoring.last_status = (
        f"Checked ({len(new_alerts)} alert{'s' if len(new_alerts) != 1 else ''})"
        if new_alerts
        else "Healthy"
    )
    if campaign.stage != "published" or analysis.snapshots:
        if any(r.status == "published" for r in campaign.publish_receipts) or analysis.snapshots:
            campaign.stage = "results_analyzed"

    await store.save_campaign(campaign)
    return campaign


async def run_due_monitoring_sweep(
    *,
    store: AdsStore,
    settings: Settings,
    http_client: httpx.AsyncClient,
    force_all: bool = False,
) -> int:
    """Check all campaigns due for scheduled monitoring (or all enabled campaigns if force_all)."""
    campaigns = await store.list_campaigns_full(limit=50)
    now = datetime.now(timezone.utc)
    checked = 0

    for camp in campaigns:
        if not camp.monitoring.enabled and not force_all:
            continue
        is_due = force_all or camp.monitoring.next_check_at is None
        if not is_due and camp.monitoring.next_check_at:
            try:
                due_dt = datetime.fromisoformat(camp.monitoring.next_check_at)
                if due_dt.tzinfo is None:
                    due_dt = due_dt.replace(tzinfo=timezone.utc)
                is_due = due_dt <= now
            except ValueError:
                is_due = True

        if not is_due:
            continue

        try:
            await execute_campaign_monitoring_check(
                campaign=camp,
                store=store,
                settings=settings,
                http_client=http_client,
                trigger="manual" if force_all else "scheduled",
            )
            checked += 1
        except Exception as exc:
            logger.warning("Monitoring sweep failed for campaign %s: %s", camp.campaign_id, exc)

    return checked


async def build_portfolio_overview(store: AdsStore) -> AdsPortfolioOverview:
    """Aggregate all campaigns, creatives, monitoring status, and alerts into one overview."""
    campaigns = await store.list_campaigns_full(limit=50)
    summaries: list[AdCampaignSummary] = []
    all_alerts: list[AdsMonitoringAlert] = []
    timeline: list[dict[str, str]] = []

    meta_spend = 0.0
    meta_clicks = 0
    meta_convs = 0.0
    google_spend = 0.0
    google_clicks = 0
    google_convs = 0.0
    meta_health_scores: list[int] = []
    google_health_scores: list[int] = []
    total_creatives = 0
    published_campaigns = 0
    active_monitors = 0

    for c in campaigns:
        total_creatives += len(c.assets)
        pub_plats = [r.platform for r in c.publish_receipts if r.status == "published"]
        if pub_plats:
            published_campaigns += 1
        if c.monitoring.enabled:
            active_monitors += 1
        all_alerts.extend(c.monitoring_alerts)

        if c.results_analysis:
            if c.results_analysis.meta_health_score is not None:
                meta_health_scores.append(c.results_analysis.meta_health_score)
            if c.results_analysis.google_health_score is not None:
                google_health_scores.append(c.results_analysis.google_health_score)
            for s in c.results_analysis.snapshots:
                if s.platform == "meta":
                    meta_spend += s.spend
                    meta_clicks += s.clicks
                    meta_convs += s.conversions
                elif s.platform == "google":
                    google_spend += s.spend
                    google_clicks += s.clicks
                    google_convs += s.conversions

        if c.monitoring.last_checked_at:
            timeline.append({
                "timestamp": c.monitoring.last_checked_at,
                "campaign": c.request.business_name,
                "event": f"Monitor check: {c.monitoring.last_status} (#{c.monitoring.checks_completed})",
            })
        for r in c.publish_receipts[:2]:
            if r.published_at:
                timeline.append({
                    "timestamp": r.published_at,
                    "campaign": c.request.business_name,
                    "event": f"Published to {r.platform.title()} ({r.launch_mode})",
                })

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
                published_platforms=pub_plats,
                monitoring_enabled=c.monitoring.enabled,
                monitoring_interval_minutes=c.monitoring.interval_minutes,
                last_checked_at=c.monitoring.last_checked_at,
                alerts_count=len(c.monitoring_alerts),
                meta_health_score=c.results_analysis.meta_health_score if c.results_analysis else None,
                google_health_score=c.results_analysis.google_health_score if c.results_analysis else None,
                updated_at=c.updated_at,
            )
        )

    all_alerts.sort(key=lambda a: a.created_at, reverse=True)
    timeline.sort(key=lambda t: t["timestamp"], reverse=True)

    return AdsPortfolioOverview(
        total_campaigns=len(campaigns),
        published_campaigns=published_campaigns,
        active_monitors=active_monitors,
        total_creatives=total_creatives,
        meta_spend_7d=round(meta_spend, 2),
        meta_clicks_7d=meta_clicks,
        meta_conversions_7d=round(meta_convs, 2),
        google_spend_7d=round(google_spend, 2),
        google_clicks_7d=google_clicks,
        google_conversions_7d=round(google_convs, 2),
        avg_meta_health=round(sum(meta_health_scores) / len(meta_health_scores)) if meta_health_scores else None,
        avg_google_health=round(sum(google_health_scores) / len(google_health_scores)) if google_health_scores else None,
        alerts=all_alerts[:20],
        campaigns=summaries,
        recent_timeline=timeline[:12],
        scheduler_interval_seconds=SCHEDULER_TICK_SECONDS,
    )


async def ads_monitoring_loop(app) -> None:
    """Long-running background scheduler polling due ad campaigns regularly."""
    logger.info("Ads monitoring scheduler started (tick=%ss).", SCHEDULER_TICK_SECONDS)
    try:
        while True:
            await asyncio.sleep(SCHEDULER_TICK_SECONDS)
            db_store = getattr(app.state, "db_store", None)
            http_client = getattr(app.state, "http_client", None)
            if db_store is None or http_client is None:
                continue
            try:
                await run_due_monitoring_sweep(
                    store=AdsStore(db_store.db_path),
                    settings=Settings(),
                    http_client=http_client,
                    force_all=False,
                )
            except Exception as exc:
                logger.warning("Background ads monitoring sweep error: %s", exc)
    except asyncio.CancelledError:
        logger.info("Ads monitoring scheduler stopped.")
        raise
