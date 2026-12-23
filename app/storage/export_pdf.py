"""Clean, visual, non-marketer-friendly PDF report generators using ReportLab."""

from __future__ import annotations

import html
import io
from collections import Counter
from datetime import datetime, timezone
from typing import Optional

from reportlab.graphics.charts.piecharts import Pie
from reportlab.graphics.shapes import Circle, Drawing, Line, Rect, String, Wedge
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.decision_report import build_decision_report
from app.marketing.models import MarketingWorkspace
from app.models import KeywordSearchOutput, RecommendedChannel, SearchIntent
from app.seo_audit.models import SeoAuditResult
from app.seo_audit.report_export import (
    _plain_category,
    _plain_category_short,
    resolve_audit_business_name,
)

# Color Palette
_NAVY = colors.HexColor("#1E1B4B")
_INDIGO = colors.HexColor("#4F46E5")
_INDIGO_SOFT = colors.HexColor("#EEF2FF")
_EMERALD = colors.HexColor("#059669")
_EMERALD_SOFT = colors.HexColor("#ECFDF5")
_AMBER = colors.HexColor("#D97706")
_AMBER_SOFT = colors.HexColor("#FFFBEB")
_ROSE = colors.HexColor("#E11D48")
_ROSE_SOFT = colors.HexColor("#FFF1F2")
_SKY = colors.HexColor("#0284C7")
_PURPLE = colors.HexColor("#7C3AED")
_SLATE_900 = colors.HexColor("#0F172A")
_SLATE_700 = colors.HexColor("#334155")
_SLATE_500 = colors.HexColor("#64748B")
_SLATE_200 = colors.HexColor("#E2E8F0")
_SLATE_50 = colors.HexColor("#F8FAFC")

_PAGE_W, _PAGE_H = A4
_CONTENT_W = _PAGE_W - 72  # 36pt left + 36pt right margins

_INTENT_PLAIN: dict[SearchIntent, str] = {
    SearchIntent.TRANSACTIONAL: "Ready to Buy / Book Now",
    SearchIntent.COMMERCIAL: "Comparing Options & Prices",
    SearchIntent.INFORMATIONAL: "Asking Questions / Researching",
    SearchIntent.NAVIGATIONAL: "Looking for a Specific Brand",
}

_CHANNEL_PLAIN: dict[RecommendedChannel, str] = {
    RecommendedChannel.SEO_SERVICE_PAGE: "Core Service / Product Page",
    RecommendedChannel.BOTH: "Priority Pillar + Paid Ads",
    RecommendedChannel.GOOGLE_ADS: "High-Intent Ad / Sales Page",
    RecommendedChannel.SEO_BLOG: "Helpful Blog / FAQ Guide",
}


def _safe_text(val: object) -> str:
    """Escape XML entities and normalize WinAnsi-unsafe symbols for ReportLab Type1 Helvetica."""
    s = str(val or "")
    s = (
        s.replace("\u2014", " - ")
        .replace("\u2013", "-")
        .replace("\u2022", "-")
        .replace("\u2192", "->")
        .replace("\u20b9", "INR ")
        .replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
    )
    return html.escape(s)


def _score_palette(score: int) -> tuple[colors.Color, colors.Color, str]:
    if score >= 80:
        return (_EMERALD, _EMERALD_SOFT, "Strong (Healthy)")
    if score >= 60:
        return (_INDIGO, _INDIGO_SOFT, "Good (Minor Fixes)")
    if score >= 40:
        return (_AMBER, _AMBER_SOFT, "Needs Attention")
    return (_ROSE, _ROSE_SOFT, "Needs Urgent Fix")


def _make_styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "h2": ParagraphStyle(
            "PdfH2",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=13,
            leading=17,
            textColor=_SLATE_900,
            spaceBefore=12,
            spaceAfter=4,
        ),
        "lead": ParagraphStyle(
            "PdfLead",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.5,
            leading=13,
            textColor=_SLATE_500,
            spaceAfter=8,
        ),
        "body": ParagraphStyle(
            "PdfBody",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.5,
            leading=13.5,
            textColor=_SLATE_700,
        ),
        "bold": ParagraphStyle(
            "PdfBold",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=9.5,
            leading=13,
            textColor=_SLATE_900,
        ),
        "small": ParagraphStyle(
            "PdfSmall",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.5,
            leading=11.5,
            textColor=_SLATE_700,
        ),
        "th": ParagraphStyle(
            "PdfTh",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.5,
            leading=11,
            textColor=colors.white,
        ),
        "kpi_title": ParagraphStyle(
            "PdfKpiTitle",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
            alignment=1,
            textColor=_INDIGO,
        ),
        "kpi_val": ParagraphStyle(
            "PdfKpiVal",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=16,
            leading=20,
            alignment=1,
            textColor=_SLATE_900,
        ),
        "kpi_sub": ParagraphStyle(
            "PdfKpiSub",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=7.8,
            leading=10,
            alignment=1,
            textColor=_SLATE_500,
        ),
    }


