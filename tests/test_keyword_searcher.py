"""Comprehensive unit and integration tests for Keyword Studio."""

from __future__ import annotations

import json
import logging
import tempfile
import unittest
from pathlib import Path
from uuid import UUID

import httpx
from fastapi.testclient import TestClient

from app.config import Settings
from app.google_ads_client import (
    CloudProjectNotApprovedError,
    UnsupportedVersionError,
    deduplicate_and_select_top,
    generate_keyword_ideas,
)
from app.localization import derive_fallback_seeds, derive_seed_keywords, map_language_code
from app.main import app, get_expander, get_llm_client, get_settings, get_website_generator
from app.models import (
    BusinessInfoInput,
    CompetitionLevel,
    DataOrigin,
    ExpandedKeywordCandidate,
    ExpandedKeywordsResponse,
    GeneratedPageDraft,
    GeneratedPagesResponse,
    KeywordSelectionUpdate,
    LLMCluster,
    LLMClusterKeyword,
    LLMStrategyResponse,
    RawKeywordIdea,
    RecommendedChannel,
    SearchIntent,
    StrategySummary,
    WebsiteBuildInput,
    WebsitePageType,
)
from app.website_builder.generator import build_core_pages_prompt
from app.website_builder.pipeline import build_website
from app.website_builder.renderer import export_website_zip
from app.website_builder.validator import sanitize_html_fragment
from app.pipeline import run_keyword_research
from app.providers.dataforseo import DataForSEOProvider
from app.providers.keywords_everywhere import KeywordsEverywhereProvider
from app.providers.noop import NoMetricsProvider
from app.providers.serp import (
    DataForSEOSerpProvider,
    SerpApiSerpProvider,
    SerperSerpProvider,
)
from app.storage.db import DatabaseStore
from app.storage.export import export_run_csv, export_run_json


class FakeExpander:
    """Deterministic fake expander simulating Gemini keyword generation."""

    async def expand_keywords(
        self,
        business_info: BusinessInfoInput,
        seed_keywords: list[str],
        max_keywords: int = 60,
    ) -> ExpandedKeywordsResponse:
        return ExpandedKeywordsResponse(
            extracted_services=["Dental Implants", "Invisalign"],
            keywords=[
                ExpandedKeywordCandidate(
                    keyword_text="dental implants austin",
                    category="local_intent",
                ),
                ExpandedKeywordCandidate(
                    keyword_text="invisalign cost austin",
                    category="problem_question",
                ),
            ],
        )


class FakeLLMClient:
    """Deterministic fake LLM client that includes one hallucinated keyword to test Step D."""

    async def cluster_keywords(
        self,
        business_info: BusinessInfoInput,
        top_keywords: list[RawKeywordIdea],
    ) -> LLMStrategyResponse:
        first_kw = top_keywords[0].keyword_text
        return LLMStrategyResponse(
            strategy_summary=StrategySummary(
                seo_pillars=["Dental Implants Austin"],
                ppc_targets=["High-intent Invisalign searches"],
                rationale="Focus on local transactional dental keywords.",
                quick_wins=[first_kw],
            ),
            clusters=[
                LLMCluster(
                    cluster_name="Dental Implants",
                    recommended_channel=RecommendedChannel.BOTH,
                    keywords=[
                        LLMClusterKeyword(
                            keyword_text=first_kw,
                            search_intent=SearchIntent.TRANSACTIONAL,
                            priority_score=95,
                            is_selected=True,
                            rationale="Direct local service match.",
                        ),
                        LLMClusterKeyword(
                            keyword_text="hallucinated fake keyword not in pool",
                            search_intent=SearchIntent.COMMERCIAL,
                            priority_score=80,
                            is_selected=True,
                        ),
                    ],
                )
            ],
        )


