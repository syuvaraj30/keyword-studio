"""FastAPI application entrypoint for the automated Keyword Research platform."""

from __future__ import annotations

import asyncio
import logging
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional
from uuid import UUID, uuid4

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.config import Settings
from app.google_ads_client import (
    CloudProjectNotApprovedError,
    GoogleAdsAPIError,
    RateLimitExceededError,
    UnsupportedVersionError,
)
from app.llm_clustering import GeminiKeywordClient, KeywordExpander, LLMClient
from app.models import (
    BusinessInfoInput,
    KeywordSearchOutput,
    KeywordSelectionUpdate,
    ResearchJobStatus,
    RunSummaryItem,
    SeoOutreachGenerateRequest,
    SeoSiteSubmissionItem,
    SeoSubmissionUpdateRequest,
    SeoVerifyBacklinkRequest,
    SerpInsightsSummary,
    SerpLookupRequest,
    WebsiteBuildInput,
    WebsiteBuildOutput,
    WebsitePageType,
    WebsiteSummaryItem,
)
from app.pipeline import fetch_serp_with_cache, run_keyword_research
from app.providers.base import KeywordMetricsProvider
from app.providers.dataforseo import DataForSEOProvider
from app.providers.keywords_everywhere import KeywordsEverywhereProvider
from app.providers.noop import NoMetricsProvider
from app.providers.serp import (
    DataForSEOSerpProvider,
    NoSerpProvider,
    SerpApiSerpProvider,
    SerperSerpProvider,
    SerpInsightsProvider,
)
from app.ads.monitoring import ads_monitoring_loop
from app.ads.router import ads_router
from app.marketing.router import marketing_router
from app.marketing.store import MarketingStore
from app.decision_report import build_decision_report
from app.seo_audit.router import seo_audit_router
from app.seo_outreach.router import stage3_router
from app.seo_outreach.service import (
    GeminiOutreachGenerator,
    OutreachKitGenerator,
    generate_outreach_for_sites,
    validate_public_http_url,
    verify_published_backlink,
)
from app.storage.db import DatabaseStore
from app.storage.export import (
    export_decision_report_csv,
    export_decision_report_html,
    export_run_csv,
    export_run_json,
    export_seo_submissions_csv,
    export_serp_csv,
    export_serp_json,
)
from app.website_builder.generator import GeminiWebsiteGenerator, WebsitePageGenerator
from app.website_builder.marketing_pagewell_skill import build_llms_txt
from app.website_builder.pipeline import build_website
from app.website_builder.renderer import (
    build_robots_txt,
    build_sitemap_xml,
    export_website_zip,
)

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIST_DIR = BASE_DIR / "frontend" / "dist"


def get_settings() -> Settings:
    return Settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    http_client = httpx.AsyncClient(
        timeout=settings.request_timeout_seconds,
        follow_redirects=True,
    )
    db_store = DatabaseStore(
        db_path=settings.database_url,
        cache_ttl_hours=settings.cache_ttl_hours,
    )
    await db_store.init()
    await MarketingStore(db_store.db_path).init()
    app.state.http_client = http_client
    app.state.db_store = db_store
    app.state.jobs = {}
    app.state.tasks = set()
    monitor_task = asyncio.create_task(ads_monitoring_loop(app))
    try:
        yield
    finally:
        monitor_task.cancel()
        for task in list(app.state.tasks):
            task.cancel()
        await http_client.aclose()


app = FastAPI(
    title="Keyword Research Studio API",
    version="2.0.0",
    description="Automated keyword research powered by Gemini API & pluggable verified metrics providers.",
    lifespan=lifespan,
)

_boot_settings = get_settings()
_origins = [o.strip() for o in _boot_settings.cors_origins.split(",") if o.strip()] or ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(stage3_router)
app.include_router(seo_audit_router)
app.include_router(ads_router)
app.include_router(marketing_router)


class AccessVerifyRequest(BaseModel):
    access_key: str


@app.middleware("http")
async def access_key_middleware(request: Request, call_next):
    path = request.url.path
    if (
        request.method == "OPTIONS"
        or not path.startswith("/api/v1/")
        or path.startswith("/api/v1/auth/")
    ):
        return await call_next(request)

    settings_provider = app.dependency_overrides.get(get_settings, get_settings)
    cfg = settings_provider()
    expected = cfg.app_access_key
    if expected:
        provided = (
            request.headers.get("x-app-access-key")
            or request.query_params.get("access_key")
            or ""
        )
        if not provided or not secrets.compare_digest(provided, expected):
            return JSONResponse(
                status_code=401,
                content={"detail": "Invalid or missing dashboard access key."},
            )
    return await call_next(request)