def _hero_banner_flowable(
    *,
    business_name: str,
    title: str,
    subtitle: str,
    intro: str,
    score: Optional[int] = None,
    score_label: Optional[str] = None,
) -> Drawing:
    """Create a crisp vector hero header banner, with optional circular score gauge."""
    h = 98
    d = Drawing(_CONTENT_W, h)
    d.add(Rect(0, 0, _CONTENT_W, h, rx=10, ry=10, fillColor=_NAVY, strokeColor=None))

    text_max_w = _CONTENT_W - (128 if score is not None else 32)
    d.add(
        String(
            18,
            h - 22,
            _safe_text(title.upper())[:70],
            fontName="Helvetica-Bold",
            fontSize=8.5,
            fillColor=colors.HexColor("#C7D2FE"),
        )
    )
    d.add(
        String(
            18,
            h - 44,
            _safe_text(business_name)[:42],
            fontName="Helvetica-Bold",
            fontSize=18,
            fillColor=colors.white,
        )
    )
    d.add(
        String(
            18,
            h - 62,
            _safe_text(subtitle)[:90],
            fontName="Helvetica",
            fontSize=9,
            fillColor=colors.HexColor("#E0E7FF"),
        )
    )
    # Trim intro cleanly onto 1-2 lines if needed
    intro_clean = intro.replace("\n", " ").strip()
    if len(intro_clean) > 95 and text_max_w < 430:
        intro_clean = intro_clean[:92].rsplit(" ", 1)[0] + "..."
    elif len(intro_clean) > 115:
        intro_clean = intro_clean[:112].rsplit(" ", 1)[0] + "..."
    d.add(
        String(
            18,
            18,
            _safe_text(intro_clean),
            fontName="Helvetica",
            fontSize=8.5,
            fillColor=colors.HexColor("#CBD5E1"),
        )
    )

    if score is not None:
        cx = _CONTENT_W - 56
        cy = h / 2.0 + 3
        r_outer = 34
        r_inner = 25
        bar_col, _, _ = _score_palette(score)
        d.add(Circle(cx, cy, r_outer, fillColor=colors.HexColor("#312E81"), strokeColor=None))
        # Arc from 90 deg clockwise by score%
        clamped = max(1, min(100, score))
        sweep = 360.0 * (clamped / 100.0)
        start_angle = 90.0 - sweep
        d.add(
            Wedge(
                cx,
                cy,
                r_outer,
                start_angle,
                90.0,
                fillColor=bar_col,
                strokeColor=None,
            )
        )
        d.add(Circle(cx, cy, r_inner, fillColor=_NAVY, strokeColor=None))
        d.add(
            String(
                cx,
                cy - 4,
                f"{score}",
                fontName="Helvetica-Bold",
                fontSize=15,
                fillColor=colors.white,
                textAnchor="middle",
            )
        )
        d.add(
            String(
                cx,
                cy - 14,
                "/ 100",
                fontName="Helvetica",
                fontSize=7,
                fillColor=colors.HexColor("#C7D2FE"),
                textAnchor="middle",
            )
        )
        if score_label:
            d.add(
                String(
                    cx,
                    7,
                    _safe_text(score_label)[:24],
                    fontName="Helvetica-Bold",
                    fontSize=7.5,
                    fillColor=colors.HexColor("#A7F3D0"),
                    textAnchor="middle",
                )
            )

    return d


def _horizontal_bars_drawing(
    items: list[tuple[str, int]],
    *,
    target_line: Optional[int] = 80,
) -> Drawing:
    """Render crisp, labeled horizontal 0-100 progress bars with optional target line."""
    row_h = 26
    top_pad = 18
    bottom_pad = 16
    h = top_pad + bottom_pad + len(items) * row_h
    d = Drawing(_CONTENT_W, h)

    label_w = 148
    score_w = 56
    bar_x = label_w + 8
    bar_w = _CONTENT_W - label_w - score_w - 16

    # Background card
    d.add(Rect(0, 0, _CONTENT_W, h, rx=8, ry=8, fillColor=_SLATE_50, strokeColor=_SLATE_200, strokeWidth=0.75))

    if target_line is not None:
        tx = bar_x + (target_line / 100.0) * bar_w
        d.add(
            Line(
                tx,
                bottom_pad - 2,
                tx,
                h - top_pad + 6,
                strokeColor=_AMBER,
                strokeWidth=1,
                strokeDashArray=[3, 3],
            )
        )
        d.add(
            String(
                tx,
                h - 11,
                f"Goal: {target_line}",
                fontName="Helvetica-Bold",
                fontSize=7.5,
                fillColor=_AMBER,
                textAnchor="middle",
            )
        )

    for idx, (label, val) in enumerate(items):
        y_center = h - top_pad - idx * row_h - row_h / 2.0
        col, _, _ = _score_palette(val)
        d.add(
            String(
                12,
                y_center - 3,
                _safe_text(label)[:26],
                fontName="Helvetica-Bold",
                fontSize=8.8,
                fillColor=_SLATE_900,
            )
        )
        # Track
        d.add(Rect(bar_x, y_center - 5, bar_w, 10, rx=5, ry=5, fillColor=_SLATE_200, strokeColor=None))
        # Fill
        fill_w = max(8.0, (max(0, min(100, val)) / 100.0) * bar_w)
        d.add(Rect(bar_x, y_center - 5, fill_w, 10, rx=5, ry=5, fillColor=col, strokeColor=None))
        # Score value
        d.add(
            String(
                bar_x + bar_w + 10,
                y_center - 3,
                f"{val}/100",
                fontName="Helvetica-Bold",
                fontSize=8.8,
                fillColor=_SLATE_900,
            )
        )

    return d


def _kpi_row_table(cards: list[tuple[str, str, str]], styles: dict[str, ParagraphStyle]) -> Table:
    col_w = _CONTENT_W / len(cards)
    row = []
    for title, val, sub in cards:
        cell_content = [
            Paragraph(_safe_text(title), styles["kpi_title"]),
            Spacer(1, 2),
            Paragraph(_safe_text(val), styles["kpi_val"]),
            Spacer(1, 1),
            Paragraph(_safe_text(sub), styles["kpi_sub"]),
        ]
        row.append(cell_content)
    tbl = Table([row], colWidths=[col_w] * len(cards))
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), _SLATE_50),
                ("BOX", (0, 0), (-1, -1), 0.75, _SLATE_200),
                ("INNERGRID", (0, 0), (-1, -1), 0.75, _SLATE_200),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    return tbl


