"""FastAPI router for Stage 3: AI Backlink Intelligence & Acquisition Engine."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import logging
from typing import Literal, Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
import httpx
from pydantic import BaseModel

from app.config import Settings
from app.seo_outreach.ai_workflows import (
    GeminiStage3Engine,
    Stage3AIEngineProtocol,
    analyze_business_profile_ai,
    analyze_competitors_ai,
    assess_prospect_quality,
    discover_backlink_prospects,
    evaluate_anchor_repetitions,
    generate_anchor_strategy_ai,
    generate_content_package_ai,
    generate_outreach_email_ai,
)
from app.seo_outreach.demo import seed_satvi_enterprises_demo
from app.seo_outreach.models import (
    AnchorGenerateRequest,
    AnchorStrategyItem,
    AnchorUpdateRequest,
    AuthorizedPublishRequest,
    BacklinkCampaignProfile,
    BacklinkProspect,
    BacklinkRecord,
    BusinessAnalyzeRequest,
    BusinessProfileUpdateRequest,
    CampaignWorkspaceState,
    CompetitorAnalyzeRequest,
    CompetitorIntelRecord,
    ContentAssetRecord,
    ContentAssetUpdateRequest,
    ContentGenerateRequest,
    ContentSectionRegenerateRequest,
    DiscoverProspectsRequest,
    OutreachLifecycleStatus,
    OutreachPublishRecord,
    OutreachPublishUpdateRequest,
    ProspectBulkUpdateRequest,
    Stage3JobStatus,
    VerifyBacklinkInput,
)
from app.seo_outreach.publisher import (
    execute_authorized_publish,
    export_campaign_report_csv,
    export_campaign_report_html,
    export_content_assets_csv,
    export_prospects_csv,
)
from app.seo_outreach.service import validate_public_http_url
from app.seo_outreach.store import Stage3Store
from app.seo_outreach.verification import run_backlink_verification
from app.storage.db import DatabaseStore

logger = logging.getLogger(__name__)

stage3_router = APIRouter(prefix="/api/v1/stage3", tags=["Stage 3 Backlink Engine"])


def get_stage3_settings() -> Settings:
    return Settings()


def get_stage3_db(request: Request) -> DatabaseStore:
    db_store = getattr(request.app.state, "db_store", None)
    if db_store is None:
        settings = get_stage3_settings()
        db_store = DatabaseStore(settings.database_url, cache_ttl_hours=settings.cache_ttl_hours)
        request.app.state.db_store = db_store
    return db_store


def get_stage3_store(db_store: DatabaseStore = Depends(get_stage3_db)) -> Stage3Store:
    return Stage3Store(db_store.db_path)


def get_stage3_http(request: Request) -> httpx.AsyncClient:
    return request.app.state.http_client


def get_stage3_engine(
    settings: Settings = Depends(get_stage3_settings),
) -> Optional[Stage3AIEngineProtocol]:
    if not settings.gemini_api_key:
        return None
    return GeminiStage3Engine(api_key=settings.gemini_api_key, settings=settings)


async def _load_campaign_checked(
    store: Stage3Store,
    campaign_id: UUID,
    agency_id: Optional[str] = None,
    client_id: Optional[str] = None,
) -> BacklinkCampaignProfile:
    camp = await store.get_campaign(str(campaign_id), agency_id=agency_id, client_id=client_id)
    if camp is None:
        raise HTTPException(status_code=404, detail="Backlink campaign not found for this client/agency.")
    return camp


async def _assemble_workspace(
    store: Stage3Store, campaign: BacklinkCampaignProfile
) -> CampaignWorkspaceState:
    cid = str(campaign.campaign_id)
    summary = await store.build_dashboard_summary(campaign)
    return CampaignWorkspaceState(
        campaign=campaign,
        summary=summary,
        prospects=await store.list_prospects(cid),
        competitors=await store.list_competitors(cid),
        anchors=await store.list_anchors(cid),
        content_assets=await store.list_content_assets(cid),
        outreach_records=await store.list_outreach_records(cid),
        backlinks=await store.list_backlinks(cid),
        verification_logs=await store.list_verification_logs(cid),
        monitoring_history=await store.list_monitoring_history(cid),
    )


# ---------------------------------------------------------------------------
# Campaigns, Workspace & Demo Seeding
# ---------------------------------------------------------------------------


@stage3_router.get("/campaigns", response_model=list[BacklinkCampaignProfile])
async def list_campaigns(
    run_id: Optional[UUID] = Query(default=None),
    agency_id: Optional[str] = Query(default=None),
    client_id: Optional[str] = Query(default=None),
    store: Stage3Store = Depends(get_stage3_store),
) -> list[BacklinkCampaignProfile]:
    return await store.list_campaigns(
        run_id=str(run_id) if run_id else None,
        agency_id=agency_id,
        client_id=client_id,
    )


@stage3_router.post("/campaigns/demo-satvi", response_model=CampaignWorkspaceState)
async def create_satvi_demo_workspace(
    run_id: Optional[UUID] = Query(default=None),
    website_id: Optional[UUID] = Query(default=None),
    agency_id: str = Query(default="default-agency"),
    client_id: str = Query(default="demo-satvi-client"),
    store: Stage3Store = Depends(get_stage3_store),
) -> CampaignWorkspaceState:
    camp = await seed_satvi_enterprises_demo(
        store=store,
        run_id=run_id,
        website_id=website_id,
        agency_id=agency_id,
        client_id=client_id,
    )
    return await _assemble_workspace(store, camp)


@stage3_router.get("/campaigns/{campaign_id}/workspace", response_model=CampaignWorkspaceState)
async def get_campaign_workspace(
    campaign_id: UUID,
    agency_id: Optional[str] = Query(default=None),
    client_id: Optional[str] = Query(default=None),
    store: Stage3Store = Depends(get_stage3_store),
) -> CampaignWorkspaceState:
    camp = await _load_campaign_checked(store, campaign_id, agency_id=agency_id, client_id=client_id)
    return await _assemble_workspace(store, camp)


# ---------------------------------------------------------------------------
# Module 1: Business Analysis (auto-hydrated from Stage 0/1/2 + editable)
# ---------------------------------------------------------------------------


@stage3_router.post("/business-analysis", response_model=CampaignWorkspaceState)
async def analyze_business_profile(
    payload: BusinessAnalyzeRequest,
    db_store: DatabaseStore = Depends(get_stage3_db),
    store: Stage3Store = Depends(get_stage3_store),
    engine: Optional[Stage3AIEngineProtocol] = Depends(get_stage3_engine),
) -> CampaignWorkspaceState:
    existing: Optional[BacklinkCampaignProfile] = None
    if payload.campaign_id:
        existing = await store.get_campaign(str(payload.campaign_id))

    biz_name = payload.business_name or (existing.business_name if existing else None)
    biz_desc = payload.business_description or (existing.business_description if existing else "")
    biz_cat = payload.business_category or (existing.business_category if existing else "")
    country = payload.target_country or (existing.target_country if existing else "IN")
    products = list(payload.products_services) or (existing.products_services if existing else [])
    keywords = list(payload.target_keywords) or (existing.target_keywords if existing else [])
    landing_pages = list(payload.target_landing_pages) or (existing.target_landing_pages if existing else [])
    competitors = list(payload.competitors) or (existing.competitors if existing else [])
    site_url = payload.website_url or (existing.website_url if existing else None)
    client_id = payload.client_id
    run_id = payload.run_id or (existing.run_id if existing else None)
    website_id = payload.website_id or (existing.website_id if existing else None)

    if run_id:
        run = await db_store.get_run(str(run_id))
        if run is not None:
            stored_biz = await db_store.get_run_business_info(str(run_id))
            biz_name = biz_name or run.business_name
            country = payload.target_country or run.localization.country_code or country
            if run.client_id:
                client_id = str(run.client_id)
            if not keywords:
                keywords = [k.keyword_text for k in run.keywords if k.is_selected][:15] or [
                    k.keyword_text for k in run.keywords[:15]
                ]
            if stored_biz is not None:
                biz_cat = biz_cat or stored_biz.industry
                biz_desc = biz_desc or stored_biz.business_description
                if not products:
                    products = list(stored_biz.services)
                if not site_url and stored_biz.existing_website_url:
                    site_url = str(stored_biz.existing_website_url)
            if not biz_desc:
                biz_desc = run.strategy_summary.rationale or ""

            if not landing_pages or not site_url:
                websites = await db_store.list_websites(run_id=str(run_id), limit=1)
                if websites:
                    w = await db_store.get_website(str(websites[0].website_id))
                    if w is not None:
                        website_id = website_id or w.website_id
                        if not landing_pages:
                            landing_pages = [
                                p.url_path
                                for p in w.pages
                                if p.page_type.value in ("HOME", "SERVICE", "SERVICES_HUB", "SHOP", "PRODUCT_CATEGORY")
                            ][:8]

    if not biz_name:
        raise HTTPException(status_code=400, detail="business_name (or valid run_id) is required.")

    if not site_url:
        slug = "".join(c for c in biz_name.lower() if c.isalnum()) or "business"
        site_url = f"https://{slug}.example"
    else:
        try:
            site_url = validate_public_http_url(site_url)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    profile = BacklinkCampaignProfile(
        campaign_id=existing.campaign_id if existing else uuid4(),
        agency_id=payload.agency_id,
        client_id=client_id,
        run_id=run_id,
        website_id=website_id,
        is_demo=existing.is_demo if existing else False,
        business_name=biz_name,
        website_url=site_url,
        business_category=biz_cat,
        business_description=biz_desc,
        products_services=products,
        target_country=country,
        target_keywords=keywords,
        target_landing_pages=landing_pages or [site_url],
        competitors=competitors,
    )
    profile = await analyze_business_profile_ai(profile=profile, engine=engine)
    await store.save_campaign(profile)
    return await _assemble_workspace(store, profile)


@stage3_router.patch("/campaigns/{campaign_id}/profile", response_model=BacklinkCampaignProfile)
async def update_business_profile(
    campaign_id: UUID,
    patch: BusinessProfileUpdateRequest,
    store: Stage3Store = Depends(get_stage3_store),
) -> BacklinkCampaignProfile:
    camp = await _load_campaign_checked(store, campaign_id)
    for field, val in patch.model_dump(exclude_none=True).items():
        if field == "website_url":
            try:
                val = validate_public_http_url(val)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        setattr(camp, field, val)
    camp.updated_at = datetime.now(timezone.utc)
    await store.save_campaign(camp)
    return camp


# ---------------------------------------------------------------------------
# Module 2 & 3: Opportunity Discovery + Website Quality Assessment
# ---------------------------------------------------------------------------


@stage3_router.get("/campaigns/{campaign_id}/prospects")
async def list_prospects_paginated(
    campaign_id: UUID,
    category: str = Query(default="ALL"),
    status: str = Query(default="ALL"),
    search: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    store: Stage3Store = Depends(get_stage3_store),
):
    await _load_campaign_checked(store, campaign_id)
    all_items = await store.list_prospects(
        str(campaign_id), category=category, status=status, search=search
    )
    total = len(all_items)
    start = (page - 1) * page_size
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [p.model_dump(mode="json") for p in all_items[start : start + page_size]],
    }


@stage3_router.post("/campaigns/{campaign_id}/discover", response_model=list[BacklinkProspect])
async def discover_opportunities(
    campaign_id: UUID,
    payload: DiscoverProspectsRequest,
    settings: Settings = Depends(get_stage3_settings),
    store: Stage3Store = Depends(get_stage3_store),
    http_client: httpx.AsyncClient = Depends(get_stage3_http),
    engine: Optional[Stage3AIEngineProtocol] = Depends(get_stage3_engine),
) -> list[BacklinkProspect]:
    camp = await _load_campaign_checked(store, campaign_id)
    existing = await store.list_prospects(str(campaign_id))
    existing_urls = {p.website_url.lower() for p in existing}

    fresh = await discover_backlink_prospects(
        campaign=camp,
        categories=payload.categories,
        custom_seed_urls=payload.custom_seed_urls,
        max_prospects=payload.max_prospects,
        use_live_search=payload.use_live_search,
        settings=settings,
        http_client=http_client,
        engine=engine,
    )
    deduped = [
        p
        for p in fresh
        if p.website_url.lower() not in existing_urls or "google.com/search" in p.website_url.lower()
    ]
    await store.save_prospects(deduped)
    return deduped


@stage3_router.post("/campaigns/{campaign_id}/prospects/bulk-update", response_model=list[BacklinkProspect])
async def bulk_update_prospects(
    campaign_id: UUID,
    payload: ProspectBulkUpdateRequest,
    store: Stage3Store = Depends(get_stage3_store),
) -> list[BacklinkProspect]:
    await _load_campaign_checked(store, campaign_id)
    updated: list[BacklinkProspect] = []
    now = datetime.now(timezone.utc)
    for pid in payload.prospect_ids:
        p = await store.get_prospect(str(pid))
        if p is None or p.campaign_id != campaign_id:
            continue
        if payload.selected is not None:
            p.selected = payload.selected
        if payload.saved is not None:
            p.saved = payload.saved
        if payload.status is not None:
            p.status = payload.status
        p.updated_at = now
        updated.append(p)
    await store.save_prospects(updated)
    return updated


class AssessRequest(BaseModel):
    prospect_ids: list[UUID]


@stage3_router.post("/campaigns/{campaign_id}/assess-quality", response_model=list[BacklinkProspect])
async def assess_prospects_endpoint(
    campaign_id: UUID,
    payload: AssessRequest,
    store: Stage3Store = Depends(get_stage3_store),
    http_client: httpx.AsyncClient = Depends(get_stage3_http),
    engine: Optional[Stage3AIEngineProtocol] = Depends(get_stage3_engine),
) -> list[BacklinkProspect]:
    camp = await _load_campaign_checked(store, campaign_id)
    targets = [
        p
        for p in (await asyncio.gather(*(store.get_prospect(str(pid)) for pid in payload.prospect_ids)))
        if p is not None and p.campaign_id == campaign_id
    ]
    if not targets:
        raise HTTPException(status_code=404, detail="No matching prospects found.")

    assessments = await asyncio.gather(
        *(
            assess_prospect_quality(
                campaign=camp,
                prospect=p,
                http_client=http_client,
                engine=engine,
            )
            for p in targets
        )
    )
    now = datetime.now(timezone.utc)
    for p, ass in zip(targets, assessments):
        p.assessment = ass
        p.estimated_opportunity_score = ass.total_score
        if p.status == OutreachLifecycleStatus.DISCOVERED and ass.total_score >= 60:
            p.status = OutreachLifecycleStatus.QUALIFIED
        p.updated_at = now

    await store.save_prospects(targets)
    return targets


# ---------------------------------------------------------------------------
# Module 4: Competitor Backlink Intelligence
# ---------------------------------------------------------------------------


@stage3_router.post("/campaigns/{campaign_id}/competitors", response_model=list[CompetitorIntelRecord])
async def analyze_competitors_endpoint(
    campaign_id: UUID,
    payload: CompetitorAnalyzeRequest,
    store: Stage3Store = Depends(get_stage3_store),
    engine: Optional[Stage3AIEngineProtocol] = Depends(get_stage3_engine),
) -> list[CompetitorIntelRecord]:
    camp = await _load_campaign_checked(store, campaign_id)
    cleaned = []
    for raw in payload.competitor_urls:
        if raw.strip():
            cleaned.append(validate_public_http_url(raw))
    if not cleaned:
        raise HTTPException(status_code=400, detail="Provide at least one valid competitor URL.")

    camp.competitors = list(dict.fromkeys([*camp.competitors, *cleaned]))[:12]
    camp.updated_at = datetime.now(timezone.utc)
    await store.save_campaign(camp)

    records = await analyze_competitors_ai(
        campaign=camp,
        competitor_urls=cleaned,
        engine=engine,
    )
    await store.save_competitors(records)
    return records


# ---------------------------------------------------------------------------
# Module 5: Anchor Text Strategy
# ---------------------------------------------------------------------------


@stage3_router.post("/campaigns/{campaign_id}/anchors/generate", response_model=list[AnchorStrategyItem])
async def generate_anchors_endpoint(
    campaign_id: UUID,
    payload: AnchorGenerateRequest,
    store: Stage3Store = Depends(get_stage3_store),
    engine: Optional[Stage3AIEngineProtocol] = Depends(get_stage3_engine),
) -> list[AnchorStrategyItem]:
    camp = await _load_campaign_checked(store, campaign_id)
    new_items = await generate_anchor_strategy_ai(
        campaign=camp,
        landing_pages=payload.target_landing_pages,
        keywords=payload.keywords,
        engine=engine,
    )
    existing = await store.list_anchors(str(campaign_id))
    seen_pairs = {(a.target_landing_page, a.anchor_text.lower()) for a in existing}
    to_add = [
        a for a in new_items if (a.target_landing_page, a.anchor_text.lower()) not in seen_pairs
    ]
    combined = evaluate_anchor_repetitions([*existing, *to_add])
    await store.save_anchors(combined)
    return combined


@stage3_router.patch("/anchors/{anchor_id}", response_model=AnchorStrategyItem)
async def update_anchor_endpoint(
    anchor_id: UUID,
    patch: AnchorUpdateRequest,
    store: Stage3Store = Depends(get_stage3_store),
) -> AnchorStrategyItem:
    item = await store.get_anchor(str(anchor_id))
    if item is None:
        raise HTTPException(status_code=404, detail="Anchor item not found.")
    for field, val in patch.model_dump(exclude_none=True).items():
        setattr(item, field, val)
    item.updated_at = datetime.now(timezone.utc)
    all_anchors = await store.list_anchors(str(item.campaign_id))
    refreshed = [item if a.anchor_id == item.anchor_id else a for a in all_anchors]
    evaluate_anchor_repetitions(refreshed)
    await store.save_anchors(refreshed)
    return next(a for a in refreshed if a.anchor_id == item.anchor_id)


# ---------------------------------------------------------------------------
# Module 6: AI Content Generation Studio
# ---------------------------------------------------------------------------


@stage3_router.post("/campaigns/{campaign_id}/content/generate", response_model=list[ContentAssetRecord])
async def generate_content_studio_endpoint(
    campaign_id: UUID,
    payload: ContentGenerateRequest,
    store: Stage3Store = Depends(get_stage3_store),
    engine: Optional[Stage3AIEngineProtocol] = Depends(get_stage3_engine),
) -> list[ContentAssetRecord]:
    camp = await _load_campaign_checked(store, campaign_id)
    anchors = await store.list_anchors(str(campaign_id))
    default_anchor = payload.anchor_text or (
        anchors[0].anchor_text if anchors else (camp.target_keywords[0] if camp.target_keywords else camp.business_name)
    )
    default_dest = payload.destination_url or (
        camp.target_landing_pages[0] if camp.target_landing_pages else camp.website_url
    )

    prospects = [
        p
        for p in (await asyncio.gather(*(store.get_prospect(str(pid)) for pid in payload.prospect_ids)))
        if p is not None and p.campaign_id == campaign_id
    ]
    if not prospects:
        raise HTTPException(status_code=404, detail="No matching prospects found.")

    assets = list(
        await asyncio.gather(
            *(
                generate_content_package_ai(
                    campaign=camp,
                    prospect=p,
                    content_format=payload.content_format,
                    anchor_text=default_anchor,
                    destination_url=default_dest,
                    engine=engine,
                )
                for p in prospects
            )
        )
    )
    await store.save_content_assets(assets)

    # Ensure corresponding Outreach & Publishing records exist cleanly & advance prospect status
    now = datetime.now(timezone.utc)
    existing_outreach = {o.prospect_id: o for o in await store.list_outreach_records(str(campaign_id))}
    outreach_updates: list[OutreachPublishRecord] = []
    for idx, (p, a) in enumerate(zip(prospects, assets)):
        p.status = OutreachLifecycleStatus.CONTENT_GENERATED
        p.updated_at = now
        if p.prospect_id not in existing_outreach:
            email_draft = await generate_outreach_email_ai(
                campaign=camp,
                prospect=p,
                asset=a,
                engine=engine if idx == 0 else None,
            )
            outreach_updates.append(
                OutreachPublishRecord(
                    campaign_id=camp.campaign_id,
                    prospect_id=p.prospect_id,
                    asset_id=a.asset_id,
                    agency_id=camp.agency_id,
                    client_id=camp.client_id,
                    website_name=p.website_name,
                    website_url=p.website_url,
                    opportunity_category=p.opportunity_category,
                    target_url=a.destination_url,
                    anchor_text=a.suggested_anchor_text,
                    publishing_method=p.publishing_method,
                    status=OutreachLifecycleStatus.CONTENT_GENERATED,
                    email_subject=email_draft.email_subject,
                    email_body=email_draft.email_body,
                )
            )
        else:
            rec = existing_outreach[p.prospect_id]
            rec.asset_id = a.asset_id
            rec.updated_at = now
            outreach_updates.append(rec)

    # Increment matching anchor usage history
    updated_anchors: list[AnchorStrategyItem] = []
    for anc in anchors:
        if anc.anchor_text.lower() == default_anchor.lower():
            anc.usage_count += len(assets)
            updated_anchors.append(anc)
    if updated_anchors:
        evaluate_anchor_repetitions(anchors)
        await store.save_anchors(anchors)

    await store.save_prospects(prospects)
    await store.save_outreach_records(outreach_updates)
    return assets


@stage3_router.patch("/content/{asset_id}", response_model=ContentAssetRecord)
async def update_content_asset(
    asset_id: UUID,
    patch: ContentAssetUpdateRequest,
    store: Stage3Store = Depends(get_stage3_store),
) -> ContentAssetRecord:
    asset = await store.get_content_asset(str(asset_id))
    if asset is None:
        raise HTTPException(status_code=404, detail="Content asset not found.")
    for field, val in patch.model_dump(exclude_none=True).items():
        setattr(asset, field, val)
    asset.updated_at = datetime.now(timezone.utc)
    await store.save_content_assets([asset])
    return asset


@stage3_router.post("/content/{asset_id}/regenerate-section", response_model=ContentAssetRecord)
async def regenerate_content_section(
    asset_id: UUID,
    payload: ContentSectionRegenerateRequest,
    store: Stage3Store = Depends(get_stage3_store),
    engine: Optional[Stage3AIEngineProtocol] = Depends(get_stage3_engine),
) -> ContentAssetRecord:
    asset = await store.get_content_asset(str(asset_id))
    if asset is None:
        raise HTTPException(status_code=404, detail="Content asset not found.")
    camp = await _load_campaign_checked(store, asset.campaign_id)
    prospect = await store.get_prospect(str(asset.prospect_id))
    if prospect is None:
        raise HTTPException(status_code=404, detail="Linked prospect not found.")

    fresh = await generate_content_package_ai(
        campaign=camp,
        prospect=prospect,
        content_format=asset.content_format,
        anchor_text=asset.suggested_anchor_text,
        destination_url=asset.destination_url,
        engine=engine,
    )
    setattr(asset, payload.section, getattr(fresh, payload.section))
    asset.updated_at = datetime.now(timezone.utc)
    await store.save_content_assets([asset])
    return asset


# ---------------------------------------------------------------------------
# Module 7: Outreach & Publishing Manager
# ---------------------------------------------------------------------------


@stage3_router.patch("/outreach/{outreach_id}", response_model=OutreachPublishRecord)
async def update_outreach_record(
    outreach_id: UUID,
    patch: OutreachPublishUpdateRequest,
    store: Stage3Store = Depends(get_stage3_store),
) -> OutreachPublishRecord:
    rec = await store.get_outreach_record(str(outreach_id))
    if rec is None:
        raise HTTPException(status_code=404, detail="Outreach record not found.")
    if patch.status is not None:
        rec.status = patch.status
    if patch.publishing_method is not None:
        rec.publishing_method = patch.publishing_method
    if patch.published_url is not None:
        rec.published_url = (
            validate_public_http_url(patch.published_url)
            if patch.published_url.strip()
            else None
        )
    if patch.notes is not None:
        rec.notes = patch.notes
    rec.updated_at = datetime.now(timezone.utc)
    await store.save_outreach_records([rec])

    p = await store.get_prospect(str(rec.prospect_id))
    if p is not None and patch.status is not None:
        p.status = patch.status
        p.updated_at = rec.updated_at
        await store.save_prospects([p])
    return rec


@stage3_router.post("/outreach/{outreach_id}/publish", response_model=OutreachPublishRecord)
async def authorized_publish_endpoint(
    outreach_id: UUID,
    payload: AuthorizedPublishRequest,
    store: Stage3Store = Depends(get_stage3_store),
    http_client: httpx.AsyncClient = Depends(get_stage3_http),
) -> OutreachPublishRecord:
    rec = await store.get_outreach_record(str(outreach_id))
    if rec is None:
        raise HTTPException(status_code=404, detail="Outreach record not found.")
    if not rec.asset_id:
        raise HTTPException(status_code=400, detail="Generate content before publishing.")
    asset = await store.get_content_asset(str(rec.asset_id))
    if asset is None:
        raise HTTPException(status_code=404, detail="Linked content asset not found.")
    try:
        updated = await execute_authorized_publish(
            req=payload,
            outreach=rec,
            asset=asset,
            http_client=http_client,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Publishing API call failed: {exc}") from exc

    await store.save_outreach_records([updated])
    return updated


# ---------------------------------------------------------------------------
# Module 8 & 9: Backlink Verification & Monitoring
# ---------------------------------------------------------------------------


@stage3_router.post("/campaigns/{campaign_id}/verify", response_model=BacklinkRecord)
async def verify_backlink_endpoint(
    campaign_id: UUID,
    payload: VerifyBacklinkInput,
    store: Stage3Store = Depends(get_stage3_store),
    http_client: httpx.AsyncClient = Depends(get_stage3_http),
) -> BacklinkRecord:
    camp = await _load_campaign_checked(store, campaign_id)
    target = payload.target_url or camp.website_url
    try:
        validate_public_http_url(payload.published_url)
        validate_public_http_url(target)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    record, _log, _hist = await run_backlink_verification(
        store=store,
        campaign_id=str(camp.campaign_id),
        agency_id=camp.agency_id,
        client_id=camp.client_id,
        published_url=payload.published_url,
        target_url=target,
        http_client=http_client,
        prospect_id=str(payload.prospect_id) if payload.prospect_id else None,
        outreach_id=str(payload.outreach_id) if payload.outreach_id else None,
        website_name=payload.website_name or "",
    )
    return record


@stage3_router.post("/backlinks/{backlink_id}/recheck", response_model=BacklinkRecord)
async def recheck_backlink_endpoint(
    backlink_id: UUID,
    store: Stage3Store = Depends(get_stage3_store),
    http_client: httpx.AsyncClient = Depends(get_stage3_http),
) -> BacklinkRecord:
    existing = await store.get_backlink(str(backlink_id))
    if existing is None:
        raise HTTPException(status_code=404, detail="Backlink record not found.")

    record, _log, _hist = await run_backlink_verification(
        store=store,
        campaign_id=str(existing.campaign_id),
        agency_id=existing.agency_id,
        client_id=existing.client_id,
        published_url=existing.published_url,
        target_url=existing.target_url,
        http_client=http_client,
        existing_record=existing,
        prospect_id=str(existing.prospect_id) if existing.prospect_id else None,
        outreach_id=str(existing.outreach_id) if existing.outreach_id else None,
        website_name=existing.website_name,
    )
    return record


# ---------------------------------------------------------------------------
# Background Batch Job Processing & Campaign Exports
# ---------------------------------------------------------------------------


class BulkJobRequest(BaseModel):
    job_type: Literal["assess_all", "recheck_all"]


@stage3_router.post("/campaigns/{campaign_id}/jobs", response_model=Stage3JobStatus)
async def start_stage3_batch_job(
    campaign_id: UUID,
    payload: BulkJobRequest,
    request: Request,
    store: Stage3Store = Depends(get_stage3_store),
    http_client: httpx.AsyncClient = Depends(get_stage3_http),
    engine: Optional[Stage3AIEngineProtocol] = Depends(get_stage3_engine),
) -> Stage3JobStatus:
    camp = await _load_campaign_checked(store, campaign_id)
    job_id = uuid4()
    now = datetime.now(timezone.utc)
    job = Stage3JobStatus(
        job_id=job_id,
        campaign_id=camp.campaign_id,
        job_type=payload.job_type,
        status="queued",
        progress=0,
        message="Starting background batch job...",
        created_at=now,
        updated_at=now,
    )
    jobs_map: dict[str, Stage3JobStatus] = getattr(request.app.state, "stage3_jobs", {})
    request.app.state.stage3_jobs = jobs_map
    jobs_map[str(job_id)] = job

    async def _worker() -> None:
        job.status = "running"
        job.updated_at = datetime.now(timezone.utc)
        try:
            if payload.job_type == "assess_all":
                items = await store.list_prospects(str(campaign_id))
                job.total_count = len(items)
                for idx, p in enumerate(items, start=1):
                    ass = await assess_prospect_quality(
                        campaign=camp, prospect=p, http_client=http_client, engine=engine
                    )
                    p.assessment = ass
                    p.estimated_opportunity_score = ass.total_score
                    await store.save_prospects([p])
                    job.processed_count = idx
                    job.progress = round((idx / max(1, len(items))) * 100)
                    job.message = f"Assessed {idx}/{len(items)} prospects"
                    job.updated_at = datetime.now(timezone.utc)
            else:
                links = await store.list_backlinks(str(campaign_id))
                job.total_count = len(links)
                for idx, b in enumerate(links, start=1):
                    await run_backlink_verification(
                        store=store,
                        campaign_id=str(b.campaign_id),
                        agency_id=b.agency_id,
                        client_id=b.client_id,
                        published_url=b.published_url,
                        target_url=b.target_url,
                        http_client=http_client,
                        existing_record=b,
                    )
                    job.processed_count = idx
                    job.progress = round((idx / max(1, len(links))) * 100)
                    job.message = f"Rechecked {idx}/{len(links)} backlinks"
                    job.updated_at = datetime.now(timezone.utc)

            job.status = "completed"
            job.progress = 100
            job.message = "Batch processing completed."
        except Exception as exc:
            job.status = "failed"
            job.error = str(exc)
            job.message = f"Batch failed: {exc}"
        job.updated_at = datetime.now(timezone.utc)

    task = asyncio.create_task(_worker())
    tasks_set: set[asyncio.Task[object]] = getattr(request.app.state, "tasks", set())
    request.app.state.tasks = tasks_set
    tasks_set.add(task)
    task.add_done_callback(tasks_set.discard)
    return job


@stage3_router.get("/jobs/{job_id}", response_model=Stage3JobStatus)
async def get_stage3_job_status(job_id: UUID, request: Request) -> Stage3JobStatus:
    jobs_map: dict[str, Stage3JobStatus] = getattr(request.app.state, "stage3_jobs", {})
    job = jobs_map.get(str(job_id))
    if job is None:
        raise HTTPException(status_code=404, detail="Stage 3 job not found.")
    return job


@stage3_router.get("/campaigns/{campaign_id}/export")
async def export_stage3_artifacts(
    campaign_id: UUID,
    kind: Literal["prospects", "content", "report_csv", "report_html"] = Query(default="report_csv"),
    store: Stage3Store = Depends(get_stage3_store),
) -> Response:
    camp = await _load_campaign_checked(store, campaign_id)
    ws = await _assemble_workspace(store, camp)
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in camp.business_name.lower())[:32]
    if kind == "prospects":
        return Response(
            content=export_prospects_csv(ws),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{safe}_prospects.csv"'},
        )
    if kind == "content":
        return Response(
            content=export_content_assets_csv(ws),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{safe}_content_kits.csv"'},
        )
    if kind == "report_html":
        return Response(
            content=export_campaign_report_html(ws),
            media_type="text/html; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{safe}_backlink_report.html"'},
        )
    return Response(
        content=export_campaign_report_csv(ws),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe}_campaign_report.csv"'},
    )
