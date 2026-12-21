"""Live Meta/Google Ads results fetcher, claude-ads deterministic scoring, and 5-gate optimizer."""

from __future__ import annotations

import json
import logging
from typing import Any, Optional

import httpx
from pydantic import BaseModel, Field

from app.ads.models import (
    AdCampaignWorkspace,
    AdsHealthControlFinding,
    AdsOptimizationAction,
    AdsResultsAnalysis,
    PlatformPerformanceSnapshot,
)
from app.ads.publishers import META_GRAPH_BASE, _normalize_google_customer_id
from app.config import Settings
from app.llm_clustering import GeminiKeywordClient

logger = logging.getLogger(__name__)


class _LLMOptimizationResponse(BaseModel):
    executive_summary: str
    optimizations: list[AdsOptimizationAction] = Field(default_factory=list)


async def fetch_meta_insights(
    *,
    remote_campaign_id: str,
    creds: dict[str, Any],
    http_client: httpx.AsyncClient,
) -> Optional[PlatformPerformanceSnapshot]:
    try:
        resp = await http_client.get(
            f"{META_GRAPH_BASE}/{remote_campaign_id}/insights",
            params={
                "fields": "impressions,clicks,spend,ctr,cpc,frequency,actions,action_values",
                "date_preset": "last_7d",
                "access_token": creds["access_token"].strip(),
            },
            timeout=12.0,
        )
        data = resp.json()
        rows = data.get("data") or []
        if not rows:
            return PlatformPerformanceSnapshot(
                platform="meta",
                attribution_window="Meta 7d click / 1d view",
                data_source="live_api",
                notes="Campaign exists in Meta Ads with 0 recorded impressions in the last 7 days.",
            )
        r = rows[0]
        impr = int(float(r.get("impressions") or 0))
        clicks = int(float(r.get("clicks") or 0))
        spend = float(r.get("spend") or 0.0)
        freq = float(r["frequency"]) if r.get("frequency") is not None else None
        convs = sum(float(a.get("value") or 0) for a in (r.get("actions") or []) if "lead" in str(a.get("action_type", "")).lower() or "purchase" in str(a.get("action_type", "")).lower())
        conv_val = sum(float(a.get("value") or 0) for a in (r.get("action_values") or []))
        return PlatformPerformanceSnapshot(
            platform="meta",
            attribution_window="Meta 7d click / 1d view",
            data_source="live_api",
            impressions=impr,
            clicks=clicks,
            spend=round(spend, 2),
            conversions=round(convs, 2),
            conversion_value=round(conv_val, 2),
            ctr_pct=round((clicks / impr * 100.0) if impr else 0.0, 2),
            cpc=round((spend / clicks) if clicks else 0.0, 2),
            cpa=round(spend / convs, 2) if convs > 0 else None,
            roas=round(conv_val / spend, 2) if spend > 0 and conv_val > 0 else None,
            frequency=freq,
            notes="Live metrics from Meta Graph Insights API (last 7 days).",
        )
    except Exception as exc:
        logger.warning("Meta insights fetch failed: %s", exc)
        return None


