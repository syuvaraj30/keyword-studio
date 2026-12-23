"""Tailored, non-marketer-friendly Excel (.xlsx) report generators with native charts."""

from __future__ import annotations

import io
from collections import Counter
from datetime import datetime, timezone
from typing import Any

from openpyxl import Workbook
from openpyxl.chart import BarChart, DoughnutChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.ads.models import AdCampaignWorkspace
from app.ads.models import AdLeadSimulationRequest
from app.ads.simulator import simulate_ads_lead_forecast
from app.decision_report import build_decision_report
from app.marketing.models import MarketingWorkspace
from app.seo_audit.models import SeoAuditResult
from app.seo_audit.report_export import (
    _plain_category,
    _plain_category_short,
    resolve_audit_business_name,
)
from app.models import (
    KeywordSearchOutput,
    RecommendedChannel,
    SearchIntent,
)

# Color Palette (Executive Slate / Indigo / Emerald)
_NAVY_FILL = PatternFill("solid", fgColor="1E1B4B")
_SLATE_SUB_FILL = PatternFill("solid", fgColor="312E81")
_CALLOUT_FILL = PatternFill("solid", fgColor="EEF2FF")
_SECTION_FILL = PatternFill("solid", fgColor="F1F5F9")
_HEADER_FILL = PatternFill("solid", fgColor="1E293B")
_ZEBRA_FILL = PatternFill("solid", fgColor="F8FAFC")
_WHITE_FILL = PatternFill("solid", fgColor="FFFFFF")
_EMERALD_SOFT = PatternFill("solid", fgColor="ECFDF5")
_AMBER_SOFT = PatternFill("solid", fgColor="FFFBEB")
_SKY_SOFT = PatternFill("solid", fgColor="F0F9FF")
_PURPLE_SOFT = PatternFill("solid", fgColor="FAF5FF")

_THIN_BORDER = Border(
    left=Side(style="thin", color="E2E8F0"),
    right=Side(style="thin", color="E2E8F0"),
    top=Side(style="thin", color="E2E8F0"),
    bottom=Side(style="thin", color="E2E8F0"),
)
_CARD_BORDER = Border(
    left=Side(style="medium", color="C7D2FE"),
    right=Side(style="thin", color="C7D2FE"),
    top=Side(style="thin", color="C7D2FE"),
    bottom=Side(style="thin", color="C7D2FE"),
)

_INTENT_PLAIN: dict[SearchIntent, str] = {
    SearchIntent.TRANSACTIONAL: "Ready to Buy / Book Now",
    SearchIntent.COMMERCIAL: "Comparing Options & Prices",
    SearchIntent.INFORMATIONAL: "Asking Questions / Researching",
    SearchIntent.NAVIGATIONAL: "Looking for a Specific Brand",
}

_CHANNEL_PLAIN: dict[RecommendedChannel, str] = {
    RecommendedChannel.SEO_SERVICE_PAGE: "Core Service / Product Page",
    RecommendedChannel.BOTH: "Priority Pillar Page + Paid Ads",
    RecommendedChannel.GOOGLE_ADS: "High-Intent Ad / Sales Landing Page",
    RecommendedChannel.SEO_BLOG: "Helpful Blog / FAQ Guide",
}

_BUCKET_PLAIN_NAMES: dict[str, tuple[str, str]] = {
    "Organic Service Pages (SEO)": (
        "Core Service & Product Pages",
        "Pages explaining what you sell so Google sends free local & buyer traffic every month.",
    ),
    "Dual Capture (SEO + Paid Ads)": (
        "Priority Sales + SEO Pillars",
        "Your highest-value revenue topics—feature these prominently in main navigation and ad landing pages.",
    ),
    "Paid Search Only (Google Ads)": (
        "Quick-Win Landing & Ad Pages",
        "Urgent, ready-to-buy searches where focused landing pages or ads convert fastest.",
    ),
    "Organic Content & Blog (SEO)": (
        "Customer Questions & FAQ Guides",
        "Helpful answers and comparison guides that build trust before customers contact you.",
    ),
}


