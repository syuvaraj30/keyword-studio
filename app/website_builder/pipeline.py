"""Stage 2 Website Creation (CUSTOM_BUILDER) end-to-end orchestrator."""

from __future__ import annotations

from collections import defaultdict
import inspect
from typing import Optional
from uuid import uuid4

import httpx

from app.config import Settings
from app.models import (
    RecommendedChannel,
    WebsiteBuildInput,
    WebsiteBuildOutput,
    WebsiteKeywordInput,
    WebsitePageType,
)
from app.storage.db import DatabaseStore
from app.website_builder.generator import WebsitePageGenerator
from app.website_builder.media import resolve_website_media_assets
from app.website_builder.renderer import render_full_page_html
from app.website_builder.taste_skill import select_design_tokens
from app.website_builder.validator import validate_and_normalize_pages


def _group_keywords_by_service(
    services: list[str],
    keywords: list[WebsiteKeywordInput],
) -> dict[str, list[dict[str, str]]]:
    """
    Filter selected keywords (`recommended_channel IN ('SEO_SERVICE_PAGE', 'BOTH')`
    and `is_selected == True`) and map them to Stage 0 services/clusters.
    """
    eligible = [
        kw
        for kw in keywords
        if kw.is_selected
        and kw.recommended_channel
        in (RecommendedChannel.SEO_SERVICE_PAGE, RecommendedChannel.BOTH)
    ]
    if not eligible:
        eligible = [kw for kw in keywords if kw.is_selected]

    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    service_list = [s.strip() for s in services if s.strip()]

    for kw in eligible:
        entry = {
            "keyword_id": str(kw.keyword_id) if kw.keyword_id else "",
            "keyword_text": kw.keyword_text,
            "keyword_cluster": kw.keyword_cluster,
            "search_intent": kw.search_intent.value,
            "recommended_channel": kw.recommended_channel.value,
        }
        matched_service: Optional[str] = None
        cluster_l = kw.keyword_cluster.lower()
        kw_l = kw.keyword_text.lower()
        for svc in service_list:
            svc_l = svc.lower()
            if svc_l in cluster_l or cluster_l in svc_l or svc_l in kw_l:
                matched_service = svc
                break
        target_bucket = matched_service or kw.keyword_cluster
        grouped[target_bucket].append(entry)

    return dict(grouped)