@app.get("/api/v1/auth/status")
async def get_auth_status(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> dict[str, bool]:
    if not settings.app_access_key:
        return {"auth_required": False, "authenticated": True}
    provided = request.headers.get("x-app-access-key") or ""
    ok = bool(provided) and secrets.compare_digest(provided, settings.app_access_key)
    return {"auth_required": True, "authenticated": ok}


@app.post("/api/v1/auth/verify")
async def verify_auth_key(
    payload: AccessVerifyRequest,
    settings: Settings = Depends(get_settings),
) -> dict[str, bool]:
    if not settings.app_access_key:
        return {"authenticated": True}
    if not secrets.compare_digest(payload.access_key, settings.app_access_key):
        raise HTTPException(status_code=401, detail="Invalid access key.")
    return {"authenticated": True}


def get_http_client(request: Request) -> httpx.AsyncClient:
    return request.app.state.http_client


def get_db_store(request: Request) -> DatabaseStore:
    return request.app.state.db_store


def get_google_ads_access_token(
    x_google_ads_access_token: Optional[str] = Header(default=None),
) -> Optional[str]:
    return x_google_ads_access_token


def get_gemini_client(settings: Settings = Depends(get_settings)) -> GeminiKeywordClient:
    if not settings.gemini_api_key:
        raise HTTPException(
            status_code=500,
            detail="GEMINI_API_KEY is not configured. Set it in .env or environment variables.",
        )
    return GeminiKeywordClient(api_key=settings.gemini_api_key, settings=settings)


def get_llm_client(
    gemini_client: GeminiKeywordClient = Depends(get_gemini_client),
) -> LLMClient:
    return gemini_client


def get_expander(
    gemini_client: GeminiKeywordClient = Depends(get_gemini_client),
) -> KeywordExpander:
    return gemini_client


def get_website_generator(
    settings: Settings = Depends(get_settings),
) -> WebsitePageGenerator:
    if not settings.gemini_api_key:
        raise HTTPException(
            status_code=500,
            detail="GEMINI_API_KEY is not configured. Set it in .env or environment variables.",
        )
    return GeminiWebsiteGenerator(
        api_key=settings.gemini_api_key,
        settings=settings,
        primary_model=settings.gemini_website_model,
    )


def get_outreach_generator(
    settings: Settings = Depends(get_settings),
) -> Optional[OutreachKitGenerator]:
    if not settings.gemini_api_key:
        return None
    return GeminiOutreachGenerator(
        api_key=settings.gemini_api_key,
        settings=settings,
        primary_model=settings.gemini_expansion_model,
    )


def resolve_metrics_provider(
    settings: Settings,
    http_client: httpx.AsyncClient,
    override: Optional[str] = None,
) -> KeywordMetricsProvider:
    if override == "none":
        return NoMetricsProvider()

    selected = override if override in {"dataforseo", "keywords_everywhere"} else settings.resolve_metrics_provider()

    if selected == "dataforseo" and settings.dataforseo_login and settings.dataforseo_password:
        return DataForSEOProvider(
            login=settings.dataforseo_login,
            password=settings.dataforseo_password,
            http_client=http_client,
            settings=settings,
        )
    if selected == "keywords_everywhere" and settings.keywords_everywhere_api_key:
        return KeywordsEverywhereProvider(
            api_key=settings.keywords_everywhere_api_key,
            http_client=http_client,
            settings=settings,
        )
    return NoMetricsProvider()


def resolve_serp_provider(
    settings: Settings,
    http_client: httpx.AsyncClient,
) -> SerpInsightsProvider:
    selected = settings.resolve_serp_provider()
    if selected == "serper" and settings.serper_api_key:
        return SerperSerpProvider(
            api_key=settings.serper_api_key,
            http_client=http_client,
            settings=settings,
        )
    if selected == "serpapi" and settings.serpapi_api_key:
        return SerpApiSerpProvider(
            api_key=settings.serpapi_api_key,
            http_client=http_client,
            settings=settings,
        )
    if selected == "dataforseo" and settings.dataforseo_login and settings.dataforseo_password:
        return DataForSEOSerpProvider(
            login=settings.dataforseo_login,
            password=settings.dataforseo_password,
            http_client=http_client,
            settings=settings,
        )
    return NoSerpProvider()


@app.api_route("/health", methods=["GET", "HEAD"])
async def health_check(settings: Settings = Depends(get_settings)) -> dict[str, object]:
    return {
        "status": "ok",
        "gemini_configured": bool(settings.gemini_api_key),
        "metrics_provider": settings.resolve_metrics_provider(),
        "serp_provider": settings.resolve_serp_provider(),
    }


@app.get("/api/v1/providers/status")
async def get_providers_status(settings: Settings = Depends(get_settings)) -> dict[str, object]:
    active_provider = settings.resolve_metrics_provider()
    active_serp = settings.resolve_serp_provider()
    return {
        "gemini": {
            "configured": bool(settings.gemini_api_key),
            "model": settings.gemini_model,
            "expansion_model": settings.gemini_expansion_model,
            "url_context_enabled": settings.gemini_use_url_context,
        },
        "metrics": {
            "active_provider": active_provider,
            "verified_metrics_available": active_provider != "none",
            "available_providers": {
                "dataforseo": bool(settings.dataforseo_login and settings.dataforseo_password),
                "keywords_everywhere": bool(settings.keywords_everywhere_api_key),
            },
        },
        "serp": {
            "active_provider": active_serp,
            "verified_serp_available": active_serp != "none",
            "available_providers": {
                "serper": bool(settings.serper_api_key),
                "serpapi": bool(settings.serpapi_api_key),
                "dataforseo": bool(settings.dataforseo_login and settings.dataforseo_password),
            },
        },
    }


@app.post("/api/v1/keyword-research", response_model=KeywordSearchOutput)
async def create_keyword_research(
    payload: BusinessInfoInput,
    top_n: int = Query(default=100, ge=10, le=300),
    access_token: Optional[str] = Depends(get_google_ads_access_token),
    llm_client: LLMClient = Depends(get_llm_client),
    expander: Optional[KeywordExpander] = Depends(get_expander),
    http_client: httpx.AsyncClient = Depends(get_http_client),
    db_store: DatabaseStore = Depends(get_db_store),
    settings: Settings = Depends(get_settings),
) -> KeywordSearchOutput:
    metrics_provider = resolve_metrics_provider(
        settings=settings,
        http_client=http_client,
        override=payload.metrics_provider_override,
    )
    serp_provider = resolve_serp_provider(settings=settings, http_client=http_client)
    try:
        return await run_keyword_research(
            business_info=payload,
            llm_client=llm_client,
            expander=expander,
            metrics_provider=metrics_provider if not access_token else None,
            serp_provider=serp_provider,
            google_ads_access_token=access_token,
            http_client=http_client,
            db_store=db_store,
            top_n=top_n,
            settings=settings,
        )
    except CloudProjectNotApprovedError as exc:
        raise HTTPException(
            status_code=403,
            detail={"error": exc.error_code, "message": str(exc), "request_id": exc.request_id},
        ) from exc
    except UnsupportedVersionError as exc:
        raise HTTPException(
            status_code=400,
            detail={"error": exc.error_code, "message": str(exc), "request_id": exc.request_id},
        ) from exc
    except RateLimitExceededError as exc:
        raise HTTPException(
            status_code=429,
            detail={"error": exc.error_code, "message": str(exc), "request_id": exc.request_id},
        ) from exc
    except GoogleAdsAPIError as exc:
        raise HTTPException(
            status_code=exc.status_code or 502,
            detail={"error": exc.error_code, "message": str(exc), "request_id": exc.request_id},
        ) from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Upstream provider HTTP error ({exc.response.status_code}): {exc.response.text[:300]}",
        ) from exc
    except Exception as exc:
        logger.exception("Keyword research pipeline failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/v1/research/jobs", response_model=ResearchJobStatus)
