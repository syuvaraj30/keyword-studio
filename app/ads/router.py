"""FastAPI router for the separated Ads Automation & Analytics module."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import logging
from typing import Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response
import httpx

from app.ads.analytics import analyze_campaign_results
from app.ads.analyzer import run_complete_ads_analysis
from app.ads.media_gen import (
    generate_ad_creatives,
    resolve_ads_media_file,
    save_uploaded_ad_media,
)
from app.ads.models import (
    AdAccountsStatusResponse,
    AdAutomationRequest,
    AdCampaignSummary,
    AdCampaignWorkspace,
    AdLeadSimulationRequest,
    AdLeadSimulationResult,
    AdsJobStatus,
    AdsMonitoringUpdateRequest,
    AdsPortfolioOverview,
    ConnectedAdAccountPublic,
    GenerateMediaRequest,
    GoogleAccountConnectRequest,
    ManualMetricsImportRequest,
    MetaAccountConnectRequest,
    PlatformPerformanceSnapshot,
    PublishCampaignRequest,
)
from app.ads.simulator import simulate_ads_lead_forecast
from app.ads.monitoring import (
    build_portfolio_overview,
    execute_campaign_monitoring_check,
    run_due_monitoring_sweep,
)
from app.ads.publishers import (
    pause_remote_campaign,
    publish_to_google,
    publish_to_meta,
    verify_google_account,
    verify_meta_account,
)
from app.ads.store import AdsStore
from app.config import Settings
from app.storage.db import DatabaseStore

logger = logging.getLogger(__name__)

ads_router = APIRouter(prefix="/api/v1/ads", tags=["Ads Automation Module"])


def _get_settings() -> Settings:
    return Settings()


def _get_db(request: Request) -> DatabaseStore:
    db_store = getattr(request.app.state, "db_store", None)
    if db_store is None:
        settings = _get_settings()
        db_store = DatabaseStore(settings.database_url, cache_ttl_hours=settings.cache_ttl_hours)
        request.app.state.db_store = db_store
    return db_store


def _get_ads_store(db_store: DatabaseStore = Depends(_get_db)) -> AdsStore:
    return AdsStore(db_store.db_path)


def _get_http(request: Request) -> httpx.AsyncClient:
    return request.app.state.http_client


# ---------------------------------------------------------------------------
# Connected Accounts (Meta Ads & Google Ads)
# ---------------------------------------------------------------------------


@ads_router.get("/accounts", response_model=AdAccountsStatusResponse)
async def get_connected_ad_accounts(
    store: AdsStore = Depends(_get_ads_store),
) -> AdAccountsStatusResponse:
    return await store.get_accounts_status()


@ads_router.post("/accounts/meta", response_model=ConnectedAdAccountPublic)
async def connect_meta_account(
    payload: MetaAccountConnectRequest,
    store: AdsStore = Depends(_get_ads_store),
    http_client: httpx.AsyncClient = Depends(_get_http),
) -> ConnectedAdAccountPublic:
    verified, name, currency, msg = await verify_meta_account(
        ad_account_id=payload.ad_account_id,
        access_token=payload.access_token,
        http_client=http_client,
    )
    return await store.save_account(
        platform="meta",
        account_name=name or payload.account_name,
        account_identifier=payload.ad_account_id.strip(),
        secondary_identifier=payload.page_id.strip(),
        currency=currency,
        verified=verified,
        verification_message=msg,
        access_token=payload.access_token.strip(),
    )


@ads_router.post("/accounts/google", response_model=ConnectedAdAccountPublic)
async def connect_google_account(
    payload: GoogleAccountConnectRequest,
    settings: Settings = Depends(_get_settings),
    store: AdsStore = Depends(_get_ads_store),
    http_client: httpx.AsyncClient = Depends(_get_http),
) -> ConnectedAdAccountPublic:
    verified, name, currency, msg = await verify_google_account(
        customer_id=payload.customer_id,
        login_customer_id=payload.login_customer_id,
        developer_token=payload.developer_token,
        access_token=payload.access_token,
        settings=settings,
        http_client=http_client,
    )
    return await store.save_account(
        platform="google",
        account_name=name or payload.account_name,
        account_identifier=payload.customer_id.strip(),
        secondary_identifier=payload.login_customer_id.strip(),
        currency=currency,
        verified=verified,
        verification_message=msg,
        access_token=payload.access_token.strip(),
        developer_token=payload.developer_token.strip(),
    )


@ads_router.delete("/accounts/{platform}")
async def disconnect_ad_account(
    platform: str,
    store: AdsStore = Depends(_get_ads_store),
) -> dict[str, bool]:
    if platform not in ("meta", "google"):
        raise HTTPException(status_code=400, detail="Unsupported ad platform.")
    return {"disconnected": await store.disconnect_account(platform)}


# ---------------------------------------------------------------------------
# End-to-End Automated Campaign Flow
# ---------------------------------------------------------------------------


@ads_router.post("/automate", response_model=AdsJobStatus)
async def start_ads_automation_job(
    payload: AdAutomationRequest,
    request: Request,
    settings: Settings = Depends(_get_settings),
    store: AdsStore = Depends(_get_ads_store),
    http_client: httpx.AsyncClient = Depends(_get_http),
) -> AdsJobStatus:
    job_id = str(uuid4())
    now = datetime.now(timezone.utc).isoformat()
    job = AdsJobStatus(
        job_id=job_id,
        status="queued",
        stage="queued",
        progress=0,
        message="Starting Ads automation pipeline...",
        created_at=now,
        updated_at=now,
    )
    jobs: dict[str, AdsJobStatus] = getattr(request.app.state, "ads_jobs", None)
    if jobs is None:
        jobs = {}
        request.app.state.ads_jobs = jobs
    jobs[job_id] = job

    def _update(stage: str, progress: int, message: str) -> None:
        job.status = "running"
        job.stage = stage
        job.progress = progress
        job.message = message
        job.updated_at = datetime.now(timezone.utc).isoformat()

    async def _runner() -> None:
        try:
            _update("analyzing", 20, "Analyzing brand DNA, landing page, unit economics & ad concepts...")
            workspace = await run_complete_ads_analysis(
                request=payload,
                settings=settings,
                http_client=http_client,
            )

            if payload.auto_generate_media and workspace.concepts:
                _update("generating_media", 50, "Generating ad image/video creatives...")
                ratio = "9:16" if payload.media_preference == "video" else "1:1"
                assets = await generate_ad_creatives(
                    campaign=workspace,
                    concept=workspace.concepts[0],
                    media_type=payload.media_preference,
                    aspect_ratio=ratio,
                    settings=settings,
                )
                workspace.assets.extend(assets)
                workspace.stage = "media_ready"

            if payload.auto_publish and workspace.concepts:
                _update("publishing", 75, "Publishing campaign to connected ad accounts...")
                concept = workspace.concepts[0]
                primary_asset = workspace.assets[0] if workspace.assets else None
                meta_creds = await store.get_account_credentials("meta")
                google_creds = await store.get_account_credentials("google")

                if payload.platforms in ("meta", "both"):
                    workspace.publish_receipts.append(
                        await publish_to_meta(
                            campaign=workspace,
                            concept=concept,
                            asset=primary_asset,
                            creds=meta_creds,
                            launch_status=payload.publish_status,
                            destination_url=payload.website_url,
                            http_client=http_client,
                        )
                    )
                if payload.platforms in ("google", "both"):
                    workspace.publish_receipts.append(
                        await publish_to_google(
                            campaign=workspace,
                            concept=concept,
                            creds=google_creds,
                            launch_status=payload.publish_status,
                            destination_url=payload.website_url,
                            settings=settings,
                            http_client=http_client,
                        )
                    )
                if any(r.status == "published" for r in workspace.publish_receipts):
                    workspace.stage = "published"

            _update("analyzing_results", 90, "Running claude-ads readiness & results diagnostics...")
            await store.save_campaign(workspace)
            workspace = await execute_campaign_monitoring_check(
                campaign=workspace,
                store=store,
                settings=settings,
                http_client=http_client,
                trigger="automation",
            )
            job.status = "completed"
            job.stage = "completed"
            job.progress = 100
            job.message = "Ads automation flow complete."
            job.campaign_id = workspace.campaign_id
            job.result = workspace
            job.updated_at = datetime.now(timezone.utc).isoformat()
        except Exception as exc:
            logger.exception("Ads automation job %s failed", job_id)
            job.status = "failed"
            job.stage = "failed"
            job.error = str(exc)
            job.message = str(exc)
            job.updated_at = datetime.now(timezone.utc).isoformat()

    task = asyncio.create_task(_runner())
    tasks = getattr(request.app.state, "tasks", None)
    if isinstance(tasks, set):
        tasks.add(task)
        task.add_done_callback(tasks.discard)
    return job


@ads_router.get("/jobs/{job_id}", response_model=AdsJobStatus)
async def get_ads_job_status(job_id: str, request: Request) -> AdsJobStatus:
    jobs: dict[str, AdsJobStatus] = getattr(request.app.state, "ads_jobs", {})
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Ads job not found.")
    return job


# ---------------------------------------------------------------------------
# Campaign Management, Media Generation, Publishing & Live Results Sync
# ---------------------------------------------------------------------------


@ads_router.get("/campaigns", response_model=list[AdCampaignSummary])
async def list_ad_campaigns(
    store: AdsStore = Depends(_get_ads_store),
) -> list[AdCampaignSummary]:
    return await store.list_campaigns()


@ads_router.get("/campaigns/{campaign_id}", response_model=AdCampaignWorkspace)
async def get_ad_campaign(
    campaign_id: UUID,
    store: AdsStore = Depends(_get_ads_store),
) -> AdCampaignWorkspace:
    camp = await store.get_campaign(str(campaign_id))
    if camp is None:
        raise HTTPException(status_code=404, detail="Ad campaign not found.")
    return camp


@ads_router.get("/campaigns/{campaign_id}/export-excel")
async def export_ad_campaign_excel_report(
    campaign_id: UUID,
    store: AdsStore = Depends(_get_ads_store),
) -> Response:
    from app.storage.export_excel import export_ads_campaign_excel

    camp = await store.get_campaign(str(campaign_id))
    if camp is None:
        raise HTTPException(status_code=404, detail="Ad campaign not found.")
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in camp.request.business_name.lower())[:40] or "ads"
    return Response(
        content=export_ads_campaign_excel(camp),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}_ads_forecast_report.xlsx"'},
    )


@ads_router.delete("/campaigns/{campaign_id}")
async def delete_ad_campaign(
    campaign_id: UUID,
    store: AdsStore = Depends(_get_ads_store),
) -> dict[str, bool]:
    deleted = await store.delete_campaign(str(campaign_id))
    if not deleted:
        raise HTTPException(status_code=404, detail="Ad campaign not found.")
    return {"deleted": True}


@ads_router.post("/campaigns/{campaign_id}/generate-media", response_model=AdCampaignWorkspace)
async def generate_campaign_media(
    campaign_id: UUID,
    payload: GenerateMediaRequest,
    settings: Settings = Depends(_get_settings),
    store: AdsStore = Depends(_get_ads_store),
) -> AdCampaignWorkspace:
    camp = await store.get_campaign(str(campaign_id))
    if camp is None:
        raise HTTPException(status_code=404, detail="Ad campaign not found.")
    concept = next(
        (c for c in camp.concepts if c.concept_id == payload.concept_id),
        camp.concepts[0] if camp.concepts else None,
    )
    if concept is None:
        raise HTTPException(status_code=400, detail="Campaign has no ad concepts.")

    new_assets = await generate_ad_creatives(
        campaign=camp,
        concept=concept,
        media_type=payload.media_type,
        aspect_ratio=payload.aspect_ratio,
        settings=settings,
    )
    camp.assets = [*new_assets, *camp.assets]
    camp.stage = "media_ready"
    await store.save_campaign(camp)
    return camp


@ads_router.post("/campaigns/{campaign_id}/upload-media", response_model=AdCampaignWorkspace)
async def upload_campaign_media(
    campaign_id: UUID,
    request: Request,
    file_name: str = Query(default="creative.png", max_length=180),
    concept_id: Optional[str] = Query(default=None),
    aspect_ratio: str = Query(default="1:1"),
    store: AdsStore = Depends(_get_ads_store),
) -> AdCampaignWorkspace:
    """Upload a custom image (PNG/JPG/WEBP) or video (MP4/MOV/WEBM) creative for a campaign."""
    camp = await store.get_campaign(str(campaign_id))
    if camp is None:
        raise HTTPException(status_code=404, detail="Ad campaign not found.")

    raw_bytes = await request.body()
    content_type = request.headers.get("content-type", "")
    try:
        uploaded_asset = save_uploaded_ad_media(
            campaign=camp,
            original_file_name=file_name,
            content_type=content_type,
            data=raw_bytes,
            concept_id=concept_id,
            aspect_ratio=aspect_ratio if aspect_ratio in ("1:1", "9:16", "16:9", "4:5") else "1:1",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    camp.assets = [uploaded_asset, *camp.assets]
    if camp.stage == "analyzed":
        camp.stage = "media_ready"
    await store.save_campaign(camp)
    return camp


@ads_router.post("/campaigns/{campaign_id}/publish", response_model=AdCampaignWorkspace)
async def publish_campaign_ads(
    campaign_id: UUID,
    payload: PublishCampaignRequest,
    settings: Settings = Depends(_get_settings),
    store: AdsStore = Depends(_get_ads_store),
    http_client: httpx.AsyncClient = Depends(_get_http),
) -> AdCampaignWorkspace:
    camp = await store.get_campaign(str(campaign_id))
    if camp is None:
        raise HTTPException(status_code=404, detail="Ad campaign not found.")

    concept = next(
        (c for c in camp.concepts if c.concept_id == payload.concept_id),
        camp.concepts[0] if camp.concepts else None,
    )
    if concept is None:
        raise HTTPException(status_code=400, detail="Campaign has no concepts to publish.")

    asset = next(
        (a for a in camp.assets if a.asset_id == payload.asset_id),
        camp.assets[0] if camp.assets else None,
    )
    dest = payload.destination_url or camp.request.website_url

    receipts = []
    if payload.platforms in ("meta", "both"):
        meta_creds = await store.get_account_credentials("meta")
        receipts.append(
            await publish_to_meta(
                campaign=camp,
                concept=concept,
                asset=asset,
                creds=meta_creds,
                launch_status=payload.launch_status,
                destination_url=dest,
                http_client=http_client,
            )
        )
    if payload.platforms in ("google", "both"):
        google_creds = await store.get_account_credentials("google")
        receipts.append(
            await publish_to_google(
                campaign=camp,
                concept=concept,
                creds=google_creds,
                launch_status=payload.launch_status,
                destination_url=dest,
                settings=settings,
                http_client=http_client,
            )
        )

    camp.publish_receipts = [*receipts, *camp.publish_receipts]
    if any(r.status == "published" for r in receipts):
        camp.stage = "published"
    await store.save_campaign(camp)
    return camp


@ads_router.post("/campaigns/{campaign_id}/pause/{platform}", response_model=AdCampaignWorkspace)
async def pause_published_campaign(
    campaign_id: UUID,
    platform: str,
    settings: Settings = Depends(_get_settings),
    store: AdsStore = Depends(_get_ads_store),
    http_client: httpx.AsyncClient = Depends(_get_http),
) -> AdCampaignWorkspace:
    camp = await store.get_campaign(str(campaign_id))
    if camp is None:
        raise HTTPException(status_code=404, detail="Ad campaign not found.")
    receipt = next(
        (r for r in camp.publish_receipts if r.platform == platform and r.status == "published" and r.remote_campaign_id),
        None,
    )
    if receipt is None or not receipt.remote_campaign_id:
        raise HTTPException(status_code=400, detail=f"No published {platform} campaign ID found.")
    creds = await store.get_account_credentials(platform)
    if not creds:
        raise HTTPException(status_code=400, detail=f"{platform} account is not connected.")

    ok, msg = await pause_remote_campaign(
        platform=platform,
        remote_campaign_id=receipt.remote_campaign_id,
        creds=creds,
        settings=settings,
        http_client=http_client,
    )
    if not ok:
        raise HTTPException(status_code=502, detail=msg)
    receipt.launch_mode = "PAUSED"
    receipt.message = msg
    await store.save_campaign(camp)
    return camp


@ads_router.post("/simulate", response_model=AdLeadSimulationResult)
async def simulate_ads_budget_and_leads(
    payload: AdLeadSimulationRequest,
    store: AdsStore = Depends(_get_ads_store),
) -> AdLeadSimulationResult:
    """Estimate expected leads and recommended spend from budget/goal & optional live campaign calibration."""
    campaign: Optional[AdCampaignWorkspace] = None
    if payload.campaign_id:
        campaign = await store.get_campaign(payload.campaign_id)
    return simulate_ads_lead_forecast(payload, campaign=campaign)


@ads_router.get("/overview", response_model=AdsPortfolioOverview)
async def get_ads_portfolio_overview(
    store: AdsStore = Depends(_get_ads_store),
) -> AdsPortfolioOverview:
    return await build_portfolio_overview(store)


@ads_router.post("/monitor/run-all", response_model=AdsPortfolioOverview)
async def run_all_ads_monitoring(
    settings: Settings = Depends(_get_settings),
    store: AdsStore = Depends(_get_ads_store),
    http_client: httpx.AsyncClient = Depends(_get_http),
) -> AdsPortfolioOverview:
    await run_due_monitoring_sweep(
        store=store,
        settings=settings,
        http_client=http_client,
        force_all=True,
    )
    return await build_portfolio_overview(store)


@ads_router.post("/campaigns/{campaign_id}/monitoring", response_model=AdCampaignWorkspace)
async def configure_campaign_monitoring(
    campaign_id: UUID,
    payload: AdsMonitoringUpdateRequest,
    settings: Settings = Depends(_get_settings),
    store: AdsStore = Depends(_get_ads_store),
    http_client: httpx.AsyncClient = Depends(_get_http),
) -> AdCampaignWorkspace:
    camp = await store.get_campaign(str(campaign_id))
    if camp is None:
        raise HTTPException(status_code=404, detail="Ad campaign not found.")
    camp.monitoring.enabled = payload.enabled
    camp.monitoring.interval_minutes = payload.interval_minutes
    if payload.run_now:
        return await execute_campaign_monitoring_check(
            campaign=camp,
            store=store,
            settings=settings,
            http_client=http_client,
            trigger="manual",
        )
    await store.save_campaign(camp)
    return camp


@ads_router.post("/campaigns/{campaign_id}/analyze-results", response_model=AdCampaignWorkspace)
async def sync_and_analyze_results(
    campaign_id: UUID,
    manual: Optional[ManualMetricsImportRequest] = None,
    settings: Settings = Depends(_get_settings),
    store: AdsStore = Depends(_get_ads_store),
    http_client: httpx.AsyncClient = Depends(_get_http),
) -> AdCampaignWorkspace:
    camp = await store.get_campaign(str(campaign_id))
    if camp is None:
        raise HTTPException(status_code=404, detail="Ad campaign not found.")

    existing_snaps = list(camp.results_analysis.snapshots) if camp.results_analysis else []
    if manual is not None:
        snap = PlatformPerformanceSnapshot(
            platform=manual.platform,
            attribution_window="Meta 7d click / 1d view" if manual.platform == "meta" else "Google Ads 30d click",
            data_source="manual_import",
            impressions=manual.impressions,
            clicks=manual.clicks,
            spend=round(manual.spend, 2),
            conversions=round(manual.conversions, 2),
            conversion_value=round(manual.conversion_value, 2),
            ctr_pct=round((manual.clicks / manual.impressions * 100.0) if manual.impressions else 0.0, 2),
            cpc=round((manual.spend / manual.clicks) if manual.clicks else 0.0, 2),
            cpa=round(manual.spend / manual.conversions, 2) if manual.conversions > 0 else None,
            roas=round(manual.conversion_value / manual.spend, 2) if manual.spend > 0 and manual.conversion_value > 0 else None,
            frequency=manual.frequency,
            notes="Imported manually into unified dashboard.",
        )
        existing_snaps = [s for s in existing_snaps if s.platform != manual.platform] + [snap]

    return await execute_campaign_monitoring_check(
        campaign=camp,
        store=store,
        settings=settings,
        http_client=http_client,
        trigger="manual",
        manual_snapshots=existing_snaps,
    )


@ads_router.get("/media/{campaign_id}/{file_name}", include_in_schema=False)
async def serve_ads_media_file(campaign_id: str, file_name: str) -> FileResponse:
    path = resolve_ads_media_file(campaign_id, file_name)
    if path is None:
        raise HTTPException(status_code=404, detail="Ad media file not found.")
    ext = path.suffix.lower()
    media_type = (
        "video/mp4" if ext == ".mp4"
        else "video/quicktime" if ext == ".mov"
        else "video/webm" if ext == ".webm"
        else "image/svg+xml" if ext == ".svg"
        else "image/webp" if ext == ".webp"
        else "image/jpeg" if ext in (".jpg", ".jpeg")
        else "image/png"
    )
    return FileResponse(str(path), media_type=media_type)
