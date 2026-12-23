"""Paid Ads Spend-to-Lead Simulation & Budget Estimator."""

from __future__ import annotations

import math
from typing import Optional

from app.ads.models import (
    AdBudgetScenario,
    AdCampaignWorkspace,
    AdLeadRange,
    AdLeadSimulationRequest,
    AdLeadSimulationResult,
    AdObjective,
    AdPlatformSimulationBreakdown,
    AdSimulationCurvePoint,
    PlatformPerformanceSnapshot,
)

DAYS_PER_MONTH = 30.4

# Baseline US USD benchmarks per platform: (cpc_usd, ctr_pct, cvr_pct)
_INDUSTRY_BENCHMARKS_USD: dict[str, dict[str, tuple[float, float, float]]] = {
    "Local Service": {"meta": (1.65, 1.45, 7.5), "google": (3.20, 4.10, 9.5)},
    "SaaS": {"meta": (2.40, 1.15, 4.2), "google": (4.80, 3.20, 5.2)},
    "E-commerce": {"meta": (1.15, 1.55, 3.1), "google": (1.65, 3.60, 3.8)},
    "B2B Enterprise": {"meta": (3.60, 0.95, 3.4), "google": (6.90, 2.85, 4.5)},
    "Healthcare": {"meta": (1.85, 1.30, 6.4), "google": (3.45, 3.80, 8.2)},
    "Finance": {"meta": (2.95, 1.05, 4.6), "google": (5.40, 3.10, 5.8)},
    "Agency": {"meta": (2.55, 1.10, 4.8), "google": (4.60, 3.00, 5.6)},
    "Real Estate": {"meta": (1.70, 1.50, 5.5), "google": (3.10, 3.90, 6.8)},
    "Info Products": {"meta": (1.25, 1.40, 4.5), "google": (2.10, 3.40, 5.0)},
    "Mobile App": {"meta": (0.85, 1.65, 8.0), "google": (1.35, 3.80, 9.0)},
    "Generic": {"meta": (1.80, 1.25, 4.8), "google": (3.25, 3.30, 6.0)},
}

# Objective multiplier on conversion / lead-capture efficiency relative to LEADS baseline
_OBJECTIVE_MULTIPLIER: dict[AdObjective, tuple[float, float]] = {
    # (cpc_multiplier, cvr_multiplier)
    "LEADS": (1.00, 1.00),
    "SALES": (1.08, 0.85),
    "TRAFFIC": (0.78, 0.45),
    "AWARENESS": (0.68, 0.25),
}

# Country tier multiplier on USD CPC (reflects local auction competition)
_COUNTRY_CPC_FACTOR: dict[str, float] = {
    "US": 1.00,
    "CA": 0.86,
    "GB": 0.88,
    "UK": 0.88,
    "AU": 0.90,
    "DE": 0.78,
    "FR": 0.72,
    "NL": 0.76,
    "SG": 0.84,
    "AE": 0.82,
    "IN": 0.24,
    "PH": 0.22,
    "BR": 0.30,
    "MX": 0.32,
    "ZA": 0.38,
}

# Approximate FX rate from 1 USD -> target currency for realistic benchmark display
_CURRENCY_FX_FROM_USD: dict[str, float] = {
    "USD": 1.0,
    "EUR": 0.92,
    "GBP": 0.79,
    "CAD": 1.36,
    "AUD": 1.52,
    "INR": 84.0,
    "AED": 3.67,
    "SGD": 1.34,
    "BRL": 5.5,
    "MXN": 19.5,
    "ZAR": 18.0,
}


def _round_money(val: float, currency: str) -> float:
    if currency.upper() in ("INR", "JPY") and val >= 100:
        return round(val, 0)
    return round(val, 2)


def _scale_efficiency_for_budget(daily_budget_usd: float) -> float:
    """Gentle diminishing-returns factor when daily spend scales into high auction saturation."""
    if daily_budget_usd <= 250.0:
        return 1.0
    excess = daily_budget_usd / 250.0
    return max(0.72, 1.0 - 0.08 * math.log(excess))


def _live_snapshot_by_platform(
    campaign: Optional[AdCampaignWorkspace],
) -> dict[str, PlatformPerformanceSnapshot]:
    if campaign is None or campaign.results_analysis is None:
        return {}
    return {s.platform: s for s in campaign.results_analysis.snapshots}