async def create_research_job(
    request: Request,
    payload: BusinessInfoInput,
    top_n: int = Query(default=100, ge=10, le=300),
    llm_client: LLMClient = Depends(get_llm_client),
    expander: KeywordExpander = Depends(get_expander),
    http_client: httpx.AsyncClient = Depends(get_http_client),
    db_store: DatabaseStore = Depends(get_db_store),
    settings: Settings = Depends(get_settings),
) -> ResearchJobStatus:
    job_id = uuid4()
    now = datetime.now(timezone.utc)
    job = ResearchJobStatus(
        job_id=job_id,
        status="queued",
        stage="queued",
        progress=0,
        message="Queued keyword research job...",
        created_at=now,
        updated_at=now,
    )
    jobs: dict[UUID, ResearchJobStatus] = request.app.state.jobs
    jobs[job_id] = job

    metrics_provider = resolve_metrics_provider(
        settings=settings,
        http_client=http_client,
        override=payload.metrics_provider_override,
    )
    serp_provider = resolve_serp_provider(settings=settings, http_client=http_client)

    async def _on_progress(stage: str, progress: int, message: str) -> None:
        current = jobs[job_id]
        current.status = "running"
        current.stage = stage
        current.progress = progress
        current.message = message
        current.updated_at = datetime.now(timezone.utc)

    async def _runner() -> None:
        try:
            output = await run_keyword_research(
                business_info=payload,
                llm_client=llm_client,
                expander=expander,
                metrics_provider=metrics_provider,
                serp_provider=serp_provider,
                http_client=http_client,
                db_store=db_store,
                top_n=top_n,
                settings=settings,
                progress_callback=_on_progress,
            )
            current = jobs[job_id]
            current.status = "completed"
            current.stage = "completed"
            current.progress = 100
            current.message = "Keyword research completed."
            current.run_id = output.metadata.run_id
            current.result = output
            current.updated_at = datetime.now(timezone.utc)
        except Exception as exc:
            logger.exception("Background research job %s failed", job_id)
            current = jobs[job_id]
            current.status = "failed"
            current.stage = "failed"
            current.error = str(exc)
            current.message = f"Failed: {exc}"
            current.updated_at = datetime.now(timezone.utc)

    task = asyncio.create_task(_runner())
    request.app.state.tasks.add(task)
    task.add_done_callback(request.app.state.tasks.discard)
    return job


