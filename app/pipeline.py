"""End-to-end automated Keyword Research pipeline orchestrator."""

from __future__ import annotations

import asyncio
import logging
from typing import Awaitable, Callable, Optional

import httpx

from app.config import Settings
from app.google_ads_client import generate_keyword_ideas
from app.llm_clustering import KeywordExpander, LLMClient
from app.localization import (
    derive_fallback_seeds,
    derive_seed_keywords,
    map_language_code,
    resolve_geo_target_constants,
)
from app.models import (
    BusinessInfoInput,
    KeywordSearchOutput,
    LocalizationSummary,
    PipelineMetadata,
    RawKeywordIdea,
    SerpInsightsSummary,
)
from app.providers.base import KeywordMetricsProvider, deduplicate_and_select_top
from app.providers.noop import NoMetricsProvider
from app.providers.serp import (
    NoSerpProvider,
    SerpInsightsProvider,
    fetch_google_autocomplete,
    merge_serp_insights,
)
from app.storage.db import DatabaseStore
from app.validator import validate_and_ground_strategy

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[str, int, str], Awaitable[None]]


async def _notify(
    callback: Optional[ProgressCallback], stage: str, progress: int, message: str
) -> None:
    if callback is not None:
        await callback(stage, progress, message)


async def fetch_serp_with_cache(
    queries: list[str],
    country_code: str,
    language_code: str,
    serp_provider: Optional[SerpInsightsProvider] = None,
    http_client: Optional[httpx.AsyncClient] = None,
    db_store: Optional[DatabaseStore] = None,
) -> SerpInsightsSummary:
    """Fetch live Google PAA & PASF insights with optional SQLite caching."""
    provider: SerpInsightsProvider = serp_provider or NoSerpProvider()
    provider_name = getattr(provider, "provider_name", "none")
    cleaned = list(dict.fromkeys(" ".join(q.split()) for q in queries if q.strip()))
    if not cleaned:
        return SerpInsightsSummary(provider=provider_name, verified=(provider_name != "none"))

    if provider_name == "none":
        return await provider.fetch_serp_insights(cleaned, country_code, language_code)

    cached_summaries: dict[str, SerpInsightsSummary] = {}
    if db_store is not None:
        cached_summaries = await db_store.get_cached_serp(
            provider=provider_name,
            country_code=country_code,
            language_code=language_code,
            queries=cleaned,
        )

    uncached = [q for q in cleaned if q.lower() not in cached_summaries]
    parts: list[SerpInsightsSummary] = list(cached_summaries.values())

    async def _empty_ac() -> list[str]:
        return []

    ac_task = (
        fetch_google_autocomplete(
            http_client=http_client,
            queries=cleaned,
            country_code=country_code,
            language_code=language_code,
        )
        if http_client is not None
        else _empty_ac()
    )

    if uncached:
        fresh, autocomplete = await asyncio.gather(
            provider.fetch_serp_insights(
                queries=uncached,
                country_code=country_code,
                language_code=language_code,
            ),
            ac_task,
        )
        parts.append(fresh)
        if db_store is not None and fresh.verified:
            await db_store.put_cached_serp(
                provider=provider_name,
                country_code=country_code,
                language_code=language_code,
                summary=fresh,
            )
    else:
        autocomplete = await ac_task

    merged = merge_serp_insights(parts, provider_name=provider_name, verified=True)

    # If target region (e.g. IN) returned 0 PAA & 0 PASF, supplement with a single US fallback query
    if (
        not merged.people_also_ask
        and not merged.people_also_search_for
        and country_code.strip().upper() != "US"
    ):
        fallback_q = cleaned[-1]
        us_cached: dict[str, SerpInsightsSummary] = {}
        if db_store is not None:
            us_cached = await db_store.get_cached_serp(
                provider=provider_name,
                country_code="US",
                language_code="en-US",
                queries=[fallback_q],
            )
        if fallback_q.lower() in us_cached:
            us_res = us_cached[fallback_q.lower()]
        else:
            us_res = await provider.fetch_serp_insights(
                queries=[fallback_q],
                country_code="US",
                language_code="en-US",
            )
            if db_store is not None and us_res.verified:
                await db_store.put_cached_serp(
                    provider=provider_name,
                    country_code="US",
                    language_code="en-US",
                    summary=us_res,
                )
        if us_res.people_also_ask or us_res.people_also_search_for:
            merged = merge_serp_insights([merged, us_res], provider_name=provider_name, verified=True)
            merged.warnings.append(
                f"Region {country_code.upper()} returned 0 PAA/relatedSearches; supplemented with live US Google SERP results for '{fallback_q}'."
            )

    if autocomplete:
        merged.autocomplete_suggestions = list(
            dict.fromkeys([*merged.autocomplete_suggestions, *autocomplete])
        )
    return merged


