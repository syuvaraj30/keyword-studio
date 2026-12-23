"""FastAPI router for the Scratch-to-End AI Digital Marketing OS (/api/v1/marketing)."""

from __future__ import annotations

from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
import httpx

from app.ads.store import AdsStore
from app.config import Settings
from app.marketing.engine import (
    build_marketing_workspace,
    execute_marketing_skill,
    export_workspace_markdown,
    generate_aarrr_marketing_plan,
    list_all_skills,
    run_marketing_council_session,
)
from app.marketing.models import (
    CreateMarketingWorkspaceRequest,
    GeneratePlanRequest,
    MarketingSkillInfo,
    MarketingWorkspace,
    MarketingWorkspaceSummary,
    ProductMarketingContext,
    RunCouncilRequest,
    RunInternetIntelRequest,
    RunSkillRequest,
    UpdateTaskStatusRequest,
)
from app.marketing.store import MarketingStore
from app.marketing.web_intel import run_live_internet_intelligence
from app.storage.db import DatabaseStore

marketing_router = APIRouter(prefix="/api/v1/marketing", tags=["AI Marketing OS"])


def _get_settings() -> Settings:
    return Settings()


def _get_db(request: Request) -> DatabaseStore:
    db_store = getattr(request.app.state, "db_store", None)
    if db_store is None:
        settings = _get_settings()
        db_store = DatabaseStore(settings.database_url, cache_ttl_hours=settings.cache_ttl_hours)
        request.app.state.db_store = db_store
    return db_store


def _get_marketing_store(db_store: DatabaseStore = Depends(_get_db)) -> MarketingStore:
    return MarketingStore(db_store.db_path)


def _get_http(request: Request) -> httpx.AsyncClient:
    return request.app.state.http_client


@marketing_router.get("/skills", response_model=list[MarketingSkillInfo])
async def get_marketing_skills() -> list[MarketingSkillInfo]:
    """Return all 53 digital marketing skills organized by funnel stage."""
    return list_all_skills()


@marketing_router.get("/workspaces", response_model=list[MarketingWorkspaceSummary])
async def list_marketing_workspaces(
    store: MarketingStore = Depends(_get_marketing_store),
) -> list[MarketingWorkspaceSummary]:
    return await store.list_workspaces()


@marketing_router.post("/workspaces", response_model=MarketingWorkspace)
async def create_marketing_workspace(
    payload: CreateMarketingWorkspaceRequest,
    settings: Settings = Depends(_get_settings),
    db_store: DatabaseStore = Depends(_get_db),
    store: MarketingStore = Depends(_get_marketing_store),
    http_client: httpx.AsyncClient = Depends(_get_http),
) -> MarketingWorkspace:
    linked_run = None
    if payload.linked_run_id:
        linked_run = await db_store.get_run(payload.linked_run_id)
    linked_campaign = None
    if payload.linked_campaign_id:
        linked_campaign = await AdsStore(db_store.db_path).get_campaign(payload.linked_campaign_id)

    ws = await build_marketing_workspace(
        request=payload,
        settings=settings,
        http_client=http_client,
        linked_run=linked_run,
        linked_campaign=linked_campaign,
    )
    await store.save_workspace(ws)
    return ws


@marketing_router.get("/workspaces/{workspace_id}", response_model=MarketingWorkspace)
async def get_marketing_workspace(
    workspace_id: UUID,
    store: MarketingStore = Depends(_get_marketing_store),
) -> MarketingWorkspace:
    ws = await store.get_workspace(str(workspace_id))
    if ws is None:
        raise HTTPException(status_code=404, detail="Marketing workspace not found.")
    return ws


@marketing_router.put("/workspaces/{workspace_id}/context", response_model=MarketingWorkspace)
async def update_marketing_context(
    workspace_id: UUID,
    context: ProductMarketingContext,
    store: MarketingStore = Depends(_get_marketing_store),
) -> MarketingWorkspace:
    ws = await store.get_workspace(str(workspace_id))
    if ws is None:
        raise HTTPException(status_code=404, detail="Marketing workspace not found.")
    ws.context = context
    await store.save_workspace(ws)
    return ws


@marketing_router.delete("/workspaces/{workspace_id}")
async def delete_marketing_workspace(
    workspace_id: UUID,
    store: MarketingStore = Depends(_get_marketing_store),
) -> dict[str, bool]:
    deleted = await store.delete_workspace(str(workspace_id))
    if not deleted:
        raise HTTPException(status_code=404, detail="Marketing workspace not found.")
    return {"deleted": True}


@marketing_router.post("/workspaces/{workspace_id}/generate-plan", response_model=MarketingWorkspace)
async def generate_marketing_plan_route(
    workspace_id: UUID,
    payload: Optional[GeneratePlanRequest] = None,
    settings: Settings = Depends(_get_settings),
    store: MarketingStore = Depends(_get_marketing_store),
) -> MarketingWorkspace:
    ws = await store.get_workspace(str(workspace_id))
    if ws is None:
        raise HTTPException(status_code=404, detail="Marketing workspace not found.")
    ws = await generate_aarrr_marketing_plan(
        workspace=ws,
        focus_notes=payload.focus_notes if payload else "",
        settings=settings,
    )
    await store.save_workspace(ws)
    return ws