@app.get("/api/v1/research/jobs/{job_id}", response_model=ResearchJobStatus)
async def get_research_job(request: Request, job_id: UUID) -> ResearchJobStatus:
    job = request.app.state.jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Research job not found.")
    return job


@app.get("/api/v1/research/runs", response_model=list[RunSummaryItem])
async def list_research_runs(
    limit: int = Query(default=50, ge=1, le=200),
    db_store: DatabaseStore = Depends(get_db_store),
) -> list[RunSummaryItem]:
    return await db_store.list_runs(limit=limit)


@app.get("/api/v1/research/runs/{run_id}", response_model=KeywordSearchOutput)
async def get_research_run(
    run_id: UUID,
    db_store: DatabaseStore = Depends(get_db_store),
) -> KeywordSearchOutput:
    run = await db_store.get_run(str(run_id))
    if run is None:
        raise HTTPException(status_code=404, detail="Research run not found.")
    return run


@app.patch("/api/v1/research/runs/{run_id}/keywords/{keyword_id}", response_model=KeywordSearchOutput)
async def update_run_keyword(
    run_id: UUID,
    keyword_id: UUID,
    patch: KeywordSelectionUpdate,
    db_store: DatabaseStore = Depends(get_db_store),
) -> KeywordSearchOutput:
    updated = await db_store.update_keyword_in_run(str(run_id), str(keyword_id), patch)
    if updated is None:
        raise HTTPException(status_code=404, detail="Run or keyword not found.")
    return updated


@app.delete("/api/v1/research/runs/{run_id}")
async def delete_research_run(
    run_id: UUID,
    db_store: DatabaseStore = Depends(get_db_store),
) -> dict[str, bool]:
    deleted = await db_store.delete_run(str(run_id))
    if not deleted:
        raise HTTPException(status_code=404, detail="Research run not found.")
    return {"deleted": True}