async def build_website(
    payload: WebsiteBuildInput,
    generator: WebsitePageGenerator,
    db_store: Optional[DatabaseStore] = None,
    settings: Optional[Settings] = None,
    http_client: Optional[httpx.AsyncClient] = None,
) -> WebsiteBuildOutput:
    """Execute Stage 2 Steps A -> B -> C -> D and persist to `websites` table."""
    cfg = settings or Settings()

    business_name = payload.business_name
    business_description = payload.business_description
    services = list(payload.services)
    location_city_region = payload.location_city_region
    target_audience_raw = payload.target_audience
    language_code = payload.language_code
    client_id = payload.client_id
    keywords = list(payload.keywords)
    blog_topics = list(payload.blog_topics)

    # Hydrate missing Stage 0 & Stage 1 inputs from a saved Stage 1 run if run_id is provided
    run_id_for_output = payload.run_id
    if payload.run_id is not None:
        run = await db_store.get_run(str(payload.run_id)) if db_store is not None else None
        if run is None:
            # If inline business details were supplied alongside a stale run_id (e.g. after server restart),
            # proceed cleanly with the supplied inline fields instead of failing with 404.
            if business_name and business_description:
                run_id_for_output = None
            elif db_store is None:
                raise ValueError("Database store is required when resolving run_id.")
            else:
                raise LookupError(f"Stage 1 research run {payload.run_id} not found.")
        else:
            stored_biz = await db_store.get_run_business_info(str(payload.run_id))

            business_name = business_name or run.business_name
            client_id = client_id or run.client_id
            location_city_region = location_city_region or run.localization.city_region
            language_code = payload.language_code or run.localization.language_code

            if not blog_topics:
                paa_qs = [p.question for p in run.serp_insights.people_also_ask[:4]]
                info_kws = [
                    k.keyword_text
                    for k in run.keywords
                    if k.recommended_channel.value == "SEO_BLOG" or k.search_intent.value == "informational"
                ][:5]
                blog_topics = list(dict.fromkeys([*paa_qs, *info_kws]))[:6]

            if stored_biz is not None:
                business_description = business_description or stored_biz.business_description
                if not services:
                    services = list(stored_biz.services)
                if target_audience_raw is None:
                    target_audience_raw = stored_biz.target_audience

            if not business_description:
                business_description = run.strategy_summary.rationale or (
                    f"{business_name} provides specialized services in {location_city_region}."
                )

            if not keywords:
                keywords = [
                    WebsiteKeywordInput(
                        keyword_id=kw.keyword_id,
                        keyword_text=kw.keyword_text,
                        keyword_cluster=kw.cluster_name,
                        search_intent=kw.search_intent,
                        recommended_channel=kw.recommended_channel,
                        is_selected=kw.is_selected,
                    )
                    for kw in run.keywords
                ]

            if not services:
                import re

                ignored = re.compile(
                    r"brand|reputation|guide|cost|pricing|informational|faq|question",
                    re.IGNORECASE,
                )
                derived_clusters = [
                    c.cluster_name
                    for c in run.clusters
                    if c.recommended_channel
                    in (RecommendedChannel.SEO_SERVICE_PAGE, RecommendedChannel.BOTH)
                    and not ignored.search(c.cluster_name)
                ]
                fallback_clusters = [
                    c.cluster_name for c in run.clusters if not ignored.search(c.cluster_name)
                ]
                services = (derived_clusters or fallback_clusters or [c.cluster_name for c in run.clusters])[:5]

    if not business_name or not business_description:
        raise ValueError(
            "business_name and business_description are required (or provide a valid Stage 1 run_id)."
        )

    location_city_region = location_city_region or "Local Service Area"
    services = [s.strip() for s in services if s and s.strip()] or ["Core Services"]

    if isinstance(target_audience_raw, str):
        target_audience_str = target_audience_raw
    elif target_audience_raw is not None:
        import json

        target_audience_str = json.dumps(target_audience_raw, ensure_ascii=False)
    else:
        target_audience_str = f"Local customers in {location_city_region}"

    grouped_keywords = _group_keywords_by_service(services=services, keywords=keywords)
    selected_count = sum(len(v) for v in grouped_keywords.values())

    website_id = uuid4()
    base_prefix = f"/sites/{website_id}"
    design_theme = select_design_tokens(
        business_name=business_name,
        business_description=business_description,
        services=services,
    )

    media_assets = await resolve_website_media_assets(
        business_name=business_name,
        business_description=business_description,
        services=services,
        location_city_region=location_city_region,
        theme=design_theme,
        settings=cfg,
        http_client=http_client,
    )

    # Step A: Core Page Generation via Gemini (with trade-tailored taste-skill tokens & business model)
    gen_kwargs: dict[str, object] = {
        "business_name": business_name,
        "business_description": business_description,
        "services": services,
        "location_city_region": location_city_region,
        "target_keywords_by_service": grouped_keywords,
        "target_audience": target_audience_str,
        "client_phone": payload.client_phone,
        "language_code": language_code,
    }
    optional_args = {
        "design_theme": design_theme,
        "business_model": payload.business_model,
        "ecommerce_config": payload.ecommerce_config,
        "blog_topics": blog_topics,
    }
    try:
        sig = inspect.signature(generator.generate_core_pages)
        has_varkw = any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
        )
        for k, v in optional_args.items():
            if k in sig.parameters or has_varkw:
                gen_kwargs[k] = v
    except (TypeError, ValueError):
        pass

    generated = await generator.generate_core_pages(**gen_kwargs)

    # Step B: Deterministic Sanitization & Metadata Validation
    validated_pages, warnings = validate_and_normalize_pages(
        generated=generated,
        services=services,
        business_name=business_name,
        business_description=business_description,
        location_city_region=location_city_region,
        client_phone=payload.client_phone,
        target_keywords_by_service=grouped_keywords,
        base_prefix=base_prefix,
        business_model=payload.business_model,
        ecommerce_config=payload.ecommerce_config,
        blog_topics=blog_topics,
    )

    # Step C: Render responsive full HTML5 documents with sample images, widgets, and taste-skill tokens
    for page in validated_pages:
        page.full_html = render_full_page_html(
            page=page,
            all_pages=validated_pages,
            business_name=business_name,
            location_city_region=location_city_region,
            client_phone=payload.client_phone,
            language_code=language_code,
            relative_links=False,
            design_theme=design_theme,
            business_model=payload.business_model,
            ecommerce_config=payload.ecommerce_config,
            widgets=payload.widgets,
            media_assets=media_assets,
        )

    home_url = next(
        (p.url_path for p in validated_pages if p.page_type == WebsitePageType.HOME),
        f"{base_prefix}/",
    )
    contact_url = next(
        (p.url_path for p in validated_pages if p.page_type == WebsitePageType.CONTACT),
        f"{base_prefix}/contact",
    )
    privacy_url = next(
        (p.url_path for p in validated_pages if p.page_type == WebsitePageType.PRIVACY_POLICY),
        f"{base_prefix}/privacy-policy",
    )

    website = WebsiteBuildOutput(
        website_id=website_id,
        run_id=run_id_for_output,
        client_id=client_id,
        agency_id=payload.agency_id,
        business_name=business_name,
        location_city_region=location_city_region,
        client_phone=payload.client_phone,
        language_code=language_code,
        website_mode=payload.website_mode,
        cms_type=payload.cms_type,
        business_model=payload.business_model,
        widgets=payload.widgets,
        ecommerce_config=payload.ecommerce_config,
        media_assets=media_assets,
        status="PUBLISHED",
        base_url=f"{base_prefix}/",
        home_url=home_url,
        contact_url=contact_url,
        privacy_policy_url=privacy_url,
        llm_model=getattr(
            generator,
            "last_used_model",
            getattr(generator, "primary_model", cfg.gemini_model),
        ),
        selected_keywords_count=selected_count,
        design_theme=design_theme,
        pages=validated_pages,
        validation_warnings=warnings,
    )

    # Step D: Persist to SQLite `websites` table
    if db_store is not None:
        await db_store.save_website(website)

    return website