def _footer_canvas_fn(business_name: str):
    label = f"Prepared for {business_name}"

    def _draw(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(_SLATE_500)
        canvas.drawString(36, 20, label[:70])
        canvas.drawRightString(_PAGE_W - 36, 20, f"Page {doc.page}")
        canvas.restoreState()

    return _draw


# ---------------------------------------------------------------------------
# 1. SEO Audit Visual PDF Report
# ---------------------------------------------------------------------------


def export_seo_audit_pdf(
    audit: SeoAuditResult,
    *,
    business_name: Optional[str] = None,
) -> bytes:
    """Generate a clean, visual, non-expert-friendly PDF report for an SEO Audit."""
    buf = io.BytesIO()
    styles = _make_styles()
    biz = resolve_audit_business_name(audit, business_name)
    try:
        date_str = datetime.fromisoformat(audit.audited_at.replace("Z", "+00:00")).strftime("%b %d, %Y")
    except ValueError:
        date_str = datetime.now(timezone.utc).strftime("%b %d, %Y")

    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=36,
        rightMargin=36,
        topMargin=32,
        bottomMargin=38,
        title=f"{biz} - Website Health & SEO Report",
    )

    _, _, rating_label = _score_palette(audit.health_score)
    story = [
        _hero_banner_flowable(
            business_name=biz,
            title="Website Health & Google Visibility Report",
            subtitle=f"{audit.business_type}  |  {audit.pages_crawled} page(s) checked  |  {date_str}",
            intro=f"A simple, jargon-free review of how easily Google and customers find and trust {biz}.",
            score=audit.health_score,
            score_label=rating_label,
        ),
        Spacer(1, 12),
        _kpi_row_table(
            [
                ("Overall Website Score", f"{audit.health_score}/100", f"Rating: {audit.health_grade}"),
                ("Customer Trust Score", f"{audit.eeat.overall_eeat}/100", "Experience & Credibility"),
                (
                    "Google Site Map",
                    "Ready" if audit.ai_readiness.sitemap_present else "Missing",
                    f"{audit.pages_crawled} pages checked",
                ),
            ],
            styles,
        ),
        Spacer(1, 10),
        Paragraph("What This Means for Your Business", styles["h2"]),
    ]

    verdict_tbl = Table(
        [
            [Paragraph(_safe_text(audit.executive_verdict), styles["body"])],
            [Paragraph(f"<b>#1 Biggest Opportunity:</b> {_safe_text(audit.biggest_lever)}", styles["body"])],
        ],
        colWidths=[_CONTENT_W],
    )
    verdict_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, 0), _SLATE_50),
                ("BACKGROUND", (0, 1), (0, 1), _AMBER_SOFT),
                ("BOX", (0, 0), (-1, -1), 0.75, _SLATE_200),
                ("LINEBELOW", (0, 0), (0, 0), 0.5, _SLATE_200),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    story.append(verdict_tbl)

    # Visual Score Bars
    if audit.categories:
        story.append(Spacer(1, 6))
        story.append(Paragraph("Website Health Breakdown (0 to 100)", styles["h2"]))
        story.append(
            Paragraph(
                "Scores of 80 or above are Strong. Any bar below 60 is an easy place to improve.",
                styles["lead"],
            )
        )
        bar_items = [(_plain_category_short(c), c.score) for c in audit.categories]
        story.append(_horizontal_bars_drawing(bar_items, target_line=80))

    # 6-Point Quick Website Checklist
    avg_ms_vals = [p.response_time_ms for p in audit.pages if p.response_time_ms is not None]
    avg_ms = round(sum(avg_ms_vals) / len(avg_ms_vals)) if avg_ms_vals else None
    missing_alt = sum(p.images_missing_alt for p in audit.pages)
    total_imgs = sum(p.images_total for p in audit.pages)

    checks = [
        ("Website Padlock (HTTPS)", audit.transport.https_enforced, "Safe & encrypted" if audit.transport.https_enforced else "Not enforced"),
        ("Google Site Map", audit.ai_readiness.sitemap_present, f"Found ({audit.ai_readiness.sitemap_urls_count} URLs)" if audit.ai_readiness.sitemap_present else "Missing"),
        ("Search Access File", audit.ai_readiness.robots_txt_present, "Present" if audit.ai_readiness.robots_txt_present else "Missing"),
        ("Loading Speed", avg_ms is not None and avg_ms < 1200, f"Fast (~{avg_ms} ms)" if (avg_ms is not None and avg_ms < 1200) else (f"Slow (~{avg_ms} ms)" if avg_ms else "Not measured")),
        ("Image Descriptions", missing_alt == 0, "All labeled" if missing_alt == 0 else f"{missing_alt}/{total_imgs} need labels"),
        ("AI Assistant File", audit.ai_readiness.llms_txt_present, "Ready" if audit.ai_readiness.llms_txt_present else "Not added yet"),
    ]

    check_rows = []
    for i in range(0, len(checks), 2):
        row_cells = []
        for title, ok, msg in checks[i : i + 2]:
            badge = "PASS" if ok else "CHECK"
            badge_col = "#059669" if ok else "#D97706"
            row_cells.append(
                Paragraph(
                    f"<b><font color='{badge_col}'>[{badge}]</font> {_safe_text(title)}</b><br/>{_safe_text(msg)}",
                    styles["small"],
                )
            )
        check_rows.append(row_cells)

    chk_tbl = Table(check_rows, colWidths=[_CONTENT_W / 2, _CONTENT_W / 2])
    chk_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), _SLATE_50),
                ("INNERGRID", (0, 0), (-1, -1), 0.75, _SLATE_200),
                ("BOX", (0, 0), (-1, -1), 0.75, _SLATE_200),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("LEFTPADDING", (0, 0), (-1, -1), 9),
                ("RIGHTPADDING", (0, 0), (-1, -1), 9),
            ]
        )
    )
    story.append(
        KeepTogether(
            [
                Spacer(1, 6),
                Paragraph("Quick Website Basics Checklist", styles["h2"]),
                Paragraph("Six simple checks that help Google and visitors trust your website.", styles["lead"]),
                chk_tbl,
            ]
        )
    )

    # Customer Trust Breakdown (E-E-A-T)
    trust_items = [
        ("Real-World Experience", audit.eeat.experience),
        ("Subject Expertise", audit.eeat.expertise),
        ("Reputation & Authority", audit.eeat.authoritativeness),
        ("Trust & Safety", audit.eeat.trustworthiness),
    ]
    story.append(
        KeepTogether(
            [
                Spacer(1, 6),
                Paragraph(f"Customer Trust & Credibility ({audit.eeat.overall_eeat}/100)", styles["h2"]),
                Paragraph("Shows how convincing and trustworthy your site looks to first-time visitors.", styles["lead"]),
                _horizontal_bars_drawing(trust_items, target_line=75),
            ]
        )
    )

    # Top Simple Action Steps
    if audit.action_plan:
        story.append(PageBreak())
        story.append(Paragraph(f"Simple Next Steps for {biz}", styles["h2"]))
        story.append(
            Paragraph(
                "Start from #1 at the top. Fixing even the first 3 items will make a clear difference.",
                styles["lead"],
            )
        )
        act_rows = [
            [
                Paragraph("#", styles["th"]),
                Paragraph("Priority", styles["th"]),
                Paragraph("What to Improve & Simple Step", styles["th"]),
                Paragraph("How to Check", styles["th"]),
            ]
        ]
        for idx, item in enumerate(audit.action_plan[:10], start=1):
            p_col = "#BE123C" if item.priority == "Critical" else "#B45309" if item.priority == "High" else "#3730A3"
            act_rows.append(
                [
                    Paragraph(f"<b>{idx}</b>", styles["small"]),
                    Paragraph(f"<b><font color='{p_col}'>{_safe_text(item.priority)}</font></b>", styles["small"]),
                    Paragraph(f"<b>{_safe_text(item.title)}</b><br/>{_safe_text(item.action)}", styles["small"]),
                    Paragraph(_safe_text(item.verify_check), styles["small"]),
                ]
            )
        act_tbl = Table(act_rows, colWidths=[24, 58, _CONTENT_W - 222, 140], repeatRows=1)
        act_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), _NAVY),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, _SLATE_50]),
                    ("INNERGRID", (0, 0), (-1, -1), 0.5, _SLATE_200),
                    ("BOX", (0, 0), (-1, -1), 0.75, _SLATE_200),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(act_tbl)

    # Pages Checked Table
    if audit.pages:
        story.append(Spacer(1, 10))
        story.append(Paragraph(f"Pages Checked ({len(audit.pages)})", styles["h2"]))
        pg_rows = [
            [
                Paragraph("Page Title & Address", styles["th"]),
                Paragraph("Speed", styles["th"]),
                Paragraph("Words", styles["th"]),
                Paragraph("Status", styles["th"]),
            ]
        ]
        for p in audit.pages[:15]:
            speed_txt = f"{p.response_time_ms} ms" if p.response_time_ms is not None else "-"
            health_txt = "Clean" if p.issues_count == 0 else f"{p.issues_count} tip(s)"
            pg_rows.append(
                [
                    Paragraph(f"<b>{_safe_text(p.title or 'Untitled')}</b><br/><font color='#64748B'>{_safe_text(p.url)}</font>", styles["small"]),
                    Paragraph(speed_txt, styles["small"]),
                    Paragraph(f"{p.word_count:,}", styles["small"]),
                    Paragraph(health_txt, styles["small"]),
                ]
            )
        pg_tbl = Table(pg_rows, colWidths=[_CONTENT_W - 165, 55, 50, 60], repeatRows=1)
        pg_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), _NAVY),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, _SLATE_50]),
                    ("INNERGRID", (0, 0), (-1, -1), 0.5, _SLATE_200),
                    ("BOX", (0, 0), (-1, -1), 0.75, _SLATE_200),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(pg_tbl)

    footer_cb = _footer_canvas_fn(biz)
    doc.build(story, onFirstPage=footer_cb, onLaterPages=footer_cb)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 3. Growth (Marketing OS) Visual PDF Report