@app.post("/api/v1/research/runs/{run_id}/serp-lookup", response_model=KeywordSearchOutput)
async def lookup_serp_for_run(
    run_id: UUID,
    payload: SerpLookupRequest,
    http_client: httpx.AsyncClient = Depends(get_http_client),
    db_store: DatabaseStore = Depends(get_db_store),
    settings: Settings = Depends(get_settings),
) -> KeywordSearchOutput:
    run = await db_store.get_run(str(run_id))
    if run is None:
        raise HTTPException(status_code=404, detail="Research run not found.")

    serp_provider = resolve_serp_provider(settings=settings, http_client=http_client)
    country = (payload.country_code or run.localization.country_code or "US").upper()
    language = payload.language_code or run.localization.language_code or "en-US"
    queries_to_fetch = [payload.query.strip()]
    if payload.dig_deeper:
        q_lower = payload.query.strip().lower()
        question_starters = ("how ", "what ", "why ", "which ", "when ", "where ", "cost ", "best ")
        if not q_lower.startswith(question_starters):
            queries_to_fetch.append(f"how much does {payload.query.strip()} cost")
            queries_to_fetch.append(f"best {payload.query.strip()}")

    try:
        insights = await fetch_serp_with_cache(
            queries=queries_to_fetch,
            country_code=country,
            language_code=language,
            serp_provider=serp_provider,
            http_client=http_client,
            db_store=db_store,
        )
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"SERP provider HTTP error ({exc.response.status_code}): {exc.response.text[:300]}",
        ) from exc

    updated = await db_store.merge_serp_into_run(str(run_id), insights)
    if updated is None:
        raise HTTPException(status_code=404, detail="Research run not found.")
    return updated


@app.post("/api/v1/serp/insights", response_model=SerpInsightsSummary)
async def fetch_standalone_serp_insights(
    payload: SerpLookupRequest,
    http_client: httpx.AsyncClient = Depends(get_http_client),
    db_store: DatabaseStore = Depends(get_db_store),
    settings: Settings = Depends(get_settings),
) -> SerpInsightsSummary:
    serp_provider = resolve_serp_provider(settings=settings, http_client=http_client)
    queries_to_fetch = [payload.query.strip()]
    if payload.dig_deeper:
        q_lower = payload.query.strip().lower()
        if not q_lower.startswith(("how ", "what ", "why ", "cost ", "best ")):
            queries_to_fetch.append(f"how much does {payload.query.strip()} cost")
    try:
        return await fetch_serp_with_cache(
            queries=queries_to_fetch,
            country_code=(payload.country_code or "US").upper(),
            language_code=payload.language_code or "en-US",
            serp_provider=serp_provider,
            http_client=http_client,
            db_store=db_store,
        )
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"SERP provider HTTP error ({exc.response.status_code}): {exc.response.text[:300]}",
        ) from exc


@app.get("/api/v1/research/runs/{run_id}/export-serp")
async def export_run_serp_insights(
    run_id: UUID,
    format: Literal["csv", "json"] = Query(default="csv"),
    db_store: DatabaseStore = Depends(get_db_store),
) -> Response:
    run = await db_store.get_run(str(run_id))
    if run is None:
        raise HTTPException(status_code=404, detail="Research run not found.")
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in run.business_name.lower())[:40]
    if format == "json":
        return Response(
            content=export_serp_json(run),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{safe_name}_paa_pasf.json"'},
        )
    return Response(
        content=export_serp_csv(run),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}_paa_pasf.csv"'},
    )


@app.get("/api/v1/research/runs/{run_id}/decision-report")
async def get_run_decision_report(
    run_id: UUID,
    db_store: DatabaseStore = Depends(get_db_store),
):
    run = await db_store.get_run(str(run_id))
    if run is None:
        raise HTTPException(status_code=404, detail="Research run not found.")
    return build_decision_report(run)


@app.post("/api/v1/research/decision-report")
async def compute_inline_decision_report(run: KeywordSearchOutput):
    """Stateless fallback computing an Organic vs Paid report from an active client session."""
    return build_decision_report(run)


_XLSX_MEDIA_TYPE = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)


@app.get("/api/v1/research/runs/{run_id}/export-report")
async def export_run_decision_report(
    run_id: UUID,
    format: Literal["csv", "html", "xlsx", "pdf"] = Query(default="csv"),
    db_store: DatabaseStore = Depends(get_db_store),
) -> Response:
    run = await db_store.get_run(str(run_id))
    if run is None:
        raise HTTPException(status_code=404, detail="Research run not found.")
    safe_biz = "_".join(
        "".join(c if c.isalnum() or c in "-_ " else " " for c in run.business_name).split()
    )[:50] or "Business"
    if format == "pdf":
        from app.storage.export_pdf import export_research_pdf

        return Response(
            content=export_research_pdf(run),
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{safe_biz}_Growth_Report.pdf"'},
        )
    if format == "xlsx":
        from app.storage.export_excel import export_research_excel

        return Response(
            content=export_research_excel(run),
            media_type=_XLSX_MEDIA_TYPE,
            headers={"Content-Disposition": f'attachment; filename="{safe_biz}_Growth_Report.xlsx"'},
        )
    if format == "html":
        return Response(
            content=export_decision_report_html(run),
            media_type="text/html; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{safe_biz}_organic_vs_paid_report.html"'},
        )
    return Response(
        content=export_decision_report_csv(run),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_biz}_organic_vs_paid_report.csv"'},
    )


