"""Authorized CMS/Webhook publishing and Stage 3 CSV/HTML campaign report exports."""

from __future__ import annotations

import base64
import csv
from datetime import datetime, timezone
import html
import io
from typing import Optional

import httpx

from app.seo_outreach.models import (
    AuthorizedPublishRequest,
    CampaignWorkspaceState,
    ContentAssetRecord,
    OutreachLifecycleStatus,
    OutreachPublishRecord,
)
from app.seo_outreach.service import validate_public_http_url


async def execute_authorized_publish(
    *,
    req: AuthorizedPublishRequest,
    outreach: OutreachPublishRecord,
    asset: ContentAssetRecord,
    http_client: httpx.AsyncClient,
) -> OutreachPublishRecord:
    """Publish content strictly to user-authorized WordPress REST API or Webhook endpoints."""
    safe_endpoint = validate_public_http_url(req.endpoint_url)
    now = datetime.now(timezone.utc)

    if req.mode == "wordpress":
        if not req.username or not req.application_password:
            raise ValueError("WordPress publishing requires both username and Application Password.")
        token = base64.b64encode(
            f"{req.username}:{req.application_password}".encode("utf-8")
        ).decode("ascii")
        wp_base = safe_endpoint.rstrip("/")
        api_url = (
            wp_base
            if wp_base.endswith("/wp-json/wp/v2/posts")
            else f"{wp_base}/wp-json/wp/v2/posts"
        )
        wp_html = (
            f"<p>{html.escape(asset.meta_description)}</p>"
            f"<div>{asset.body_content}</div>"
            f'<p><a href="{html.escape(asset.destination_url, quote=True)}">{html.escape(asset.suggested_anchor_text)}</a></p>'
            f"<hr/><p><em>{html.escape(asset.short_bio)}</em></p>"
        )
        resp = await http_client.post(
            api_url,
            json={
                "title": asset.headline,
                "content": wp_html,
                "status": "publish",
                "excerpt": asset.meta_description,
            },
            headers={
                "Authorization": f"Basic {token}",
                "Content-Type": "application/json",
            },
            timeout=12.0,
        )
        resp.raise_for_status()
        data = resp.json()
        outreach.publishing_method = "WordPress publishing"
        outreach.status = OutreachLifecycleStatus.PUBLISHED
        outreach.published_url = data.get("link") or outreach.published_url
        outreach.external_post_id = str(data.get("id") or "")
        outreach.api_response_note = f"Published via WordPress REST API (post ID {outreach.external_post_id})."
        outreach.updated_at = now
        return outreach

    # Authorized Webhook / Make / Zapier / Custom API
    headers = {"Content-Type": "application/json"}
    if req.bearer_token:
        headers["Authorization"] = f"Bearer {req.bearer_token}"

    resp = await http_client.post(
        safe_endpoint,
        json={
            "campaign_id": str(outreach.campaign_id),
            "prospect_id": str(outreach.prospect_id),
            "website_name": outreach.website_name,
            "content_format": asset.content_format,
            "headline": asset.headline,
            "body_content": asset.body_content,
            "short_bio": asset.short_bio,
            "anchor_text": asset.suggested_anchor_text,
            "destination_url": asset.destination_url,
            "image_prompt": asset.image_prompt,
            "image_caption": asset.image_caption,
            "alt_text": asset.alt_text,
        },
        headers=headers,
        timeout=12.0,
    )
    resp.raise_for_status()
    resp_data = {}
    try:
        resp_data = resp.json()
    except Exception:
        resp_data = {}

    outreach.publishing_method = "Authorized API"
    outreach.status = OutreachLifecycleStatus.PUBLISHED
    if isinstance(resp_data, dict) and resp_data.get("published_url"):
        outreach.published_url = str(resp_data["published_url"])
    if isinstance(resp_data, dict) and resp_data.get("id"):
        outreach.external_post_id = str(resp_data["id"])
    outreach.api_response_note = f"Sent via authorized API/webhook (HTTP {resp.status_code})."
    outreach.updated_at = now
    return outreach


def export_prospects_csv(workspace: CampaignWorkspaceState) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(
        [
            "website_name",
            "website_url",
            "opportunity_category",
            "discovery_source",
            "discovered_verified",
            "publishing_method",
            "status",
            "demo_quality_score_out_of_100",
            "demo_classification",
            "estimated_da_demo",
            "reason_for_recommendation",
        ]
    )
    for p in workspace.prospects:
        w.writerow(
            [
                p.website_name,
                p.website_url,
                p.opportunity_category,
                p.discovery_source,
                p.discovered_verified,
                p.publishing_method,
                p.status.value,
                p.assessment.total_score if p.assessment else p.estimated_opportunity_score,
                p.assessment.classification if p.assessment else "Pending",
                p.assessment.estimated_domain_authority if p.assessment else "",
                p.reason_for_recommendation,
            ]
        )
    return "\ufeff" + buf.getvalue()


def export_content_assets_csv(workspace: CampaignWorkspaceState) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(
        [
            "website_name",
            "content_format",
            "headline",
            "suggested_anchor_text",
            "destination_url",
            "short_bio",
            "meta_description",
            "image_prompt",
            "image_caption",
            "alt_text",
            "approved",
            "body_content",
            "publishing_instructions",
        ]
    )
    for a in workspace.content_assets:
        w.writerow(
            [
                a.website_name,
                a.content_format,
                a.headline,
                a.suggested_anchor_text,
                a.destination_url,
                a.short_bio,
                a.meta_description,
                a.image_prompt,
                a.image_caption,
                a.alt_text,
                a.approved,
                a.body_content,
                a.publishing_instructions,
            ]
        )
    return "\ufeff" + buf.getvalue()