# ---------------------------------------------------------------------------

_FUNNEL_PLAIN: dict[str, str] = {
    "Acquisition": "Attracting Visitors",
    "Activation": "First Impression & Trial",
    "Retention": "Keeping Customers",
    "Referral": "Word of Mouth",
    "Revenue": "Turning Leads into Sales",
}


def export_marketing_pdf(ws: MarketingWorkspace) -> bytes:
    """Generate a clear, business-tailored Growth Plan PDF report."""
    buf = io.BytesIO()
    styles = _make_styles()
    biz = ws.context.business_name or "Your Business"
    today = datetime.now(timezone.utc).strftime("%b %d, %Y")
    cur = "INR " if ws.context.currency.upper() == "INR" else f"{ws.context.currency.upper()} "
    budget_str = f"{cur}{ws.context.monthly_budget:,.0f}/mo"

    tasks_done = sum(1 for t in ws.funnel_tasks if t.status == "done")
    tasks_total = len(ws.funnel_tasks)
    comp_count = len(ws.internet_intel.competitors) if ws.internet_intel else 0

    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=36,
        rightMargin=36,
        topMargin=32,
        bottomMargin=38,
        title=f"{biz} - Growth & Marketing Plan",
    )

    story = [
        _hero_banner_flowable(
            business_name=biz,
            title="Business Growth & Marketing Plan",
            subtitle=f"{ws.context.business_model}  |  Market: {ws.context.target_market}  |  {today}",
            intro=f"A clear, step-by-step growth roadmap for {biz}: positioning, channels, 90-day priorities, and action checklist.",
        ),
        Spacer(1, 12),
        _kpi_row_table(
            [
                ("Monthly Budget", budget_str, ws.context.team_size),
                ("Action Tasks", f"{tasks_done}/{tasks_total}", "Completed vs planned"),
                ("Competitors Checked", f"{comp_count}", "Live market intel"),
                ("Playbooks Ready", f"{len(ws.deliverables)}", "Generated assets"),
            ],
            styles,
        ),
        Spacer(1, 10),
        Paragraph(f"Executive Summary for {biz}", styles["h2"]),
    ]

    summary_rows = []
    if ws.context.positioning_statement:
        summary_rows.append([Paragraph(f"<b>Your Clear Positioning:</b> {_safe_text(ws.context.positioning_statement)}", styles["body"])])
    if ws.plan and ws.plan.executive_summary:
        summary_rows.append([Paragraph(f"<b>Growth Focus:</b> {_safe_text(ws.plan.executive_summary)}", styles["body"])])
    if ws.context.ideal_customer_profile:
        summary_rows.append([Paragraph(f"<b>Ideal Customers:</b> {_safe_text(ws.context.ideal_customer_profile)}", styles["body"])])
    if not summary_rows:
        summary_rows.append([Paragraph(f"<b>Primary Goal:</b> {_safe_text(ws.context.primary_goal)}", styles["body"])])

    sum_tbl = Table(summary_rows, colWidths=[_CONTENT_W])
    sum_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), _SLATE_50),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, _SLATE_200),
                ("BOX", (0, 0), (-1, -1), 0.75, _SLATE_200),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    story.append(sum_tbl)

    # Funnel Stage Task Chart
    if ws.funnel_tasks:
        stage_counts = Counter(t.funnel_stage for t in ws.funnel_tasks)
        max_cnt = max(stage_counts.values(), default=1)
        chart_items = [
            (_FUNNEL_PLAIN.get(st, st), round((stage_counts.get(st, 0) / max_cnt) * 100))
            for st in ("Acquisition", "Activation", "Retention", "Referral", "Revenue")
            if stage_counts.get(st, 0) > 0
        ]
        if chart_items:
            story.append(
                KeepTogether(
                    [
                        Spacer(1, 8),
                        Paragraph("Where Your Growth Actions Focus", styles["h2"]),
                        Paragraph("Relative distribution of your action items across the 5 customer journey stages.", styles["lead"]),
                        _horizontal_bars_drawing(chart_items, target_line=None),
                    ]
                )
            )

    # 90-Day Sprints & Budget Split
    if ws.plan and (ws.plan.ninety_day_sprints or ws.plan.budget_allocation):
        story.append(Spacer(1, 8))
        story.append(Paragraph("90-Day Roadmap & Budget Guide", styles["h2"]))
        if ws.plan.ninety_day_sprints:
            for sp in ws.plan.ninety_day_sprints[:5]:
                story.append(Paragraph(f"- {_safe_text(sp)}", styles["small"]))
                story.append(Spacer(1, 2))
        if ws.plan.budget_allocation:
            story.append(Spacer(1, 4))
            for ba in ws.plan.budget_allocation[:5]:
                story.append(Paragraph(f"<b>Budget Tip:</b> {_safe_text(ba)}", styles["small"]))
                story.append(Spacer(1, 2))

    # Action Checklist Table
    if ws.funnel_tasks:
        story.append(PageBreak())
        story.append(Paragraph(f"Step-by-Step Growth Checklist for {biz}", styles["h2"]))
        story.append(
            Paragraph("Start with High Impact actions first and mark each one complete in your dashboard.", styles["lead"])
        )
        t_rows = [
            [
                Paragraph("#", styles["th"]),
                Paragraph("Customer Stage", styles["th"]),
                Paragraph("Action Item", styles["th"]),
                Paragraph("Channel", styles["th"]),
                Paragraph("Status", styles["th"]),
            ]
        ]
        for idx, t in enumerate(ws.funnel_tasks[:25], start=1):
            st_lbl = "Done" if t.status == "done" else "In Progress" if t.status == "in_progress" else "To Do"
            detail_line = f"<br/><font color='#64748B'>{_safe_text(t.detail[:140])}</font>" if t.detail else ""
            t_rows.append(
                [
                    Paragraph(f"<b>{idx}</b>", styles["small"]),
                    Paragraph(_safe_text(_FUNNEL_PLAIN.get(t.funnel_stage, t.funnel_stage)), styles["small"]),
                    Paragraph(f"<b>{_safe_text(t.title)}</b>{detail_line}", styles["small"]),
                    Paragraph(_safe_text(t.channel), styles["small"]),
                    Paragraph(f"<b>{st_lbl}</b>", styles["small"]),
                ]
            )
        t_tbl = Table(t_rows, colWidths=[24, 105, _CONTENT_W - 264, 75, 60], repeatRows=1)
        t_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), _NAVY),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, _SLATE_50]),
                    ("INNERGRID", (0, 0), (-1, -1), 0.5, _SLATE_200),
                    ("BOX", (0, 0), (-1, -1), 0.75, _SLATE_200),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(t_tbl)

    # Competitor Snapshot
    if ws.internet_intel and ws.internet_intel.competitors:
        story.append(Spacer(1, 10))
        story.append(Paragraph("Competitor Gaps You Can Win", styles["h2"]))
        for comp in ws.internet_intel.competitors[:5]:
            gaps = "; ".join(comp.key_gaps_we_can_win[:2]) if comp.key_gaps_we_can_win else comp.observed_positioning
            story.append(Paragraph(f"<b>- {_safe_text(comp.name)}:</b> {_safe_text(gaps)}", styles["small"]))
            story.append(Spacer(1, 3))

    footer_cb = _footer_canvas_fn(biz)
    doc.build(story, onFirstPage=footer_cb, onLaterPages=footer_cb)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 2. Keyword & Growth Strategy Visual PDF Report