@app.get("/api/v1/research/runs/{run_id}/export")
async def export_research_run(
    run_id: UUID,
    format: Literal["csv", "json", "xlsx", "pdf"] = Query(default="csv"),
    db_store: DatabaseStore = Depends(get_db_store),
) -> Response:
    run = await db_store.get_run(str(run_id))
    if run is None:
        raise HTTPException(status_code=404, detail="Research run not found.")

    safe_biz = "_".join(
        "".join(c if c.isalnum() or c in "-_ " else " " for c in run.business_name).split()
    )[:50] or "Business"
    if format == "pdf":
        from app.storage.export_pdf import export_research_pdf

        return Response(
            content=export_research_pdf(run),
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{safe_biz}_Growth_Report.pdf"'},
        )
    if format == "xlsx":
        from app.storage.export_excel import export_research_excel

        return Response(
            content=export_research_excel(run),
            media_type=_XLSX_MEDIA_TYPE,
            headers={"Content-Disposition": f'attachment; filename="{safe_biz}_Growth_Report.xlsx"'},
        )
    if format == "json":
        return Response(
            content=export_run_json(run),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{safe_biz}_keywords.json"'},
        )
    return Response(
        content=export_run_csv(run),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_biz}_keywords.csv"'},
    )


# ---------------------------------------------------------------------------
# Stage 2: Website Creation (CUSTOM_BUILDER) API & Live Serving Routes
# ---------------------------------------------------------------------------


@app.post("/api/v1/websites/generate", response_model=WebsiteBuildOutput)
async def generate_website(
    payload: WebsiteBuildInput,
    generator: WebsitePageGenerator = Depends(get_website_generator),
    http_client: httpx.AsyncClient = Depends(get_http_client),
    db_store: DatabaseStore = Depends(get_db_store),
    settings: Settings = Depends(get_settings),
) -> WebsiteBuildOutput:
    try:
        return await build_website(
            payload=payload,
            generator=generator,
            db_store=db_store,
            settings=settings,
            http_client=http_client,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Stage 2 website generation failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/v1/websites", response_model=list[WebsiteSummaryItem])
async def list_generated_websites(
    run_id: Optional[UUID] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db_store: DatabaseStore = Depends(get_db_store),
) -> list[WebsiteSummaryItem]:
    return await db_store.list_websites(
        run_id=str(run_id) if run_id else None,
        limit=limit,
    )


@app.get("/api/v1/websites/{website_id}", response_model=WebsiteBuildOutput)
async def get_generated_website(
    website_id: UUID,
    db_store: DatabaseStore = Depends(get_db_store),
) -> WebsiteBuildOutput:
    website = await db_store.get_website(str(website_id))
    if website is None:
        raise HTTPException(status_code=404, detail="Website not found.")
    return website


@app.delete("/api/v1/websites/{website_id}")
async def delete_generated_website(
    website_id: UUID,
    db_store: DatabaseStore = Depends(get_db_store),
) -> dict[str, bool]:
    deleted = await db_store.delete_website(str(website_id))
    if not deleted:
        raise HTTPException(status_code=404, detail="Website not found.")
    return {"deleted": True}


@app.get("/api/v1/websites/{website_id}/export")
async def export_generated_website_zip(
    website_id: UUID,
    db_store: DatabaseStore = Depends(get_db_store),
) -> Response:
    website = await db_store.get_website(str(website_id))
    if website is None:
        raise HTTPException(status_code=404, detail="Website not found.")
    zip_bytes = export_website_zip(website)
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in website.business_name.lower())[:40]
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}_website.zip"'},
    )


@app.get("/sites/{website_id}", include_in_schema=False)
@app.get("/sites/{website_id}/", include_in_schema=False)
async def serve_published_home(
    website_id: UUID,
    db_store: DatabaseStore = Depends(get_db_store),
) -> HTMLResponse:
    website = await db_store.get_website(str(website_id))
    if website is None:
        raise HTTPException(status_code=404, detail="Website not found.")
    home = next((p for p in website.pages if p.page_type == WebsitePageType.HOME), None)
    if home is None:
        raise HTTPException(status_code=404, detail="Home page not found.")
    return HTMLResponse(content=home.full_html)