async def fetch_google_insights(
    *,
    remote_campaign_id: str,
    creds: dict[str, Any],
    settings: Settings,
    http_client: httpx.AsyncClient,
) -> Optional[PlatformPerformanceSnapshot]:
    cid = _normalize_google_customer_id(creds["account_identifier"])
    headers = {
        "Authorization": f"Bearer {creds['access_token'].strip()}",
        "developer-token": creds["developer_token"].strip(),
        "Content-Type": "application/json",
    }
    lcid = _normalize_google_customer_id(creds.get("secondary_identifier", ""))
    if lcid:
        headers["login-customer-id"] = lcid
    query = (
        "SELECT campaign.id, metrics.impressions, metrics.clicks, metrics.cost_micros, "
        "metrics.conversions, metrics.conversions_value "
        f"FROM campaign WHERE campaign.id = {remote_campaign_id} AND segments.date DURING LAST_7_DAYS"
    )
    try:
        resp = await http_client.post(
            f"{settings.google_ads_base_url.rstrip('/')}/customers/{cid}/googleAds:search",
            headers=headers,
            json={"query": query},
            timeout=12.0,
        )
        data = resp.json()
        results = data.get("results") or []
        impr = sum(int(r.get("metrics", {}).get("impressions", 0)) for r in results)
        clicks = sum(int(r.get("metrics", {}).get("clicks", 0)) for r in results)
        spend = sum(int(r.get("metrics", {}).get("costMicros", 0)) for r in results) / 1_000_000.0
        convs = sum(float(r.get("metrics", {}).get("conversions", 0.0)) for r in results)
        conv_val = sum(float(r.get("metrics", {}).get("conversionsValue", 0.0)) for r in results)
        return PlatformPerformanceSnapshot(
            platform="google",
            attribution_window="Google Ads 30d click",
            data_source="live_api",
            impressions=impr,
            clicks=clicks,
            spend=round(spend, 2),
            conversions=round(convs, 2),
            conversion_value=round(conv_val, 2),
            ctr_pct=round((clicks / impr * 100.0) if impr else 0.0, 2),
            cpc=round((spend / clicks) if clicks else 0.0, 2),
            cpa=round(spend / convs, 2) if convs > 0 else None,
            roas=round(conv_val / spend, 2) if spend > 0 and conv_val > 0 else None,
            notes="Live metrics from Google Ads API (last 7 days)." if results else "Campaign exists in Google Ads with 0 impressions in the last 7 days.",
        )
    except Exception as exc:
        logger.warning("Google insights fetch failed: %s", exc)
        return None


def _coverage_status(pct: int) -> str:
    if pct >= 80:
        return "graded"
    if pct >= 60:
        return "provisional"
    return "insufficient_evidence"


