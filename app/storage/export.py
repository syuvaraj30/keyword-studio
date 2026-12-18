"""Export helpers for keyword research runs, SERP insights, and Decision Reports (CSV, JSON, HTML)."""

from __future__ import annotations

import csv
import html
import io

from app.decision_report import build_decision_report
from app.models import KeywordSearchOutput, SeoSiteSubmissionItem


def export_run_csv(output: KeywordSearchOutput) -> str:
    """Serialize a KeywordSearchOutput into a UTF-8 BOM CSV string."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "keyword_text",
            "cluster_name",
            "search_intent",
            "recommended_channel",
            "priority_score",
            "is_selected",
            "avg_monthly_searches",
            "volume_min",
            "volume_max",
            "cpc_avg",
            "cpc_low",
            "cpc_high",
            "competition_level",
            "competition_index",
            "keyword_difficulty",
            "metrics_verified",
            "metrics_provider",
            "data_origin",
            "rationale",
        ]
    )
    for kw in output.keywords:
        writer.writerow(
            [
                kw.keyword_text,
                kw.cluster_name,
                kw.search_intent.value,
                kw.recommended_channel.value,
                kw.priority_score,
                kw.is_selected,
                kw.avg_monthly_searches if kw.avg_monthly_searches is not None else "",
                kw.volume_min if kw.volume_min is not None else "",
                kw.volume_max if kw.volume_max is not None else "",
                f"{kw.cpc_avg:.2f}" if kw.cpc_avg is not None else "",
                f"{kw.cpc_low:.2f}" if kw.cpc_low is not None else "",
                f"{kw.cpc_high:.2f}" if kw.cpc_high is not None else "",
                kw.competition_level.value,
                kw.competition_index if kw.competition_index is not None else "",
                kw.keyword_difficulty if kw.keyword_difficulty is not None else "",
                kw.metrics_verified,
                kw.metrics_provider or "",
                kw.data_origin.value,
                kw.rationale or "",
            ]
        )
    return "\ufeff" + buf.getvalue()


def export_run_json(output: KeywordSearchOutput) -> str:
    """Serialize a KeywordSearchOutput into pretty-printed JSON."""
    return output.model_dump_json(indent=2)


def export_serp_csv(output: KeywordSearchOutput) -> str:
    """Serialize People Also Ask, People Also Search For, and Autocomplete items to CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "type",
            "query_or_question",
            "answer_snippet",
            "source_title",
            "source_url",
            "seed_query",
            "country_code",
            "provider",
        ]
    )
    insights = output.serp_insights
    cc = output.localization.country_code
    prov = insights.provider

    for paa in insights.people_also_ask:
        writer.writerow(
            [
                "PEOPLE_ALSO_ASK",
                paa.question,
                paa.snippet or "",
                paa.title or "",
                paa.link or "",
                paa.source_query,
                cc,
                prov,
            ]
        )

    for pasf in insights.people_also_search_for:
        writer.writerow(
            [
                "PEOPLE_ALSO_SEARCH_FOR",
                pasf.query,
                "",
                "",
                "",
                pasf.source_query,
                cc,
                prov,
            ]
        )

    for sug in insights.autocomplete_suggestions:
        writer.writerow(
            [
                "GOOGLE_AUTOCOMPLETE",
                sug,
                "",
                "",
                "",
                "",
                cc,
                "google_autocomplete",
            ]
        )

    return "\ufeff" + buf.getvalue()


def export_serp_json(output: KeywordSearchOutput) -> str:
    """Serialize the SERP insights payload into formatted JSON."""
    return output.serp_insights.model_dump_json(indent=2)


def export_decision_report_csv(output: KeywordSearchOutput) -> str:
    """Serialize the Organic vs Paid Decision-Making Report into CSV."""
    report = build_decision_report(output)
    buf = io.StringIO()
    writer = csv.writer(buf)

    writer.writerow(["ORGANIC VS PAID DECISION-MAKING REPORT"])
    writer.writerow(["Business", report.business_name])
    writer.writerow(["Location", f"{report.city_region} ({report.country_code})"])
    writer.writerow(
        [
            "Metrics Status",
            f"Verified ({report.metrics_provider})" if report.metrics_verified else "Unverified (AI Priority Score Only)",
        ]
    )
    writer.writerow(["Executive Summary", report.executive_summary])
    writer.writerow([])

    writer.writerow(
        [
            "Channel Bucket",
            "Keywords",
            "Avg Priority Score",
            "Verified Monthly Volume",
            "Avg Verified CPC",
            "Timeline",
            "Focus",
            "Top Keywords",
        ]
    )
    for b in report.buckets:
        writer.writerow(
            [
                b.bucket_name,
                b.keyword_count,
                b.avg_priority_score,
                b.verified_monthly_volume if b.verified_monthly_volume is not None else "",
                f"{b.avg_verified_cpc:.2f}" if b.avg_verified_cpc is not None else "",
                b.recommended_timeline,
                b.focus,
                "; ".join(b.top_keywords),
            ]
        )

    writer.writerow([])
    writer.writerow(
        [
            "Cluster Name",
            "Verdict (Organic vs Paid)",
            "Recommended Channel",
            "Keywords",
            "Avg Priority Score",
            "Verified Monthly Volume",
            "Avg Verified CPC",
            "Landing Page Type",
            "Recommended Action",
            "Top Keywords",
        ]
    )
    for c in report.cluster_recommendations:
        writer.writerow(
            [
                c.cluster_name,
                c.verdict,
                c.recommended_channel.value,
                c.keyword_count,
                c.avg_priority_score,
                c.verified_monthly_volume if c.verified_monthly_volume is not None else "",
                f"{c.avg_verified_cpc:.2f}" if c.avg_verified_cpc is not None else "",
                c.landing_page_type,
                c.recommended_action,
                "; ".join(c.top_keywords),
            ]
        )

    return "\ufeff" + buf.getvalue()