@app.get("/sites/{website_id}/services/{service_slug}", include_in_schema=False)
async def serve_published_service_page(
    website_id: UUID,
    service_slug: str,
    db_store: DatabaseStore = Depends(get_db_store),
) -> HTMLResponse:
    website = await db_store.get_website(str(website_id))
    if website is None:
        raise HTTPException(status_code=404, detail="Website not found.")
    page = next(
        (
            p
            for p in website.pages
            if p.page_type == WebsitePageType.SERVICE and p.slug == service_slug
        ),
        None,
    )
    if page is None:
        raise HTTPException(status_code=404, detail="Service page not found.")
    return HTMLResponse(content=page.full_html)


@app.get("/sites/{website_id}/shop/{category_slug}", include_in_schema=False)
async def serve_published_shop_category_page(
    website_id: UUID,
    category_slug: str,
    db_store: DatabaseStore = Depends(get_db_store),
) -> HTMLResponse:
    website = await db_store.get_website(str(website_id))
    if website is None:
        raise HTTPException(status_code=404, detail="Website not found.")
    page = next(
        (
            p
            for p in website.pages
            if p.page_type == WebsitePageType.PRODUCT_CATEGORY and p.slug == category_slug
        ),
        None,
    )
    if page is None:
        raise HTTPException(status_code=404, detail="Category page not found.")
    return HTMLResponse(content=page.full_html)


@app.get("/sites/{website_id}/sitemap.xml", include_in_schema=False)
async def serve_published_sitemap(
    website_id: UUID,
    request: Request,
    db_store: DatabaseStore = Depends(get_db_store),
) -> Response:
    website = await db_store.get_website(str(website_id))
    if website is None:
        raise HTTPException(status_code=404, detail="Website not found.")
    origin = str(request.base_url).rstrip("/")
    return Response(
        content=build_sitemap_xml(website, base_origin=origin),
        media_type="application/xml",
    )


@app.get("/sites/{website_id}/robots.txt", include_in_schema=False)
async def serve_published_robots(
    website_id: UUID,
    request: Request,
    db_store: DatabaseStore = Depends(get_db_store),
) -> Response:
    website = await db_store.get_website(str(website_id))
    if website is None:
        raise HTTPException(status_code=404, detail="Website not found.")
    origin = str(request.base_url).rstrip("/")
    return Response(
        content=build_robots_txt(f"{origin}/sites/{website_id}/sitemap.xml"),
        media_type="text/plain",
    )


@app.get("/sites/{website_id}/llms.txt", include_in_schema=False)
async def serve_published_llms_txt(
    website_id: UUID,
    request: Request,
    db_store: DatabaseStore = Depends(get_db_store),
) -> Response:
    website = await db_store.get_website(str(website_id))
    if website is None:
        raise HTTPException(status_code=404, detail="Website not found.")
    origin = str(request.base_url).rstrip("/")
    return Response(
        content=build_llms_txt(website, base_origin=origin),
        media_type="text/plain; charset=utf-8",
    )


# ---------------------------------------------------------------------------
# Stage 3: Off-Page SEO, Multi-Format Content & Backlink Verification API
# ---------------------------------------------------------------------------