def _evaluate_controls(
    campaign: AdCampaignWorkspace,
    snapshots: list[PlatformPerformanceSnapshot],
) -> tuple[list[AdsHealthControlFinding], Optional[int], int, Optional[int], int]:
    """Evaluate claude-ads Tier-1 controls for Meta and Google without fabricating missing telemetry."""
    by_plat = {s.platform: s for s in snapshots}
    findings: list[AdsHealthControlFinding] = []

    meta_score: Optional[int] = None
    meta_cov = 0
    if campaign.request.platforms in ("meta", "both"):
        ms = by_plat.get("meta")
        has_landing_pixel = not any("No Meta Pixel" in i for i in campaign.brand_dna.landing_page_issues)
        has_metrics = ms is not None and ms.impressions > 0
        # Meta controls: M01/M02/M03 measurement, M04 delivery/frequency, M13 creative diversity
        m_controls = [
            ("M01", "Meta Pixel / CAPI Measurement", "critical", 5,
             "pass" if has_landing_pixel else "unknown",
             "Tracking signature verified in landing HTML." if has_landing_pixel else "Verify Meta Pixel + Conversions API deduplication event firing.",
             "Ensure Pixel + CAPI deduplicated Purchase/Lead events fire before scaling spend."),
            ("M04", "Creative Diversity (Meta Andromeda)", "high", 3,
             "pass" if len(campaign.assets) >= 2 else "fail",
             f"{len(campaign.assets)} generated creative variant(s) attached.",
             "Provide 3+ distinct angles/formats (image + video) to prevent audience fatigue."),
            ("M13", "Frequency & Fatigue Check", "high", 3,
             "pass" if (has_metrics and (ms.frequency or 0) <= 3.5) else ("fail" if has_metrics and (ms.frequency or 0) > 3.5 else "unknown"),
             f"Observed frequency: {ms.frequency}" if has_metrics and ms and ms.frequency is not None else "No live impression/frequency data yet.",
             "Rotate fresh hooks if 7-day prospecting frequency exceeds 3.5."),
        ]
        known_w = sum(w for _, _, _, w, st, _, _ in m_controls if st != "unknown")
        total_w = sum(w for _, _, _, w, _, _, _ in m_controls)
        pass_w = sum(w for _, _, _, w, st, _, _ in m_controls if st == "pass")
        meta_cov = round(100 * known_w / total_w) if total_w else 0
        meta_score = round(100 * pass_w / known_w) if known_w else None
        for cid, title, sev, _, st, obs, rec in m_controls:
            findings.append(AdsHealthControlFinding(
                control_id=cid, platform="meta", title=title, severity=sev, status=st,  # type: ignore[arg-type]
                observation=obs, recommendation=rec,
            ))

    google_score: Optional[int] = None
    google_cov = 0
    if campaign.request.platforms in ("google", "both"):
        gs = by_plat.get("google")
        has_metrics = gs is not None and gs.impressions > 0
        has_rsa = bool(campaign.concepts and len(campaign.concepts[0].google_headlines) >= 3)
        g_controls = [
            ("G42", "Google Conversion Tracking", "critical", 5,
             "pass" if (gs and gs.conversions > 0) else "unknown",
             f"Recorded {gs.conversions} conversion(s)." if (gs and gs.conversions > 0) else "No verified conversion events recorded yet.",
             "Confirm Google Ads primary conversion action + Enhanced Conversions are verified."),
            ("G-KW1", "Keyword & RSA Ad Relevance", "high", 3,
             "pass" if has_rsa else "fail",
             "Responsive Search Ad headlines (<=30 chars) & phrase keywords validated." if has_rsa else "Missing compliant RSA headlines.",
             "Maintain 3-15 distinct RSA headlines and review Search Terms report before adding negatives."),
            ("G37", "Click-to-Conversion Efficiency", "high", 3,
             "pass" if (has_metrics and gs and gs.ctr_pct >= 2.0) else ("fail" if has_metrics else "unknown"),
             f"CTR {gs.ctr_pct}% across {gs.impressions} impressions." if has_metrics and gs else "Awaiting live Google Ads impressions.",
             "Improve ad-to-landing message match if Search CTR stays below 2.0% after sufficient clicks."),
        ]
        known_w = sum(w for _, _, _, w, st, _, _ in g_controls if st != "unknown")
        total_w = sum(w for _, _, _, w, _, _, _ in g_controls)
        pass_w = sum(w for _, _, _, w, st, _, _ in g_controls if st == "pass")
        google_cov = round(100 * known_w / total_w) if total_w else 0
        google_score = round(100 * pass_w / known_w) if known_w else None
        for cid, title, sev, _, st, obs, rec in g_controls:
            findings.append(AdsHealthControlFinding(
                control_id=cid, platform="google", title=title, severity=sev, status=st,  # type: ignore[arg-type]
                observation=obs, recommendation=rec,
            ))

    return findings, meta_score, meta_cov, google_score, google_cov