def export_decision_report_html(output: KeywordSearchOutput) -> str:
    """Render a clean, printable standalone HTML Organic vs Paid Decision Report."""
    report = build_decision_report(output)
    esc = html.escape
    bucket_rows = "".join(
        f"<tr><td><strong>{esc(b.bucket_name)}</strong></td>"
        f"<td>{b.keyword_count}</td>"
        f"<td>{b.avg_priority_score}/100</td>"
        f"<td>{b.verified_monthly_volume if b.verified_monthly_volume is not None else '—'}</td>"
        f"<td>{f'${b.avg_verified_cpc:.2f}' if b.avg_verified_cpc is not None else '—'}</td>"
        f"<td>{esc(b.recommended_timeline)}</td>"
        f"<td>{esc(', '.join(b.top_keywords))}</td></tr>"
        for b in report.buckets
    )
    cluster_rows = "".join(
        f"<tr><td><strong>{esc(c.cluster_name)}</strong></td>"
        f"<td>{esc(c.verdict)}</td>"
        f"<td>{c.keyword_count}</td>"
        f"<td>{esc(c.landing_page_type)}</td>"
        f"<td>{esc(c.recommended_action)}</td>"
        f"<td>{esc(', '.join(c.top_keywords))}</td></tr>"
        for c in report.cluster_recommendations
    )
    rules_li = "".join(f"<li>{esc(rule)}</li>" for rule in report.decision_rules)
    status_badge = (
        f"Verified metrics ({esc(report.metrics_provider)})"
        if report.metrics_verified
        else "AI Priority Discovery (No paid CPC/volume provider connected)"
    )

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>Organic vs Paid Decision Report - {esc(report.business_name)}</title>
  <style>
    body {{ font-family: system-ui, -apple-system, sans-serif; color: #111827; margin: 2rem auto; max-width: 1020px; padding: 0 1.25rem; line-height: 1.55; }}
    h1, h2 {{ letter-spacing: -0.02em; }}
    .meta {{ color: #4b5563; font-size: 0.9rem; margin-bottom: 1.25rem; }}
    .summary {{ background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 10px; padding: 1rem 1.25rem; margin-bottom: 1.5rem; }}
    table {{ width: 100%; border-collapse: collapse; margin: 1rem 0 2rem; font-size: 0.88rem; }}
    th, td {{ border-bottom: 1px solid #e5e7eb; padding: 0.65rem 0.75rem; text-align: left; vertical-align: top; }}
    th {{ background: #f1f5f9; font-weight: 600; }}
    @media print {{ body {{ margin: 0.5in; }} }}
  </style>
</head>
<body>
  <h1>Organic SEO vs Paid Search Decision Report: {esc(report.business_name)}</h1>
  <p class="meta">{esc(report.city_region)} ({esc(report.country_code)}) &bull; {status_badge}</p>
  <div class="summary"><strong>Executive Recommendation:</strong> {esc(report.executive_summary)}</div>
  <h2>Channel Mix Breakdown</h2>
  <table>
    <thead><tr><th>Channel Bucket</th><th>Keywords</th><th>Avg Priority</th><th>Verified Vol</th><th>Avg CPC</th><th>Timeline</th><th>Top Keywords</th></tr></thead>
    <tbody>{bucket_rows}</tbody>
  </table>
  <h2>Cluster-by-Cluster Action Plan</h2>
  <table>
    <thead><tr><th>Cluster</th><th>Decision</th><th>Keywords</th><th>Target Page</th><th>Action Plan</th><th>Top Keywords</th></tr></thead>
    <tbody>{cluster_rows}</tbody>
  </table>
  <h2>Decision Rules</h2>
  <ul>{rules_li}</ul>
</body>
</html>
"""


def export_seo_submissions_csv(items: list[SeoSiteSubmissionItem]) -> str:
    """Serialize Stage 3 Off-Page SEO target site kits and verification status into CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "business_name",
            "target_site_url",
            "target_site_domain",
            "platform_type",
            "status",
            "anchor_text",
            "target_backlink_url",
            "headline",
            "summary_bio",
            "body_copy",
            "image_title",
            "image_caption",
            "video_title",
            "video_hook",
            "published_url",
            "backlink_found",
            "rel_attribute",
            "verified_http_status",
            "gate_notice",
        ]
    )
    for item in items:
        writer.writerow(
            [
                item.business_name,
                item.target_site_url,
                item.target_site_domain,
                item.platform_type,
                item.status.value,
                item.anchor_text,
                item.target_backlink_url,
                item.text_package.headline if item.text_package else "",
                item.text_package.summary_bio if item.text_package else "",
                item.text_package.body_copy if item.text_package else "",
                item.image_package.image_title if item.image_package else "",
                item.image_package.caption if item.image_package else "",
                item.video_package.video_title if item.video_package else "",
                item.video_package.hook_line if item.video_package else "",
                item.published_url or "",
                item.backlink_found if item.backlink_found is not None else "",
                item.rel_attribute or "",
                item.verified_http_status if item.verified_http_status is not None else "",
                item.gate_notice or "",
            ]
        )
    return "\ufeff" + buf.getvalue()
