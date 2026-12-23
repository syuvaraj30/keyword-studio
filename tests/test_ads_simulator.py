"""Unit and FastAPI integration tests for Ads Spend-to-Lead Simulation."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from app.ads.analyzer import run_complete_ads_analysis
from app.ads.models import (
    AdAutomationRequest,
    AdCampaignWorkspace,
    AdLeadSimulationRequest,
    AdsResultsAnalysis,
    BrandDnaProfile,
    PlatformPerformanceSnapshot,
    UnitEconomicsPlan,
)
from app.ads.simulator import simulate_ads_lead_forecast
from app.ads.store import AdsStore
from app.config import Settings
from app.main import app


class TestAdsLeadSimulator(unittest.IsolatedAsyncioTestCase):
    def test_forward_and_reverse_lead_simulation(self) -> None:
        res = simulate_ads_lead_forecast(
            AdLeadSimulationRequest(
                industry="Local Service",
                objective="LEADS",
                platforms="both",
                daily_budget=50.0,
                currency="USD",
                target_country="US",
                target_leads_monthly=40,
                close_rate_pct=25.0,
                avg_deal_value=600.0,
            )
        )
        self.assertEqual(res.calibration_source, "industry_benchmark")
        self.assertEqual(res.daily_budget, 50.0)
        self.assertGreater(res.estimated_leads_monthly.expected, 0)
        self.assertLess(res.estimated_leads_monthly.conservative, res.estimated_leads_monthly.expected)
        self.assertGreater(res.estimated_leads_monthly.optimistic, res.estimated_leads_monthly.expected)
        self.assertEqual(len(res.platform_breakdown), 2)
        self.assertEqual(len(res.spend_curve), 7)
        self.assertEqual(len(res.scenarios), 4)
        self.assertIsNotNone(res.recommended_daily_budget_for_target)
        self.assertIsNotNone(res.recommended_monthly_budget_for_target)
        self.assertIsNotNone(res.estimated_customers_monthly)
        self.assertIsNotNone(res.estimated_revenue_monthly)
        self.assertGreater(res.estimated_roas or 0, 0)

    def test_live_campaign_calibration_overrides_benchmarks(self) -> None:
        campaign = AdCampaignWorkspace(
            request=AdAutomationRequest(
                business_name="Bright Dental",
                offer_summary="Cosmetic dental veneers and whitening consultations.",
                industry="Local Service",
                objective="LEADS",
                platforms="meta",
                daily_budget=80.0,
                currency="USD",
                target_country="US",
            ),
            brand_dna=BrandDnaProfile(
                brand_name="Bright Dental",
                offer_clarity="Clear",
                value_proposition="Fast consultations",
                visual_style="Clean",
            ),
            unit_economics=UnitEconomicsPlan(
                daily_budget=80.0,
                monthly_budget_estimate=2432.0,
                currency="USD",
                meta_daily_split=80.0,
                google_daily_split=0.0,
                recommended_bidding_meta="Highest Volume",
                recommended_bidding_google="N/A",
                learning_phase_note="7 days",
                break_even_note="Track CPA",
            ),
            results_analysis=AdsResultsAnalysis(
                executive_summary="Observed metrics",
                snapshots=[
                    PlatformPerformanceSnapshot(
                        platform="meta",
                        attribution_window="Meta 7d click / 1d view",
                        data_source="manual_import",
                        impressions=10000,
                        clicks=200,
                        spend=200.0,
                        conversions=20.0,
                        ctr_pct=2.0,
                        cpc=1.0,
                        cpa=10.0,
                    )
                ],
            ),
        )
        res = simulate_ads_lead_forecast(
            AdLeadSimulationRequest(
                industry="Local Service",
                objective="LEADS",
                platforms="meta",
                daily_budget=80.0,
                currency="USD",
                target_country="US",
            ),
            campaign=campaign,
        )
        self.assertEqual(res.calibration_source, "live_campaign_metrics")
        self.assertEqual(res.estimated_cpc, 1.0)
        self.assertEqual(res.estimated_cvr_pct, 10.0)
        self.assertAlmostEqual(res.estimated_cpl.expected, 10.0, delta=0.5)

    async def test_analysis_attaches_lead_simulation(self) -> None:
        settings = Settings(gemini_api_key="")
        async with httpx.AsyncClient() as http_client:
            ws = await run_complete_ads_analysis(
                request=AdAutomationRequest(
                    business_name="Acme HVAC",
                    offer_summary="Same-day AC repair and annual maintenance plans across Dallas.",
                    industry="Local Service",
                    objective="LEADS",
                    platforms="both",
                    daily_budget=60.0,
                    currency="USD",
                    target_country="US",
                ),
                settings=settings,
                http_client=http_client,
            )
        self.assertIsNotNone(ws.unit_economics.lead_simulation)
        assert ws.unit_economics.lead_simulation is not None
        self.assertGreater(ws.unit_economics.lead_simulation.estimated_leads_monthly.expected, 0)

    def test_simulate_api_endpoint_and_campaign_lookup(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = str(Path(tmpdir) / "ads_sim_test.db")
            with TestClient(app) as client:
                app.state.db_store.db_path = db_path  # type: ignore[attr-defined]
                resp = client.post(
                    "/api/v1/ads/simulate",
                    json={
                        "industry": "SaaS",
                        "objective": "LEADS",
                        "platforms": "both",
                        "daily_budget": 100.0,
                        "currency": "INR",
                        "target_country": "IN",
                        "target_leads_monthly": 50,
                    },
                )
                self.assertEqual(resp.status_code, 200)
                data = resp.json()
                self.assertEqual(data["currency"], "INR")
                self.assertEqual(data["target_leads_monthly"], 50)
                self.assertIsNotNone(data["recommended_daily_budget_for_target"])
                self.assertEqual(len(data["scenarios"]), 4)