# ---------------------------------------------------------------------------


def _intent_donut_drawing(intent_counts: Counter[SearchIntent], total: int) -> Drawing:
    """Draw a clean Donut chart + color legend explaining customer buyer readiness."""
    h = 148
    d = Drawing(_CONTENT_W, h)
    d.add(Rect(0, 0, _CONTENT_W, h, rx=8, ry=8, fillColor=_SLATE_50, strokeColor=_SLATE_200, strokeWidth=0.75))

    order = [
        (SearchIntent.TRANSACTIONAL, _EMERALD),
        (SearchIntent.COMMERCIAL, _INDIGO),
        (SearchIntent.INFORMATIONAL, _SKY),
        (SearchIntent.NAVIGATIONAL, _PURPLE),
    ]

    values = [max(0, intent_counts.get(i, 0)) for i, _ in order]
    if sum(values) == 0:
        values = [1, 0, 0, 0]

    pie = Pie()
    pie.x = 34
    pie.y = 20
    pie.width = 108
    pie.height = 108
    pie.data = values
    pie.innerRadiusFraction = 0.52
    pie.sideLabels = False
    for idx, (_, col) in enumerate(order):
        pie.slices[idx].fillColor = col
        pie.slices[idx].strokeColor = colors.white
        pie.slices[idx].strokeWidth = 1.5
    d.add(pie)

    # Center text
    d.add(
        String(
            88,
            78,
            f"{total}",
            fontName="Helvetica-Bold",
            fontSize=15,
            fillColor=_SLATE_900,
            textAnchor="middle",
        )
    )
    d.add(
        String(
            88,
            65,
            "Searches",
            fontName="Helvetica",
            fontSize=8,
            fillColor=_SLATE_500,
            textAnchor="middle",
        )
    )

    # Legend on the right
    lx = 175
    d.add(
        String(
            lx,
            h - 24,
            "What Your Customers Are Looking For",
            fontName="Helvetica-Bold",
            fontSize=10,
            fillColor=_SLATE_900,
        )
    )
    for idx, (intent, col) in enumerate(order):
        cnt = intent_counts.get(intent, 0)
        pct = round((cnt / total) * 100) if total else 0
        ly = h - 46 - idx * 23
        d.add(Rect(lx, ly - 2, 11, 11, rx=2, ry=2, fillColor=col, strokeColor=None))
        d.add(
            String(
                lx + 18,
                ly,
                _INTENT_PLAIN[intent],
                fontName="Helvetica-Bold",
                fontSize=9,
                fillColor=_SLATE_900,
            )
        )
        d.add(
            String(
                _CONTENT_W - 18,
                ly,
                f"{cnt} searches ({pct}%)",
                fontName="Helvetica",
                fontSize=9,
                fillColor=_SLATE_700,
                textAnchor="end",
            )
        )

    return d