class TestKeywordSearcher(unittest.IsolatedAsyncioTestCase):
    def _sample_input(self, **overrides) -> BusinessInfoInput:
        base = {
            "client_id": "123e4567-e89b-12d3-a456-426614174000",
            "business_name": "Austin Smile Studio",
            "business_description": "Cosmetic and restorative dentistry in Austin.",
            "industry": "Healthcare / Dentistry",
            "location_country_code": "US",
            "location_city_region": "Austin, Texas",
            "services": ["Dental Implants", "Invisalign", "Teeth Whitening"],
            "target_audience": "Adults aged 25-60 in Austin metro",
            "language_code": "en-US",
            "existing_website_url": "https://austinsmilestudio.com",
            "google_ads_customer_id": "1234567890",
            "agency_mcc_id": "9876543210",
        }
        base.update(overrides)
        return BusinessInfoInput(**base)

    def test_input_validation_rules(self) -> None:
        # Description-only input works without Google Ads ID, services, or website URL
        minimal = BusinessInfoInput(
            business_name="Simple Bakery",
            business_description="Artisan sourdough bakery in Portland delivering fresh loaves.",
        )
        self.assertEqual(minimal.location_country_code, "US")
        self.assertIsNone(minimal.google_ads_customer_id)

        valid = self._sample_input()
        self.assertEqual(valid.google_ads_customer_id, "1234567890")
        self.assertEqual(valid.location_country_code, "US")

        with self.assertRaises(ValueError):
            self._sample_input(google_ads_customer_id="123-456-7890")

        with self.assertRaises(ValueError):
            self._sample_input(existing_website_url="http://insecure.example.com")

        with self.assertRaises(ValueError):
            self._sample_input(location_country_code="USA")

    def test_step_a_seeds_and_language(self) -> None:
        seeds = derive_seed_keywords(
            services=["Dental Implants", "Invisalign", "Teeth Whitening"],
            location_city_region="Austin, Texas",
            existing_website_url="https://austinsmilestudio.com",
        )
        self.assertGreaterEqual(len(seeds), 1)
        self.assertLessEqual(len(seeds), 20)
        self.assertIn("Dental Implants Austin", seeds)

        # URL-only seed mode returns []
        url_only = derive_seed_keywords(
            services=[],
            location_city_region="Austin, Texas",
            existing_website_url="https://austinsmilestudio.com",
        )
        self.assertEqual(url_only, [])

        # Fallback seeds work from description alone
        fallback = derive_fallback_seeds(
            business_name="Austin Smile Studio",
            industry="Dentistry",
            business_description="Cosmetic dental veneers and implants.",
            location_city_region="Austin, Texas",
        )
        self.assertIn("Dentistry Austin", fallback)

        self.assertEqual(map_language_code("en-US"), "languageConstants/1000")
        self.assertEqual(map_language_code("es-MX"), "languageConstants/1003")

    async def test_step_b_pagination_headers_and_429_backoff(self) -> None:
        calls: list[dict] = []
        attempt_counter = {"count": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            attempt_counter["count"] += 1
            self.assertNotIn("developer-token", {k.lower() for k in request.headers.keys()})
            self.assertEqual(request.headers.get("login-customer-id"), "9876543210")

            body = json.loads(request.content.decode("utf-8"))
            calls.append(body)

            if attempt_counter["count"] == 1:
                return httpx.Response(
                    429,
                    headers={"request-id": "req-429-1"},
                    json={"error": {"status": "RESOURCE_EXHAUSTED"}},
                )

            if "pageToken" not in body:
                return httpx.Response(
                    200,
                    headers={"request-id": "req-page-1"},
                    json={
                        "results": [
                            {
                                "text": "dental implants austin",
                                "closeVariants": ["austin dental implants"],
                                "keywordIdeaMetrics": {
                                    "avgMonthlySearches": "2400",
                                    "competition": "HIGH",
                                    "competitionIndex": 88,
                                    "lowTopOfPageBidMicros": "4500000",
                                    "highTopOfPageBidMicros": "12000000",
                                },
                            },
                            {
                                "text": "Dental Implants Austin",
                                "keywordIdeaMetrics": {
                                    "avgMonthlySearches": "1900",
                                    "competition": "HIGH",
                                    "competitionIndex": 80,
                                },
                            },
                        ],
                        "nextPageToken": "page-2-token",
                    },
                )

            return httpx.Response(
                200,
                headers={"request-id": "req-page-2"},
                json={
                    "results": [
                        {
                            "text": "invisalign austin",
                            "keywordIdeaMetrics": {
                                "avgMonthlySearches": "1600",
                                "competition": "MEDIUM",
                                "competitionIndex": 64,
                            },
                        }
                    ]
                },
            )

        transport = httpx.MockTransport(handler)
        cfg = Settings(base_backoff_seconds=0.01, max_retries_429=2)
        async with httpx.AsyncClient(transport=transport) as client:
            with self.assertLogs("app.google_ads_client", level=logging.INFO) as cm:
                ideas, req_ids = await generate_keyword_ideas(
                    http_client=client,
                    access_token="fake-oauth-token",
                    customer_id="1234567890",
                    seed_keywords=["Dental Implants Austin"],
                    geo_target_constant_ids=["geoTargetConstants/1026339"],
                    language_constant_id="languageConstants/1000",
                    existing_website_url="https://austinsmilestudio.com",
                    agency_mcc_id="9876543210",
                    settings=cfg,
                )

        self.assertEqual(req_ids, ["req-page-1", "req-page-2"])
        self.assertTrue(any("request-id=req-page-1" in line for line in cm.output))
        self.assertEqual(len(ideas), 3)
        deduped = deduplicate_and_select_top(ideas, top_n=200)
        self.assertEqual(len(deduped), 2)
        self.assertEqual(deduped[0].avg_monthly_searches, 2400)

    async def test_step_b_specific_google_ads_errors(self) -> None:
        def unapproved_handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                403,
                headers={"request-id": "req-err-1"},
                json={
                    "error": {
                        "details": [
                            {
                                "errors": [
                                    {
                                        "errorCode": {
                                            "authorizationError": "CLOUD_PROJECT_NOT_APPROVED_FOR_PRODUCTION"
                                        }
                                    }
                                ]
                            }
                        ]
                    }
                },
            )

        async with httpx.AsyncClient(
            transport=httpx.MockTransport(unapproved_handler)
        ) as client:
            with self.assertRaises(CloudProjectNotApprovedError):
                await generate_keyword_ideas(
                    http_client=client,
                    access_token="tok",
                    customer_id="1234567890",
                    seed_keywords=["Dental Implants Austin"],
                    geo_target_constant_ids=["geoTargetConstants/1026339"],
                    language_constant_id="languageConstants/1000",
                )

        def unsupported_handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                400,
                headers={"request-id": "req-err-2"},
                json={
                    "error": {
                        "details": [
                            {"errors": [{"errorCode": {"requestError": "UNSUPPORTED_VERSION"}}]}
                        ]
                    }
                },
            )

        async with httpx.AsyncClient(
            transport=httpx.MockTransport(unsupported_handler)
        ) as client:
            with self.assertRaises(UnsupportedVersionError):
                await generate_keyword_ideas(
                    http_client=client,
                    access_token="tok",
                    customer_id="1234567890",
                    seed_keywords=["Dental Implants Austin"],
                    geo_target_constant_ids=["geoTargetConstants/1026339"],
                    language_constant_id="languageConstants/1000",
                )

    async def test_automated_pipeline_without_google_ads_unverified(self) -> None:
        payload = BusinessInfoInput(
            business_name="Austin Smile Studio",
            business_description="Cosmetic dental clinic offering implants and Invisalign in Austin.",
            location_country_code="US",
            location_city_region="Austin, Texas",
        )
        output = await run_keyword_research(
            business_info=payload,
            llm_client=FakeLLMClient(),
            expander=FakeExpander(),
            metrics_provider=NoMetricsProvider(),
        )

        self.assertFalse(output.metadata.metrics_verified)
        self.assertEqual(output.metadata.metrics_provider, "none")
        self.assertEqual(output.metadata.validated_count, 1)
        self.assertEqual(
            output.metadata.rejected_hallucinations,
            ["hallucinated fake keyword not in pool"],
        )
        kw = output.keywords[0]
        self.assertIsNone(kw.avg_monthly_searches)
        self.assertIsNone(kw.cpc_avg)
        self.assertEqual(kw.competition_level, CompetitionLevel.UNSPECIFIED)
        self.assertFalse(kw.metrics_verified)
        self.assertEqual(kw.data_origin, DataOrigin.AI_ONLY_UNVERIFIED)

    async def test_dataforseo_provider_and_cache(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            url = str(request.url)
            if "search_volume/live" in url:
                return httpx.Response(
                    200,
                    json={
                        "tasks": [
                            {
                                "status_code": 20000,
                                "result": [
                                    {
                                        "keyword": "dental implants austin",
                                        "search_volume": 2900,
                                        "competition": "HIGH",
                                        "competition_index": 84,
                                        "cpc": 8.45,
                                        "low_top_of_page_bid": 4.2,
                                        "high_top_of_page_bid": 12.8,
                                        "monthly_searches": [
                                            {"year": 2026, "month": 10, "search_volume": 2800},
                                            {"year": 2026, "month": 11, "search_volume": 3100},
                                        ],
                                    }
                                ],
                            }
                        ]
                    },
                )
            if "keywords_for_keywords/live" in url:
                return httpx.Response(
                    200,
                    json={
                        "tasks": [
                            {
                                "status_code": 20000,
                                "result": [
                                    {
                                        "keyword": "best dental implants austin",
                                        "search_volume": 720,
                                        "competition": "MEDIUM",
                                        "competition_index": 58,
                                        "cpc": 6.1,
                                    }
                                ],
                            }
                        ]
                    },
                )
            return httpx.Response(
                200,
                json={
                    "tasks": [
                        {
                            "status_code": 20000,
                            "result": [
                                {
                                    "items": [
                                        {"keyword": "dental implants austin", "keyword_difficulty": 62}
                                    ]
                                }
                            ],
                        }
                    ]
                },
            )

        with tempfile.TemporaryDirectory() as tmpdir:
            db = DatabaseStore(str(Path(tmpdir) / "test.db"))
            await db.init()

            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                provider = DataForSEOProvider(
                    login="user",
                    password="secret",
                    http_client=client,
                )
                output = await run_keyword_research(
                    business_info=self._sample_input(google_ads_customer_id=None),
                    llm_client=FakeLLMClient(),
                    expander=FakeExpander(),
                    metrics_provider=provider,
                    http_client=client,
                    db_store=db,
                )

            self.assertTrue(output.metadata.metrics_verified)
            self.assertEqual(output.metadata.metrics_provider, "dataforseo")
            self.assertEqual(output.keywords[0].avg_monthly_searches, 2900)
            self.assertEqual(output.keywords[0].keyword_difficulty, 62)
            self.assertAlmostEqual(output.keywords[0].cpc_avg or 0.0, 8.45)

            # Verify run saved & updatable & exportable
            runs = await db.list_runs()
            self.assertEqual(len(runs), 1)
            loaded = await db.get_run(str(output.metadata.run_id))
            self.assertIsNotNone(loaded)
            updated = await db.update_keyword_in_run(
                str(output.metadata.run_id),
                str(output.keywords[0].keyword_id),
                KeywordSelectionUpdate(is_selected=False),
            )
            self.assertIsNotNone(updated)
            self.assertFalse(updated.keywords[0].is_selected)
            self.assertIn("dental implants austin", export_run_csv(updated))
            self.assertIn("dataforseo", export_run_json(updated))

    async def test_keywords_everywhere_provider(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.headers.get("Authorization"), "Bearer ke-test-key")
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "keyword": "invisalign cost austin",
                            "vol": 1300,
                            "cpc": {"currency": "$", "value": "5.75"},
                            "competition": 0.72,
                            "trend": [{"month": "November", "year": 2026, "value": 1400}],
                        }
                    ]
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = KeywordsEverywhereProvider(api_key="ke-test-key", http_client=client)
            res = await provider.fetch_keyword_metrics(
                keywords=["invisalign cost austin"],
                country_code="US",
                language_code="en-US",
            )

        self.assertTrue(res.verified)
        self.assertEqual(res.ideas[0].avg_monthly_searches, 1300)
        self.assertEqual(res.ideas[0].competition_level, CompetitionLevel.HIGH)
        self.assertEqual(res.ideas[0].competition_index, 72)

    async def test_end_to_end_legacy_google_ads_pipeline(self) -> None:
        def mock_google_handler(request: httpx.Request) -> httpx.Response:
            if "geoTargetConstants:suggest" in str(request.url):
                return httpx.Response(
                    200,
                    headers={"request-id": "geo-req-1"},
                    json={
                        "geoTargetConstantSuggestions": [
                            {"geoTargetConstant": {"resourceName": "geoTargetConstants/1026339"}}
                        ]
                    },
                )
            return httpx.Response(
                200,
                headers={"request-id": "idea-req-1"},
                json={
                    "results": [
                        {
                            "text": "dental implants austin",
                            "closeVariants": ["dental implant austin tx"],
                            "keywordIdeaMetrics": {
                                "avgMonthlySearches": "2400",
                                "competition": "HIGH",
                                "competitionIndex": 91,
                                "lowTopOfPageBidMicros": "5000000",
                                "highTopOfPageBidMicros": "14000000",
                            },
                        }
                    ]
                },
            )

        async with httpx.AsyncClient(
            transport=httpx.MockTransport(mock_google_handler)
        ) as client:
            output = await run_keyword_research(
                business_info=self._sample_input(),
                google_ads_access_token="fake-token",
                llm_client=FakeLLMClient(),
                http_client=client,
            )

        self.assertEqual(output.metadata.validated_count, 1)
        self.assertEqual(output.keywords[0].avg_monthly_searches, 2400)
        self.assertIsInstance(output.keywords[0].keyword_id, UUID)
        self.assertEqual(
            output.metadata.google_ads_request_ids, ["geo-req-1", "idea-req-1"]
        )

    def test_fastapi_endpoints_without_google_ads(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            test_settings = Settings(
                gemini_api_key="test-key",
                metrics_provider="none",
                database_url=str(Path(tmpdir) / "api_test.db"),
            )
            app.dependency_overrides[get_settings] = lambda: test_settings
            app.dependency_overrides[get_llm_client] = lambda: FakeLLMClient()
            app.dependency_overrides[get_expander] = lambda: FakeExpander()

            try:
                with TestClient(app) as client:
                    # Override lifespan db_store to point at temp dir
                    app.state.db_store = DatabaseStore(test_settings.database_url)
                    import asyncio
                    asyncio.run(app.state.db_store.init())

                    health = client.get("/health")
                    self.assertEqual(health.status_code, 200)
                    self.assertEqual(health.json()["status"], "ok")

                    status = client.get("/api/v1/providers/status")
                    self.assertEqual(status.status_code, 200)
                    self.assertTrue(status.json()["gemini"]["configured"])

                    resp = client.post(
                        "/api/v1/keyword-research?top_n=50",
                        json={
                            "business_name": "Austin Smile Studio",
                            "business_description": "Dental implants and Invisalign clinic.",
                            "location_country_code": "US",
                            "location_city_region": "Austin, Texas",
                        },
                    )
                    self.assertEqual(resp.status_code, 200, resp.text)
                    data = resp.json()
                    run_id = data["metadata"]["run_id"]
                    self.assertEqual(data["metadata"]["metrics_provider"], "none")
                    self.assertFalse(data["metadata"]["metrics_verified"])

                    runs = client.get("/api/v1/research/runs")
                    self.assertEqual(runs.status_code, 200)
                    self.assertEqual(len(runs.json()), 1)

                    csv_resp = client.get(f"/api/v1/research/runs/{run_id}/export?format=csv")
                    self.assertEqual(csv_resp.status_code, 200)
                    self.assertIn("keyword_text", csv_resp.text)
            finally:
                app.dependency_overrides.clear()

    def test_access_key_protection(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            protected_settings = Settings(
                gemini_api_key="test-key",
                metrics_provider="none",
                database_url=str(Path(tmpdir) / "auth_test.db"),
                app_access_key="super-secret-passphrase",
            )
            app.dependency_overrides[get_settings] = lambda: protected_settings
            try:
                with TestClient(app) as client:
                    # Public routes stay open
                    self.assertEqual(client.get("/health").status_code, 200)
                    auth_status = client.get("/api/v1/auth/status")
                    self.assertEqual(auth_status.status_code, 200)
                    self.assertTrue(auth_status.json()["auth_required"])
                    self.assertFalse(auth_status.json()["authenticated"])

                    # Protected API routes reject without valid access key
                    self.assertEqual(client.get("/api/v1/providers/status").status_code, 401)
                    self.assertEqual(client.get("/api/v1/research/runs").status_code, 401)

                    # Verify endpoint validates key
                    bad_verify = client.post("/api/v1/auth/verify", json={"access_key": "wrong"})
                    self.assertEqual(bad_verify.status_code, 401)
                    ok_verify = client.post(
                        "/api/v1/auth/verify", json={"access_key": "super-secret-passphrase"}
                    )
                    self.assertEqual(ok_verify.status_code, 200)

                    # Valid header unlocks protected endpoints
                    ok_status = client.get(
                        "/api/v1/providers/status",
                        headers={"X-App-Access-Key": "super-secret-passphrase"},
                    )
                    self.assertEqual(ok_status.status_code, 200)
            finally:
                app.dependency_overrides.clear()

    async def test_serp_providers_paa_and_pasf_with_cache(self) -> None:
        def serper_handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.headers.get("X-API-KEY"), "serper-test-key")
            return httpx.Response(
                200,
                json={
                    "peopleAlsoAsk": [
                        {
                            "question": "How much do interior designers charge in Coimbatore?",
                            "snippet": "Interior design fees in Coimbatore typically vary by scope.",
                            "title": "Coimbatore Design Guide",
                            "link": "https://example.com/guide",
                        }
                    ],
                    "relatedSearches": [
                        {"query": "top 10 interior designers in coimbatore"},
                        {"query": "interior decorators in coimbatore with price"},
                    ],
                },
            )

        def serpapi_handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "related_questions": [
                        {"question": "What is modular kitchen cost in Coimbatore?", "snippet": "Varies by finish."}
                    ],
                    "related_searches": [{"query": "modular kitchen coimbatore"}],
                },
            )

        def dfs_handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "tasks": [
                        {
                            "status_code": 20000,
                            "result": [
                                {
                                    "items": [
                                        {
                                            "type": "people_also_ask",
                                            "items": [
                                                {
                                                    "title": "Who is the best interior designer in Coimbatore?",
                                                    "expanded_element": [
                                                        {
                                                            "description": "Look for turnkey studios.",
                                                            "title": "Design Tips",
                                                            "url": "https://example.com/tips",
                                                        }
                                                    ],
                                                }
                                            ],
                                        },
                                        {
                                            "type": "related_searches",
                                            "items": ["luxury interior designers coimbatore"],
                                        },
                                    ]
                                }
                            ],
                        }
                    ]
                },
            )

        with tempfile.TemporaryDirectory() as tmpdir:
            db = DatabaseStore(str(Path(tmpdir) / "serp_test.db"))
            await db.init()

            async with httpx.AsyncClient(transport=httpx.MockTransport(serper_handler)) as client:
                serper = SerperSerpProvider(api_key="serper-test-key", http_client=client)
                output = await run_keyword_research(
                    business_info=self._sample_input(google_ads_customer_id=None),
                    llm_client=FakeLLMClient(),
                    expander=FakeExpander(),
                    metrics_provider=NoMetricsProvider(),
                    serp_provider=serper,
                    http_client=client,
                    db_store=db,
                )

            self.assertTrue(output.serp_insights.verified)
            self.assertEqual(output.serp_insights.provider, "serper")
            self.assertEqual(len(output.serp_insights.people_also_ask), 1)
            self.assertEqual(len(output.serp_insights.people_also_search_for), 2)

            # Test SerpApi & DataForSEO adapters too
            async with httpx.AsyncClient(transport=httpx.MockTransport(serpapi_handler)) as client:
                serpapi = SerpApiSerpProvider(api_key="serpapi-key", http_client=client)
                sa_res = await serpapi.fetch_serp_insights(["modular kitchen"], "IN", "en-IN")
                self.assertEqual(sa_res.people_also_ask[0].question, "What is modular kitchen cost in Coimbatore?")
                self.assertEqual(sa_res.people_also_search_for[0].query, "modular kitchen coimbatore")

            async with httpx.AsyncClient(transport=httpx.MockTransport(dfs_handler)) as client:
                dfs = DataForSEOSerpProvider(login="u", password="p", http_client=client)
                dfs_res = await dfs.fetch_serp_insights(["interior designer"], "IN", "en-IN")
                self.assertEqual(dfs_res.people_also_ask[0].question, "Who is the best interior designer in Coimbatore?")
                self.assertEqual(dfs_res.people_also_search_for[0].query, "luxury interior designers coimbatore")

                # Merging into saved run persists new PAA & PASF
                merged_run = await db.merge_serp_into_run(str(output.metadata.run_id), dfs_res)
                self.assertIsNotNone(merged_run)
                self.assertEqual(len(merged_run.serp_insights.people_also_ask), 2)
                self.assertEqual(len(merged_run.serp_insights.people_also_search_for), 3)

    async def test_stage2_website_builder_validation_and_serving(self) -> None:
        test_case = self

        class FakeWebsiteGenerator:
            primary_model = "gemini-4-hydrogen"

            async def generate_core_pages(
                self,
                *,
                business_name: str,
                business_description: str,
                services: list[str],
                location_city_region: str,
                target_keywords_by_service: dict[str, list[dict[str, str]]],
                target_audience: str,
                client_phone: str,
                language_code: str,
            ) -> GeneratedPagesResponse:
                # Verify prompt builder injects all required context
                _, user_prompt = build_core_pages_prompt(
                    business_name=business_name,
                    business_description=business_description,
                    services=services,
                    location_city_region=location_city_region,
                    target_keywords_by_service=target_keywords_by_service,
                    target_audience=target_audience,
                    client_phone=client_phone,
                    language_code=language_code,
                )
                test_case.assertIn(business_name, user_prompt)
                test_case.assertIn(client_phone, user_prompt)
                test_case.assertIn(location_city_region, user_prompt)

                return GeneratedPagesResponse(
                    pages=[
                        GeneratedPageDraft(
                            page_type=WebsitePageType.HOME,
                            service_name=None,
                            title=f"{business_name} | Home",
                            meta_description="Trusted residential and commercial interiors in Coimbatore.",
                            slug="index",
                            primary_keyword="residential interior design",
                            html_content=(
                                '<section><h1>Welcome</h1><p onclick="alert(1)">Great spaces.</p>'
                                '<script>alert("xss")</script></section>'
                            ),
                        ),
                        GeneratedPageDraft(
                            page_type=WebsitePageType.SERVICE,
                            service_name=services[0],
                            title=f"{services[0]} | {business_name}",
                            meta_description="Dedicated modular kitchen design services.",
                            slug="modular-kitchen",
                            primary_keyword="modular kitchen coimbatore",
                            html_content='<section><h1>Modular Kitchen</h1><a href="javascript:alert(1)">Bad</a></section>',
                        ),
                        GeneratedPageDraft(
                            page_type=WebsitePageType.ABOUT,
                            service_name=None,
                            title=f"About {business_name}",
                            meta_description="About our studio.",
                            slug="about",
                            primary_keyword=f"about {business_name}",
                            html_content="<section><h1>About</h1><p>Studio story.</p></section>",
                        ),
                        GeneratedPageDraft(
                            page_type=WebsitePageType.CONTACT,
                            service_name=None,
                            title=f"Contact {business_name}",
                            meta_description="Reach out today.",
                            slug="contact",
                            primary_keyword=f"contact {business_name}",
                            # Intentionally omit phone to verify deterministic contact grounding
                            html_content="<section><h1>Contact Us</h1></section>",
                        ),
                        # Intentionally omit PRIVACY_POLICY to verify deterministic fallback
                    ]
                )

        # Unit check HTML sanitizer
        cleaned = sanitize_html_fragment(
            '<section><h1 onload="x()">Hi</h1><script>bad()</script><a href="javascript:evil()">Link</a></section>'
        )
        self.assertNotIn("<script", cleaned)
        self.assertNotIn("onload", cleaned)
        self.assertNotIn("javascript:", cleaned)

        with tempfile.TemporaryDirectory() as tmpdir:
            test_settings = Settings(
                gemini_api_key="test-key",
                metrics_provider="none",
                database_url=str(Path(tmpdir) / "stage2_test.db"),
                app_access_key="secret-dashboard-key",
            )
            db = DatabaseStore(test_settings.database_url)
            await db.init()

            # Create Stage 1 run first
            stage1_out = await run_keyword_research(
                business_info=BusinessInfoInput(
                    business_name="Lorem Designs",
                    business_description="Interior designers in Coimbatore.",
                    services=["Modular Kitchen Design", "Home Interiors"],
                    location_country_code="IN",
                    location_city_region="Coimbatore, Tamil Nadu",
                    language_code="en-IN",
                ),
                llm_client=FakeLLMClient(),
                expander=FakeExpander(),
                metrics_provider=NoMetricsProvider(),
                db_store=db,
                settings=test_settings,
            )

            # Build Stage 2 website linked to Stage 1 run_id
            website = await build_website(
                payload=WebsiteBuildInput(
                    run_id=stage1_out.metadata.run_id,
                    client_phone="+91-98400-12345",
                ),
                generator=FakeWebsiteGenerator(),
                db_store=db,
                settings=test_settings,
            )

            self.assertEqual(website.cms_type, "CUSTOM_BUILDER")
            self.assertEqual(website.website_mode, "CREATE_NEW")
            self.assertEqual(website.status, "PUBLISHED")
            # HOME + SERVICES_HUB + 2 SERVICES + BLOG + ABOUT + CONTACT + PRIVACY_POLICY = 8 pages
            self.assertEqual(len(website.pages), 8)
            contact_page = next(p for p in website.pages if p.page_type == WebsitePageType.CONTACT)
            self.assertIn("+91-98400-12345", contact_page.html_content)
            home_page = next(p for p in website.pages if p.page_type == WebsitePageType.HOME)
            self.assertNotIn("<script", home_page.full_html)
            self.assertNotIn("onclick", home_page.full_html)
            self.assertIn("data:image/svg+xml", home_page.full_html)

            # ZIP export check
            zip_data = export_website_zip(website)
            self.assertGreater(len(zip_data), 500)

            # FastAPI integration check (dashboard protected by key, /sites/* public!)
            app.dependency_overrides[get_settings] = lambda: test_settings
            app.dependency_overrides[get_website_generator] = lambda: FakeWebsiteGenerator()
            try:
                with TestClient(app) as client:
                    app.state.db_store = db

                    # Protected endpoints enforce access key
                    self.assertEqual(client.get("/api/v1/websites").status_code, 401)
                    headers = {"X-App-Access-Key": "secret-dashboard-key"}

                    # Decision report & SERP export endpoints work cleanly
                    rep_resp = client.get(
                        f"/api/v1/research/runs/{stage1_out.metadata.run_id}/decision-report",
                        headers=headers,
                    )
                    self.assertEqual(rep_resp.status_code, 200)
                    rep_json = rep_resp.json()
                    self.assertGreaterEqual(rep_json["total_keywords"], 1)
                    self.assertTrue(len(rep_json["buckets"]) == 4)

                    rep_html = client.get(
                        f"/api/v1/research/runs/{stage1_out.metadata.run_id}/export-report?format=html",
                        headers=headers,
                    )
                    self.assertEqual(rep_html.status_code, 200)
                    self.assertIn("Organic SEO vs Paid Search Decision Report", rep_html.text)

                    serp_csv = client.get(
                        f"/api/v1/research/runs/{stage1_out.metadata.run_id}/export-serp?format=csv",
                        headers=headers,
                    )
                    self.assertEqual(serp_csv.status_code, 200)
                    self.assertIn("query_or_question", serp_csv.text)

                    gen_resp = client.post(
                        "/api/v1/websites/generate",
                        headers=headers,
                        json={
                            "run_id": str(stage1_out.metadata.run_id),
                            "client_phone": "+91-98400-12345",
                        },
                    )
                    self.assertEqual(gen_resp.status_code, 200, gen_resp.text)
                    site_id = gen_resp.json()["website_id"]

                    list_resp = client.get(
                        f"/api/v1/websites?run_id={stage1_out.metadata.run_id}",
                        headers=headers,
                    )
                    self.assertEqual(list_resp.status_code, 200)
                    self.assertEqual(len(list_resp.json()), 2)

                    # Published site routes are publicly accessible without dashboard key
                    home_http = client.get(f"/sites/{site_id}/")
                    self.assertEqual(home_http.status_code, 200)
                    self.assertIn("Lorem Designs", home_http.text)

                    services_hub_http = client.get(f"/sites/{site_id}/services")
                    self.assertEqual(services_hub_http.status_code, 200)

                    blog_http = client.get(f"/sites/{site_id}/blog")
                    self.assertEqual(blog_http.status_code, 200)

                    privacy_http = client.get(f"/sites/{site_id}/privacy-policy")
                    self.assertEqual(privacy_http.status_code, 200)
                    self.assertIn("Privacy Policy", privacy_http.text)

                    svc_http = client.get(f"/sites/{site_id}/services/modular-kitchen-design")
                    self.assertEqual(svc_http.status_code, 200)

                    zip_http = client.get(f"/api/v1/websites/{site_id}/export", headers=headers)
                    self.assertEqual(zip_http.status_code, 200)
                    self.assertEqual(zip_http.headers["content-type"], "application/zip")

                    sitemap_http = client.get(f"/sites/{site_id}/sitemap.xml")
                    self.assertEqual(sitemap_http.status_code, 200)
                    self.assertIn("<urlset", sitemap_http.text)

                    robots_http = client.get(f"/sites/{site_id}/robots.txt")
                    self.assertEqual(robots_http.status_code, 200)
                    self.assertIn("Sitemap:", robots_http.text)
            finally:
                app.dependency_overrides.clear()

    def test_taste_skill_theme_selection_and_copy_guardrails(self) -> None:
        from app.website_builder.generator import build_core_pages_prompt
        from app.website_builder.renderer import export_website_zip
        from app.website_builder.taste_skill import (
            check_copy_quality,
            select_design_tokens,
        )
        from app.website_builder.validator import sanitize_html_fragment

        interior_theme = select_design_tokens(
            business_name="Lorem Designs",
            business_description="Residential & commercial interior design studio in Coimbatore.",
            services=["Modular Kitchen Design", "Turnkey Home Interiors"],
        )
        self.assertEqual(interior_theme.trade, "interior")
        self.assertEqual(interior_theme.palette_id, "warm-paper-walnut")
        self.assertEqual(interior_theme.display_font, "Instrument Serif")

        clinic_theme = select_design_tokens(
            business_name="Care Dental Studio",
            business_description="Family dental clinic offering implants and orthodontics.",
            services=["Dental Implants"],
        )
        self.assertEqual(clinic_theme.trade, "clinic")
        self.assertEqual(clinic_theme.palette_id, "cool-white-slate")

        sys_p, user_p = build_core_pages_prompt(
            business_name="Lorem Designs",
            business_description="Residential interior studio in Coimbatore.",
            services=["Modular Kitchen Design"],
            location_city_region="Coimbatore, India",
            target_keywords_by_service={"Modular Kitchen Design": []},
            target_audience="Homeowners",
            client_phone="+91-98400-12345",
            language_code="en-US",
            design_theme=interior_theme,
        )
        self.assertIn("DESIGN & COPY STANDARDS (taste-skill)", user_p)
        self.assertIn("Warm Paper & Walnut", user_p)
        self.assertIn("table", sys_p)

        # Table tags are allowed while script tags are stripped
        cleaned = sanitize_html_fragment(
            "<table><thead><tr><th>Stage</th></tr></thead><tbody><tr><td>Concept</td></tr></tbody></table><script>x()</script>"
        )
        self.assertIn("<table>", cleaned)
        self.assertNotIn("<script", cleaned)

        warnings = check_copy_quality(
            "<p>We elevate your home with seamless bespoke design.</p><a href='/c'>Learn more</a>",
            "HOME",
        )
        self.assertEqual(len(warnings), 2)

        # Avoid unused import warnings and ensure ZIP helper uses sitemap.xml
        _ = export_website_zip

    async def test_ecommerce_website_builder_policies_media_and_widgets(self) -> None:
        from app.models import (
            EcommerceConfig,
            GeneratedPageDraft,
            GeneratedPagesResponse,
            WebsiteBuildInput,
            WebsiteBusinessModel,
            WebsitePageType,
            WebsiteWidgetsConfig,
        )
        from app.storage.db import DatabaseStore
        from app.website_builder.pipeline import build_website
        from fastapi.testclient import TestClient
        from app.main import app, get_settings, get_website_generator

        class EmptyEcommerceGenerator:
            last_used_model = "gemini-4-hydrogen"

            async def generate_core_pages(self, **kwargs) -> GeneratedPagesResponse:
                # Minimal HOME draft so deterministic validation populates SHOP, PRODUCT_CATEGORY,
                # SHIPPING_POLICY, RETURN_POLICY, TERMS_CONDITIONS, ABOUT, CONTACT, PRIVACY_POLICY
                return GeneratedPagesResponse(
                    pages=[
                        GeneratedPageDraft(
                            page_type=WebsitePageType.HOME,
                            service_name=None,
                            title="Artisan Home Store | Handcrafted Furniture",
                            meta_description="Shop solid wood furniture online with insured India shipping.",
                            slug="index",
                            primary_keyword="buy wood furniture online",
                            html_content="<section class='hero-intro'><h2>Solid Wood Furniture Store</h2><p>Direct delivery across Coimbatore and South India.</p></section>",
                        )
                    ]
                )

        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmpdir:
            db = DatabaseStore(str(Path(tmpdir) / "ecom_test.db"))
            await db.init()
            test_settings = Settings(gemini_api_key="test-key", app_access_key="")

            website = await build_website(
                payload=WebsiteBuildInput(
                    business_name="Kovai Woodcraft Store",
                    business_description="Handcrafted teakwood home furniture delivered nationwide.",
                    services=["Teak Dining Tables", "Modular Wardrobes"],
                    location_city_region="Coimbatore, Tamil Nadu",
                    client_phone="+91-98400-55555",
                    business_model=WebsiteBusinessModel.ECOMMERCE,
                    ecommerce_config=EcommerceConfig(
                        currency_code="INR",
                        payment_gateways=["Razorpay", "UPI", "Cash on Delivery"],
                        shipping_summary="Insured doorstep dispatch within 5-7 business days.",
                        return_window_days=14,
                    ),
                    widgets=WebsiteWidgetsConfig(
                        whatsapp_enabled=True,
                        whatsapp_number="+91-98400-55555",
                        calendly_enabled=True,
                        calendly_url="https://calendly.com/kovai-woodcraft/30min",
                        live_chat_enabled=True,
                        live_chat_greeting="Hello! Ask about custom dimensions or delivery dates.",
                    ),
                ),
                generator=EmptyEcommerceGenerator(),
                db_store=db,
                settings=test_settings,
            )

            self.assertEqual(website.business_model, WebsiteBusinessModel.ECOMMERCE)
            # HOME + SHOP + 2 PRODUCT_CATEGORY + ABOUT + CONTACT + SHIPPING + RETURN + TERMS + PRIVACY = 10 pages
            self.assertEqual(len(website.pages), 10)
            self.assertGreaterEqual(len(website.media_assets), 4)

            page_types = {p.page_type for p in website.pages}
            self.assertTrue(
                {
                    WebsitePageType.HOME,
                    WebsitePageType.SHOP,
                    WebsitePageType.PRODUCT_CATEGORY,
                    WebsitePageType.SHIPPING_POLICY,
                    WebsitePageType.RETURN_POLICY,
                    WebsitePageType.TERMS_CONDITIONS,
                    WebsitePageType.PRIVACY_POLICY,
                }.issubset(page_types)
            )

            shop_page = next(p for p in website.pages if p.page_type == WebsitePageType.SHOP)
            self.assertIn("Razorpay", shop_page.full_html)
            self.assertIn("WhatsApp Chat", shop_page.full_html)
            self.assertIn("https://calendly.com/kovai-woodcraft/30min", shop_page.full_html)
            self.assertIn("Live Chat", shop_page.full_html)

            app.dependency_overrides[get_settings] = lambda: test_settings
            app.dependency_overrides[get_website_generator] = lambda: EmptyEcommerceGenerator()
            try:
                with TestClient(app) as client:
                    app.state.db_store = db
                    site_id = str(website.website_id)
                    self.assertEqual(client.get(f"/sites/{site_id}/shop").status_code, 200)
                    self.assertEqual(client.get(f"/sites/{site_id}/shop/teak-dining-tables").status_code, 200)
                    self.assertEqual(client.get(f"/sites/{site_id}/shipping-policy").status_code, 200)
                    self.assertEqual(client.get(f"/sites/{site_id}/return-policy").status_code, 200)
                    self.assertEqual(client.get(f"/sites/{site_id}/terms-conditions").status_code, 200)
                    llms_resp = client.get(f"/sites/{site_id}/llms.txt")
                    self.assertEqual(llms_resp.status_code, 200)
                    self.assertIn("Kovai Woodcraft Store", llms_resp.text)
                    shop_cat_resp = client.get(f"/sites/{site_id}/shop/teak-dining-tables")
                    self.assertIn("BreadcrumbList", shop_cat_resp.text)
                    self.assertIn("Explore Related Pages", shop_cat_resp.text)
            finally:
                app.dependency_overrides.clear()

    def test_marketingskills_and_pagewell_integration(self) -> None:
        import io
        import zipfile
        from app.models import ValidatedWebsitePage, WebsiteBuildOutput, WebsitePageType
        from app.website_builder.generator import build_core_pages_prompt
        from app.website_builder.marketing_pagewell_skill import audit_page_seo_cro_claims
        from app.website_builder.renderer import export_website_zip

        _, user_prompt = build_core_pages_prompt(
            business_name="Lorem Designs",
            business_description="Interior studio in Coimbatore.",
            services=["Modular Kitchen Design"],
            location_city_region="Coimbatore, Tamil Nadu",
            target_keywords_by_service={"Modular Kitchen Design": []},
            target_audience="Homeowners",
            client_phone="+91-98400-12345",
            language_code="en-US",
        )
        self.assertIn("marketingskills + pagewell", user_prompt)
        self.assertIn("Three-Question Gate", user_prompt)
        self.assertIn("Claim-Check Guardrail", user_prompt)

        bad_page = ValidatedWebsitePage(
            page_type=WebsitePageType.HOME,
            title="Home",
            meta_description="Test description",
            slug="index",
            url_path="/sites/1/",
            primary_keyword="test",
            html_content="<section><p>We are the #1 studio with guaranteed results.</p></section>",
            full_html="",
        )
        audit_notes = audit_page_seo_cro_claims([bad_page])
        self.assertTrue(any("generic page title" in n for n in audit_notes))
        self.assertTrue(any("unsupported '#1'" in n for n in audit_notes))
        self.assertTrue(any("'guaranteed'" in n for n in audit_notes))

        site = WebsiteBuildOutput(
            business_name="Lorem Designs",
            location_city_region="Coimbatore",
            client_phone="+91-98400-12345",
            language_code="en-US",
            base_url="/sites/test/",
            home_url="/sites/test/",
            contact_url="/sites/test/contact",
            privacy_policy_url="/sites/test/privacy-policy",
            pages=[bad_page],
        )
        zip_bytes = export_website_zip(site)
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            names = set(zf.namelist())
            self.assertIn("llms.txt", names)
            self.assertIn("sitemap.xml", names)
            self.assertIn("robots.txt", names)
            self.assertIn("Lorem Designs", zf.read("llms.txt").decode("utf-8"))

    async def test_gemini_website_generator_calls_create_with_fallback_cleanly(self) -> None:
        from unittest.mock import AsyncMock, MagicMock
        from app.models import GeneratedPageDraft, GeneratedPagesResponse, WebsitePageType
        from app.website_builder.generator import GeminiWebsiteGenerator

        gen = GeminiWebsiteGenerator(api_key="test-key", primary_model="gemini-4-hydrogen")
        fake_resp = GeneratedPagesResponse(
            pages=[
                GeneratedPageDraft(
                    page_type=WebsitePageType.HOME,
                    service_name=None,
                    title="Lorem Designs | Interior Studio Coimbatore",
                    meta_description="Interior design studio in Coimbatore serving homes and offices.",
                    slug="index",
                    primary_keyword="interior designers in coimbatore",
                    html_content="<section class='hero-intro'><h2>Interior Design Studio</h2><p>Home and office spaces.</p></section>",
                )
            ]
        )
        mock_interaction = MagicMock()
        mock_interaction.output_text = fake_resp.model_dump_json()
        gen._client.client.aio.interactions.create = AsyncMock(return_value=mock_interaction)

        out = await gen.generate_core_pages(
            business_name="Lorem Designs",
            business_description="Interior design studio in Coimbatore.",
            services=["Modular Kitchen Design"],
            location_city_region="Coimbatore, Tamil Nadu",
            target_keywords_by_service={"Modular Kitchen Design": []},
            target_audience="Homeowners",
            client_phone="+91-98400-12345",
            language_code="en-US",
        )
        self.assertEqual(len(out.pages), 1)
        self.assertEqual(gen.last_used_model, "gemini-4-hydrogen")
        gen._client.client.aio.interactions.create.assert_awaited_once()

    async def test_stage3_seo_outreach_kits_and_backlink_verification(self) -> None:
        from pathlib import Path
        import httpx
        from fastapi.testclient import TestClient
        from app.main import app, get_http_client, get_outreach_generator, get_settings
        from app.models import (
            LLMSiteKitResponse,
            OutreachVideoScene,
            SeoOutreachGenerateRequest,
            SeoSubmissionStatus,
        )
        from app.seo_outreach.service import (
            generate_outreach_for_sites,
            validate_public_http_url,
            verify_published_backlink,
        )
        from app.storage.db import DatabaseStore

        with self.assertRaises(ValueError):
            validate_public_http_url("http://127.0.0.1:8000/admin")
        with self.assertRaises(ValueError):
            validate_public_http_url("http://192.168.1.5/test")
        self.assertEqual(validate_public_http_url("medium.com"), "https://medium.com")

        def mock_handler(request: httpx.Request) -> httpx.Response:
            host = request.url.host or ""
            if "captcha-site.example" in host:
                return httpx.Response(
                    403,
                    text="<html><title>Submit Site</title><div class='g-recaptcha'>Verify you are human</div></html>",
                )
            if "medium.example" in host and "/my-post" in request.url.path:
                return httpx.Response(
                    200,
                    text="<html><body><article><a href='https://loremdesigns.in?utm_source=medium'>modular kitchen coimbatore</a></article></body></html>",
                )
            return httpx.Response(
                200,
                text="<html><title>Medium Publishing</title><meta name='description' content='Write and share stories'/></html>",
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(mock_handler)) as mock_http:
            class FakeOutreachGen:
                async def generate_site_kit(self, **kwargs) -> LLMSiteKitResponse:
                    return LLMSiteKitResponse(
                        platform_type=kwargs["platform_hint"],
                        headline=f"Guide: {kwargs['anchor_text']}",
                        summary_bio="Coimbatore interior studio focused on modular spaces.",
                        body_copy=f"See our work on {kwargs['anchor_text']} at {kwargs['target_backlink_url']}.",
                        image_title=f"{kwargs['anchor_text']} Visual",
                        image_alt_text="Interior layout graphic",
                        image_caption="Coimbatore studio projects",
                        image_design_brief="Warm editorial layout with accent border",
                        video_title="Kitchen Planning Walkthrough",
                        video_hook="3 things to check before modular kitchen installation",
                        video_scenes=[
                            OutreachVideoScene(
                                timecode="0:00-0:10",
                                visual_direction="Show kitchen layout drawing",
                                voiceover_line="Start with workflow zoning.",
                                on_screen_text="Step 1: Layout",
                            )
                        ],
                        video_description=f"Details: {kwargs['target_backlink_url']}",
                        hashtags=["#InteriorDesign", "#Coimbatore"],
                    )

            with tempfile.TemporaryDirectory() as tmpdir:
                db = DatabaseStore(str(Path(tmpdir) / "seo3.db"))
                await db.init()
                test_settings = Settings(gemini_api_key="test-key", app_access_key="")

                items = await generate_outreach_for_sites(
                    payload=SeoOutreachGenerateRequest(
                        business_name="Lorem Designs",
                        business_description="Interior design studio in Coimbatore.",
                        location_city_region="Coimbatore, Tamil Nadu",
                        target_backlink_url="https://loremdesigns.in",
                        target_sites=["https://medium.example", "https://captcha-site.example"],
                        anchor_keywords=["modular kitchen coimbatore"],
                    ),
                    db_store=db,
                    settings=test_settings,
                    generator=FakeOutreachGen(),
                    http_client=mock_http,
                )

                self.assertEqual(len(items), 2)
                normal = next(i for i in items if "medium.example" in i.target_site_domain)
                gated = next(i for i in items if "captcha-site.example" in i.target_site_domain)
                self.assertEqual(normal.status, SeoSubmissionStatus.READY_TO_POST)
                self.assertEqual(gated.status, SeoSubmissionStatus.MANUAL_VERIFICATION_REQUIRED)
                self.assertIsNotNone(normal.text_package)
                self.assertIsNotNone(normal.image_package)
                self.assertIsNotNone(normal.video_package)
                self.assertTrue(normal.image_package.svg_data_uri.startswith("data:image/svg+xml"))

                # Verify live backlink after user posts
                verified = await verify_published_backlink(
                    submission=normal,
                    published_url="https://medium.example/my-post",
                    http_client=mock_http,
                    db_store=db,
                )
                self.assertEqual(verified.status, SeoSubmissionStatus.BACKLINK_VERIFIED)
                self.assertTrue(verified.backlink_found)
                self.assertEqual(verified.verified_http_status, 200)
                self.assertEqual(verified.rel_attribute, "dofollow")

                # FastAPI route & CSV export check
                app.dependency_overrides[get_settings] = lambda: test_settings
                app.dependency_overrides[get_http_client] = lambda: mock_http
                app.dependency_overrides[get_outreach_generator] = lambda: FakeOutreachGen()
                try:
                    with TestClient(app) as client:
                        app.state.db_store = db
                        list_r = client.get("/api/v1/seo-outreach/submissions")
                        self.assertEqual(list_r.status_code, 200)
                        self.assertEqual(len(list_r.json()), 2)

                        exp_r = client.get("/api/v1/seo-outreach/export")
                        self.assertEqual(exp_r.status_code, 200)
                        self.assertIn("target_site_url", exp_r.text)
                finally:
                    app.dependency_overrides.clear()

    async def test_satvi_enterprises_stage3_full_15_step_workflow(self) -> None:
        from pathlib import Path
        import httpx
        from fastapi.testclient import TestClient
        from app.main import app, get_settings
        from app.seo_outreach.router import (
            get_stage3_engine,
            get_stage3_http,
            get_stage3_settings,
        )
        from app.storage.db import DatabaseStore

        # Stateful mock HTTP server: first check finds dofollow link, second check sees anchor change / nofollow
        call_counter = {"checks": 0}

        def satvi_mock_handler(request: httpx.Request) -> httpx.Response:
            url_str = str(request.url)
            if "fashion-journal.example/saree-article" in url_str:
                call_counter["checks"] += 1
                if call_counter["checks"] == 1:
                    return httpx.Response(
                        200,
                        text=(
                            "<html><head><title>Saree Guide</title>"
                            "<link rel='canonical' href='https://fashion-journal.example/saree-article'/></head>"
                            "<body><article><a href='https://satvienterprises.example/sarees'>Satvi Enterprises saree collection</a></article></body></html>"
                        ),
                    )
                return httpx.Response(
                    200,
                    text=(
                        "<html><head><title>Saree Guide</title>"
                        "<link rel='canonical' href='https://fashion-journal.example/saree-article'/></head>"
                        "<body><article><a href='https://satvienterprises.example/sarees' rel='nofollow sponsored'>Explore saree range</a></article></body></html>"
                    ),
                )
            if "blocked-forum.example" in url_str:
                return httpx.Response(403, text="<div class='cf-turnstile'>Verify you are human</div>")
            return httpx.Response(200, text="<html><title>Directory Partner</title></html>")

        async with httpx.AsyncClient(transport=httpx.MockTransport(satvi_mock_handler)) as mock_http:
            with tempfile.TemporaryDirectory() as tmpdir:
                db = DatabaseStore(str(Path(tmpdir) / "satvi_stage3.db"))
                await db.init()
                test_settings = Settings(gemini_api_key="", app_access_key="demo-key")
                headers = {"X-App-Access-Key": "demo-key"}

                app.dependency_overrides[get_settings] = lambda: test_settings
                app.dependency_overrides[get_stage3_settings] = lambda: test_settings
                app.dependency_overrides[get_stage3_http] = lambda: mock_http
                app.dependency_overrides[get_stage3_engine] = lambda: None
                try:
                    with TestClient(app) as client:
                        app.state.db_store = db

                        # 1. Analyze Satvi Enterprises business profile
                        ana = client.post(
                            "/api/v1/stage3/business-analysis",
                            headers=headers,
                            json={
                                "agency_id": "agency-1",
                                "client_id": "client-satvi",
                                "business_name": "Satvi Enterprises",
                                "website_url": "https://satvienterprises.example",
                                "business_category": "Ethnic wear and clothing",
                                "business_description": "Satvi Enterprises offers Banarasi, Kanjivaram, and handloom sarees online across India.",
                                "products_services": ["Silk Sarees", "Cotton Handloom Sarees"],
                                "target_country": "IN",
                                "target_keywords": ["Buy sarees online India", "handloom sarees"],
                                "target_landing_pages": [
                                    "https://satvienterprises.example/",
                                    "https://satvienterprises.example/sarees",
                                ],
                                "competitors": ["https://www.nalli.com"],
                            },
                        )
                        self.assertEqual(ana.status_code, 200, ana.text)
                        cid = ana.json()["campaign"]["campaign_id"]

                        # Prevent cross-client data access
                        wrong_client = client.get(
                            f"/api/v1/stage3/campaigns/{cid}/workspace?client_id=other-client",
                            headers=headers,
                        )
                        self.assertEqual(wrong_client.status_code, 404)

                        # 2. Discover backlink opportunities (including a real URL & blocked site)
                        disc = client.post(
                            f"/api/v1/stage3/campaigns/{cid}/discover",
                            headers=headers,
                            json={
                                "categories": [
                                    "Business directories",
                                    "Guest posting websites",
                                    "Infographic content",
                                ],
                                "custom_seed_urls": [
                                    "https://fashion-journal.example",
                                    "https://blocked-forum.example",
                                ],
                                "max_prospects": 6,
                                "use_live_search": False,
                            },
                        )
                        self.assertEqual(disc.status_code, 200, disc.text)
                        disc_items = disc.json()
                        self.assertEqual(len(disc_items), 6)
                        prospect_ids = [p["prospect_id"] for p in disc_items[:3]]

                        # 3. Generate AI-estimated 100-pt quality assessments
                        ass = client.post(
                            f"/api/v1/stage3/campaigns/{cid}/assess-quality",
                            headers=headers,
                            json={"prospect_ids": prospect_ids},
                        )
                        self.assertEqual(ass.status_code, 200, ass.text)
                        for scored in ass.json():
                            self.assertTrue(scored["assessment"]["is_demo_estimate"])
                            self.assertEqual(scored["assessment"]["estimate_label"], "DEMO / AI-ESTIMATED")

                        # 4. Competitor suggestions
                        comp = client.post(
                            f"/api/v1/stage3/campaigns/{cid}/competitors",
                            headers=headers,
                            json={"competitor_urls": ["https://www.kalkifashion.com"]},
                        )
                        self.assertEqual(comp.status_code, 200, comp.text)
                        self.assertEqual(comp.json()[0]["data_origin"], "AI_SUGGESTED")

                        # 5. Anchor text strategy (7 types)
                        anc = client.post(
                            f"/api/v1/stage3/campaigns/{cid}/anchors/generate",
                            headers=headers,
                            json={
                                "target_landing_pages": ["https://satvienterprises.example/sarees"],
                                "keywords": ["Buy sarees online India"],
                            },
                        )
                        self.assertEqual(anc.status_code, 200, anc.text)
                        anchor_types = {a["anchor_type"] for a in anc.json()}
                        self.assertGreaterEqual(len(anchor_types), 6)

                        # 6-10. Generate Guest article, Directory listing, Infographic concept + Outreach kits
                        for fmt, pid in [
                            ("Guest blog articles", prospect_ids[0]),
                            ("Business directory listings", prospect_ids[1]),
                            ("Infographic content", prospect_ids[2]),
                        ]:
                            c_resp = client.post(
                                f"/api/v1/stage3/campaigns/{cid}/content/generate",
                                headers=headers,
                                json={
                                    "prospect_ids": [pid],
                                    "content_format": fmt,
                                    "anchor_text": "Satvi Enterprises saree collection",
                                    "destination_url": "https://satvienterprises.example/sarees",
                                },
                            )
                            self.assertEqual(c_resp.status_code, 200, c_resp.text)
                            self.assertEqual(c_resp.json()[0]["content_format"], fmt)

                        # 11-13. Submit published URL & run real verification (plus blocked site check)
                        ver = client.post(
                            f"/api/v1/stage3/campaigns/{cid}/verify",
                            headers=headers,
                            json={
                                "published_url": "https://fashion-journal.example/saree-article",
                                "target_url": "https://satvienterprises.example/sarees",
                                "prospect_id": prospect_ids[0],
                                "website_name": "Fashion Journal",
                            },
                        )
                        self.assertEqual(ver.status_code, 200, ver.text)
                        ver_json = ver.json()
                        self.assertEqual(ver_json["verification_status"], "Verified live")
                        self.assertEqual(ver_json["link_type"], "Dofollow")
                        self.assertEqual(ver_json["extracted_anchor_text"], "Satvi Enterprises saree collection")

                        blk_ver = client.post(
                            f"/api/v1/stage3/campaigns/{cid}/verify",
                            headers=headers,
                            json={
                                "published_url": "https://blocked-forum.example/thread",
                                "target_url": "https://satvienterprises.example/sarees",
                            },
                        )
                        self.assertEqual(blk_ver.status_code, 200)
                        self.assertEqual(blk_ver.json()["verification_status"], "Blocked")

                        # 14. Monitoring recheck detects anchor & rel change and preserves immutable history
                        recheck = client.post(
                            f"/api/v1/stage3/backlinks/{ver_json['backlink_id']}/recheck",
                            headers=headers,
                        )
                        self.assertEqual(recheck.status_code, 200, recheck.text)
                        rec_json = recheck.json()
                        self.assertTrue(rec_json["has_changed"])
                        self.assertEqual(rec_json["link_type"], "Sponsored")
                        self.assertIn("Anchor changed", rec_json["change_summary"])

                        ws_final = client.get(
                            f"/api/v1/stage3/campaigns/{cid}/workspace",
                            headers=headers,
                        ).json()
                        self.assertGreaterEqual(len(ws_final["monitoring_history"]), 3)
                        self.assertGreaterEqual(len(ws_final["verification_logs"]), 3)

                        # 15. Campaign reports & demo Satvi seeding endpoint
                        rep_csv = client.get(f"/api/v1/stage3/campaigns/{cid}/export?kind=report_csv", headers=headers)
                        self.assertEqual(rep_csv.status_code, 200)
                        self.assertIn("Satvi Enterprises", rep_csv.text)

                        rep_html = client.get(f"/api/v1/stage3/campaigns/{cid}/export?kind=report_html", headers=headers)
                        self.assertEqual(rep_html.status_code, 200)
                        self.assertIn("DEMO / AI-ESTIMATED", rep_html.text)

                        demo_satvi = client.post("/api/v1/stage3/campaigns/demo-satvi", headers=headers)
                        self.assertEqual(demo_satvi.status_code, 200, demo_satvi.text)
                        self.assertTrue(demo_satvi.json()["campaign"]["is_demo"])
                finally:
                    app.dependency_overrides.clear()

    def test_dashboard_head_and_no_cache_headers(self) -> None:
        from fastapi.testclient import TestClient
        from app.main import app

        with TestClient(app) as client:
            head_resp = client.head("/")
            self.assertEqual(head_resp.status_code, 200)
            get_resp = client.get("/")
            self.assertEqual(get_resp.status_code, 200)
            self.assertIn("no-store", get_resp.headers.get("cache-control", ""))


if __name__ == "__main__":
    unittest.main()