@app.post("/api/v1/seo-outreach/generate", response_model=list[SeoSiteSubmissionItem])
async def generate_seo_outreach_kits(
    payload: SeoOutreachGenerateRequest,
    generator: Optional[OutreachKitGenerator] = Depends(get_outreach_generator),
    http_client: httpx.AsyncClient = Depends(get_http_client),
    db_store: DatabaseStore = Depends(get_db_store),
    settings: Settings = Depends(get_settings),
) -> list[SeoSiteSubmissionItem]:
    try:
        return await generate_outreach_for_sites(
            payload=payload,
            db_store=db_store,
            settings=settings,
            generator=generator,
            http_client=http_client,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Stage 3 SEO outreach generation failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/v1/seo-outreach/submissions", response_model=list[SeoSiteSubmissionItem])
async def list_seo_outreach_submissions(
    run_id: Optional[UUID] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
    db_store: DatabaseStore = Depends(get_db_store),
) -> list[SeoSiteSubmissionItem]:
    return await db_store.list_seo_submissions(
        run_id=str(run_id) if run_id else None,
        limit=limit,
    )


@app.patch(
    "/api/v1/seo-outreach/submissions/{submission_id}",
    response_model=SeoSiteSubmissionItem,
)
async def update_seo_outreach_submission(
    submission_id: UUID,
    patch: SeoSubmissionUpdateRequest,
    db_store: DatabaseStore = Depends(get_db_store),
) -> SeoSiteSubmissionItem:
    item = await db_store.get_seo_submission(str(submission_id))
    if item is None:
        raise HTTPException(status_code=404, detail="SEO submission not found.")
    if patch.status is not None:
        item.status = patch.status
    if patch.published_url is not None:
        item.published_url = (
            validate_public_http_url(patch.published_url)
            if patch.published_url.strip()
            else None
        )
    if patch.notes is not None:
        item.notes = patch.notes
    item.updated_at = datetime.now(timezone.utc)
    await db_store.save_seo_submissions([item])
    return item


@app.post(
    "/api/v1/seo-outreach/submissions/{submission_id}/verify",
    response_model=SeoSiteSubmissionItem,
)
async def verify_seo_outreach_backlink(
    submission_id: UUID,
    payload: SeoVerifyBacklinkRequest,
    http_client: httpx.AsyncClient = Depends(get_http_client),
    db_store: DatabaseStore = Depends(get_db_store),
) -> SeoSiteSubmissionItem:
    item = await db_store.get_seo_submission(str(submission_id))
    if item is None:
        raise HTTPException(status_code=404, detail="SEO submission not found.")
    try:
        return await verify_published_backlink(
            submission=item,
            published_url=payload.published_url,
            http_client=http_client,
            db_store=db_store,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Could not fetch live URL for verification: {exc}",
        ) from exc


@app.delete("/api/v1/seo-outreach/submissions/{submission_id}")
async def delete_seo_outreach_submission(
    submission_id: UUID,
    db_store: DatabaseStore = Depends(get_db_store),
) -> dict[str, bool]:
    deleted = await db_store.delete_seo_submission(str(submission_id))
    if not deleted:
        raise HTTPException(status_code=404, detail="SEO submission not found.")
    return {"deleted": True}


@app.get("/api/v1/seo-outreach/export")
async def export_seo_outreach_csv_route(
    run_id: Optional[UUID] = Query(default=None),
    db_store: DatabaseStore = Depends(get_db_store),
) -> Response:
    items = await db_store.list_seo_submissions(
        run_id=str(run_id) if run_id else None,
        limit=200,
    )
    return Response(
        content=export_seo_submissions_csv(items),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="seo_outreach_kits.csv"'},
    )


@app.get("/sites/{website_id}/{page_slug}", include_in_schema=False)
async def serve_published_page(
    website_id: UUID,
    page_slug: str,
    db_store: DatabaseStore = Depends(get_db_store),
) -> HTMLResponse:
    website = await db_store.get_website(str(website_id))
    if website is None:
        raise HTTPException(status_code=404, detail="Website not found.")
    if page_slug in {"index", "index.html"}:
        page = next((p for p in website.pages if p.page_type == WebsitePageType.HOME), None)
    else:
        page = next(
            (
                p
                for p in website.pages
                if p.slug == page_slug and p.page_type not in (WebsitePageType.SERVICE, WebsitePageType.PRODUCT_CATEGORY)
            ),
            None,
        )
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found.")
    return HTMLResponse(content=page.full_html)


# Serve built React dashboard if present
if (FRONTEND_DIST_DIR / "assets").exists():
    app.mount(
        "/assets",
        StaticFiles(directory=str(FRONTEND_DIST_DIR / "assets")),
        name="frontend-assets",
    )


_NO_CACHE_HTML_HEADERS = {
    "Cache-Control": "no-store, no-cache, must-revalidate",
    "Pragma": "no-cache",
    "Expires": "0",
}


@app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
async def serve_dashboard() -> Response:
    index_file = FRONTEND_DIST_DIR / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file), headers=_NO_CACHE_HTML_HEADERS)
    return Response(
        content=(
            "<html><body style='font-family:sans-serif;padding:2rem'>"
            "<h2>Keyword Research Studio API</h2>"
            "<p>Backend is running. Build the frontend in <code>frontend/</code> or open "
            "<a href='/docs'>/docs</a>.</p></body></html>"
        ),
        media_type="text/html",
        headers=_NO_CACHE_HTML_HEADERS,
    )