def export_research_pdf(output: KeywordSearchOutput) -> bytes:
    """Generate a clean, plain-English PDF report for Keyword Research & Growth Strategy."""
    buf = io.BytesIO()
    styles = _make_styles()
    biz = output.business_name or "Your Business"
    loc = output.localization.city_region or output.localization.country_code or "Target Market"
    today = datetime.now(timezone.utc).strftime("%b %d, %Y")

    total_kw = len(output.keywords)
    ready_to_buy = sum(
        1 for k in output.keywords if k.search_intent in (SearchIntent.TRANSACTIONAL, SearchIntent.COMMERCIAL)
    )
    ready_pct = round((ready_to_buy / total_kw) * 100) if total_kw else 0
    selected_count = sum(1 for k in output.keywords if k.is_selected)
    report = build_decision_report(output)

    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=36,
        rightMargin=36,
        topMargin=32,
        bottomMargin=38,
        title=f"{biz} - Customer Search & Growth Report",
    )

    story = [
        _hero_banner_flowable(
            business_name=biz,
            title="Customer Search & Growth Strategy Report",
            subtitle=f"Market: {loc} ({output.localization.country_code})  |  {total_kw} Searches Analyzed  |  {today}",
            intro=f"Shows what real customers type into Google and which pages {biz} should launch first.",
        ),
        Spacer(1, 12),
        _kpi_row_table(
            [
                ("Customer Searches", f"{total_kw}", "Phrases analyzed"),
                ("Ready-to-Buy", f"{ready_to_buy} ({ready_pct}%)", "High buying intent"),
                ("Priority Picks", f"{selected_count}", "Shortlisted topics"),
                ("Website Topics", f"{len(output.clusters)}", "Page themes"),
            ],
            styles,
        ),
        Spacer(1, 8),
        Paragraph(f"What This Means for {biz}", styles["h2"]),
    ]

    top_clusters = [c.cluster_name for c in report.cluster_recommendations[:2]]
    top_phrases = [k.keyword_text for k in sorted(output.keywords, key=lambda x: x.priority_score, reverse=True)[:4]]
    steps_tbl = Table(
        [
            [
                Paragraph(
                    f"<b>Overall Takeaway:</b> {_safe_text(biz)} has <b>{ready_to_buy}</b> high-intent buyer searches "
                    f"out of {total_kw} in {_safe_text(loc)}. "
                    + (f"Focus first on {_safe_text(', '.join(top_clusters))}." if top_clusters else ""),
                    styles["body"],
                )
            ],
            [
                Paragraph(
                    "<b>Step 1 - Quick Wins (This Week):</b> Put your top buying phrases on a clear service or offer page with a direct call/inquiry button: "
                    + _safe_text(", ".join(top_phrases) if top_phrases else "see Priority Picks below."),
                    styles["body"],
                )
            ],
            [
                Paragraph(
                    f"<b>Step 2 - Core Website Pages:</b> Build or update one clear page for each Topic Group listed on Page 2 so Google understands every service {_safe_text(biz)} offers.",
                    styles["body"],
                )
            ],
        ],
        colWidths=[_CONTENT_W],
    )
    steps_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), _SLATE_50),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, _SLATE_200),
                ("BOX", (0, 0), (-1, -1), 0.75, _SLATE_200),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    story.append(steps_tbl)

    # Chart 1: Buyer Readiness Donut
    story.append(Spacer(1, 8))
    story.append(Paragraph("Customer Readiness Breakdown", styles["h2"]))
    story.append(
        Paragraph(
            "Shows how many searchers are ready to buy right now vs. still researching.",
            styles["lead"],
        )
    )
    intent_counts = Counter(k.search_intent for k in output.keywords)
    story.append(_intent_donut_drawing(intent_counts, total_kw))

    # Chart 2: Top Topic Opportunities Bar Chart
    if report.cluster_recommendations:
        story.append(
            KeepTogether(
                [
                    Spacer(1, 8),
                    Paragraph(f"Top Topic Opportunities for {biz} (Score 0 to 100)", styles["h2"]),
                    Paragraph("Higher scores mean stronger customer demand and clearer buyer intent.", styles["lead"]),
                    _horizontal_bars_drawing(
                        [(c.cluster_name, c.avg_priority_score) for c in report.cluster_recommendations[:8]],
                        target_line=75,
                    ),
                ]
            )
        )

    # Action Plan by Topic
    if report.cluster_recommendations:
        story.append(PageBreak())
        story.append(Paragraph(f"Website Action Plan by Topic for {biz}", styles["h2"]))
        story.append(
            Paragraph(
                "Each row is one page or section to build on your website, starting with the highest opportunities.",
                styles["lead"],
            )
        )
        plan_rows = [
            [
                Paragraph("Topic Theme", styles["th"]),
                Paragraph("Score", styles["th"]),
                Paragraph("Best Page Type", styles["th"]),
                Paragraph("Recommended Action & Top Searches", styles["th"]),
            ]
        ]
        for rec in report.cluster_recommendations:
            page_type = _CHANNEL_PLAIN.get(rec.recommended_channel, rec.landing_page_type)
            top_kw_txt = ", ".join(rec.top_keywords[:4])
            plan_rows.append(
                [
                    Paragraph(f"<b>{_safe_text(rec.cluster_name)}</b><br/>{rec.keyword_count} searches", styles["small"]),
                    Paragraph(f"<b>{rec.avg_priority_score}/100</b>", styles["small"]),
                    Paragraph(_safe_text(page_type), styles["small"]),
                    Paragraph(
                        f"{_safe_text(rec.recommended_action)}<br/><font color='#4F46E5'><b>Examples:</b> {_safe_text(top_kw_txt)}</font>",
                        styles["small"],
                    ),
                ]
            )
        plan_tbl = Table(plan_rows, colWidths=[115, 48, 115, _CONTENT_W - 278], repeatRows=1)
        plan_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), _NAVY),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, _SLATE_50]),
                    ("INNERGRID", (0, 0), (-1, -1), 0.5, _SLATE_200),
                    ("BOX", (0, 0), (-1, -1), 0.75, _SLATE_200),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(plan_tbl)

    # Top 30 Customer Search Phrases
    sorted_kws = sorted(output.keywords, key=lambda k: k.priority_score, reverse=True)[:30]
    if sorted_kws:
        story.append(Spacer(1, 10))
        story.append(Paragraph(f"Top {len(sorted_kws)} Customer Search Phrases", styles["h2"]))
        story.append(
            Paragraph(
                "Exact phrases your ideal customers type into Google, sorted from highest priority.",
                styles["lead"],
            )
        )
        kw_rows = [
            [
                Paragraph("What Customers Search", styles["th"]),
                Paragraph("Topic Group", styles["th"]),
                Paragraph("Buyer Stage", styles["th"]),
                Paragraph("Where to Use", styles["th"]),
                Paragraph("Score", styles["th"]),
            ]
        ]
        for kw in sorted_kws:
            kw_rows.append(
                [
                    Paragraph(f"<b>{_safe_text(kw.keyword_text)}</b>", styles["small"]),
                    Paragraph(_safe_text(kw.cluster_name), styles["small"]),
                    Paragraph(_safe_text(_INTENT_PLAIN.get(kw.search_intent, "")), styles["small"]),
                    Paragraph(_safe_text(_CHANNEL_PLAIN.get(kw.recommended_channel, "")), styles["small"]),
                    Paragraph(f"<b>{kw.priority_score}</b>", styles["small"]),
                ]
            )
        kw_tbl = Table(kw_rows, colWidths=[145, 95, 120, 123, 40], repeatRows=1)
        kw_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), _NAVY),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, _SLATE_50]),
                    ("INNERGRID", (0, 0), (-1, -1), 0.5, _SLATE_200),
                    ("BOX", (0, 0), (-1, -1), 0.75, _SLATE_200),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(kw_tbl)

    # Real Customer Questions (PAA)
    if output.serp_insights.people_also_ask:
        story.append(Spacer(1, 10))
        story.append(Paragraph("Real Customer Questions from Google", styles["h2"]))
        story.append(
            Paragraph(
                f"Turn these questions directly into FAQs or short helpful posts for {biz}.",
                styles["lead"],
            )
        )
        for paa in output.serp_insights.people_also_ask[:10]:
            ans = f" - {paa.snippet}" if paa.snippet else ""
            story.append(Paragraph(f"<b>- {_safe_text(paa.question)}</b>{_safe_text(ans)}", styles["small"]))
            story.append(Spacer(1, 3))

    footer_cb = _footer_canvas_fn(biz)
    doc.build(story, onFirstPage=footer_cb, onLaterPages=footer_cb)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 3. Growth (Marketing OS) Visual PDF Report
