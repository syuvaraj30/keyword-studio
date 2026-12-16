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
from app.main import app, get_expander, get_llm_client, get_settings
from app.models import (
    BusinessInfoInput,
    CompetitionLevel,
    DataOrigin,
    ExpandedKeywordCandidate,
    ExpandedKeywordsResponse,
    KeywordSelectionUpdate,
    LLMCluster,
    LLMClusterKeyword,
    LLMStrategyResponse,
    RawKeywordIdea,
    RecommendedChannel,
    SearchIntent,
    StrategySummary,
)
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


if __name__ == "__main__":
    unittest.main()
