"""Unit and FastAPI integration tests for tailored Excel (.xlsx) reports with charts."""

from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.ads.models import (
    AdAutomationRequest,
    AdCampaignWorkspace,
    AdConceptSpec,
    BrandDnaProfile,
    UnitEconomicsPlan,
)
from app.ads.store import AdsStore
from app.main import app
from app.marketing.models import (
    AarrrActionItem,
    InternetIntelReport,
    LiveCompetitorProfile,
    MarketingPlanReport,
    MarketingWorkspace,
    ProductMarketingContext,
)
from app.marketing.store import MarketingStore
from app.seo_audit.models import (
    ActionPlanItem,
    AiReadinessAuditSummary,
    AuditCategoryScore,
    EeatScoreBreakdown,
    PageAuditSnapshot,
    SeoAuditResult,
    TransportAuditSummary,
)
from app.seo_audit.report_export import render_seo_audit_visual_html
from app.seo_audit.store import SeoAuditStore
from app.models import (
    BusinessInfoInput,
    CompetitionLevel,
    DataOrigin,
    KeywordOutputItem,
    KeywordSearchOutput,
    LLMCluster,
    LLMClusterKeyword,
    LocalizationSummary,
    PeopleAlsoAskItem,
    PipelineMetadata,
    RecommendedChannel,
    SearchIntent,
    SerpInsightsSummary,
    StrategySummary,
)
from app.storage.db import DatabaseStore
from app.storage.export_excel import (
    export_ads_campaign_excel,
    export_marketing_excel,
    export_research_excel,
    export_seo_audit_excel,
)
from app.storage.export_pdf import (
    export_marketing_pdf,
    export_research_pdf,
    export_seo_audit_pdf,
)


def _sample_research_output() -> KeywordSearchOutput:
    return KeywordSearchOutput(
        business_name="Austin Smile Studio",
        localization=LocalizationSummary(
            seed_keywords=["cosmetic dentist austin", "porcelain veneers"],
            ai_expanded_keywords=["veneers cost austin"],
            country_code="US",
            city_region="Austin, Texas",
            language_code="en-US",
        ),
        strategy_summary=StrategySummary(
            seo_pillars=["Porcelain Veneers Austin"],
            ppc_targets=["Book Veneers Consultation"],
            rationale="Focus on cosmetic dentistry buyer queries.",
            quick_wins=["porcelain veneers austin"],
        ),
        clusters=[
            LLMCluster(
                cluster_name="Porcelain Veneers",
                recommended_channel=RecommendedChannel.BOTH,
                keywords=[
                    LLMClusterKeyword(
                        keyword_text="porcelain veneers austin",
                        search_intent=SearchIntent.TRANSACTIONAL,
                        priority_score=94,
                        is_selected=True,
                    )
                ],
            ),
            LLMCluster(
                cluster_name="Veneer Care & FAQs",
                recommended_channel=RecommendedChannel.SEO_BLOG,
                keywords=[
                    LLMClusterKeyword(
                        keyword_text="how long do porcelain veneers last",
                        search_intent=SearchIntent.INFORMATIONAL,
                        priority_score=72,
                        is_selected=False,
                    )
                ],
            ),
        ],
        keywords=[
            KeywordOutputItem(
                keyword_text="porcelain veneers austin",
                cluster_name="Porcelain Veneers",
                search_intent=SearchIntent.TRANSACTIONAL,
                recommended_channel=RecommendedChannel.BOTH,
                priority_score=94,
                is_selected=True,
                avg_monthly_searches=720,
                cpc_avg=8.5,
                competition_level=CompetitionLevel.HIGH,
                metrics_verified=True,
                data_origin=DataOrigin.VERIFIED_PROVIDER,
                rationale="High-value local patient ready to book a consultation.",
            ),
            KeywordOutputItem(
                keyword_text="how long do porcelain veneers last",
                cluster_name="Veneer Care & FAQs",
                search_intent=SearchIntent.INFORMATIONAL,
                recommended_channel=RecommendedChannel.SEO_BLOG,
                priority_score=72,
                is_selected=False,
                competition_level=CompetitionLevel.UNSPECIFIED,
                metrics_verified=False,
                data_origin=DataOrigin.AI_ONLY_UNVERIFIED,
            ),
        ],
        metadata=PipelineMetadata(
            run_id="123e4567-e89b-12d3-a456-426614174000",
            created_at="2026-12-23T00:00:00Z",
            total_raw_ideas=20,
            deduplicated_count=15,
            sent_to_llm_count=15,
            validated_count=2,
            llm_model="gemini-test",
        ),
        serp_insights=SerpInsightsSummary(
            people_also_ask=[
                PeopleAlsoAskItem(
                    question="How much do porcelain veneers cost in Austin?",
                    snippet="Typically $1,000 to $2,500 per tooth depending on material.",
                    source_query="porcelain veneers austin",
                )
            ]
        ),
    )