# ---------------------------------------------------------------------------

_FUNNEL_PLAIN: dict[str, str] = {
    "Acquisition": "Attracting Visitors",
    "Activation": "First Impression & Trial",
    "Retention": "Keeping Customers",
    "Referral": "Word of Mouth",
    "Revenue": "Turning Leads into Sales",
}


def export_marketing_pdf(ws: MarketingWorkspace) -> bytes:
    """Generate a clear, business-tailored Growth Plan PDF report."""
    buf = io.BytesIO()
    styles = _make_styles()
    biz = ws.context.business_name or "Your Business"
    today = datetime.now(timezone.utc).strftime("%b %d, %Y")
    cur = "INR " if ws.context.currency.upper() == "INR" else f"{ws.context.currency.upper()} "
    budget_str = f"{cur}{ws.context.monthly_budget:,.0f}/mo"

    tasks_done = sum(1 for t in ws.funnel_tasks if t.status == "done")
    tasks_total = len(ws.funnel_tasks)
    comp_count = len(ws.internet_intel.competitors) if ws.internet_intel else 0

    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=36,
        rightMargin=36,
        topMargin=32,
        bottomMargin=38,
        title=f"{biz} - Growth & Marketing Plan",
    )

    story = [
        _hero_banner_flowable(
            business_name=biz,
            title="Business Growth & Marketing Plan",
            subtitle=f"{ws.context.business_model}  |  Market: {ws.context.target_market}  |  {today}",
            intro=f"A clear, step-by-step growth roadmap for {biz}: positioning, channels, 90-day priorities, and action checklist.",
        ),
        Spacer(1, 12),
        _kpi_row_table(
            [
                ("Monthly Budget", budget_str, ws.context.team_size),
                ("Action Tasks", f"{tasks_done}/{tasks_total}", "Completed vs planned"),
                ("Competitors Checked", f"{comp_count}", "Live market intel"),
                ("Playbooks Ready", f"{len(ws.deliverables)}", "Generated assets"),
            ],
            styles,
        ),
        Spacer(1, 10),
        Paragraph(f"Executive Summary for {biz}", styles["h2"]),
    ]

    summary_rows = []
    if ws.context.positioning_statement:
        summary_rows.append([Paragraph(f"<b>Your Clear Positioning:</b> {_safe_text(ws.context.positioning_statement)}", styles["body"])])
    if ws.plan and ws.plan.executive_summary:
        summary_rows.append([Paragraph(f"<b>Growth Focus:</b> {_safe_text(ws.plan.executive_summary)}", styles["body"])])
    if ws.context.ideal_customer_profile:
        summary_rows.append([Paragraph(f"<b>Ideal Customers:</b> {_safe_text(ws.context.ideal_customer_profile)}", styles["body"])])
    if not summary_rows:
        summary_rows.append([Paragraph(f"<b>Primary Goal:</b> {_safe_text(ws.context.primary_goal)}", styles["body"])])

    sum_tbl = Table(summary_rows, colWidths=[_CONTENT_W])
    sum_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), _SLATE_50),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, _SLATE_200),
                ("BOX", (0, 0), (-1, -1), 0.75, _SLATE_200),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    story.append(sum_tbl)

    # Funnel Stage Task Chart
    if ws.funnel_tasks:
        stage_counts = Counter(t.funnel_stage for t in ws.funnel_tasks)
        max_cnt = max(stage_counts.values(), default=1)
        chart_items = [
            (_FUNNEL_PLAIN.get(st, st), round((stage_counts.get(st, 0) / max_cnt) * 100))
            for st in ("Acquisition", "Activation", "Retention", "Referral", "Revenue")
            if stage_counts.get(st, 0) > 0
        ]
        if chart_items:
            story.append(
                KeepTogether(
                    [
                        Spacer(1, 8),
                        Paragraph("Where Your Growth Actions Focus", styles["h2"]),
                        Paragraph("Relative distribution of your action items across the 5 customer journey stages.", styles["lead"]),
                        _horizontal_bars_drawing(chart_items, target_line=None),
                    ]
                )
            )

    # 90-Day Sprints & Budget Split
    if ws.plan and (ws.plan.ninety_day_sprints or ws.plan.budget_allocation):
        story.append(Spacer(1, 8))
        story.append(Paragraph("90-Day Roadmap & Budget Guide", styles["h2"]))
        if ws.plan.ninety_day_sprints:
            for sp in ws.plan.ninety_day_sprints[:5]:
                story.append(Paragraph(f"- {_safe_text(sp)}", styles["small"]))
                story.append(Spacer(1, 2))
        if ws.plan.budget_allocation:
            story.append(Spacer(1, 4))
            for ba in ws.plan.budget_allocation[:5]:
                story.append(Paragraph(f"<b>Budget Tip:</b> {_safe_text(ba)}", styles["small"]))
                story.append(Spacer(1, 2))

    # Action Checklist Table
    if ws.funnel_tasks:
        story.append(PageBreak())
        story.append(Paragraph(f"Step-by-Step Growth Checklist for {biz}", styles["h2"]))
        story.append(
            Paragraph("Start with High Impact actions first and mark each one complete in your dashboard.", styles["lead"])
        )
        t_rows = [
            [
                Paragraph("#", styles["th"]),
                Paragraph("Customer Stage", styles["th"]),
                Paragraph("Action Item", styles["th"]),
                Paragraph("Channel", styles["th"]),
                Paragraph("Status", styles["th"]),
            ]
        ]
        for idx, t in enumerate(ws.funnel_tasks[:25], start=1):
            st_lbl = "Done" if t.status == "done" else "In Progress" if t.status == "in_progress" else "To Do"
            detail_line = f"<br/><font color='#64748B'>{_safe_text(t.detail[:140])}</font>" if t.detail else ""
            t_rows.append(
                [
                    Paragraph(f"<b>{idx}</b>", styles["small"]),
                    Paragraph(_safe_text(_FUNNEL_PLAIN.get(t.funnel_stage, t.funnel_stage)), styles["small"]),
                    Paragraph(f"<b>{_safe_text(t.title)}</b>{detail_line}", styles["small"]),
                    Paragraph(_safe_text(t.channel), styles["small"]),
                    Paragraph(f"<b>{st_lbl}</b>", styles["small"]),
                ]
            )
        t_tbl = Table(t_rows, colWidths=[24, 105, _CONTENT_W - 264, 75, 60], repeatRows=1)
        t_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), _NAVY),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, _SLATE_50]),
                    ("INNERGRID", (0, 0), (-1, -1), 0.5, _SLATE_200),
                    ("BOX", (0, 0), (-1, -1), 0.75, _SLATE_200),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(t_tbl)

    # Competitor Snapshot
    if ws.internet_intel and ws.internet_intel.competitors:
        story.append(Spacer(1, 10))
        story.append(Paragraph("Competitor Gaps You Can Win", styles["h2"]))
        for comp in ws.internet_intel.competitors[:5]:
            gaps = "; ".join(comp.key_gaps_we_can_win[:2]) if comp.key_gaps_we_can_win else comp.observed_positioning
            story.append(Paragraph(f"<b>- {_safe_text(comp.name)}:</b> {_safe_text(gaps)}", styles["small"]))
            story.append(Spacer(1, 3))

    footer_cb = _footer_canvas_fn(biz)
    doc.build(story, onFirstPage=footer_cb, onLaterPages=footer_cb)
    return buf.getvalue()