async def run_keyword_research(
    business_info: BusinessInfoInput,
    llm_client: LLMClient,
    expander: Optional[KeywordExpander] = None,
    metrics_provider: Optional[KeywordMetricsProvider] = None,
    serp_provider: Optional[SerpInsightsProvider] = None,
    google_ads_access_token: Optional[str] = None,
    http_client: Optional[httpx.AsyncClient] = None,
    db_store: Optional[DatabaseStore] = None,
    top_n: int = 200,
    settings: Optional[Settings] = None,
    progress_callback: Optional[ProgressCallback] = None,
) -> KeywordSearchOutput:
    """
    Execute the automated Keyword Research pipeline:
      Step A: Seed preparation + Gemini semantic keyword expansion
      Step B: Provider metrics enrichment (with SQLite cache) & deduplication
      Step C: Gemini intent classification, clustering & strategy
      Step D: Deterministic verbatim validation & provenance grounding
    """
    cfg = settings or Settings()
    effective_top_n = max(1, min(top_n, cfg.max_top_keywords))

    owns_client = http_client is None
    client = http_client or httpx.AsyncClient(timeout=cfg.request_timeout_seconds)

    try:
        url_str = (
            str(business_info.existing_website_url)
            if business_info.existing_website_url is not None
            else None
        )

        # Legacy Google Ads mode (only when caller explicitly passes an OAuth token & no modern provider)
        if google_ads_access_token and metrics_provider is None and business_info.google_ads_customer_id:
            await _notify(progress_callback, "localization", 15, "Resolving legacy Google Ads localization...")
            seed_keywords = derive_seed_keywords(
                services=business_info.services,
                location_city_region=business_info.location_city_region,
                existing_website_url=url_str,
                max_seeds=cfg.max_seed_keywords,
            )
            language_constant_id = map_language_code(business_info.language_code)
            geo_target_ids, geo_req_ids = await resolve_geo_target_constants(
                http_client=client,
                access_token=google_ads_access_token,
                country_code=business_info.location_country_code,
                city_region=business_info.location_city_region,
                agency_mcc_id=business_info.agency_mcc_id,
                settings=cfg,
            )
            await _notify(progress_callback, "metrics", 45, "Fetching Google Ads keyword ideas...")
            raw_ideas, idea_req_ids = await generate_keyword_ideas(
                http_client=client,
                access_token=google_ads_access_token,
                customer_id=business_info.google_ads_customer_id,
                seed_keywords=seed_keywords,
                geo_target_constant_ids=geo_target_ids,
                language_constant_id=language_constant_id,
                existing_website_url=url_str,
                agency_mcc_id=business_info.agency_mcc_id,
                settings=cfg,
            )
            for idea in raw_ideas:
                idea.metrics_provider = "google_ads"
                idea.metrics_verified = True

            deduped_top = deduplicate_and_select_top(raw_ideas, top_n=effective_top_n)
            await _notify(progress_callback, "clustering", 75, "Clustering keywords and building strategy...")
            llm_strategy = await llm_client.cluster_keywords(
                business_info=business_info,
                top_keywords=deduped_top,
            )
            await _notify(progress_callback, "validation", 90, "Validating keywords and grounding metrics...")
            validation = validate_and_ground_strategy(raw_ideas=raw_ideas, llm_response=llm_strategy)
            verified_count = sum(1 for kw in validation.validated_keywords if kw.metrics_verified)

            return KeywordSearchOutput(
                client_id=business_info.client_id,
                business_name=business_info.business_name,
                localization=LocalizationSummary(
                    seed_keywords=seed_keywords,
                    country_code=business_info.location_country_code,
                    city_region=business_info.location_city_region,
                    language_code=business_info.language_code,
                    geo_target_constant_ids=geo_target_ids,
                    language_constant_id=language_constant_id,
                ),
                strategy_summary=llm_strategy.strategy_summary,
                clusters=validation.validated_clusters,
                keywords=validation.validated_keywords,
                metadata=PipelineMetadata(
                    total_raw_ideas=len(raw_ideas),
                    deduplicated_count=len(deduped_top),
                    sent_to_llm_count=len(deduped_top),
                    validated_count=len(validation.validated_keywords),
                    rejected_hallucinations=validation.rejected_hallucinations,
                    google_ads_request_ids=[*geo_req_ids, *idea_req_ids],
                    llm_provider="custom",
                    llm_model=cfg.llm_model,
                    metrics_provider="google_ads",
                    metrics_verified=True,
                    verified_keyword_count=verified_count,
                    unverified_keyword_count=len(validation.validated_keywords) - verified_count,
                ),
            )

        # Modern Automated Pipeline (Zero Google Ads Dependency)
        await _notify(progress_callback, "seeding", 15, "Deriving initial seeds from business profile...")
        seed_keywords = derive_seed_keywords(
            services=business_info.services,
            location_city_region=business_info.location_city_region,
            existing_website_url=url_str,
            max_seeds=cfg.max_seed_keywords,
        )
        if not seed_keywords:
            seed_keywords = derive_fallback_seeds(
                business_name=business_info.business_name,
                industry=business_info.industry,
                business_description=business_info.business_description,
                location_city_region=business_info.location_city_region,
                max_seeds=10,
            )

        ai_expanded_keywords: list[str] = []
        provider_warnings: list[str] = []

        if expander is not None:
            await _notify(
                progress_callback,
                "expansion",
                32,
                "Using Gemini to expand high-intent keywords from your business description...",
            )
            expanded = await expander.expand_keywords(
                business_info=business_info,
                seed_keywords=seed_keywords,
                max_keywords=min(cfg.max_ai_expanded_keywords, effective_top_n),
            )
            ai_expanded_keywords = [
                " ".join(item.keyword_text.split())
                for item in expanded.keywords
                if item.keyword_text.strip()
            ]
            # Merge extracted services into seeds if user didn't provide services
            if not business_info.services and expanded.extracted_services:
                seed_keywords = list(dict.fromkeys([*seed_keywords, *expanded.extracted_services]))[: cfg.max_seed_keywords]

        candidate_keywords = list(dict.fromkeys([*seed_keywords, *ai_expanded_keywords]))

        # Step B: Verified Metrics Enrichment (with SQLite cache)
        active_provider: KeywordMetricsProvider = metrics_provider or NoMetricsProvider()
        provider_name = getattr(active_provider, "provider_name", "none")

        await _notify(
            progress_callback,
            "metrics",
            55,
            f"Fetching keyword metrics ({provider_name})...",
        )

        cached_map: dict[str, RawKeywordIdea] = {}
        if db_store is not None and provider_name != "none":
            cached_map = await db_store.get_cached_metrics(
                provider=provider_name,
                country_code=business_info.location_country_code,
                language_code=business_info.language_code,
                keywords=candidate_keywords,
            )

        uncached_keywords = [
            kw for kw in candidate_keywords if kw.lower() not in cached_map
        ]

        fresh_ideas: list[RawKeywordIdea] = []
        metrics_verified = False

        if uncached_keywords or (provider_name != "none"):
            target_batch = uncached_keywords if uncached_keywords else seed_keywords[:5]
            provider_result = await active_provider.fetch_keyword_metrics(
                keywords=target_batch,
                country_code=business_info.location_country_code,
                language_code=business_info.language_code,
                include_related=(provider_name != "none"),
            )
            fresh_ideas = provider_result.ideas
            metrics_verified = provider_result.verified or bool(cached_map)
            provider_warnings.extend(provider_result.warnings)

            if db_store is not None and provider_result.verified:
                await db_store.put_cached_metrics(
                    provider=provider_result.provider_name,
                    country_code=business_info.location_country_code,
                    language_code=business_info.language_code,
                    ideas=fresh_ideas,
                )
        elif cached_map:
            metrics_verified = True

        raw_ideas = [*cached_map.values(), *fresh_ideas]
        deduped_top = deduplicate_and_select_top(raw_ideas, top_n=effective_top_n)

        # Step C: Gemini Intent Classification, Clustering & Strategy
        await _notify(
            progress_callback,
            "clustering",
            78,
            f"Clustering {len(deduped_top)} keywords & classifying search intent with Gemini...",
        )
        llm_strategy = await llm_client.cluster_keywords(
            business_info=business_info,
            top_keywords=deduped_top,
        )

        # Step D: Deterministic Verbatim Grounding
        await _notify(progress_callback, "validation", 92, "Validating output & grounding metrics...")
        validation = validate_and_ground_strategy(
            raw_ideas=raw_ideas,
            llm_response=llm_strategy,
        )

        verified_count = sum(1 for kw in validation.validated_keywords if kw.metrics_verified)
        unverified_count = len(validation.validated_keywords) - verified_count

        # Step E: Google SERP Insights ("People also ask" & "People also search for")
        await _notify(
            progress_callback,
            "serp",
            95,
            "Pulling live Google People Also Ask & Related Searches...",
        )
        brand_lower = business_info.business_name.strip().lower()
        non_brand_seeds = [s for s in seed_keywords if brand_lower not in s.lower()]
        question_or_topic_kw = [
            kw.keyword_text
            for kw in validation.validated_keywords
            if brand_lower not in kw.keyword_text.lower()
            and any(
                w in kw.keyword_text.lower()
                for w in ("cost", "price", "how", "what", "best", "ideas", "types", "vs", "guide")
            )
        ]
        broad_non_brand = [
            kw.keyword_text
            for kw in validation.validated_keywords
            if brand_lower not in kw.keyword_text.lower()
        ]
        core_topic = (
            business_info.services[0]
            if business_info.services
            else (
                business_info.industry
                if business_info.industry.strip().lower() not in {"general business", "general", "other"}
                else (non_brand_seeds[0] if non_brand_seeds else business_info.business_name)
            )
        )
        cost_probe = f"how much does {core_topic} cost"
        serp_candidates = list(
            dict.fromkeys(
                [
                    *non_brand_seeds[:1],
                    *question_or_topic_kw[:1],
                    cost_probe,
                    *broad_non_brand[:2],
                    *seed_keywords[:2],
                ]
            )
        )
        serp_queries = serp_candidates[: cfg.serp_max_seed_queries] or [business_info.business_name]
        try:
            serp_insights = await fetch_serp_with_cache(
                queries=serp_queries,
                country_code=business_info.location_country_code,
                language_code=business_info.language_code,
                serp_provider=serp_provider,
                http_client=client,
                db_store=db_store,
            )
        except Exception as exc:
            logger.warning("SERP insights fetch failed: %s", exc)
            serp_insights = SerpInsightsSummary(
                provider=getattr(serp_provider, "provider_name", "none"),
                verified=False,
                warnings=[f"Google SERP lookup failed: {exc}"],
            )

        output = KeywordSearchOutput(
            client_id=business_info.client_id,
            business_name=business_info.business_name,
            localization=LocalizationSummary(
                seed_keywords=seed_keywords,
                ai_expanded_keywords=ai_expanded_keywords,
                country_code=business_info.location_country_code,
                city_region=business_info.location_city_region,
                language_code=business_info.language_code,
            ),
            strategy_summary=llm_strategy.strategy_summary,
            clusters=validation.validated_clusters,
            keywords=validation.validated_keywords,
            metadata=PipelineMetadata(
                total_raw_ideas=len(raw_ideas),
                deduplicated_count=len(deduped_top),
                sent_to_llm_count=len(deduped_top),
                validated_count=len(validation.validated_keywords),
                rejected_hallucinations=validation.rejected_hallucinations,
                llm_provider="gemini",
                llm_model=cfg.gemini_model,
                metrics_provider=provider_name,
                metrics_verified=metrics_verified,
                verified_keyword_count=verified_count,
                unverified_keyword_count=unverified_count,
                cached_hits=len(cached_map),
                provider_warnings=provider_warnings,
            ),
            serp_insights=serp_insights,
        )

        if db_store is not None:
            await db_store.save_run(output=output, business_info=business_info)

        await _notify(progress_callback, "completed", 100, "Keyword research complete.")
        return output
    finally:
        if owns_client:
            await client.aclose()
