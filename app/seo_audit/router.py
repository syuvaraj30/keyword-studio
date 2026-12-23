"""FastAPI router for the full-site SEO Audit engine."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import logging
from typing import Literal, Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
import httpx

from app.config import Settings
from app.seo_audit.ai_synthesis import synthesize_seo_audit
from app.seo_audit.analyzer import run_deterministic_seo_audit
from app.seo_audit.report_export import (
    render_seo_audit_visual_html,
    resolve_audit_business_name,
)
from app.seo_audit.models import (
    SeoAuditJobStatus,
    SeoAuditRequest,
    SeoAuditResult,
    SeoAuditSummaryItem,
)
from app.seo_audit.store import SeoAuditStore
from app.seo_outreach.service import validate_public_http_url
from app.storage.db import DatabaseStore

logger = logging.getLogger(__name__)

seo_audit_router = APIRouter(prefix="/api/v1/seo-audit", tags=["SEO Audit"])


def _get_settings() -> Settings:
    return Settings()


def _get_db(request: Request) -> DatabaseStore:
    db_store = getattr(request.app.state, "db_store", None)
    if db_store is None:
        settings = _get_settings()
        db_store = DatabaseStore(settings.database_url, cache_ttl_hours=settings.cache_ttl_hours)
        request.app.state.db_store = db_store
    return db_store


def _get_audit_store(db_store: DatabaseStore = Depends(_get_db)) -> SeoAuditStore:
    return SeoAuditStore(db_store.db_path)


def _get_http_client(request: Request) -> httpx.AsyncClient:
    return request.app.state.http_client


def _render_markdown_report(audit: SeoAuditResult) -> str:
    lines = [
        f"# Full SEO Audit Report — {audit.domain}",
        "",
        f"- **Audited URL:** {audit.url}",
        f"- **Audit Date:** {audit.audited_at}",
        f"- **SEO Health Score:** {audit.health_score}/100 ({audit.health_grade})",
        f"- **Detected Business Type:** {audit.business_type}",
        f"- **Pages Crawled:** {audit.pages_crawled}{' (partial)' if audit.crawl_truncated else ''}",
        "",
        "## Executive Verdict",
        audit.executive_verdict,
        "",
        f"**Single Biggest Lever:** {audit.biggest_lever}",
        "",
        "## Weighted Score Breakdown",
        "| Category | Weight | Score | Weighted Points |",
        "|---|---:|---:|---:|",
    ]
    for c in audit.categories:
        lines.append(f"| {c.name} | {c.weight}% | {c.score}/100 | {c.weighted_points} |")

    lines.extend([
        "",
        "## E-E-A-T Breakdown",
        f"- **Overall E-E-A-T:** {audit.eeat.overall_eeat}/100 "
        f"(Experience {audit.eeat.experience}, Expertise {audit.eeat.expertise}, "
        f"Authoritativeness {audit.eeat.authoritativeness}, Trustworthiness {audit.eeat.trustworthiness})",
        "",
        "## Prioritized Action Plan",
    ])
    for item in audit.action_plan:
        lines.append(
            f"- **[{item.priority}] {item.phase} — {item.title}** "
            f"(Surface: {item.surface}, Effort: {item.effort}): {item.action} "
            f"_Verify: {item.verify_check}_"
        )

    lines.extend(["", "## Category Findings"])
    for c in audit.categories:
        lines.append(f"### {c.name} ({c.score}/100)")
        if not c.findings:
            lines.append("- No issues flagged in this category.")
        for f in c.findings:
            lines.append(
                f"- **[{f.severity}] {f.title}**: {f.description} -> *Fix:* {f.recommendation}"
            )
    if audit.limitations:
        lines.extend(["", "## Coverage & Limitations", *[f"- {lim}" for lim in audit.limitations]])
    return "\n".join(lines)


@seo_audit_router.post("/jobs", response_model=SeoAuditJobStatus)
async def start_seo_audit_job(
    payload: SeoAuditRequest,
    request: Request,
    settings: Settings = Depends(_get_settings),
    store: SeoAuditStore = Depends(_get_audit_store),
    http_client: httpx.AsyncClient = Depends(_get_http_client),
) -> SeoAuditJobStatus:
    try:
        validate_public_http_url(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    job_id = str(uuid4())
    now = datetime.now(timezone.utc).isoformat()
    job = SeoAuditJobStatus(
        job_id=job_id,
        status="queued",
        stage="queued",
        progress=0,
        message="Queued SEO audit...",
        created_at=now,
        updated_at=now,
    )
    audit_jobs: dict[str, SeoAuditJobStatus] = request.app.state.setdefault("seo_audit_jobs", {}) if hasattr(request.app.state, "setdefault") else getattr(request.app.state, "seo_audit_jobs", None)
    if audit_jobs is None:
        audit_jobs = {}
        request.app.state.seo_audit_jobs = audit_jobs
    audit_jobs[job_id] = job

    async def _progress(stage: str, progress: int, message: str) -> None:
        job.status = "running"
        job.stage = stage
        job.progress = progress
        job.message = message
        job.updated_at = datetime.now(timezone.utc).isoformat()

    async def _runner() -> None:
        try:
            await _progress("transport", 5, "Validating URL & starting SEO audit...")
            raw = await run_deterministic_seo_audit(
                url=payload.url,
                max_pages=payload.max_pages,
                http_client=http_client,
                business_name=payload.business_name,
                target_keywords=payload.target_keywords,
                progress_callback=_progress,
            )
            await _progress("ai_synthesis", 85, "Synthesizing E-E-A-T, Action Plan & Fix Kit...")
            result = await synthesize_seo_audit(
                raw_audit=raw,
                settings=settings,
                run_id=payload.run_id,
                include_ai_synthesis=payload.include_ai_synthesis,
            )
            await store.save_audit(result)
            job.status = "completed"
            job.stage = "completed"
            job.progress = 100
            job.message = f"Audit complete — Health Score {result.health_score}/100 ({result.pages_crawled} pages)"
            job.audit_id = result.audit_id
            job.result = result
            job.updated_at = datetime.now(timezone.utc).isoformat()
        except Exception as exc:
            logger.exception("SEO audit job %s failed", job_id)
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


@seo_audit_router.get("/jobs/{job_id}", response_model=SeoAuditJobStatus)
async def get_seo_audit_job(job_id: str, request: Request) -> SeoAuditJobStatus:
    audit_jobs: dict[str, SeoAuditJobStatus] = getattr(request.app.state, "seo_audit_jobs", {})
    job = audit_jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="SEO audit job not found.")
    return job


@seo_audit_router.get("/audits", response_model=list[SeoAuditSummaryItem])
async def list_seo_audits(
    run_id: Optional[str] = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    store: SeoAuditStore = Depends(_get_audit_store),
) -> list[SeoAuditSummaryItem]:
    return await store.list_audits(run_id=run_id, limit=limit)


@seo_audit_router.get("/audits/{audit_id}", response_model=SeoAuditResult)
async def get_seo_audit_detail(
    audit_id: UUID,
    store: SeoAuditStore = Depends(_get_audit_store),
) -> SeoAuditResult:
    audit = await store.get_audit(str(audit_id))
    if audit is None:
        raise HTTPException(status_code=404, detail="SEO audit not found.")
    return audit


@seo_audit_router.delete("/audits/{audit_id}")
async def delete_seo_audit(
    audit_id: UUID,
    store: SeoAuditStore = Depends(_get_audit_store),
) -> dict[str, bool]:
    deleted = await store.delete_audit(str(audit_id))
    if not deleted:
        raise HTTPException(status_code=404, detail="SEO audit not found.")
    return {"deleted": True}


@seo_audit_router.get("/audits/{audit_id}/export")
async def export_seo_audit(
    audit_id: UUID,
    format: Literal["pdf", "html", "xlsx", "md", "json"] = Query(default="pdf"),
    store: SeoAuditStore = Depends(_get_audit_store),
    db_store: DatabaseStore = Depends(_get_db),
) -> Response:
    audit = await store.get_audit(str(audit_id))
    if audit is None:
        raise HTTPException(status_code=404, detail="SEO audit not found.")
    run_biz_name: Optional[str] = None
    if audit.run_id:
        try:
            linked_run = await db_store.get_run(audit.run_id)
            if linked_run:
                run_biz_name = linked_run.business_name
        except Exception:
            run_biz_name = None

    biz_name = resolve_audit_business_name(audit, run_biz_name)
    safe_biz = "_".join(
        "".join(c if c.isalnum() or c in "-_ " else " " for c in biz_name).split()
    )[:50] or "Business_SEO"

    if format == "pdf":
        from app.storage.export_pdf import export_seo_audit_pdf

        return Response(
            content=export_seo_audit_pdf(audit, business_name=biz_name),
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{safe_biz}_SEO_Report.pdf"'},
        )
    if format == "xlsx":
        from app.storage.export_excel import export_seo_audit_excel

        return Response(
            content=export_seo_audit_excel(audit, business_name=biz_name),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{safe_biz}_SEO_Report.xlsx"'},
        )
    if format == "html":
        return Response(
            content=render_seo_audit_visual_html(audit, business_name=biz_name),
            media_type="text/html; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{safe_biz}_SEO_Report.html"'},
        )
    if format == "json":
        return Response(
            content=audit.model_dump_json(indent=2),
            media_type="application/json; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{safe_biz}_audit_data.json"'},
        )
    return Response(
        content=_render_markdown_report(audit),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_biz}_SEO_Report.md"'},
    )