def _apply_banner(
    ws: Any,
    *,
    business_name: str,
    title: str,
    subtitle: str,
    intro: str,
    max_col: int,
) -> None:
    end_col = get_column_letter(max_col)
    ws.merge_cells(f"A1:{end_col}2")
    c1 = ws["A1"]
    c1.value = f"{business_name.upper()} — {title}"
    c1.font = Font(name="Calibri", size=16, bold=True, color="FFFFFF")
    c1.fill = _NAVY_FILL
    c1.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 24
    ws.row_dimensions[2].height = 22

    ws.merge_cells(f"A3:{end_col}3")
    c3 = ws["A3"]
    c3.value = subtitle
    c3.font = Font(name="Calibri", size=10, italic=True, color="E0E7FF")
    c3.fill = _SLATE_SUB_FILL
    c3.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[3].height = 20

    ws.merge_cells(f"A4:{end_col}4")
    c4 = ws["A4"]
    c4.value = intro
    c4.font = Font(name="Calibri", size=10, color="1E1B4B")
    c4.fill = _CALLOUT_FILL
    c4.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)
    ws.row_dimensions[4].height = 30

    for row_idx in range(1, 5):
        for col_idx in range(1, max_col + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            if row_idx in (1, 2):
                cell.fill = _NAVY_FILL
            elif row_idx == 3:
                cell.fill = _SLATE_SUB_FILL
            else:
                cell.fill = _CALLOUT_FILL


def _style_table_header(ws: Any, row_idx: int, headers: list[str]) -> None:
    ws.row_dimensions[row_idx].height = 26
    for col_idx, text in enumerate(headers, start=1):
        cell = ws.cell(row=row_idx, column=col_idx, value=text)
        cell.font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
        cell.fill = _HEADER_FILL
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        cell.border = _THIN_BORDER


def _auto_fit_columns(ws: Any, min_w: int = 12, max_w: int = 44) -> None:
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        longest = 0
        for cell in col:
            if cell.row <= 4:
                continue
            val = str(cell.value or "")
            for line in val.splitlines():
                longest = max(longest, len(line))
        ws.column_dimensions[col_letter].width = max(min_w, min(max_w, longest + 4))


def _priority_label(score: int) -> tuple[str, PatternFill, Font]:
    if score >= 80:
        return (
            f"High Priority ({score}/100)",
            _EMERALD_SOFT,
            Font(name="Calibri", size=10, bold=True, color="065F46"),
        )
    if score >= 60:
        return (
            f"Good Opportunity ({score}/100)",
            _AMBER_SOFT,
            Font(name="Calibri", size=10, bold=True, color="92400E"),
        )
    return (
        f"Supporting ({score}/100)",
        _ZEBRA_FILL,
        Font(name="Calibri", size=10, color="475569"),
    )


def export_research_excel(output: KeywordSearchOutput) -> bytes:
    """Build a tailored, plain-English Excel workbook (.xlsx) with native charts for a business."""
    wb = Workbook()
    report = build_decision_report(output)
    biz = output.business_name or "Your Business"
    loc = output.localization.city_region or output.localization.country_code or "Target Market"
    today = datetime.now(timezone.utc).strftime("%b %d, %Y")

    # ------------------------------------------------------------------
    # Sheet 1: Executive Summary (Business-Tailored Overview + 3 Charts)
    # ------------------------------------------------------------------
    ws_exec = wb.active
    ws_exec.title = "Executive Summary"
    ws_exec.views.sheetView[0].showGridLines = True

    _apply_banner(
        ws_exec,
        business_name=biz,
        title="CUSTOMER SEARCH & GROWTH REPORT",
        subtitle=(
            f"Tailored specifically for {biz}  •  Market: {loc} ({output.localization.country_code})  •  "
            f"Language: {output.localization.language_code}  •  Prepared: {today}"
        ),
        intro=(
            f"Plain-English Guide for {biz}: This report translates Google search data into simple website and "
            "advertising actions—showing what your customers are actively searching for, which pages to build first, "
            "and where the biggest growth opportunities are."
        ),
        max_col=8,
    )

    total_kw = len(output.keywords)
    ready_to_buy = sum(
        1 for k in output.keywords if k.search_intent in (SearchIntent.TRANSACTIONAL, SearchIntent.COMMERCIAL)
    )
    ready_pct = round((ready_to_buy / total_kw) * 100) if total_kw else 0
    selected_count = sum(1 for k in output.keywords if k.is_selected)
    cluster_count = len(output.clusters)

    # KPI Cards across rows 6-8 (4 cards, 2 cols each)
    kpis = [
        ("A", "B", "Customer Searches Found", f"{total_kw}", f"Real search ideas analyzed for {biz}"),
        ("C", "D", "Ready-to-Buy Searches", f"{ready_to_buy} ({ready_pct}%)", "People comparing prices or ready to book"),
        ("E", "F", "Shortlisted Priorities", f"{selected_count}", "Top picks flagged for immediate action"),
        ("G", "H", "Website Topic Groups", f"{cluster_count}", "Distinct service & content themes"),
    ]
    ws_exec.row_dimensions[6].height = 18
    ws_exec.row_dimensions[7].height = 26
    ws_exec.row_dimensions[8].height = 18
    for c_start, c_end, k_title, k_val, k_sub in kpis:
        ws_exec.merge_cells(f"{c_start}6:{c_end}6")
        ws_exec.merge_cells(f"{c_start}7:{c_end}7")
        ws_exec.merge_cells(f"{c_start}8:{c_end}8")
        t_cell = ws_exec[f"{c_start}6"]
        t_cell.value = k_title
        t_cell.font = Font(name="Calibri", size=9, bold=True, color="4338CA")
        t_cell.alignment = Alignment(horizontal="center", vertical="center")

        v_cell = ws_exec[f"{c_start}7"]
        v_cell.value = k_val
        v_cell.font = Font(name="Calibri", size=16, bold=True, color="0F172A")
        v_cell.alignment = Alignment(horizontal="center", vertical="center")

        s_cell = ws_exec[f"{c_start}8"]
        s_cell.value = k_sub
        s_cell.font = Font(name="Calibri", size=9, color="64748B")
        s_cell.alignment = Alignment(horizontal="center", vertical="center")

        for r in (6, 7, 8):
            for col_let in (c_start, c_end):
                cell = ws_exec[f"{col_let}{r}"]
                cell.fill = _ZEBRA_FILL
                cell.border = _CARD_BORDER

    # Plain-English Summary & 3-Step Roadmap (Rows 10-14)
    ws_exec.merge_cells("A10:H10")
    sec = ws_exec["A10"]
    sec.value = f"What This Means for {biz} — Plain-English Action Plan"
    sec.font = Font(name="Calibri", size=11, bold=True, color="0F172A")
    sec.fill = _SECTION_FILL
    sec.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws_exec.row_dimensions[10].height = 24

    top_clusters = [c.cluster_name for c in report.cluster_recommendations[:3]]
    top_phrases = [
        k.keyword_text
        for k in sorted(output.keywords, key=lambda x: x.priority_score, reverse=True)[:4]
    ]
    plain_steps = [
        (
            "Overall Recommendation",
            f"{biz} has {ready_to_buy} high-intent buyer searches out of {total_kw} total searches in {loc}. "
            + (
                f"Focus first on {'; '.join(top_clusters[:2])} to turn active searchers into inquiries."
                if top_clusters
                else "Focus on your highest-opportunity service topics first."
            ),
        ),
        (
            "Step 1 — Quick Wins (This Week)",
            f"Feature your top ready-to-buy phrases on a clear service or ad landing page with pricing & a direct call/quote button: "
            + (", ".join(top_phrases) if top_phrases else "Review the 'Customer Search Phrases' tab."),
        ),
        (
            "Step 2 — Core Website Pages (Next 1–3 Months)",
            "Create one dedicated page per topic in the 'Action Plan by Topic' tab so Google knows every service/product "
            + f"{biz} offers.",
        ),
        (
            "Step 3 — Answer Customer Questions (Ongoing)",
            "Use the common questions in the 'Customer Questions (FAQs)' tab as website FAQs and short helpful posts to win free repeat visitors.",
        ),
    ]
    for offset, (step_label, step_body) in enumerate(plain_steps):
        r = 11 + offset
        ws_exec.row_dimensions[r].height = 28
        ws_exec.merge_cells(f"A{r}:B{r}")
        ws_exec.merge_cells(f"C{r}:H{r}")
        lc = ws_exec[f"A{r}"]
        lc.value = step_label
        lc.font = Font(name="Calibri", size=10, bold=True, color="1E1B4B")
        lc.fill = _CALLOUT_FILL
        lc.alignment = Alignment(horizontal="left", vertical="center", indent=1, wrap_text=True)
        bc = ws_exec[f"C{r}"]
        bc.value = step_body
        bc.font = Font(name="Calibri", size=10, color="1E293B")
        bc.fill = _WHITE_FILL
        bc.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        for ci in range(1, 9):
            ws_exec.cell(row=r, column=ci).border = _THIN_BORDER

    # ------------------------------------------------------------------
    # Chart Data Tables (Cols A-C) + Native Charts (Anchored at Col E)
    # ------------------------------------------------------------------
    # Table 1 (Rows 16-20): Buyer Readiness Breakdown
    intent_counts = Counter(k.search_intent for k in output.keywords)
    _style_table_header(ws_exec, 16, ["Customer Buyer Stage", "Searches", "Share %"])
    intent_order = [
        SearchIntent.TRANSACTIONAL,
        SearchIntent.COMMERCIAL,
        SearchIntent.INFORMATIONAL,
        SearchIntent.NAVIGATIONAL,
    ]
    for idx, intent in enumerate(intent_order, start=17):
        cnt = intent_counts.get(intent, 0)
        ws_exec.row_dimensions[idx].height = 20
        ws_exec.cell(row=idx, column=1, value=_INTENT_PLAIN[intent]).font = Font(name="Calibri", size=10)
        c_cnt = ws_exec.cell(row=idx, column=2, value=cnt)
        c_cnt.alignment = Alignment(horizontal="right")
        c_pct = ws_exec.cell(row=idx, column=3, value=round((cnt / total_kw) * 100, 1) if total_kw else 0.0)
        c_pct.number_format = '0.0"%"'
        c_pct.alignment = Alignment(horizontal="right")
        for ci in range(1, 4):
            ws_exec.cell(row=idx, column=ci).border = _THIN_BORDER
            if idx % 2 == 0:
                ws_exec.cell(row=idx, column=ci).fill = _ZEBRA_FILL

    chart1 = DoughnutChart()
    chart1.title = f"What {biz}'s Customers Are Looking For"
    chart1.style = 10
    chart1.holeSize = 48
    chart1.width = 15.5
    chart1.height = 7.5
    data1 = Reference(ws_exec, min_col=2, min_row=16, max_row=20)
    cats1 = Reference(ws_exec, min_col=1, min_row=17, max_row=20)
    chart1.add_data(data1, titles_from_data=True)
    chart1.set_categories(cats1)
    chart1.dataLabels = DataLabelList()
    chart1.dataLabels.showPercent = True
    chart1.dataLabels.showVal = False
    ws_exec.add_chart(chart1, "E16")

    # Table 2 (Rows 23-27): Where to Use These Topics
    channel_counts = Counter(k.recommended_channel for k in output.keywords)
    _style_table_header(ws_exec, 23, ["Recommended Website / Ad Use", "Topics", "Share %"])
    chan_order = [
        RecommendedChannel.SEO_SERVICE_PAGE,
        RecommendedChannel.BOTH,
        RecommendedChannel.GOOGLE_ADS,
        RecommendedChannel.SEO_BLOG,
    ]
    for idx, ch in enumerate(chan_order, start=24):
        cnt = channel_counts.get(ch, 0)
        ws_exec.row_dimensions[idx].height = 20
        ws_exec.cell(row=idx, column=1, value=_CHANNEL_PLAIN[ch]).font = Font(name="Calibri", size=10)
        c_cnt = ws_exec.cell(row=idx, column=2, value=cnt)
        c_cnt.alignment = Alignment(horizontal="right")
        c_pct = ws_exec.cell(row=idx, column=3, value=round((cnt / total_kw) * 100, 1) if total_kw else 0.0)
        c_pct.number_format = '0.0"%"'
        c_pct.alignment = Alignment(horizontal="right")
        for ci in range(1, 4):
            ws_exec.cell(row=idx, column=ci).border = _THIN_BORDER
            if idx % 2 == 0:
                ws_exec.cell(row=idx, column=ci).fill = _ZEBRA_FILL

    chart2 = BarChart()
    chart2.type = "bar"
    chart2.style = 10
    chart2.title = f"Where {biz} Should Use These Searches"
    chart2.y_axis.title = "Website / Ad Purpose"
    chart2.x_axis.title = "Number of Search Phrases"
    chart2.legend = None
    chart2.width = 15.5
    chart2.height = 7.5
    data2 = Reference(ws_exec, min_col=2, min_row=23, max_row=27)
    cats2 = Reference(ws_exec, min_col=1, min_row=24, max_row=27)
    chart2.add_data(data2, titles_from_data=True)
    chart2.set_categories(cats2)
    ws_exec.add_chart(chart2, "E31")

    # Table 3 (Rows 30+): Top Topic Groups by Opportunity Score
    top_cluster_recs = report.cluster_recommendations[:8]
    if top_cluster_recs:
        _style_table_header(ws_exec, 30, ["Top Topic Groups", "Opportunity Score", "Search Phrases"])
        for idx, rec in enumerate(top_cluster_recs, start=31):
            ws_exec.row_dimensions[idx].height = 20
            ws_exec.cell(row=idx, column=1, value=rec.cluster_name).font = Font(name="Calibri", size=10)
            c_sc = ws_exec.cell(row=idx, column=2, value=rec.avg_priority_score)
            c_sc.alignment = Alignment(horizontal="right")
            c_kw = ws_exec.cell(row=idx, column=3, value=rec.keyword_count)
            c_kw.alignment = Alignment(horizontal="right")
            for ci in range(1, 4):
                ws_exec.cell(row=idx, column=ci).border = _THIN_BORDER
                if idx % 2 == 0:
                    ws_exec.cell(row=idx, column=ci).fill = _ZEBRA_FILL

        end_row = 30 + len(top_cluster_recs)
        chart3 = BarChart()
        chart3.type = "col"
        chart3.style = 11
        chart3.title = f"Top Topic Opportunities for {biz} (Score 0–100)"
        chart3.y_axis.title = "Opportunity Score"
        chart3.x_axis.title = "Topic Group"
        chart3.legend = None
        chart3.width = 15.5
        chart3.height = 8.0
        data3 = Reference(ws_exec, min_col=2, min_row=30, max_row=end_row)
        cats3 = Reference(ws_exec, min_col=1, min_row=31, max_row=end_row)
        chart3.add_data(data3, titles_from_data=True)
        chart3.set_categories(cats3)
        ws_exec.add_chart(chart3, "E46")

    ws_exec.column_dimensions["A"].width = 34
    ws_exec.column_dimensions["B"].width = 18
    ws_exec.column_dimensions["C"].width = 18
    ws_exec.column_dimensions["D"].width = 16
    for col_let in ("E", "F", "G", "H"):
        ws_exec.column_dimensions[col_let].width = 18

    # ------------------------------------------------------------------
    # Sheet 2: Action Plan by Topic (Plain-English Roadmap)
    # ------------------------------------------------------------------
    ws_plan = wb.create_sheet("Action Plan by Topic")
    _apply_banner(
        ws_plan,
        business_name=biz,
        title="WEBSITE & CONTENT ACTION PLAN",
        subtitle=f"Tailored topic roadmap for {biz} ({loc})  •  Organized from highest buyer value to supporting topics",
        intro=(
            f"How to use this page: Think of each row below as one topic or page to strengthen on {biz}'s website. "
            "Start with the green High Priority rows first."
        ),
        max_col=8,
    )

    plan_headers = [
        "Topic / Service Theme",
        "Priority Level",
        "Opportunity Score",
        "Customer Readiness",
        "Best Page to Build",
        f"Next Step for {biz}",
        "Search Phrases",
        "Example Phrases Customers Type",
    ]
    _style_table_header(ws_plan, 6, plan_headers)

    for idx, rec in enumerate(report.cluster_recommendations, start=7):
        ws_plan.row_dimensions[idx].height = 36
        p_label, p_fill, p_font = _priority_label(rec.avg_priority_score)
        best_page = _CHANNEL_PLAIN.get(rec.recommended_channel, rec.landing_page_type)
        readiness = (
            "Ready-to-Buy / Urgent Need"
            if rec.recommended_channel in (RecommendedChannel.GOOGLE_ADS, RecommendedChannel.BOTH)
            else "Researching / Comparing Options"
            if rec.recommended_channel == RecommendedChannel.SEO_BLOG
            else "Core Service Buyer"
        )
        vals = [
            rec.cluster_name,
            p_label,
            rec.avg_priority_score,
            readiness,
            best_page,
            rec.recommended_action,
            rec.keyword_count,
            ", ".join(rec.top_keywords[:5]),
        ]
        for ci, val in enumerate(vals, start=1):
            cell = ws_plan.cell(row=idx, column=ci, value=val)
            cell.border = _THIN_BORDER
            cell.alignment = Alignment(
                horizontal="center" if ci in (3, 7) else "left",
                vertical="center",
                wrap_text=True,
            )
            if ci == 1:
                cell.font = Font(name="Calibri", size=10, bold=True, color="0F172A")
            elif ci == 2:
                cell.fill = p_fill
                cell.font = p_font
            else:
                cell.font = Font(name="Calibri", size=10, color="1E293B")
                if idx % 2 == 0:
                    cell.fill = _ZEBRA_FILL

    if report.cluster_recommendations:
        last_plan_row = 6 + len(report.cluster_recommendations)
        ws_plan.auto_filter.ref = f"A6:H{last_plan_row}"
        ws_plan.freeze_panes = "A7"

        plan_chart = BarChart()
        plan_chart.type = "bar"
        plan_chart.style = 10
        plan_chart.title = f"{biz} — Topic Opportunity & Search Count Comparison"
        plan_chart.y_axis.title = "Topic Theme"
        plan_chart.x_axis.title = "Score"
        plan_chart.width = 20
        plan_chart.height = 9
        max_chart_row = min(last_plan_row, 18)
        plan_chart.add_data(Reference(ws_plan, min_col=3, min_row=6, max_row=max_chart_row), titles_from_data=True)
        plan_chart.add_data(Reference(ws_plan, min_col=7, min_row=6, max_row=max_chart_row), titles_from_data=True)
        plan_chart.set_categories(Reference(ws_plan, min_col=1, min_row=7, max_row=max_chart_row))
        ws_plan.add_chart(plan_chart, f"A{last_plan_row + 2}")

    ws_plan.column_dimensions["A"].width = 28
    ws_plan.column_dimensions["B"].width = 22
    ws_plan.column_dimensions["C"].width = 16
    ws_plan.column_dimensions["D"].width = 24
    ws_plan.column_dimensions["E"].width = 26
    ws_plan.column_dimensions["F"].width = 44
    ws_plan.column_dimensions["G"].width = 14
    ws_plan.column_dimensions["H"].width = 42

    # ------------------------------------------------------------------
    # Sheet 3: Customer Search Phrases (Plain-English Keyword Table)
    # ------------------------------------------------------------------
    ws_kw = wb.create_sheet("Customer Search Phrases")
    _apply_banner(
        ws_kw,
        business_name=biz,
        title="WHAT YOUR CUSTOMERS SEARCH FOR",
        subtitle=f"All {total_kw} validated search phrases for {biz}  •  Sorted from highest business opportunity",
        intro=(
            "Every row shows an exact phrase people type into Google, how ready they are to buy, where to place it on "
            f"{biz}'s website or ads, and why it matters."
        ),
        max_col=10,
    )

    kw_headers = [
        "What Customers Type in Google",
        "Topic Group",
        "Buyer Readiness",
        "Where to Use It",
        "Opportunity Score",
        "Shortlisted?",
        "Monthly Searches",
        "Est. Ad Click Cost",
        "Competition",
        f"Why This Matters for {biz}",
    ]
    _style_table_header(ws_kw, 6, kw_headers)

    sorted_kws = sorted(output.keywords, key=lambda k: k.priority_score, reverse=True)
    for idx, kw in enumerate(sorted_kws, start=7):
        ws_kw.row_dimensions[idx].height = 24
        intent_label = _INTENT_PLAIN.get(kw.search_intent, kw.search_intent.value.title())
        channel_label = _CHANNEL_PLAIN.get(kw.recommended_channel, kw.recommended_channel.value)
        demand_val: Any = kw.avg_monthly_searches if kw.avg_monthly_searches is not None else "AI Discovered"
        cpc_val: Any = round(kw.cpc_avg, 2) if kw.cpc_avg is not None else "—"
        comp_val = (
            kw.competition_level.value.title()
            if kw.competition_level.value != "UNSPECIFIED"
            else "Not Measured"
        )
        why_note = kw.rationale or f"Matches {intent_label.lower()} demand for {biz} ({kw.cluster_name})."

        vals = [
            kw.keyword_text,
            kw.cluster_name,
            intent_label,
            channel_label,
            kw.priority_score,
            "Yes — Priority" if kw.is_selected else "Optional",
            demand_val,
            cpc_val,
            comp_val,
            why_note,
        ]
        for ci, val in enumerate(vals, start=1):
            cell = ws_kw.cell(row=idx, column=ci, value=val)
            cell.border = _THIN_BORDER
            cell.alignment = Alignment(
                horizontal="center" if ci in (5, 6, 7, 8, 9) else "left",
                vertical="center",
                wrap_text=(ci == 10),
            )
            if ci == 1:
                cell.font = Font(name="Calibri", size=10, bold=True, color="0F172A")
            elif ci == 3:
                if kw.search_intent == SearchIntent.TRANSACTIONAL:
                    cell.fill = _EMERALD_SOFT
                    cell.font = Font(name="Calibri", size=10, bold=True, color="065F46")
                elif kw.search_intent == SearchIntent.COMMERCIAL:
                    cell.fill = _CALLOUT_FILL
                    cell.font = Font(name="Calibri", size=10, bold=True, color="3730A3")
                elif kw.search_intent == SearchIntent.INFORMATIONAL:
                    cell.fill = _SKY_SOFT
                    cell.font = Font(name="Calibri", size=10, color="0369A1")
                else:
                    cell.fill = _PURPLE_SOFT
                    cell.font = Font(name="Calibri", size=10, color="6B21A8")
            elif ci == 8 and isinstance(val, (int, float)):
                cell.number_format = "$#,##0.00"
                cell.font = Font(name="Calibri", size=10, color="1E293B")
            else:
                cell.font = Font(name="Calibri", size=10, color="1E293B")
                if idx % 2 == 0:
                    cell.fill = _ZEBRA_FILL

    if sorted_kws:
        ws_kw.auto_filter.ref = f"A6:J{6 + len(sorted_kws)}"
    ws_kw.freeze_panes = "A7"
    ws_kw.column_dimensions["A"].width = 32
    ws_kw.column_dimensions["B"].width = 24
    ws_kw.column_dimensions["C"].width = 28
    ws_kw.column_dimensions["D"].width = 28
    ws_kw.column_dimensions["E"].width = 16
    ws_kw.column_dimensions["F"].width = 15
    ws_kw.column_dimensions["G"].width = 16
    ws_kw.column_dimensions["H"].width = 16
    ws_kw.column_dimensions["I"].width = 15
    ws_kw.column_dimensions["J"].width = 44

    # ------------------------------------------------------------------
    # Sheet 4: Customer Questions (FAQs) — if SERP insights are present
    # ------------------------------------------------------------------
    insights = output.serp_insights
    has_serp = bool(
        insights.people_also_ask or insights.people_also_search_for or insights.autocomplete_suggestions
    )
    if has_serp:
        ws_faq = wb.create_sheet("Customer Questions (FAQs)")
        _apply_banner(
            ws_faq,
            business_name=biz,
            title="REAL CUSTOMER QUESTIONS & RELATED SEARCHES",
            subtitle=f"Live Google question & suggestion intelligence for {biz} ({loc})",
            intro=(
                f"Use these real customer questions directly on {biz}'s FAQ page, service descriptions, "
                "or sales brochures to answer buyer doubts before they ask."
            ),
            max_col=4,
        )
        _style_table_header(
            ws_faq,
            6,
            ["Customer Question / Search Idea", "Type", "Answer / Context Preview", "Related Topic"],
        )
        r_idx = 7
        for paa in insights.people_also_ask:
            ws_faq.row_dimensions[r_idx].height = 28
            for ci, val in enumerate(
                [paa.question, "Customer Question (Google PAA)", paa.snippet or paa.title or "—", paa.source_query],
                start=1,
            ):
                cell = ws_faq.cell(row=r_idx, column=ci, value=val)
                cell.border = _THIN_BORDER
                cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
                cell.font = Font(name="Calibri", size=10, bold=(ci == 1), color="0F172A")
                if r_idx % 2 == 0:
                    cell.fill = _ZEBRA_FILL
            r_idx += 1

        for pasf in insights.people_also_search_for:
            ws_faq.row_dimensions[r_idx].height = 22
            for ci, val in enumerate([pasf.query, "Related Customer Search", "—", pasf.source_query], start=1):
                cell = ws_faq.cell(row=r_idx, column=ci, value=val)
                cell.border = _THIN_BORDER
                cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
                cell.font = Font(name="Calibri", size=10, color="1E293B")
                if r_idx % 2 == 0:
                    cell.fill = _ZEBRA_FILL
            r_idx += 1

        for ac in insights.autocomplete_suggestions:
            ws_faq.row_dimensions[r_idx].height = 22
            for ci, val in enumerate([ac, "Google Autocomplete Idea", "—", "—"], start=1):
                cell = ws_faq.cell(row=r_idx, column=ci, value=val)
                cell.border = _THIN_BORDER
                cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
                cell.font = Font(name="Calibri", size=10, color="1E293B")
                if r_idx % 2 == 0:
                    cell.fill = _ZEBRA_FILL
            r_idx += 1

        ws_faq.freeze_panes = "A7"
        ws_faq.column_dimensions["A"].width = 40
        ws_faq.column_dimensions["B"].width = 28
        ws_faq.column_dimensions["C"].width = 46
        ws_faq.column_dimensions["D"].width = 24

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_marketing_excel(ws_data: MarketingWorkspace) -> bytes:
    """Build a tailored, plain-English Growth Plan Excel (.xlsx) workbook with charts."""
    wb = Workbook()
    biz = ws_data.context.business_name or "Your Business"
    today = datetime.now(timezone.utc).strftime("%b %d, %Y")
    cur = "₹" if ws_data.context.currency.upper() == "INR" else ws_data.context.currency.upper()

    # Sheet 1: Growth Overview + Funnel Chart
    ws = wb.active
    ws.title = "Growth Overview"
    _apply_banner(
        ws,
        business_name=biz,
        title="BUSINESS GROWTH & MARKETING PLAN",
        subtitle=f"{ws_data.context.business_model}  •  Market: {ws_data.context.target_market}  •  Date: {today}",
        intro=f"A simple, structured growth roadmap tailored for {biz}—covering positioning, 90-day priorities, and channel actions.",
        max_col=6,
    )

    tasks_done = sum(1 for t in ws_data.funnel_tasks if t.status == "done")
    tasks_total = len(ws_data.funnel_tasks)
    comp_count = len(ws_data.internet_intel.competitors) if ws_data.internet_intel else 0

    kpis = [
        ("A", "B", "Monthly Budget", f"{cur} {ws_data.context.monthly_budget:,.0f}", ws_data.context.team_size),
        ("C", "D", "Growth Action Tasks", f"{tasks_done}/{tasks_total} done", "Step-by-step roadmap"),
        ("E", "F", "Market & Playbooks", f"{comp_count} competitors", f"{len(ws_data.deliverables)} playbook(s) ready"),
    ]
    ws.row_dimensions[6].height = 18
    ws.row_dimensions[7].height = 24
    ws.row_dimensions[8].height = 18
    for c_start, c_end, k_title, k_val, k_sub in kpis:
        ws.merge_cells(f"{c_start}6:{c_end}6")
        ws.merge_cells(f"{c_start}7:{c_end}7")
        ws.merge_cells(f"{c_start}8:{c_end}8")
        ws[f"{c_start}6"].value = k_title
        ws[f"{c_start}6"].font = Font(name="Calibri", size=9, bold=True, color="4338CA")
        ws[f"{c_start}6"].alignment = Alignment(horizontal="center", vertical="center")
        ws[f"{c_start}7"].value = k_val
        ws[f"{c_start}7"].font = Font(name="Calibri", size=15, bold=True, color="0F172A")
        ws[f"{c_start}7"].alignment = Alignment(horizontal="center", vertical="center")
        ws[f"{c_start}8"].value = k_sub
        ws[f"{c_start}8"].font = Font(name="Calibri", size=9, color="64748B")
        ws[f"{c_start}8"].alignment = Alignment(horizontal="center", vertical="center")
        for r in (6, 7, 8):
            for col_let in (c_start, c_end):
                ws[f"{col_let}{r}"].fill = _ZEBRA_FILL
                ws[f"{col_let}{r}"].border = _CARD_BORDER

    ws.row_dimensions[10].height = 32
    ws.merge_cells("A10:F10")
    ws["A10"].value = f"Positioning for {biz}: {ws_data.context.positioning_statement or ws_data.context.primary_goal}"
    ws["A10"].font = Font(name="Calibri", size=10, color="0F172A")
    ws["A10"].fill = _SECTION_FILL
    ws["A10"].alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)

    if ws_data.plan and ws_data.plan.executive_summary:
        ws.row_dimensions[11].height = 34
        ws.merge_cells("A11:F11")
        ws["A11"].value = f"Executive Growth Plan: {ws_data.plan.executive_summary}"
        ws["A11"].font = Font(name="Calibri", size=10, color="1E1B4B")
        ws["A11"].fill = _CALLOUT_FILL
        ws["A11"].alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)

    # 5-Stage Funnel Breakdown + Bar Chart
    stage_plain = {
        "Acquisition": "Attracting Visitors",
        "Activation": "First Impression & Trial",
        "Retention": "Keeping Customers",
        "Referral": "Word of Mouth",
        "Revenue": "Turning Leads into Sales",
    }
    stage_counts = Counter(t.funnel_stage for t in ws_data.funnel_tasks)
    _style_table_header(ws, 13, ["Customer Journey Stage", "Total Actions", "Completed", "Remaining"])
    stages = ["Acquisition", "Activation", "Retention", "Referral", "Revenue"]
    for idx, st in enumerate(stages, start=14):
        tot = stage_counts.get(st, 0)
        done = sum(1 for t in ws_data.funnel_tasks if t.funnel_stage == st and t.status == "done")
        rem = max(0, tot - done)
        ws.row_dimensions[idx].height = 22
        ws.cell(row=idx, column=1, value=stage_plain[st]).font = Font(name="Calibri", size=10, bold=True)
        for ci, val in enumerate([tot, done, rem], start=2):
            c = ws.cell(row=idx, column=ci, value=val)
            c.alignment = Alignment(horizontal="center", vertical="center")
            c.font = Font(name="Calibri", size=10)
        for ci in range(1, 5):
            ws.cell(row=idx, column=ci).border = _THIN_BORDER

    chart = BarChart()
    chart.type = "col"
    chart.style = 10
    chart.title = f"{biz} — Growth Actions by Customer Stage"
    chart.y_axis.title = "Number of Actions"
    chart.x_axis.title = "Customer Journey Stage"
    chart.width = 18
    chart.height = 9
    chart.add_data(Reference(ws, min_col=2, max_col=3, min_row=13, max_row=18), titles_from_data=True)
    chart.set_categories(Reference(ws, min_col=1, min_row=14, max_row=18))
    chart.dataLabels = DataLabelList()
    chart.dataLabels.showVal = True
    ws.add_chart(chart, "A20")

    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 16
    ws.column_dimensions["C"].width = 16
    ws.column_dimensions["D"].width = 16
    ws.column_dimensions["E"].width = 20
    ws.column_dimensions["F"].width = 20

    # Sheet 2: Action Checklist
    ws_act = wb.create_sheet("Growth Action Checklist")
    _apply_banner(
        ws_act,
        business_name=biz,
        title="STEP-BY-STEP GROWTH ACTION CHECKLIST",
        subtitle=f"Actionable growth tasks tailored for {biz}",
        intro="Work through High Impact items first across each customer stage.",
        max_col=6,
    )
    _style_table_header(ws_act, 6, ["#", "Customer Stage", "Action Step", "Channel", "Impact", "Status"])
    for idx, t in enumerate(ws_data.funnel_tasks, start=7):
        ws_act.row_dimensions[idx].height = 32
        st_lbl = "Done" if t.status == "done" else "In Progress" if t.status == "in_progress" else "To Do"
        vals = [idx - 6, stage_plain.get(t.funnel_stage, t.funnel_stage), t.title, t.channel, t.impact, st_lbl]
        for ci, val in enumerate(vals, start=1):
            cell = ws_act.cell(row=idx, column=ci, value=val)
            cell.border = _THIN_BORDER
            cell.alignment = Alignment(horizontal="center" if ci in (1, 5, 6) else "left", vertical="center", wrap_text=True)
            cell.font = Font(name="Calibri", size=10, bold=(ci in (1, 3)))
            if idx % 2 == 0:
                cell.fill = _ZEBRA_FILL
    ws_act.column_dimensions["A"].width = 8
    ws_act.column_dimensions["B"].width = 24
    ws_act.column_dimensions["C"].width = 44
    ws_act.column_dimensions["D"].width = 20
    ws_act.column_dimensions["E"].width = 14
    ws_act.column_dimensions["F"].width = 14

    # Sheet 3: Competitor Snapshot (if available)
    if ws_data.internet_intel and ws_data.internet_intel.competitors:
        ws_comp = wb.create_sheet("Competitor Snapshot")
        _apply_banner(
            ws_comp,
            business_name=biz,
            title="COMPETITOR & MARKET OPPORTUNITIES",
            subtitle=f"Live market observations for {biz}",
            intro="See how competitors position themselves and the gaps your business can win.",
            max_col=4,
        )
        _style_table_header(ws_comp, 6, ["Competitor", "Website", "Observed Positioning", "Gaps We Can Win"])
        for idx, comp in enumerate(ws_data.internet_intel.competitors, start=7):
            ws_comp.row_dimensions[idx].height = 38
            vals = [comp.name, comp.url, comp.observed_positioning, " | ".join(comp.key_gaps_we_can_win)]
            for ci, val in enumerate(vals, start=1):
                cell = ws_comp.cell(row=idx, column=ci, value=val)
                cell.border = _THIN_BORDER
                cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
                cell.font = Font(name="Calibri", size=10, bold=(ci == 1))
                if idx % 2 == 0:
                    cell.fill = _ZEBRA_FILL
        ws_comp.column_dimensions["A"].width = 24
        ws_comp.column_dimensions["B"].width = 28
        ws_comp.column_dimensions["C"].width = 38
        ws_comp.column_dimensions["D"].width = 44

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_ads_campaign_excel(campaign: AdCampaignWorkspace) -> bytes:
    """Build a tailored, plain-English Paid Ads & Lead Forecast Excel workbook (.xlsx) with charts."""
    wb = Workbook()
    biz = campaign.request.business_name or "Your Business"
    today = datetime.now(timezone.utc).strftime("%b %d, %Y")

    sim = campaign.unit_economics.lead_simulation or simulate_ads_lead_forecast(
        AdLeadSimulationRequest(
            industry=campaign.request.industry,
            objective=campaign.request.objective,
            platforms=campaign.request.platforms,
            daily_budget=campaign.request.daily_budget,
            currency=campaign.request.currency,
            target_country=campaign.request.target_country,
        ),
        campaign=campaign,
    )

    ws = wb.active
    ws.title = "Ads & Lead Forecast"
    _apply_banner(
        ws,
        business_name=biz,
        title="AD BUDGET & LEAD FORECAST REPORT",
        subtitle=(
            f"Prepared for {biz}  •  Industry: {campaign.request.industry}  •  "
            f"Region: {campaign.request.target_region} ({campaign.request.target_country})  •  Date: {today}"
        ),
        intro=(
            f"Plain-English Summary for {biz}: See how much your planned ad budget can generate in expected monthly "
            "leads, compare budget levels visually, and review ready-to-launch ad copy concepts."
        ),
        max_col=7,
    )

    cur = "₹" if sim.currency.upper() == "INR" else sim.currency
    kpis = [
        ("A", "B", "Planned Monthly Spend", f"{cur} {sim.monthly_budget:,.0f}", f"{cur} {sim.daily_budget:,.0f} per day"),
        (
            "C",
            "D",
            "Expected Leads / Month",
            f"{round(sim.estimated_leads_monthly.conservative)}–{round(sim.estimated_leads_monthly.optimistic)}",
            f"Midpoint estimate: ~{round(sim.estimated_leads_monthly.expected)} leads",
        ),
        (
            "E",
            "F",
            "Estimated Cost Per Lead",
            f"{cur} {sim.estimated_cpl.expected:,.2f}",
            f"Estimated clicks: {sim.estimated_clicks_monthly:,}/mo",
        ),
    ]
    ws.row_dimensions[6].height = 18
    ws.row_dimensions[7].height = 24
    ws.row_dimensions[8].height = 18
    for c_start, c_end, k_title, k_val, k_sub in kpis:
        ws.merge_cells(f"{c_start}6:{c_end}6")
        ws.merge_cells(f"{c_start}7:{c_end}7")
        ws.merge_cells(f"{c_start}8:{c_end}8")
        ws[f"{c_start}6"].value = k_title
        ws[f"{c_start}6"].font = Font(name="Calibri", size=9, bold=True, color="4338CA")
        ws[f"{c_start}6"].alignment = Alignment(horizontal="center", vertical="center")
        ws[f"{c_start}7"].value = k_val
        ws[f"{c_start}7"].font = Font(name="Calibri", size=15, bold=True, color="0F172A")
        ws[f"{c_start}7"].alignment = Alignment(horizontal="center", vertical="center")
        ws[f"{c_start}8"].value = k_sub
        ws[f"{c_start}8"].font = Font(name="Calibri", size=9, color="64748B")
        ws[f"{c_start}8"].alignment = Alignment(horizontal="center", vertical="center")
        for r in (6, 7, 8):
            for col_let in (c_start, c_end):
                ws[f"{col_let}{r}"].fill = _ZEBRA_FILL
                ws[f"{col_let}{r}"].border = _CARD_BORDER

    # Scenario Table (Rows 10-14)
    _style_table_header(
        ws,
        10,
        [
            "Budget Tier",
            f"Daily Spend ({cur})",
            f"Monthly Spend ({cur})",
            "Est. Monthly Clicks",
            "Conservative Leads",
            "Expected Leads",
            "Optimistic Leads",
        ],
    )
    for idx, sc in enumerate(sim.scenarios, start=11):
        ws.row_dimensions[idx].height = 22
        vals = [
            sc.label,
            sc.daily_budget,
            sc.monthly_budget,
            sc.expected_clicks_monthly,
            round(sc.expected_leads_monthly.conservative, 1),
            round(sc.expected_leads_monthly.expected, 1),
            round(sc.expected_leads_monthly.optimistic, 1),
        ]
        for ci, val in enumerate(vals, start=1):
            cell = ws.cell(row=idx, column=ci, value=val)
            cell.border = _THIN_BORDER
            cell.alignment = Alignment(horizontal="left" if ci == 1 else "right", vertical="center")
            cell.font = Font(name="Calibri", size=10, bold=(ci in (1, 6)))
            if idx % 2 == 0:
                cell.fill = _ZEBRA_FILL

    # Spend vs Expected Leads Chart
    lead_chart = BarChart()
    lead_chart.type = "col"
    lead_chart.style = 10
    lead_chart.title = f"{biz} — Expected Monthly Leads by Budget Tier"
    lead_chart.y_axis.title = "Estimated Leads / Month"
    lead_chart.x_axis.title = "Budget Level"
    lead_chart.width = 18
    lead_chart.height = 8.5
    lead_chart.add_data(Reference(ws, min_col=5, max_col=7, min_row=10, max_row=14), titles_from_data=True)
    lead_chart.set_categories(Reference(ws, min_col=1, min_row=11, max_row=14))
    ws.add_chart(lead_chart, "A17")

    # Disclaimer note
    ws.merge_cells("A34:G34")
    disc = ws["A34"]
    disc.value = f"Note (Estimation Only): {sim.disclaimer}"
    disc.font = Font(name="Calibri", size=9, italic=True, color="92400E")
    disc.fill = _AMBER_SOFT
    disc.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)
    ws.row_dimensions[34].height = 28

    for col_let in ("A", "B", "C", "D", "E", "F", "G"):
        ws.column_dimensions[col_let].width = 20

    # Sheet 2: Ad Concepts & Copy
    ws_copy = wb.create_sheet("Ad Copy & Angles")
    _apply_banner(
        ws_copy,
        business_name=biz,
        title="READY-TO-USE AD ANGLES & COPY",
        subtitle=f"Tailored ad messages for {biz}  •  Brand Offer: {campaign.brand_dna.value_proposition[:120]}",
        intro="Each row gives your team a complete ad angle, hook, Facebook/Instagram text, and Google Search headlines.",
        max_col=6,
    )
    _style_table_header(
        ws_copy,
        6,
        ["Concept Name", "Angle", "Opening Hook", "Meta Headline", "Meta Ad Text", "Google Search Headlines"],
    )
    for idx, c in enumerate(campaign.concepts, start=7):
        ws_copy.row_dimensions[idx].height = 48
        vals = [
            c.title,
            c.angle,
            c.hook,
            c.meta_headline,
            c.meta_primary_text,
            " | ".join(c.google_headlines),
        ]
        for ci, val in enumerate(vals, start=1):
            cell = ws_copy.cell(row=idx, column=ci, value=val)
            cell.border = _THIN_BORDER
            cell.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
            cell.font = Font(name="Calibri", size=10, bold=(ci == 1))
            if idx % 2 == 0:
                cell.fill = _ZEBRA_FILL
    ws_copy.column_dimensions["A"].width = 24
    ws_copy.column_dimensions["B"].width = 20
    ws_copy.column_dimensions["C"].width = 30
    ws_copy.column_dimensions["D"].width = 24
    ws_copy.column_dimensions["E"].width = 40
    ws_copy.column_dimensions["F"].width = 36

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_marketing_excel(ws_data: MarketingWorkspace) -> bytes:
    """Build a tailored, plain-English Growth Plan Excel (.xlsx) workbook with charts."""
    wb = Workbook()
    biz = ws_data.context.business_name or "Your Business"
    today = datetime.now(timezone.utc).strftime("%b %d, %Y")
    cur = "₹" if ws_data.context.currency.upper() == "INR" else ws_data.context.currency.upper()

    # Sheet 1: Growth Overview + Funnel Chart
    ws = wb.active
    ws.title = "Growth Overview"
    _apply_banner(
        ws,
        business_name=biz,
        title="BUSINESS GROWTH & MARKETING PLAN",
        subtitle=f"{ws_data.context.business_model}  •  Market: {ws_data.context.target_market}  •  Date: {today}",
        intro=f"A simple, structured growth roadmap tailored for {biz}—covering positioning, 90-day priorities, and channel actions.",
        max_col=6,
    )

    tasks_done = sum(1 for t in ws_data.funnel_tasks if t.status == "done")
    tasks_total = len(ws_data.funnel_tasks)
    comp_count = len(ws_data.internet_intel.competitors) if ws_data.internet_intel else 0

    kpis = [
        ("A", "B", "Monthly Budget", f"{cur} {ws_data.context.monthly_budget:,.0f}", ws_data.context.team_size),
        ("C", "D", "Growth Action Tasks", f"{tasks_done}/{tasks_total} done", "Step-by-step roadmap"),
        ("E", "F", "Market & Playbooks", f"{comp_count} competitors", f"{len(ws_data.deliverables)} playbook(s) ready"),
    ]
    ws.row_dimensions[6].height = 18
    ws.row_dimensions[7].height = 24
    ws.row_dimensions[8].height = 18
    for c_start, c_end, k_title, k_val, k_sub in kpis:
        ws.merge_cells(f"{c_start}6:{c_end}6")
        ws.merge_cells(f"{c_start}7:{c_end}7")
        ws.merge_cells(f"{c_start}8:{c_end}8")
        ws[f"{c_start}6"].value = k_title
        ws[f"{c_start}6"].font = Font(name="Calibri", size=9, bold=True, color="4338CA")
        ws[f"{c_start}6"].alignment = Alignment(horizontal="center", vertical="center")
        ws[f"{c_start}7"].value = k_val
        ws[f"{c_start}7"].font = Font(name="Calibri", size=15, bold=True, color="0F172A")
        ws[f"{c_start}7"].alignment = Alignment(horizontal="center", vertical="center")
        ws[f"{c_start}8"].value = k_sub
        ws[f"{c_start}8"].font = Font(name="Calibri", size=9, color="64748B")
        ws[f"{c_start}8"].alignment = Alignment(horizontal="center", vertical="center")
        for r in (6, 7, 8):
            for col_let in (c_start, c_end):
                ws[f"{col_let}{r}"].fill = _ZEBRA_FILL
                ws[f"{col_let}{r}"].border = _CARD_BORDER

    ws.row_dimensions[10].height = 32
    ws.merge_cells("A10:F10")
    ws["A10"].value = f"Positioning for {biz}: {ws_data.context.positioning_statement or ws_data.context.primary_goal}"
    ws["A10"].font = Font(name="Calibri", size=10, color="0F172A")
    ws["A10"].fill = _SECTION_FILL
    ws["A10"].alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)

    if ws_data.plan and ws_data.plan.executive_summary:
        ws.row_dimensions[11].height = 34
        ws.merge_cells("A11:F11")
        ws["A11"].value = f"Executive Growth Plan: {ws_data.plan.executive_summary}"
        ws["A11"].font = Font(name="Calibri", size=10, color="1E1B4B")
        ws["A11"].fill = _CALLOUT_FILL
        ws["A11"].alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)

    # 5-Stage Funnel Breakdown + Bar Chart
    stage_plain = {
        "Acquisition": "Attracting Visitors",
        "Activation": "First Impression & Trial",
        "Retention": "Keeping Customers",
        "Referral": "Word of Mouth",
        "Revenue": "Turning Leads into Sales",
    }
    stage_counts = Counter(t.funnel_stage for t in ws_data.funnel_tasks)
    _style_table_header(ws, 13, ["Customer Journey Stage", "Total Actions", "Completed", "Remaining"])
    stages = ["Acquisition", "Activation", "Retention", "Referral", "Revenue"]
    for idx, st in enumerate(stages, start=14):
        tot = stage_counts.get(st, 0)
        done = sum(1 for t in ws_data.funnel_tasks if t.funnel_stage == st and t.status == "done")
        rem = max(0, tot - done)
        ws.row_dimensions[idx].height = 22
        ws.cell(row=idx, column=1, value=stage_plain[st]).font = Font(name="Calibri", size=10, bold=True)
        for ci, val in enumerate([tot, done, rem], start=2):
            c = ws.cell(row=idx, column=ci, value=val)
            c.alignment = Alignment(horizontal="center", vertical="center")
            c.font = Font(name="Calibri", size=10)
        for ci in range(1, 5):
            ws.cell(row=idx, column=ci).border = _THIN_BORDER

    chart = BarChart()
    chart.type = "col"
    chart.style = 10
    chart.title = f"{biz} — Growth Actions by Customer Stage"
    chart.y_axis.title = "Number of Actions"
    chart.x_axis.title = "Customer Journey Stage"
    chart.width = 18
    chart.height = 9
    chart.add_data(Reference(ws, min_col=2, max_col=3, min_row=13, max_row=18), titles_from_data=True)
    chart.set_categories(Reference(ws, min_col=1, min_row=14, max_row=18))
    chart.dataLabels = DataLabelList()
    chart.dataLabels.showVal = True
    ws.add_chart(chart, "A20")

    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 16
    ws.column_dimensions["C"].width = 16
    ws.column_dimensions["D"].width = 16
    ws.column_dimensions["E"].width = 20
    ws.column_dimensions["F"].width = 20

    # Sheet 2: Action Checklist
    ws_act = wb.create_sheet("Growth Action Checklist")
    _apply_banner(
        ws_act,
        business_name=biz,
        title="STEP-BY-STEP GROWTH ACTION CHECKLIST",
        subtitle=f"Actionable growth tasks tailored for {biz}",
        intro="Work through High Impact items first across each customer stage.",
        max_col=6,
    )
    _style_table_header(ws_act, 6, ["#", "Customer Stage", "Action Step", "Channel", "Impact", "Status"])
    for idx, t in enumerate(ws_data.funnel_tasks, start=7):
        ws_act.row_dimensions[idx].height = 32
        st_lbl = "Done" if t.status == "done" else "In Progress" if t.status == "in_progress" else "To Do"
        vals = [idx - 6, stage_plain.get(t.funnel_stage, t.funnel_stage), t.title, t.channel, t.impact, st_lbl]
        for ci, val in enumerate(vals, start=1):
            cell = ws_act.cell(row=idx, column=ci, value=val)
            cell.border = _THIN_BORDER
            cell.alignment = Alignment(horizontal="center" if ci in (1, 5, 6) else "left", vertical="center", wrap_text=True)
            cell.font = Font(name="Calibri", size=10, bold=(ci in (1, 3)))
            if idx % 2 == 0:
                cell.fill = _ZEBRA_FILL
    ws_act.column_dimensions["A"].width = 8
    ws_act.column_dimensions["B"].width = 24
    ws_act.column_dimensions["C"].width = 44
    ws_act.column_dimensions["D"].width = 20
    ws_act.column_dimensions["E"].width = 14
    ws_act.column_dimensions["F"].width = 14

    # Sheet 3: Competitor Snapshot (if available)
    if ws_data.internet_intel and ws_data.internet_intel.competitors:
        ws_comp = wb.create_sheet("Competitor Snapshot")
        _apply_banner(
            ws_comp,
            business_name=biz,
            title="COMPETITOR & MARKET OPPORTUNITIES",
            subtitle=f"Live market observations for {biz}",
            intro="See how competitors position themselves and the gaps your business can win.",
            max_col=4,
        )
        _style_table_header(ws_comp, 6, ["Competitor", "Website", "Observed Positioning", "Gaps We Can Win"])
        for idx, comp in enumerate(ws_data.internet_intel.competitors, start=7):
            ws_comp.row_dimensions[idx].height = 38
            vals = [comp.name, comp.url, comp.observed_positioning, " | ".join(comp.key_gaps_we_can_win)]
            for ci, val in enumerate(vals, start=1):
                cell = ws_comp.cell(row=idx, column=ci, value=val)
                cell.border = _THIN_BORDER
                cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
                cell.font = Font(name="Calibri", size=10, bold=(ci == 1))
                if idx % 2 == 0:
                    cell.fill = _ZEBRA_FILL
        ws_comp.column_dimensions["A"].width = 24
        ws_comp.column_dimensions["B"].width = 28
        ws_comp.column_dimensions["C"].width = 38
        ws_comp.column_dimensions["D"].width = 44

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _seo_health_badge(score: int) -> tuple[str, PatternFill, Font]:
    if score >= 80:
        return (
            "Strong (Healthy)",
            _EMERALD_SOFT,
            Font(name="Calibri", size=10, bold=True, color="065F46"),
        )
    if score >= 60:
        return (
            "Good (Minor Fixes)",
            _CALLOUT_FILL,
            Font(name="Calibri", size=10, bold=True, color="3730A3"),
        )
    if score >= 40:
        return (
            "Needs Attention",
            _AMBER_SOFT,
            Font(name="Calibri", size=10, bold=True, color="92400E"),
        )
    return (
        "Needs Urgent Fix",
        PatternFill("solid", fgColor="FFF1F2"),
        Font(name="Calibri", size=10, bold=True, color="BE123C"),
    )