def export_campaign_report_csv(workspace: CampaignWorkspaceState) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    c = workspace.campaign
    s = workspace.summary
    w.writerow(["AI BACKLINK INTELLIGENCE & ACQUISITION CAMPAIGN REPORT"])
    w.writerow(["Business Name", c.business_name])
    w.writerow(["Website URL", c.website_url])
    w.writerow(["Category", c.business_category])
    w.writerow(["Country", c.target_country])
    w.writerow(["Demo Mode", "YES (Contains DEMO / AI-ESTIMATED figures)" if c.is_demo else "NO (Live workspace; scores remain DEMO / AI-ESTIMATED)"])
    w.writerow(["Total Prospects", s.total_prospects])
    w.writerow(["Qualified Prospects", s.qualified_prospects])
    w.writerow(["AI Content Kits", s.ai_content_kits_generated])
    w.writerow(["Published Backlinks", s.published_backlinks])
    w.writerow(["Verified Backlinks", s.verified_backlinks])
    w.writerow(["Lost Backlinks", s.lost_backlinks])
    w.writerow(["Avg Opportunity Score (DEMO / AI-ESTIMATED)", s.avg_opportunity_score])
    w.writerow([])

    w.writerow(["VERIFIED & MONITORED BACKLINKS"])
    w.writerow(
        [
            "website_name",
            "published_url",
            "target_url",
            "observed_destination_url",
            "extracted_anchor_text",
            "http_status",
            "link_type",
            "verification_status",
            "canonical_url",
            "indexable_indicator",
            "has_changed",
            "change_summary",
            "last_checked_at",
        ]
    )
    for b in workspace.backlinks:
        w.writerow(
            [
                b.website_name,
                b.published_url,
                b.target_url,
                b.observed_destination_url or "",
                b.extracted_anchor_text or "",
                b.http_status if b.http_status is not None else "",
                b.link_type,
                b.verification_status.value,
                b.canonical_url or "",
                b.indexable_indicator,
                b.has_changed,
                b.change_summary,
                b.last_checked_at.isoformat(),
            ]
        )
    return "\ufeff" + buf.getvalue()


def export_campaign_report_html(workspace: CampaignWorkspaceState) -> str:
    esc = html.escape
    c = workspace.campaign
    s = workspace.summary
    demo_banner = (
        '<div style="background:#fef3c7;border:1px solid #f59e0b;padding:12px 16px;border-radius:8px;margin-bottom:20px;">'
        "<strong>DEMO / AI-ESTIMATED NOTICE:</strong> Quality scores, opportunity scores, and competitor/prospect suggestions marked AI/DEMO are illustrative estimates—not third-party Ahrefs/Semrush/DataForSEO metrics. Live backlink verifications come strictly from backend HTTP/HTML checks."
        "</div>"
    )
    bl_rows = "".join(
        f"<tr><td>{esc(b.website_name)}</td><td>{esc(b.published_url)}</td>"
        f"<td>{esc(b.extracted_anchor_text or '—')}</td><td>{b.http_status or '—'}</td>"
        f"<td>{esc(b.link_type)}</td><td><strong>{esc(b.verification_status.value)}</strong></td>"
        f"<td>{esc(b.last_checked_at.strftime('%Y-%m-%d %H:%M'))}</td></tr>"
        for b in workspace.backlinks
    ) or '<tr><td colspan="7">No backlinks verified yet.</td></tr>'

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>Backlink Campaign Report - {esc(c.business_name)}</title>
  <style>
    body {{ font-family: system-ui, -apple-system, sans-serif; color: #0f172a; max-width: 1080px; margin: 2rem auto; padding: 0 1.25rem; line-height: 1.55; }}
    .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; margin: 1.25rem 0; }}
    .kpi {{ border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px; background: #f8fafc; }}
    .kpi span {{ display: block; font-size: 12px; color: #475569; }}
    .kpi strong {{ font-size: 22px; }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 1rem; font-size: 13px; }}
    th, td {{ border-bottom: 1px solid #e2e8f0; padding: 8px; text-align: left; }}
    th {{ background: #f1f5f9; }}
  </style>
</head>
<body>
  <h1>AI Backlink Campaign Report: {esc(c.business_name)}</h1>
  <p>{esc(c.website_url)} &bull; {esc(c.business_category)} &bull; {esc(c.target_country)}</p>
  {demo_banner}
  <div class="kpis">
    <div class="kpi"><span>Total Prospects</span><strong>{s.total_prospects}</strong></div>
    <div class="kpi"><span>Qualified Prospects</span><strong>{s.qualified_prospects}</strong></div>
    <div class="kpi"><span>AI Content Kits</span><strong>{s.ai_content_kits_generated}</strong></div>
    <div class="kpi"><span>Verified Backlinks</span><strong>{s.verified_backlinks}</strong></div>
    <div class="kpi"><span>Lost Backlinks</span><strong>{s.lost_backlinks}</strong></div>
    <div class="kpi"><span>Avg Score (DEMO / AI)</span><strong>{s.avg_opportunity_score}/100</strong></div>
  </div>
  <h2>Verified &amp; Monitored Backlinks</h2>
  <table>
    <thead><tr><th>Site</th><th>Published URL</th><th>Anchor Text</th><th>HTTP</th><th>Link Type</th><th>Status</th><th>Last Checked</th></tr></thead>
    <tbody>{bl_rows}</tbody>
  </table>
</body>
</html>
"""