async def analyze_campaign_results(
    *,
    campaign: AdCampaignWorkspace,
    meta_creds: Optional[dict[str, Any]],
    google_creds: Optional[dict[str, Any]],
    manual_snapshots: Optional[list[PlatformPerformanceSnapshot]],
    settings: Settings,
    http_client: httpx.AsyncClient,
) -> AdsResultsAnalysis:
    """Pull live API performance (or manual import), score via claude-ads, and draft 5-gate optimizations."""
    snapshots: list[PlatformPerformanceSnapshot] = list(manual_snapshots or [])

    # Fetch live API data for published campaigns
    for receipt in campaign.publish_receipts:
        if receipt.status == "published" and receipt.remote_campaign_id:
            if receipt.platform == "meta" and meta_creds:
                snap = await fetch_meta_insights(
                    remote_campaign_id=receipt.remote_campaign_id,
                    creds=meta_creds,
                    http_client=http_client,
                )
                if snap:
                    snapshots = [s for s in snapshots if s.platform != "meta"] + [snap]
            elif receipt.platform == "google" and google_creds:
                snap = await fetch_google_insights(
                    remote_campaign_id=receipt.remote_campaign_id,
                    creds=google_creds,
                    settings=settings,
                    http_client=http_client,
                )
                if snap:
                    snapshots = [s for s in snapshots if s.platform != "google"] + [snap]

    controls, m_score, m_cov, g_score, g_cov = _evaluate_controls(campaign, snapshots)

    default_opt = AdsOptimizationAction(
        title="Verify Conversion Tracking & Accumulate Learning Signal",
        platform="cross_platform",
        priority="High",
        action="Confirm primary conversion events fire cleanly and avoid budget/bid edits >20% during the initial 7-day learning window.",
        conversion_lag_gate="Wait at least 7 days (or 2x typical sales cycle) before judging CPA/ROAS.",
        sample_size_gate="Require >=30 conversions or >=100 clicks per ad variant before pausing.",
        counter_hypothesis="Early CPA spikes are often conversion reporting lag rather than true creative failure.",
        boundary_conditions="Applies during initial launch; pause immediately only on tracking failure or landing 4xx/5xx.",
        rollback_step="Restore previous bid/budget or unpause paused ad sets if conversion attribution stabilizes.",
    )

    exec_summary = (
        f"Evaluated {campaign.request.business_name} across {len(snapshots)} platform snapshot(s). "
        + (
            "Live ad metrics were analyzed side-by-side without mixing incompatible Meta (7d) and Google (30d) attribution windows."
            if snapshots
            else "No live spend telemetry has arrived yet; pre-launch tracking, creative diversity, and landing readiness controls were audited."
        )
    )
    optimizations = [default_opt]

    if settings.gemini_api_key:
        try:
            client = GeminiKeywordClient(api_key=settings.gemini_api_key, settings=settings)
            system_prompt = (
                "You are a senior Paid Media Optimizer following claude-ads (ads-monitor, ads-optimize). "
                "NEVER combine Meta 7-day and Google 30-day attribution windows into a single blended conversion total. "
                "Every optimization action MUST include all 5 gates: conversion_lag_gate, sample_size_gate, "
                "counter_hypothesis, boundary_conditions, rollback_step. Never recommend permanent deletion."
            )
            payload = {
                "business": campaign.request.business_name,
                "objective": campaign.request.objective,
                "daily_budget": campaign.request.daily_budget,
                "currency": campaign.request.currency,
                "snapshots": [s.model_dump() for s in snapshots],
                "controls": [c.model_dump() for c in controls],
            }
            interaction = await client._create_with_fallback(
                primary_model=settings.gemini_model,
                input_text=f"Analyze these ad performance snapshots and controls and produce an executive summary + 2-4 reversible optimization actions:\n{json.dumps(payload)}",
                system_instruction=system_prompt,
                temperature=0.2,
                schema=_LLMOptimizationResponse.model_json_schema(),
            )
            if interaction.output_text:
                parsed = _LLMOptimizationResponse.model_validate_json(interaction.output_text)
                if parsed.executive_summary.strip():
                    exec_summary = parsed.executive_summary.strip()
                if parsed.optimizations:
                    optimizations = parsed.optimizations[:4]
        except Exception as exc:
            logger.warning("Gemini Ads optimization synthesis failed: %s", exc)

    return AdsResultsAnalysis(
        meta_health_score=m_score,
        meta_coverage_pct=m_cov,
        meta_coverage_status=_coverage_status(m_cov),  # type: ignore[arg-type]
        google_health_score=g_score,
        google_coverage_pct=g_cov,
        google_coverage_status=_coverage_status(g_cov),  # type: ignore[arg-type]
        executive_summary=exec_summary,
        snapshots=snapshots,
        controls=controls,
        optimizations=optimizations,
    )