@marketing_router.post("/workspaces/{workspace_id}/council", response_model=MarketingWorkspace)
async def run_marketing_council_route(
    workspace_id: UUID,
    payload: RunCouncilRequest,
    settings: Settings = Depends(_get_settings),
    store: MarketingStore = Depends(_get_marketing_store),
) -> MarketingWorkspace:
    ws = await store.get_workspace(str(workspace_id))
    if ws is None:
        raise HTTPException(status_code=404, detail="Marketing workspace not found.")
    ws = await run_marketing_council_session(
        workspace=ws,
        question=payload.question,
        settings=settings,
    )
    await store.save_workspace(ws)
    return ws


@marketing_router.post("/workspaces/{workspace_id}/run-skill", response_model=MarketingWorkspace)
async def run_marketing_skill_route(
    workspace_id: UUID,
    payload: RunSkillRequest,
    settings: Settings = Depends(_get_settings),
    store: MarketingStore = Depends(_get_marketing_store),
) -> MarketingWorkspace:
    ws = await store.get_workspace(str(workspace_id))
    if ws is None:
        raise HTTPException(status_code=404, detail="Marketing workspace not found.")
    try:
        ws = await execute_marketing_skill(
            workspace=ws,
            skill_slug=payload.skill_slug,
            user_goal=payload.user_goal,
            extra_context=payload.extra_context,
            settings=settings,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await store.save_workspace(ws)
    return ws


@marketing_router.patch("/workspaces/{workspace_id}/tasks/{task_id}", response_model=MarketingWorkspace)
async def update_marketing_task_status(
    workspace_id: UUID,
    task_id: str,
    payload: UpdateTaskStatusRequest,
    store: MarketingStore = Depends(_get_marketing_store),
) -> MarketingWorkspace:
    ws = await store.get_workspace(str(workspace_id))
    if ws is None:
        raise HTTPException(status_code=404, detail="Marketing workspace not found.")
    found = False
    for task in ws.funnel_tasks:
        if task.task_id == task_id:
            task.status = payload.status
            found = True
            break
    if not found:
        raise HTTPException(status_code=404, detail="Funnel task not found.")
    await store.save_workspace(ws)
    return ws


@marketing_router.post("/workspaces/{workspace_id}/internet-intel", response_model=MarketingWorkspace)
async def run_marketing_internet_intel(
    workspace_id: UUID,
    payload: Optional[RunInternetIntelRequest] = None,
    settings: Settings = Depends(_get_settings),
    store: MarketingStore = Depends(_get_marketing_store),
    http_client: httpx.AsyncClient = Depends(_get_http),
) -> MarketingWorkspace:
    ws = await store.get_workspace(str(workspace_id))
    if ws is None:
        raise HTTPException(status_code=404, detail="Marketing workspace not found.")

    comp_urls = (payload.competitor_urls if payload and payload.competitor_urls else ws.context.competitor_urls)
    if payload and payload.competitor_urls:
        ws.context.competitor_urls = payload.competitor_urls
    intel = await run_live_internet_intelligence(
        context=ws.context,
        competitor_urls=comp_urls,
        research_focus=payload.research_focus if payload else "",
        settings=settings,
        http_client=http_client,
    )
    ws.internet_intel = intel
    await store.save_workspace(ws)
    return ws


@marketing_router.post("/workspaces/{workspace_id}/apply-intel", response_model=MarketingWorkspace)
async def apply_internet_intel_to_context(
    workspace_id: UUID,
    store: MarketingStore = Depends(_get_marketing_store),
) -> MarketingWorkspace:
    ws = await store.get_workspace(str(workspace_id))
    if ws is None:
        raise HTTPException(status_code=404, detail="Marketing workspace not found.")
    if ws.internet_intel is None:
        raise HTTPException(status_code=400, detail="Run Live Internet Intelligence first.")
    ii = ws.internet_intel
    if ii.competitors:
        ws.context.competitor_alternatives = [
            f"{c.name} ({c.url})" if c.url else c.name for c in ii.competitors
        ]
    if ii.winning_opportunities:
        merged_diff = list(dict.fromkeys([*ws.context.unique_differentiators, *ii.winning_opportunities[:3]]))
        ws.context.unique_differentiators = merged_diff[:6]
    await store.save_workspace(ws)
    return ws


@marketing_router.get("/workspaces/{workspace_id}/export")
async def export_marketing_playbook(
    workspace_id: UUID,
    format: Literal["pdf", "xlsx", "md"] = Query(default="md"),
    store: MarketingStore = Depends(_get_marketing_store),
) -> Response:
    ws = await store.get_workspace(str(workspace_id))
    if ws is None:
        raise HTTPException(status_code=404, detail="Marketing workspace not found.")
    safe_biz = "_".join(
        "".join(c if c.isalnum() or c in "-_ " else " " for c in ws.context.business_name).split()
    )[:50] or "Business_Growth"
    if format == "pdf":
        from app.storage.export_pdf import export_marketing_pdf

        return Response(
            content=export_marketing_pdf(ws),
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{safe_biz}_Growth_Plan.pdf"'},
        )
    if format == "xlsx":
        from app.storage.export_excel import export_marketing_excel

        return Response(
            content=export_marketing_excel(ws),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{safe_biz}_Growth_Plan.xlsx"'},
        )
    md = export_workspace_markdown(ws)
    safe_slug = "".join(c.lower() if c.isalnum() else "-" for c in ws.context.business_name).strip("-") or "playbook"
    return Response(
        content=md,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_slug}_marketing_playbook.md"'},
    )