def simulate_ads_lead_forecast(
    req: AdLeadSimulationRequest,
    *,
    campaign: Optional[AdCampaignWorkspace] = None,
) -> AdLeadSimulationResult:
    """Compute conservative/expected/optimistic lead & budget estimates."""
    currency = req.currency.strip().upper() or "USD"
    country = req.target_country.strip().upper() or "US"
    fx = _CURRENCY_FX_FROM_USD.get(currency, 1.0)
    country_factor = _COUNTRY_CPC_FACTOR.get(country, 0.65)
    cpc_obj_mult, cvr_obj_mult = _OBJECTIVE_MULTIPLIER.get(req.objective, (1.0, 1.0))

    bench = _INDUSTRY_BENCHMARKS_USD.get(req.industry, _INDUSTRY_BENCHMARKS_USD["Generic"])
    live_snaps = _live_snapshot_by_platform(campaign)

    if req.platforms == "meta":
        plat_shares = [("meta", 1.0, "Meta 7d click / 1d view")]
    elif req.platforms == "google":
        plat_shares = [("google", 1.0, "Google Ads 30d click")]
    else:
        plat_shares = [
            ("meta", 0.55, "Meta 7d click / 1d view"),
            ("google", 0.45, "Google Ads 30d click"),
        ]

    monthly_budget = round(req.daily_budget * DAYS_PER_MONTH, 2)
    daily_budget_usd = req.daily_budget / max(fx, 0.01)
    scale_factor = _scale_efficiency_for_budget(daily_budget_usd)

    calibration_sources_used: set[str] = set()
    breakdowns: list[AdPlatformSimulationBreakdown] = []

    total_impr_monthly = 0
    total_clicks_monthly = 0
    total_leads_cons = 0.0
    total_leads_exp = 0.0
    total_leads_opt = 0.0

    for plat, share, attr_win in plat_shares:
        base_cpc_usd, base_ctr_pct, base_cvr_pct = bench[plat]
        est_cpc = base_cpc_usd * country_factor * cpc_obj_mult * fx
        est_ctr = base_ctr_pct
        est_cvr = base_cvr_pct * cvr_obj_mult
        cal_note = f"{req.industry} ({country}) benchmark baseline"

        snap = live_snaps.get(plat)
        if snap and snap.clicks >= 15 and snap.spend > 0:
            est_cpc = snap.cpc if snap.cpc > 0 else est_cpc
            if snap.ctr_pct > 0:
                est_ctr = snap.ctr_pct
            if snap.conversions > 0:
                obs_cvr = (snap.conversions / snap.clicks) * 100.0
                est_cvr = max(0.3, min(45.0, obs_cvr))
            calibration_sources_used.add("live_campaign_metrics")
            cal_note = f"Calibrated from live {plat.title()} snapshot ({snap.clicks} clicks, {snap.conversions} conv)"

        if req.custom_cpc is not None:
            est_cpc = req.custom_cpc * (0.82 if plat == "meta" and req.platforms == "both" else 1.22 if plat == "google" and req.platforms == "both" else 1.0)
            calibration_sources_used.add("custom_override")
            cal_note = "Adjusted with custom CPC assumption"

        if req.custom_cvr_pct is not None:
            est_cvr = req.custom_cvr_pct
            calibration_sources_used.add("custom_override")
            cal_note = "Adjusted with custom landing page CVR%"

        est_cpc = max(0.05 * fx, est_cpc)
        est_cvr = max(0.2, min(50.0, est_cvr))
        est_ctr = max(0.2, min(20.0, est_ctr))

        plat_daily = round(req.daily_budget * share, 2)
        plat_monthly = round(monthly_budget * share, 2)

        clicks_monthly = int(round((plat_monthly / est_cpc) * scale_factor))
        impressions_monthly = int(round(clicks_monthly / (est_ctr / 100.0))) if est_ctr > 0 else 0

        exp_leads = round(clicks_monthly * (est_cvr / 100.0), 1)
        cons_leads = round(exp_leads * 0.70, 1)
        opt_leads = round(exp_leads * 1.32, 1)

        exp_cpl = _round_money(plat_monthly / exp_leads, currency) if exp_leads > 0 else 0.0
        cons_cpl = _round_money(plat_monthly / cons_leads, currency) if cons_leads > 0 else 0.0
        opt_cpl = _round_money(plat_monthly / opt_leads, currency) if opt_leads > 0 else 0.0

        total_impr_monthly += impressions_monthly
        total_clicks_monthly += clicks_monthly
        total_leads_cons += cons_leads
        total_leads_exp += exp_leads
        total_leads_opt += opt_leads

        breakdowns.append(
            AdPlatformSimulationBreakdown(
                platform=plat,  # type: ignore[arg-type]
                attribution_window=attr_win,
                daily_spend=plat_daily,
                monthly_spend=plat_monthly,
                budget_share_pct=round(share * 100.0, 1),
                estimated_cpc=_round_money(est_cpc, currency),
                estimated_ctr_pct=round(est_ctr, 2),
                estimated_cvr_pct=round(est_cvr, 2),
                estimated_impressions_monthly=impressions_monthly,
                estimated_clicks_monthly=clicks_monthly,
                estimated_leads_monthly=AdLeadRange(
                    conservative=round(cons_leads, 1),
                    expected=round(exp_leads, 1),
                    optimistic=round(opt_leads, 1),
                ),
                estimated_cpl=AdLeadRange(
                    conservative=cons_cpl,
                    expected=exp_cpl,
                    optimistic=opt_cpl,
                ),
                calibration_note=cal_note,
            )
        )

    if "custom_override" in calibration_sources_used:
        cal_source = "custom_override"
        cal_label = "Custom Funnel Overrides Applied"
    elif "live_campaign_metrics" in calibration_sources_used:
        cal_source = "live_campaign_metrics"
        cal_label = "Calibrated with Live Campaign Telemetry"
    else:
        cal_source = "industry_benchmark"
        cal_label = f"{req.industry} ({country}) Industry Benchmarks"

    blended_cpc = _round_money(monthly_budget / total_clicks_monthly, currency) if total_clicks_monthly > 0 else 0.0
    blended_ctr = round((total_clicks_monthly / total_impr_monthly) * 100.0, 2) if total_impr_monthly > 0 else 0.0
    blended_cvr = round((total_leads_exp / total_clicks_monthly) * 100.0, 2) if total_clicks_monthly > 0 else 0.0

    leads_monthly = AdLeadRange(
        conservative=round(total_leads_cons, 1),
        expected=round(total_leads_exp, 1),
        optimistic=round(total_leads_opt, 1),
    )
    leads_daily = AdLeadRange(
        conservative=round(total_leads_cons / DAYS_PER_MONTH, 2),
        expected=round(total_leads_exp / DAYS_PER_MONTH, 2),
        optimistic=round(total_leads_opt / DAYS_PER_MONTH, 2),
    )

    cpl_range = AdLeadRange(
        conservative=_round_money(monthly_budget / leads_monthly.conservative, currency) if leads_monthly.conservative > 0 else 0.0,
        expected=_round_money(monthly_budget / leads_monthly.expected, currency) if leads_monthly.expected > 0 else 0.0,
        optimistic=_round_money(monthly_budget / leads_monthly.optimistic, currency) if leads_monthly.optimistic > 0 else 0.0,
    )

    # Reverse budget recommendation when target_leads_monthly is specified
    rec_daily: Optional[AdLeadRange] = None
    rec_monthly: Optional[AdLeadRange] = None
    if req.target_leads_monthly is not None and req.target_leads_monthly > 0 and cpl_range.expected > 0:
        # Note: to hit target leads conservatively, owner needs higher budget (conservative CPL * target)
        need_monthly_opt = _round_money(req.target_leads_monthly * cpl_range.optimistic, currency)
        need_monthly_exp = _round_money(req.target_leads_monthly * cpl_range.expected, currency)
        need_monthly_cons = _round_money(req.target_leads_monthly * cpl_range.conservative, currency)
        rec_monthly = AdLeadRange(
            conservative=need_monthly_cons,
            expected=need_monthly_exp,
            optimistic=need_monthly_opt,
        )
        rec_daily = AdLeadRange(
            conservative=_round_money(need_monthly_cons / DAYS_PER_MONTH, currency),
            expected=_round_money(need_monthly_exp / DAYS_PER_MONTH, currency),
            optimistic=_round_money(need_monthly_opt / DAYS_PER_MONTH, currency),
        )

    # Optional downstream business revenue projection
    est_customers: Optional[AdLeadRange] = None
    est_revenue: Optional[AdLeadRange] = None
    est_roas: Optional[float] = None
    if req.close_rate_pct is not None and req.close_rate_pct > 0:
        close_frac = req.close_rate_pct / 100.0
        est_customers = AdLeadRange(
            conservative=round(leads_monthly.conservative * close_frac, 1),
            expected=round(leads_monthly.expected * close_frac, 1),
            optimistic=round(leads_monthly.optimistic * close_frac, 1),
        )
        if req.avg_deal_value is not None and req.avg_deal_value > 0:
            est_revenue = AdLeadRange(
                conservative=_round_money(est_customers.conservative * req.avg_deal_value, currency),
                expected=_round_money(est_customers.expected * req.avg_deal_value, currency),
                optimistic=_round_money(est_customers.optimistic * req.avg_deal_value, currency),
            )
            if monthly_budget > 0:
                est_roas = round(est_revenue.expected / monthly_budget, 2)

    # Build spend curve across 7 points around current daily budget
    base_eff_per_dollar = total_leads_exp / max(monthly_budget, 1.0)
    multipliers = [0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0]
    spend_curve: list[AdSimulationCurvePoint] = []
    for mult in multipliers:
        pt_daily = max(1.0, _round_money(req.daily_budget * mult, currency))
        pt_monthly = round(pt_daily * DAYS_PER_MONTH, 2)
        pt_scale = _scale_efficiency_for_budget(pt_daily / max(fx, 0.01)) / max(scale_factor, 0.01)
        pt_exp = round(pt_monthly * base_eff_per_dollar * pt_scale, 1)
        pt_cons = round(pt_exp * 0.70, 1)
        pt_opt = round(pt_exp * 1.32, 1)
        pt_cpl = _round_money(pt_monthly / pt_exp, currency) if pt_exp > 0 else 0.0
        spend_curve.append(
            AdSimulationCurvePoint(
                daily_budget=pt_daily,
                monthly_budget=pt_monthly,
                conservative_leads=pt_cons,
                expected_leads=pt_exp,
                optimistic_leads=pt_opt,
                expected_cpl=pt_cpl,
            )
        )

    # 4 actionable scenarios
    scenario_specs = [
        ("starter", "Starter Test", 0.5),
        ("current", "Planned Budget", 1.0),
        ("growth", "Growth Push", 1.75),
        ("scale", "Aggressive Scale", 3.0),
    ]
    scenarios: list[AdBudgetScenario] = []
    for tier, label, mult in scenario_specs:
        sc_daily = max(1.0, _round_money(req.daily_budget * mult, currency))
        sc_monthly = round(sc_daily * DAYS_PER_MONTH, 2)
        sc_scale = _scale_efficiency_for_budget(sc_daily / max(fx, 0.01)) / max(scale_factor, 0.01)
        sc_clicks = int(round(total_clicks_monthly * mult * sc_scale))
        sc_exp = round(sc_monthly * base_eff_per_dollar * sc_scale, 1)
        sc_cons = round(sc_exp * 0.70, 1)
        sc_opt = round(sc_exp * 1.32, 1)
        sc_cpl = _round_money(sc_monthly / sc_exp, currency) if sc_exp > 0 else 0.0
        sc_cust = round(sc_exp * (req.close_rate_pct / 100.0), 1) if req.close_rate_pct else None
        sc_rev = _round_money(sc_cust * req.avg_deal_value, currency) if (sc_cust is not None and req.avg_deal_value) else None
        scenarios.append(
            AdBudgetScenario(
                tier=tier,
                label=label,
                daily_budget=sc_daily,
                monthly_budget=sc_monthly,
                expected_clicks_monthly=sc_clicks,
                expected_leads_monthly=AdLeadRange(
                    conservative=sc_cons,
                    expected=sc_exp,
                    optimistic=sc_opt,
                ),
                expected_cpl=sc_cpl,
                estimated_customers_monthly=sc_cust,
                estimated_revenue_monthly=sc_rev,
            )
        )

    assumptions = [
        f"Blended estimated CPC: {currency} {blended_cpc} across {req.platforms.upper()} ({country} market tier).",
        f"Assumed landing conversion rate (CVR): {blended_cvr}% with {blended_ctr}% CTR for {req.objective} objective.",
        "Range reflects -30% conservative variance (cold-start/learning) to +32% optimistic variance (strong creative & page match).",
    ]
    if req.platforms == "both":
        assumptions.append("Dual-platform split allocates 55% to Meta Ads and 45% to Google Ads; attribution windows remain separate.")

    disclaimer = (
        "Estimation only — actual lead volume and Cost Per Lead depend on ad creative quality, offer strength, "
        "landing page speed/CVR, seasonal auction competition, and pixel/conversion tracking accuracy."
    )

    return AdLeadSimulationResult(
        currency=currency,
        industry=req.industry,
        objective=req.objective,
        platforms=req.platforms,
        target_country=country,
        daily_budget=req.daily_budget,
        monthly_budget=monthly_budget,
        calibration_source=cal_source,  # type: ignore[arg-type]
        calibration_label=cal_label,
        estimated_impressions_monthly=total_impr_monthly,
        estimated_clicks_monthly=total_clicks_monthly,
        estimated_ctr_pct=blended_ctr,
        estimated_cpc=blended_cpc,
        estimated_cvr_pct=blended_cvr,
        estimated_leads_daily=leads_daily,
        estimated_leads_monthly=leads_monthly,
        estimated_cpl=cpl_range,
        target_leads_monthly=req.target_leads_monthly,
        recommended_daily_budget_for_target=rec_daily,
        recommended_monthly_budget_for_target=rec_monthly,
        close_rate_pct=req.close_rate_pct,
        avg_deal_value=req.avg_deal_value,
        estimated_customers_monthly=est_customers,
        estimated_revenue_monthly=est_revenue,
        estimated_roas=est_roas,
        platform_breakdown=breakdowns,
        spend_curve=spend_curve,
        scenarios=scenarios,
        assumptions_summary=assumptions,
        disclaimer=disclaimer,
    )