def export_seo_audit_excel(
    audit: SeoAuditResult,
    *,
    business_name: Optional[str] = None,
) -> bytes:
    """Build a simple, visual, beginner-friendly SEO Audit Excel (.xlsx) workbook."""
    wb = Workbook()
    biz = resolve_audit_business_name(audit, business_name)
    today = datetime.now(timezone.utc).strftime("%b %d, %Y")

    # Sheet 1: Simple SEO Health Summary + Visual Charts
    ws = wb.active
    ws.title = "Website Health Summary"
    _apply_banner(
        ws,
        business_name=biz,
        title="WEBSITE HEALTH & SEO REPORT",
        subtitle=f"Prepared for {biz}  •  Business Type: {audit.business_type}  •  Pages Checked: {audit.pages_crawled}  •  Date: {today}",
        intro=(
            f"Plain-English Guide for {biz}: Each score below runs from 0 to 100 (80+ means Strong). "
            "Focus first on any area marked Needs Urgent Fix or Needs Attention."
        ),
        max_col=6,
    )

    kpis = [
        ("A", "B", "Overall Website Score", f"{audit.health_score}/100", f"Rating: {audit.health_grade}"),
        ("C", "D", "Customer Trust Score", f"{audit.eeat.overall_eeat}/100", "Experience, Expertise & Trust"),
        ("E", "F", "Pages Checked", f"{audit.pages_crawled}", f"Google Site Map: {'Found' if audit.ai_readiness.sitemap_present else 'Missing'}"),
    ]
    ws.row_dimensions[6].height = 18
    ws.row_dimensions[7].height = 24
    ws.row_dimensions[8].height = 18
    for c_start, c_end, k_title, k_val, k_sub in kpis:
        ws.merge_cells(f"{c_start}6:{c_end}6")
        ws.merge_cells(f"{c_start}7:{c_end}7")
        ws.merge_cells(f"{c_start}8:{c_end}8")
        ws[f"{c_start}6"].value = k_title
        ws[f"{c_start}6"].font = Font(name="Calibri", size=9, bold=True, color="4338CA")
        ws[f"{c_start}6"].alignment = Alignment(horizontal="center", vertical="center")
        ws[f"{c_start}7"].value = k_val
        ws[f"{c_start}7"].font = Font(name="Calibri", size=15, bold=True, color="0F172A")
        ws[f"{c_start}7"].alignment = Alignment(horizontal="center", vertical="center")
        ws[f"{c_start}8"].value = k_sub
        ws[f"{c_start}8"].font = Font(name="Calibri", size=9, color="64748B")
        ws[f"{c_start}8"].alignment = Alignment(horizontal="center", vertical="center")
        for r in (6, 7, 8):
            for col_let in (c_start, c_end):
                ws[f"{col_let}{r}"].fill = _ZEBRA_FILL
                ws[f"{col_let}{r}"].border = _CARD_BORDER

    # Verdict + Biggest Opportunity
    ws.row_dimensions[10].height = 36
    ws.merge_cells("A10:F10")
    ws["A10"].value = f"What This Means for {biz}: {audit.executive_verdict}"
    ws["A10"].font = Font(name="Calibri", size=10, color="0F172A")
    ws["A10"].fill = _SECTION_FILL
    ws["A10"].alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)

    ws.row_dimensions[11].height = 28
    ws.merge_cells("A11:F11")
    ws["A11"].value = f"#1 Biggest Opportunity: {audit.biggest_lever}"
    ws["A11"].font = Font(name="Calibri", size=10, bold=True, color="92400E")
    ws["A11"].fill = _AMBER_SOFT
    ws["A11"].alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)

    # Category Breakdown Table + Clear Column Chart (0-100 scale + Goal 80 + Value Labels)
    _style_table_header(
        ws,
        13,
        ["Website Area", "Your Score (0–100)", "Target Goal", "Health Rating", "What This Means for Your Business", "Checks"],
    )
    for idx, cat in enumerate(audit.categories, start=14):
        short_label = _plain_category_short(cat)
        _, c_desc = _plain_category(cat)
        h_label, h_fill, h_font = _seo_health_badge(cat.score)
        ws.row_dimensions[idx].height = 28
        ws.cell(row=idx, column=1, value=short_label).font = Font(name="Calibri", size=10, bold=True, color="0F172A")
        c_sc = ws.cell(row=idx, column=2, value=cat.score)
        c_sc.alignment = Alignment(horizontal="center", vertical="center")
        c_sc.font = Font(name="Calibri", size=10, bold=True, color="0F172A")
        c_tgt = ws.cell(row=idx, column=3, value=80)
        c_tgt.alignment = Alignment(horizontal="center", vertical="center")
        c_tgt.font = Font(name="Calibri", size=10, color="64748B")
        c_st = ws.cell(row=idx, column=4, value=h_label)
        c_st.fill = h_fill
        c_st.font = h_font
        c_st.alignment = Alignment(horizontal="center", vertical="center")
        ws.merge_cells(start_row=idx, start_column=5, end_row=idx, end_column=6)
        c_ds = ws.cell(row=idx, column=5, value=c_desc)
        c_ds.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        for ci in range(1, 7):
            ws.cell(row=idx, column=ci).border = _THIN_BORDER

    if audit.categories:
        end_row = 13 + len(audit.categories)
        chart = BarChart()
        chart.type = "col"
        chart.grouping = "clustered"
        chart.overlap = -15
        chart.style = 10
        chart.title = f"{biz} — Website Score vs. Target Goal (80/100)"
        chart.y_axis.title = "Score (Out of 100)"
        chart.x_axis.title = "Website Area"
        chart.y_axis.scaling.min = 0
        chart.y_axis.scaling.max = 100
        chart.y_axis.majorUnit = 20
        chart.width = 21
        chart.height = 10
        chart.add_data(Reference(ws, min_col=2, max_col=3, min_row=13, max_row=end_row), titles_from_data=True)
        chart.set_categories(Reference(ws, min_col=1, min_row=14, max_row=end_row))
        chart.dataLabels = DataLabelList()
        chart.dataLabels.showVal = True
        ws.add_chart(chart, f"A{end_row + 2}")

        # 4-Part Customer Trust Score Table + Chart placed cleanly below the first chart
        trust_start = end_row + 23
        _style_table_header(ws, trust_start, ["Customer Trust Area", "Score (0–100)", "Rating"])
        trust_rows = [
            ("Real-World Experience", audit.eeat.experience),
            ("Subject Expertise", audit.eeat.expertise),
            ("Reputation & Authority", audit.eeat.authoritativeness),
            ("Trust & Safety", audit.eeat.trustworthiness),
        ]
        for offset, (t_lbl, t_val) in enumerate(trust_rows, start=1):
            r = trust_start + offset
            ws.row_dimensions[r].height = 22
            t_badge, t_fill, t_font = _seo_health_badge(t_val)
            ws.cell(row=r, column=1, value=t_lbl).font = Font(name="Calibri", size=10, bold=True)
            c_tv = ws.cell(row=r, column=2, value=t_val)
            c_tv.alignment = Alignment(horizontal="center", vertical="center")
            c_tb = ws.cell(row=r, column=3, value=t_badge)
            c_tb.fill = t_fill
            c_tb.font = t_font
            c_tb.alignment = Alignment(horizontal="center", vertical="center")
            for ci in range(1, 4):
                ws.cell(row=r, column=ci).border = _THIN_BORDER

        trust_chart = BarChart()
        trust_chart.type = "col"
        trust_chart.style = 11
        trust_chart.title = f"{biz} — Customer Trust Breakdown (0–100)"
        trust_chart.y_axis.title = "Score (Out of 100)"
        trust_chart.y_axis.scaling.min = 0
        trust_chart.y_axis.scaling.max = 100
        trust_chart.y_axis.majorUnit = 20
        trust_chart.legend = None
        trust_chart.width = 14
        trust_chart.height = 7.5
        trust_chart.add_data(Reference(ws, min_col=2, min_row=trust_start, max_row=trust_start + 4), titles_from_data=True)
        trust_chart.set_categories(Reference(ws, min_col=1, min_row=trust_start + 1, max_row=trust_start + 4))
        trust_chart.dataLabels = DataLabelList()
        trust_chart.dataLabels.showVal = True
        ws.add_chart(trust_chart, f"D{trust_start}")

    ws.column_dimensions["A"].width = 24
    ws.column_dimensions["B"].width = 18
    ws.column_dimensions["C"].width = 14
    ws.column_dimensions["D"].width = 20
    ws.column_dimensions["E"].width = 28
    ws.column_dimensions["F"].width = 28

    # Sheet 2: Simple Fix Checklist
    ws_act = wb.create_sheet("Top Fixes Checklist")
    _apply_banner(
        ws_act,
        business_name=biz,
        title="SIMPLE STEP-BY-STEP FIX CHECKLIST",
        subtitle=f"Prioritized improvements for {biz}—start from #1 at the top",
        intro="Each row explains what to improve in plain English, why it helps, and how to confirm it's done.",
        max_col=5,
    )
    _style_table_header(ws_act, 6, ["#", "Priority", "What to Improve", "Simple Action Step", "How to Verify"])
    for idx, item in enumerate(audit.action_plan[:15], start=7):
        ws_act.row_dimensions[idx].height = 36
        vals = [idx - 6, item.priority, item.title, item.action, item.verify_check]
        for ci, val in enumerate(vals, start=1):
            cell = ws_act.cell(row=idx, column=ci, value=val)
            cell.border = _THIN_BORDER
            cell.alignment = Alignment(horizontal="center" if ci in (1, 2) else "left", vertical="center", wrap_text=True)
            cell.font = Font(name="Calibri", size=10, bold=(ci in (1, 3)))
            if idx % 2 == 0:
                cell.fill = _ZEBRA_FILL
    ws_act.column_dimensions["A"].width = 8
    ws_act.column_dimensions["B"].width = 14
    ws_act.column_dimensions["C"].width = 30
    ws_act.column_dimensions["D"].width = 48
    ws_act.column_dimensions["E"].width = 36

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_marketing_excel(ws_data: MarketingWorkspace) -> bytes:
    """Build a tailored, plain-English Growth Plan Excel (.xlsx) workbook with charts."""
    wb = Workbook()
    biz = ws_data.context.business_name or "Your Business"
    today = datetime.now(timezone.utc).strftime("%b %d, %Y")
    cur = "₹" if ws_data.context.currency.upper() == "INR" else ws_data.context.currency.upper()

    # Sheet 1: Growth Overview + Funnel Chart
    ws = wb.active
    ws.title = "Growth Overview"
    _apply_banner(
        ws,
        business_name=biz,
        title="BUSINESS GROWTH & MARKETING PLAN",
        subtitle=f"{ws_data.context.business_model}  •  Market: {ws_data.context.target_market}  •  Date: {today}",
        intro=f"A simple, structured growth roadmap tailored for {biz}—covering positioning, 90-day priorities, and channel actions.",
        max_col=6,
    )

    tasks_done = sum(1 for t in ws_data.funnel_tasks if t.status == "done")
    tasks_total = len(ws_data.funnel_tasks)
    comp_count = len(ws_data.internet_intel.competitors) if ws_data.internet_intel else 0

    kpis = [
        ("A", "B", "Monthly Budget", f"{cur} {ws_data.context.monthly_budget:,.0f}", ws_data.context.team_size),
        ("C", "D", "Growth Action Tasks", f"{tasks_done}/{tasks_total} done", "Step-by-step roadmap"),
        ("E", "F", "Market & Playbooks", f"{comp_count} competitors", f"{len(ws_data.deliverables)} playbook(s) ready"),
    ]
    ws.row_dimensions[6].height = 18
    ws.row_dimensions[7].height = 24
    ws.row_dimensions[8].height = 18
    for c_start, c_end, k_title, k_val, k_sub in kpis:
        ws.merge_cells(f"{c_start}6:{c_end}6")
        ws.merge_cells(f"{c_start}7:{c_end}7")
        ws.merge_cells(f"{c_start}8:{c_end}8")
        ws[f"{c_start}6"].value = k_title
        ws[f"{c_start}6"].font = Font(name="Calibri", size=9, bold=True, color="4338CA")
        ws[f"{c_start}6"].alignment = Alignment(horizontal="center", vertical="center")
        ws[f"{c_start}7"].value = k_val
        ws[f"{c_start}7"].font = Font(name="Calibri", size=15, bold=True, color="0F172A")
        ws[f"{c_start}7"].alignment = Alignment(horizontal="center", vertical="center")
        ws[f"{c_start}8"].value = k_sub
        ws[f"{c_start}8"].font = Font(name="Calibri", size=9, color="64748B")
        ws[f"{c_start}8"].alignment = Alignment(horizontal="center", vertical="center")
        for r in (6, 7, 8):
            for col_let in (c_start, c_end):
                ws[f"{col_let}{r}"].fill = _ZEBRA_FILL
                ws[f"{col_let}{r}"].border = _CARD_BORDER

    ws.row_dimensions[10].height = 32
    ws.merge_cells("A10:F10")
    ws["A10"].value = f"Positioning for {biz}: {ws_data.context.positioning_statement or ws_data.context.primary_goal}"
    ws["A10"].font = Font(name="Calibri", size=10, color="0F172A")
    ws["A10"].fill = _SECTION_FILL
    ws["A10"].alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)

    if ws_data.plan and ws_data.plan.executive_summary:
        ws.row_dimensions[11].height = 34
        ws.merge_cells("A11:F11")
        ws["A11"].value = f"Executive Growth Plan: {ws_data.plan.executive_summary}"
        ws["A11"].font = Font(name="Calibri", size=10, color="1E1B4B")
        ws["A11"].fill = _CALLOUT_FILL
        ws["A11"].alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)

    # 5-Stage Funnel Breakdown + Bar Chart
    stage_plain = {
        "Acquisition": "Attracting Visitors",
        "Activation": "First Impression & Trial",
        "Retention": "Keeping Customers",
        "Referral": "Word of Mouth",
        "Revenue": "Turning Leads into Sales",
    }
    stage_counts = Counter(t.funnel_stage for t in ws_data.funnel_tasks)
    _style_table_header(ws, 13, ["Customer Journey Stage", "Total Actions", "Completed", "Remaining"])
    stages = ["Acquisition", "Activation", "Retention", "Referral", "Revenue"]
    for idx, st in enumerate(stages, start=14):
        tot = stage_counts.get(st, 0)
        done = sum(1 for t in ws_data.funnel_tasks if t.funnel_stage == st and t.status == "done")
        rem = max(0, tot - done)
        ws.row_dimensions[idx].height = 22
        ws.cell(row=idx, column=1, value=stage_plain[st]).font = Font(name="Calibri", size=10, bold=True)
        for ci, val in enumerate([tot, done, rem], start=2):
            c = ws.cell(row=idx, column=ci, value=val)
            c.alignment = Alignment(horizontal="center", vertical="center")
            c.font = Font(name="Calibri", size=10)
        for ci in range(1, 5):
            ws.cell(row=idx, column=ci).border = _THIN_BORDER

    chart = BarChart()
    chart.type = "col"
    chart.style = 10
    chart.title = f"{biz} — Growth Actions by Customer Stage"
    chart.y_axis.title = "Number of Actions"
    chart.x_axis.title = "Customer Journey Stage"
    chart.width = 18
    chart.height = 9
    chart.add_data(Reference(ws, min_col=2, max_col=3, min_row=13, max_row=18), titles_from_data=True)
    chart.set_categories(Reference(ws, min_col=1, min_row=14, max_row=18))
    chart.dataLabels = DataLabelList()
    chart.dataLabels.showVal = True
    ws.add_chart(chart, "A20")

    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 16
    ws.column_dimensions["C"].width = 16
    ws.column_dimensions["D"].width = 16
    ws.column_dimensions["E"].width = 20
    ws.column_dimensions["F"].width = 20

    # Sheet 2: Action Checklist
    ws_act = wb.create_sheet("Growth Action Checklist")
    _apply_banner(
        ws_act,
        business_name=biz,
        title="STEP-BY-STEP GROWTH ACTION CHECKLIST",
        subtitle=f"Actionable growth tasks tailored for {biz}",
        intro="Work through High Impact items first across each customer stage.",
        max_col=6,
    )
    _style_table_header(ws_act, 6, ["#", "Customer Stage", "Action Step", "Channel", "Impact", "Status"])
    for idx, t in enumerate(ws_data.funnel_tasks, start=7):
        ws_act.row_dimensions[idx].height = 32
        st_lbl = "Done" if t.status == "done" else "In Progress" if t.status == "in_progress" else "To Do"
        vals = [idx - 6, stage_plain.get(t.funnel_stage, t.funnel_stage), t.title, t.channel, t.impact, st_lbl]
        for ci, val in enumerate(vals, start=1):
            cell = ws_act.cell(row=idx, column=ci, value=val)
            cell.border = _THIN_BORDER
            cell.alignment = Alignment(horizontal="center" if ci in (1, 5, 6) else "left", vertical="center", wrap_text=True)
            cell.font = Font(name="Calibri", size=10, bold=(ci in (1, 3)))
            if idx % 2 == 0:
                cell.fill = _ZEBRA_FILL
    ws_act.column_dimensions["A"].width = 8
    ws_act.column_dimensions["B"].width = 24
    ws_act.column_dimensions["C"].width = 44
    ws_act.column_dimensions["D"].width = 20
    ws_act.column_dimensions["E"].width = 14
    ws_act.column_dimensions["F"].width = 14

    # Sheet 3: Competitor Snapshot (if available)
    if ws_data.internet_intel and ws_data.internet_intel.competitors:
        ws_comp = wb.create_sheet("Competitor Snapshot")
        _apply_banner(
            ws_comp,
            business_name=biz,
            title="COMPETITOR & MARKET OPPORTUNITIES",
            subtitle=f"Live market observations for {biz}",
            intro="See how competitors position themselves and the gaps your business can win.",
            max_col=4,
        )
        _style_table_header(ws_comp, 6, ["Competitor", "Website", "Observed Positioning", "Gaps We Can Win"])
        for idx, comp in enumerate(ws_data.internet_intel.competitors, start=7):
            ws_comp.row_dimensions[idx].height = 38
            vals = [comp.name, comp.url, comp.observed_positioning, " | ".join(comp.key_gaps_we_can_win)]
            for ci, val in enumerate(vals, start=1):
                cell = ws_comp.cell(row=idx, column=ci, value=val)
                cell.border = _THIN_BORDER
                cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
                cell.font = Font(name="Calibri", size=10, bold=(ci == 1))
                if idx % 2 == 0:
                    cell.fill = _ZEBRA_FILL
        ws_comp.column_dimensions["A"].width = 24
        ws_comp.column_dimensions["B"].width = 28
        ws_comp.column_dimensions["C"].width = 38
        ws_comp.column_dimensions["D"].width = 44

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