class TestExcelExport(unittest.IsolatedAsyncioTestCase):
    def test_research_excel_has_business_branding_plain_language_and_charts(self) -> None:
        out = _sample_research_output()
        xlsx_bytes = export_research_excel(out)
        wb = load_workbook(io.BytesIO(xlsx_bytes))

        self.assertIn("Executive Summary", wb.sheetnames)
        self.assertIn("Action Plan by Topic", wb.sheetnames)
        self.assertIn("Customer Search Phrases", wb.sheetnames)
        self.assertIn("Customer Questions (FAQs)", wb.sheetnames)

        ws_exec = wb["Executive Summary"]
        self.assertIn("AUSTIN SMILE STUDIO", str(ws_exec["A1"].value))
        self.assertGreaterEqual(len(ws_exec._charts), 2)

        ws_plan = wb["Action Plan by Topic"]
        self.assertIn("AUSTIN SMILE STUDIO", str(ws_plan["A1"].value))
        self.assertGreaterEqual(len(ws_plan._charts), 1)

        ws_kw = wb["Customer Search Phrases"]
        self.assertEqual(ws_kw["A6"].value, "What Customers Type in Google")
        self.assertEqual(ws_kw["C7"].value, "Ready to Buy / Book Now")

    def test_ads_campaign_excel_has_business_branding_and_chart(self) -> None:
        camp = AdCampaignWorkspace(
            campaign_id="123e4567-e89b-12d3-a456-426614174111",
            request=AdAutomationRequest(
                business_name="Austin Smile Studio",
                offer_summary="Same-day porcelain veneers & Invisalign consultations.",
                industry="Local Service",
                objective="LEADS",
                platforms="both",
                daily_budget=60.0,
                currency="USD",
                target_country="US",
                target_region="Austin, Texas",
            ),
            brand_dna=BrandDnaProfile(
                brand_name="Austin Smile Studio",
                offer_clarity="Clear offer",
                value_proposition="Same-day cosmetic consultations",
                visual_style="Editorial",
            ),
            unit_economics=UnitEconomicsPlan(
                daily_budget=60.0,
                monthly_budget_estimate=1824.0,
                currency="USD",
                meta_daily_split=33.0,
                google_daily_split=27.0,
                recommended_bidding_meta="Lowest Cost",
                recommended_bidding_google="Max Conversions",
                learning_phase_note="7 days",
                break_even_note="Track CPL",
            ),
            concepts=[
                AdConceptSpec(
                    title="Direct Offer",
                    angle="Pain-to-Outcome",
                    hook="Want a brighter smile in one visit?",
                    promise="0% financing available",
                    proof="Trusted in Austin",
                    cta_text="Book Now",
                    meta_primary_text="Book your cosmetic consultation today.",
                    meta_headline="Austin Smile Studio",
                    meta_description="Book Consultation",
                    google_headlines=["Austin Veneers", "Book Today"],
                    google_descriptions=["Same-day consultations in Austin."],
                    image_prompt="Clean studio photo",
                    video_prompt="Smooth showcase",
                )
            ],
        )
        xlsx_bytes = export_ads_campaign_excel(camp)
        wb = load_workbook(io.BytesIO(xlsx_bytes))
        self.assertIn("Ads & Lead Forecast", wb.sheetnames)
        self.assertIn("Ad Copy & Angles", wb.sheetnames)
        ws_ads = wb["Ads & Lead Forecast"]
        self.assertIn("AUSTIN SMILE STUDIO", str(ws_ads["A1"].value))
        self.assertEqual(len(ws_ads._charts), 1)

    async def test_excel_export_endpoints(self) -> None:
        out = _sample_research_output()
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = str(Path(tmpdir) / "excel_test.db")
            store = DatabaseStore(db_path)
            await store.init()
            biz_input = BusinessInfoInput(
                business_name="Austin Smile Studio",
                business_description="Same-day cosmetic dentistry, porcelain veneers, and Invisalign.",
                industry="Healthcare / Dentistry",
                location_country_code="US",
                location_city_region="Austin, Texas",
            )
            await store.save_run(out, biz_input)

            ads_store = AdsStore(db_path)
            camp = AdCampaignWorkspace(
                campaign_id="123e4567-e89b-12d3-a456-426614174222",
                request=AdAutomationRequest(
                    business_name="Austin Smile Studio",
                    offer_summary="Same-day porcelain veneers & Invisalign consultations.",
                    industry="Local Service",
                    objective="LEADS",
                    platforms="both",
                    daily_budget=60.0,
                ),
                brand_dna=BrandDnaProfile(
                    brand_name="Austin Smile Studio",
                    offer_clarity="Clear",
                    value_proposition="Cosmetic dental",
                    visual_style="Clean",
                ),
                unit_economics=UnitEconomicsPlan(
                    daily_budget=60.0,
                    monthly_budget_estimate=1824.0,
                    currency="USD",
                    meta_daily_split=33.0,
                    google_daily_split=27.0,
                    recommended_bidding_meta="Lowest Cost",
                    recommended_bidding_google="Max Conversions",
                    learning_phase_note="7 days",
                    break_even_note="Track CPL",
                ),
            )
            await ads_store.save_campaign(camp)

            with TestClient(app) as client:
                app.state.db_store = store  # type: ignore[attr-defined]
                r1 = client.get(f"/api/v1/research/runs/{out.metadata.run_id}/export?format=xlsx")
                self.assertEqual(r1.status_code, 200)
                self.assertIn("spreadsheetml.sheet", r1.headers["content-type"])
                wb1 = load_workbook(io.BytesIO(r1.content))
                self.assertIn("Executive Summary", wb1.sheetnames)

                r2 = client.get(f"/api/v1/research/runs/{out.metadata.run_id}/export-report?format=xlsx")
                self.assertEqual(r2.status_code, 200)
                self.assertIn("spreadsheetml.sheet", r2.headers["content-type"])

                r3 = client.get(f"/api/v1/ads/campaigns/{camp.campaign_id}/export-excel")
                self.assertEqual(r3.status_code, 200)
                wb3 = load_workbook(io.BytesIO(r3.content))
                self.assertIn("Ads & Lead Forecast", wb3.sheetnames)

                audit_store = SeoAuditStore(db_path)
                sample_audit = SeoAuditResult(
                    audit_id="123e4567-e89b-12d3-a456-426614174333",
                    business_name="Aarav Dental Studio",
                    url="https://www.aaravdentalstudio.in",
                    domain="www.aaravdentalstudio.in",
                    health_score=78,
                    health_grade="Good",
                    business_type="Dental Clinic",
                    executive_verdict="Your website has a solid foundation with clear service pages.",
                    biggest_lever="Add missing image descriptions and a sitemap.",
                    pages_crawled=4,
                    categories=[
                        AuditCategoryScore(
                            key="crawlability",
                            name="Crawlability & Indexation",
                            weight=20,
                            score=82,
                            weighted_points=16.4,
                        ),
                        AuditCategoryScore(
                            key="on_page",
                            name="On-Page SEO",
                            weight=20,
                            score=74,
                            weighted_points=14.8,
                        ),
                    ],
                    pages=[
                        PageAuditSnapshot(
                            url="https://aaravdentalstudio.in/",
                            status_code=200,
                            title="Aarav Dental Studio | Home",
                            response_time_ms=420,
                            word_count=650,
                        )
                    ],
                    transport=TransportAuditSummary(https_enforced=True),
                    ai_readiness=AiReadinessAuditSummary(sitemap_present=True, sitemap_urls_count=4),
                    eeat=EeatScoreBreakdown(
                        experience=76,
                        expertise=80,
                        authoritativeness=70,
                        trustworthiness=85,
                        overall_eeat=78,
                    ),
                    action_plan=[
                        ActionPlanItem(
                            priority="High",
                            phase="Quick Wins (Days 1-7)",
                            title="Add descriptive titles to service pages",
                            action="Update page titles so customers know your city and service.",
                            verify_check="Check browser tab title on service pages.",
                        )
                    ],
                )
                await audit_store.save_audit(sample_audit)

                html_doc = render_seo_audit_visual_html(sample_audit)
                self.assertIn("Can Google Find &amp; Read Your Site?", html_doc)
                self.assertIn("Aarav Dental Studio", html_doc)
                self.assertIn("<svg", html_doc)

                xlsx_audit = export_seo_audit_excel(sample_audit)
                wb_audit = load_workbook(io.BytesIO(xlsx_audit))
                self.assertIn("Website Health Summary", wb_audit.sheetnames)
                ws_summary = wb_audit["Website Health Summary"]
                self.assertIn("AARAV DENTAL STUDIO", str(ws_summary["A1"].value))
                self.assertEqual(ws_summary["D14"].value, "Strong (Healthy)")
                self.assertEqual(len(ws_summary._charts), 2)

                r4 = client.get(f"/api/v1/seo-audit/audits/{sample_audit.audit_id}/export?format=html")
                self.assertEqual(r4.status_code, 200)
                self.assertIn("Aarav_Dental_Studio_SEO_Report.html", r4.headers["content-disposition"])
                self.assertNotIn("www.", r4.headers["content-disposition"])

                r5 = client.get(f"/api/v1/seo-audit/audits/{sample_audit.audit_id}/export?format=xlsx")
                self.assertEqual(r5.status_code, 200)
                self.assertIn("spreadsheetml.sheet", r5.headers["content-type"])
                self.assertIn("Aarav_Dental_Studio_SEO_Report.xlsx", r5.headers["content-disposition"])
                self.assertNotIn("www.", r5.headers["content-disposition"])

                pdf_kw = export_research_pdf(out)
                self.assertTrue(pdf_kw.startswith(b"%PDF-"))
                self.assertGreater(len(pdf_kw), 2000)

                pdf_audit = export_seo_audit_pdf(sample_audit)
                self.assertTrue(pdf_audit.startswith(b"%PDF-"))
                self.assertGreater(len(pdf_audit), 2000)

                r6 = client.get(f"/api/v1/research/runs/{out.metadata.run_id}/export?format=pdf")
                self.assertEqual(r6.status_code, 200)
                self.assertEqual(r6.headers["content-type"], "application/pdf")
                self.assertTrue(r6.content.startswith(b"%PDF-"))
                self.assertIn("Austin_Smile_Studio_Growth_Report.pdf", r6.headers["content-disposition"])

                r7 = client.get(f"/api/v1/research/runs/{out.metadata.run_id}/export-report?format=pdf")
                self.assertEqual(r7.status_code, 200)
                self.assertEqual(r7.headers["content-type"], "application/pdf")
                self.assertTrue(r7.content.startswith(b"%PDF-"))

                r8 = client.get(f"/api/v1/seo-audit/audits/{sample_audit.audit_id}/export?format=pdf")
                self.assertEqual(r8.status_code, 200)
                self.assertEqual(r8.headers["content-type"], "application/pdf")
                self.assertTrue(r8.content.startswith(b"%PDF-"))
                self.assertIn("Aarav_Dental_Studio_SEO_Report.pdf", r8.headers["content-disposition"])

                mkt_store = MarketingStore(db_path)
                sample_ws = MarketingWorkspace(
                    workspace_id="123e4567-e89b-12d3-a456-426614174444",
                    context=ProductMarketingContext(
                        business_name="Avava Ventures",
                        business_model="B2B Agency / Services",
                        target_market="India",
                        monthly_budget=50000.0,
                        currency="INR",
                        positioning_statement="Avava Ventures helps Indian SMBs scale leads predictably.",
                    ),
                    plan=MarketingPlanReport(
                        executive_summary="Focus on high-intent local search and conversion pages.",
                        market_quality_gate="Strong demand",
                        positioning_summary="Trusted partner for SMB growth.",
                        ninety_day_sprints=["Month 1: Launch core landing pages"],
                        budget_allocation=["60% Search & Lead Ads, 40% Content"],
                    ),
                    funnel_tasks=[
                        AarrrActionItem(
                            funnel_stage="Acquisition",
                            title="Launch Google Search Ads",
                            skill_slug="paid-ads",
                            channel="Google Ads",
                            status="done",
                        ),
                        AarrrActionItem(
                            funnel_stage="Revenue",
                            title="Add WhatsApp inquiry widget",
                            skill_slug="conversion-opt",
                            channel="Website",
                            status="todo",
                        ),
                    ],
                    internet_intel=InternetIntelReport(
                        competitors=[
                            LiveCompetitorProfile(
                                name="Rival Studio",
                                url="https://rival.in",
                                observed_positioning="Generic agency",
                                key_gaps_we_can_win=["No transparent pricing"],
                            )
                        ]
                    ),
                )
                await mkt_store.save_workspace(sample_ws)

                mkt_pdf = export_marketing_pdf(sample_ws)
                self.assertTrue(mkt_pdf.startswith(b"%PDF-"))
                self.assertGreater(len(mkt_pdf), 2000)

                mkt_xlsx = export_marketing_excel(sample_ws)
                wb_mkt = load_workbook(io.BytesIO(mkt_xlsx))
                self.assertIn("Growth Overview", wb_mkt.sheetnames)
                self.assertIn("Growth Action Checklist", wb_mkt.sheetnames)
                self.assertEqual(len(wb_mkt["Growth Overview"]._charts), 1)

                r9 = client.get(f"/api/v1/marketing/workspaces/{sample_ws.workspace_id}/export?format=pdf")
                self.assertEqual(r9.status_code, 200)
                self.assertEqual(r9.headers["content-type"], "application/pdf")
                self.assertTrue(r9.content.startswith(b"%PDF-"))
                self.assertIn("Avava_Ventures_Growth_Plan.pdf", r9.headers["content-disposition"])

                r10 = client.get(f"/api/v1/marketing/workspaces/{sample_ws.workspace_id}/export?format=xlsx")
                self.assertEqual(r10.status_code, 200)
                self.assertIn("spreadsheetml.sheet", r10.headers["content-type"])
                self.assertIn("Avava_Ventures_Growth_Plan.xlsx", r10.headers["content-disposition"])
