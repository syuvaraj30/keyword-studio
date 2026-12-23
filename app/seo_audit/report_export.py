"""Clean, visual, non-marketer-friendly HTML report renderer for SEO Audits."""

from __future__ import annotations

import html
import re
from datetime import datetime
from typing import Optional

from app.seo_audit.models import AuditCategoryScore, SeoAuditResult

# Translate technical SEO category names/keys into plain English:
# (short_chart_label, plain_question_title, simple_description)
_CATEGORY_PLAIN_META: dict[str, tuple[str, str, str]] = {
    "crawlability": (
        "Google Access",
        "Can Google Find & Read Your Site?",
        "Checks whether search engines can easily discover and read all of your pages.",
    ),
    "technical": (
        "Site Setup & Links",
        "Website Setup & Clean Links",
        "Checks behind-the-scenes setup like redirects, broken pages, and duplicate URLs.",
    ),
    "on_page": (
        "Titles & Headings",
        "Are Your Page Titles & Headings Clear?",
        "Checks if every page clearly tells both visitors and Google what your business offers.",
    ),
    "content": (
        "Content & Trust",
        "Does Your Content Build Customer Trust?",
        "Checks depth, clarity, and real-world trust signals that turn visitors into inquiries.",
    ),
    "performance": (
        "Loading Speed",
        "Does Your Website Load Fast?",
        "Faster websites keep visitors engaged instead of hitting the back button.",
    ),
    "security": (
        "Safety & Padlock",
        "Is Your Website Safe & Secure (HTTPS)?",
        "Checks the browser padlock and security protections that protect visitor trust.",
    ),
    "schema": (
        "Google Business Info",
        "Does Google Understand Your Business Details?",
        "Structured business tags that help Google show rich details about your company.",
    ),
    "ai_readiness": (
        "AI Search Readiness",
        "Can AI Assistants (ChatGPT / Gemini) Recommend You?",
        "Checks whether modern AI search tools can read and cite your website cleanly.",
    ),
    "images": (
        "Image Labels",
        "Are Your Images Described for Google?",
        "Checks if website photos carry short descriptions (alt text) and load smoothly.",
    ),
}


def _category_meta(cat: AuditCategoryScore) -> tuple[str, str, str]:
    key = cat.key.lower().strip()
    if key in _CATEGORY_PLAIN_META:
        return _CATEGORY_PLAIN_META[key]
    name_low = cat.name.lower()
    if "crawl" in name_low or "index" in name_low:
        return _CATEGORY_PLAIN_META["crawlability"]
    if "tech" in name_low or "link" in name_low:
        return _CATEGORY_PLAIN_META["technical"]
    if "on-page" in name_low or "on_page" in name_low or "meta" in name_low or "title" in name_low:
        return _CATEGORY_PLAIN_META["on_page"]
    if "content" in name_low or "eeat" in name_low or "e-e-a-t" in name_low:
        return _CATEGORY_PLAIN_META["content"]
    if "speed" in name_low or "perf" in name_low:
        return _CATEGORY_PLAIN_META["performance"]
    if "sec" in name_low or "tls" in name_low or "transport" in name_low:
        return _CATEGORY_PLAIN_META["security"]
    if "schema" in name_low or "struct" in name_low:
        return _CATEGORY_PLAIN_META["schema"]
    if "ai" in name_low or "geo" in name_low:
        return _CATEGORY_PLAIN_META["ai_readiness"]
    if "image" in name_low or "media" in name_low:
        return _CATEGORY_PLAIN_META["images"]
    return (
        cat.name[:22],
        cat.name,
        "Measures an important part of how search engines evaluate your website.",
    )


def _plain_category(cat: AuditCategoryScore) -> tuple[str, str]:
    _, title, desc = _category_meta(cat)
    return (title, desc)


def _plain_category_short(cat: AuditCategoryScore) -> str:
    short, _, _ = _category_meta(cat)
    return short


def resolve_audit_business_name(
    audit: SeoAuditResult,
    run_business_name: Optional[str] = None,
) -> str:
    """Resolve a clean human-readable business name (never returning a raw URL/www domain if avoidable)."""
    generic_titles = {"home", "homepage", "welcome", "index", "untitled", "untitled page", "404"}
    if audit.business_name and audit.business_name.strip():
        cand = audit.business_name.strip()
        if not cand.lower().startswith(("http://", "https://", "www.")) and "." not in cand:
            return cand
    if run_business_name and run_business_name.strip():
        return run_business_name.strip()
    if audit.pages and audit.pages[0].title:
        raw_title = audit.pages[0].title.strip()
        for sep in ("|", "—", "–", " - ", ":"):
            if sep in raw_title:
                parts = [p.strip() for p in raw_title.split(sep) if p.strip()]
                # Prefer the non-generic brand segment (often first or last)
                for candidate in (parts[0], parts[-1]):
                    if candidate.lower() not in generic_titles and len(candidate) <= 50:
                        return candidate
        if raw_title.lower() not in generic_titles and len(raw_title) <= 50:
            return raw_title

    host = re.sub(r"^https?://", "", (audit.domain or audit.url or "").strip().lower())
    host = host.split("/")[0]
    host = re.sub(r"^www\.", "", host)
    stem = host.split(".")[0] if host else "Website"
    cleaned = re.sub(r"[-_]+", " ", stem).strip()
    return cleaned.title() if cleaned else "Business Website"


def _score_color(score: int) -> tuple[str, str, str]:
    """Return (accent_hex, bg_hex, plain_badge) for a 0-100 score."""
    if score >= 80:
        return ("#059669", "#ECFDF5", "Looking Great")
    if score >= 60:
        return ("#4F46E5", "#EEF2FF", "Good, Room to Grow")
    if score >= 40:
        return ("#D97706", "#FFFBEB", "Needs Attention")
    return ("#E11D48", "#FFF1F2", "Needs Urgent Fixes")


def _effort_plain(effort: str) -> str:
    if effort == "Low":
        return "Quick Fix (10–20 mins)"
    if effort == "High":
        return "Developer / Deeper Update"
    return "Moderate Effort"


def _format_audit_date(iso: str) -> str:
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return dt.strftime("%b %d, %Y")
    except ValueError:
        return iso[:10]


def render_seo_audit_visual_html(
    audit: SeoAuditResult,
    *,
    business_name: Optional[str] = None,
) -> str:
    """Render a clean, spacious, beginner-friendly HTML report with inline SVG visuals."""
    esc = html.escape
    biz = resolve_audit_business_name(audit, business_name)
    accent, accent_bg, plain_verdict = _score_color(audit.health_score)
    date_label = _format_audit_date(audit.audited_at)

    # SVG Circular Score Gauge (circumference = 2 * pi * 54 = 339.29)
    radius = 54
    circ = 339.29
    dash = round((max(0, min(100, audit.health_score)) / 100.0) * circ, 1)

    # 7-Category Visual Bars
    cat_bars_html = []
    for cat in audit.categories:
        c_title, c_desc = _plain_category(cat)
        c_hex, c_bg, c_badge = _score_color(cat.score)
        cat_bars_html.append(
            f"""
            <div class="bar-item">
              <div class="bar-top">
                <div>
                  <div class="bar-title">{esc(c_title)}</div>
                  <div class="bar-sub">{esc(c_desc)}</div>
                </div>
                <div class="bar-right">
                  <span class="pill" style="background:{c_bg};color:{c_hex};">{esc(c_badge)}</span>
                  <span class="bar-num">{cat.score}/100</span>
                </div>
              </div>
              <div class="track">
                <div class="fill" style="width:{max(4, cat.score)}%;background:{c_hex};"></div>
              </div>
            </div>
            """
        )

    # 6 Simple Traffic-Light Tiles
    avg_ms_vals = [p.response_time_ms for p in audit.pages if p.response_time_ms is not None]
    avg_ms = round(sum(avg_ms_vals) / len(avg_ms_vals)) if avg_ms_vals else None
    missing_alt_total = sum(p.images_missing_alt for p in audit.pages)
    total_imgs = sum(p.images_total for p in audit.pages)

    quick_checks = [
        (
            "Website Padlock (HTTPS)",
            audit.transport.https_enforced,
            "Safe & encrypted for visitors" if audit.transport.https_enforced else "Not enforced — visitors may see a 'Not Secure' warning",
        ),
        (
            "Google Site Map",
            audit.ai_readiness.sitemap_present,
            f"Found ({audit.ai_readiness.sitemap_urls_count} pages listed)" if audit.ai_readiness.sitemap_present else "Missing — helps Google find all your pages",
        ),
        (
            "Search Access File (robots.txt)",
            audit.ai_readiness.robots_txt_present,
            "Present and guiding search crawlers" if audit.ai_readiness.robots_txt_present else "Missing — recommended so crawlers know where to look",
        ),
        (
            "Page Loading Speed",
            avg_ms is not None and avg_ms < 1200,
            f"Fast (~{avg_ms} ms average)" if (avg_ms is not None and avg_ms < 1200) else (f"Could be faster (~{avg_ms} ms)" if avg_ms else "Not measured"),
        ),
        (
            "Image Descriptions (Alt Text)",
            missing_alt_total == 0,
            "All images are labeled for Google" if missing_alt_total == 0 else f"{missing_alt_total} of {total_imgs} images need short descriptions",
        ),
        (
            "AI Search Readiness (llms.txt)",
            audit.ai_readiness.llms_txt_present,
            "Ready for ChatGPT & AI assistants" if audit.ai_readiness.llms_txt_present else "Not added yet — easy file to help AI cite your site",
        ),
    ]
    tiles_html = "".join(
        f"""
        <div class="tile {'tile-ok' if ok else 'tile-warn'}">
          <div class="tile-head">
            <span class="dot {'dot-ok' if ok else 'dot-warn'}"></span>
            <span class="tile-title">{esc(title)}</span>
          </div>
          <div class="tile-msg">{esc(msg)}</div>
        </div>
        """
        for title, ok, msg in quick_checks
    )

    # 4-Part Trust (E-E-A-T) Bars
    trust_bars = [
        ("Real-World Experience", audit.eeat.experience, "Shows real examples, photos, or first-hand work"),
        ("Subject Expertise", audit.eeat.expertise, "Explains your services clearly and accurately"),
        ("Reputation & Authority", audit.eeat.authoritativeness, "Signals that others recognize your business"),
        ("Visitor Trust & Safety", audit.eeat.trustworthiness, "Clear contact info, policies, and secure pages"),
    ]
    trust_html = "".join(
        f"""
        <div class="trust-card">
          <div class="trust-top">
            <strong>{esc(lbl)}</strong>
            <span>{val}/100</span>
          </div>
          <div class="track"><div class="fill" style="width:{max(4, val)}%;background:{_score_color(val)[0]};"></div></div>
          <div class="trust-sub">{esc(desc)}</div>
        </div>
        """
        for lbl, val, desc in trust_bars
    )

    # Top 6 Action Items (Simple, numbered, non-overwhelming)
    top_actions = audit.action_plan[:6]
    actions_html = ""
    if top_actions:
        items = []
        for idx, item in enumerate(top_actions, start=1):
            p_color = "#E11D48" if item.priority == "Critical" else "#D97706" if item.priority == "High" else "#4F46E5"
            items.append(
                f"""
                <div class="action-card">
                  <div class="action-num">{idx}</div>
                  <div class="action-body">
                    <div class="action-top">
                      <span class="action-title">{esc(item.title)}</span>
                      <span class="pill" style="background:#F1F5F9;color:{p_color};">{esc(item.priority)} Priority • {esc(_effort_plain(item.effort))}</span>
                    </div>
                    <p class="action-desc">{esc(item.action)}</p>
                  </div>
                </div>
                """
            )
        actions_html = "".join(items)
    else:
        actions_html = "<p class='muted'>No major fixes needed — keep publishing helpful updates regularly.</p>"

    # Pages Checked (Clean, breathable list capped at 15 rows so report stays simple)
    page_rows = "".join(
        f"""
        <tr>
          <td><div class="page-title">{esc(p.title or 'Untitled Page')}</div><div class="page-url">{esc(p.url)}</div></td>
          <td class="num">{p.status_code or '—'}</td>
          <td class="num">{f'{p.response_time_ms} ms' if p.response_time_ms is not None else '—'}</td>
          <td class="num">{p.word_count:,}</td>
          <td><span class="pill" style="background:{'#ECFDF5' if p.issues_count == 0 else '#FFFBEB'};color:{'#059669' if p.issues_count == 0 else '#B45309'};">{'Clean' if p.issues_count == 0 else f'{p.issues_count} tip(s)'}</span></td>
        </tr>
        """
        for p in audit.pages[:15]
    )

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Website Health &amp; SEO Report — {esc(biz)}</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{
      font-family: "Inter", system-ui, -apple-system, "Segoe UI", sans-serif;
      color: #0F172A;
      background: #F8FAFC;
      margin: 0;
      padding: 32px 20px 64px;
      line-height: 1.55;
    }}
    .wrap {{ max-width: 920px; margin: 0 auto; }}
    .toolbar {{
      display: flex; justify-content: space-between; align-items: center;
      margin-bottom: 16px; font-size: 13px; color: #475569;
    }}
    .print-btn {{
      background: #4F46E5; color: #FFFFFF; border: 0; border-radius: 10px;
      padding: 9px 16px; font-size: 13px; font-weight: 600; cursor: pointer;
    }}
    .print-btn:hover {{ background: #4338CA; }}
    .hero {{
      background: linear-gradient(135deg, #1E1B4B 0%, #312E81 100%);
      color: #FFFFFF; border-radius: 20px; padding: 28px 32px;
      display: flex; flex-wrap: wrap; gap: 24px; align-items: center; justify-content: space-between;
      box-shadow: 0 10px 25px rgba(15, 23, 42, 0.12);
    }}
    .hero-tag {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.08em; color: #C7D2FE; font-weight: 700; }}
    .hero h1 {{ margin: 6px 0 6px; font-size: 26px; letter-spacing: -0.02em; }}
    .hero-meta {{ font-size: 13px; color: #E0E7FF; }}
    .gauge-box {{
      display: flex; align-items: center; gap: 16px;
      background: rgba(255,255,255,0.10); border: 1px solid rgba(255,255,255,0.18);
      border-radius: 16px; padding: 14px 20px;
    }}
    .gauge-wrap {{ position: relative; width: 120px; height: 120px; }}
    .gauge-text {{
      position: absolute; inset: 0; display: flex; flex-direction: column;
      align-items: center; justify-content: center; text-align: center;
    }}
    .gauge-num {{ font-size: 28px; font-weight: 800; line-height: 1; }}
    .gauge-den {{ font-size: 11px; color: #C7D2FE; margin-top: 2px; }}
    .section {{
      background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 18px;
      padding: 24px 26px; margin-top: 22px;
      box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
    }}
    h2 {{ margin: 0 0 6px; font-size: 18px; letter-spacing: -0.01em; color: #0F172A; }}
    .lead {{ margin: 0 0 18px; font-size: 13.5px; color: #475569; }}
    .verdict-box {{
      background: #F8FAFC; border-left: 4px solid {accent}; border-radius: 10px;
      padding: 14px 16px; font-size: 14px; color: #1E293B;
    }}
    .lever-box {{
      margin-top: 12px; background: #FFFBEB; border: 1px solid #FDE68A;
      border-radius: 10px; padding: 12px 16px; font-size: 13.5px; color: #78350F;
    }}
    .bar-item {{ margin-bottom: 16px; }}
    .bar-item:last-child {{ margin-bottom: 0; }}
    .bar-top {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; margin-bottom: 6px; }}
    .bar-title {{ font-size: 14px; font-weight: 700; color: #0F172A; }}
    .bar-sub {{ font-size: 12px; color: #64748B; }}
    .bar-right {{ display: flex; align-items: center; gap: 8px; shrink: 0; }}
    .bar-num {{ font-size: 14px; font-weight: 700; color: #0F172A; min-width: 48px; text-align: right; }}
    .track {{ height: 10px; background: #E2E8F0; border-radius: 999px; overflow: hidden; }}
    .fill {{ height: 100%; border-radius: 999px; }}
    .pill {{
      display: inline-block; padding: 2px 9px; border-radius: 999px;
      font-size: 11px; font-weight: 700; white-space: nowrap;
    }}
    .grid-3 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 12px; }}
    .grid-2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 14px; }}
    .tile {{ border-radius: 12px; padding: 14px; border: 1px solid #E2E8F0; }}
    .tile-ok {{ background: #F0FDF4; border-color: #BBF7D0; }}
    .tile-warn {{ background: #FFFBEB; border-color: #FDE68A; }}
    .tile-head {{ display: flex; align-items: center; gap: 8px; font-size: 13px; font-weight: 700; }}
    .dot {{ width: 9px; height: 9px; border-radius: 50%; display: inline-block; }}
    .dot-ok {{ background: #059669; }}
    .dot-warn {{ background: #D97706; }}
    .tile-msg {{ margin-top: 5px; font-size: 12px; color: #334155; }}
    .trust-card {{ background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 12px; padding: 14px; }}
    .trust-top {{ display: flex; justify-content: space-between; font-size: 13px; margin-bottom: 6px; }}
    .trust-sub {{ margin-top: 6px; font-size: 12px; color: #64748B; }}
    .action-card {{
      display: flex; gap: 14px; align-items: flex-start;
      border: 1px solid #E2E8F0; border-radius: 12px; padding: 14px 16px; margin-bottom: 10px;
    }}
    .action-num {{
      width: 28px; height: 28px; border-radius: 50%; background: #EEF2FF; color: #4338CA;
      font-weight: 800; font-size: 13px; display: flex; align-items: center; justify-content: center; flex-shrink: 0;
    }}
    .action-body {{ flex: 1; }}
    .action-top {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px; }}
    .action-title {{ font-size: 14px; font-weight: 700; color: #0F172A; }}
    .action-desc {{ margin: 6px 0 0; font-size: 13px; color: #334155; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
    th {{ text-align: left; font-size: 11px; text-transform: uppercase; letter-spacing: 0.04em; color: #64748B; padding: 10px 8px; border-bottom: 2px solid #E2E8F0; }}
    td {{ padding: 10px 8px; border-bottom: 1px solid #F1F5F9; vertical-align: middle; }}
    td.num, th.num {{ text-align: right; }}
    .page-title {{ font-weight: 600; color: #0F172A; }}
    .page-url {{ font-size: 11.5px; color: #64748B; word-break: break-all; }}
    .muted {{ font-size: 13px; color: #64748B; }}
    @media print {{
      body {{ background: #FFFFFF; padding: 0; }}
      .toolbar {{ display: none; }}
      .section {{ box-shadow: none; break-inside: avoid; }}
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="toolbar">
      <span>Plain-English Website Health &amp; SEO Report for <strong>{esc(biz)}</strong></span>
      <button class="print-btn" onclick="window.print()">Print / Save as PDF</button>
    </div>

    <header class="hero">
      <div style="flex:1;min-width:260px;">
        <div class="hero-tag">Website Health &amp; Google Visibility Report</div>
        <h1>{esc(biz)}</h1>
        <div class="hero-meta">
          {esc(audit.business_type)} &bull; {audit.pages_crawled} page(s) reviewed &bull; Checked on {esc(date_label)}
        </div>
        <div style="margin-top:12px;">
          <span class="pill" style="background:{accent_bg};color:{accent};font-size:12px;padding:4px 12px;">
            Overall Rating: {esc(plain_verdict)} ({esc(audit.health_grade)})
          </span>
        </div>
      </div>

      <div class="gauge-box">
        <div class="gauge-wrap">
          <svg viewBox="0 0 120 120" width="120" height="120" style="transform:rotate(-90deg);">
            <circle cx="60" cy="60" r="{radius}" fill="none" stroke="rgba(255,255,255,0.2)" stroke-width="10" />
            <circle cx="60" cy="60" r="{radius}" fill="none" stroke="#34D399" stroke-width="10" stroke-linecap="round" stroke-dasharray="{dash} {circ}" />
          </svg>
          <div class="gauge-text">
            <span class="gauge-num">{audit.health_score}</span>
            <span class="gauge-den">out of 100</span>
          </div>
        </div>
      </div>
    </header>

    <section class="section">
      <h2>What This Score Means for Your Business</h2>
      <p class="lead">A simple, jargon-free summary of how well your website performs on Google today.</p>
      <div class="verdict-box">{esc(audit.executive_verdict)}</div>
      <div class="lever-box"><strong>#1 Biggest Opportunity:</strong> {esc(audit.biggest_lever)}</div>
    </section>

    <section class="section">
      <h2>Your Website Health Breakdown</h2>
      <p class="lead">Each bar shows how your website scored in one key area (higher is better).</p>
      {''.join(cat_bars_html)}
    </section>

    <section class="section">
      <h2>Quick Website Checklist</h2>
      <p class="lead">Six essential basics that help Google and customers trust your site.</p>
      <div class="grid-3">
        {tiles_html}
      </div>
    </section>

    <section class="section">
      <h2>Customer Trust &amp; Credibility Score ({audit.eeat.overall_eeat}/100)</h2>
      <p class="lead">Google ranks websites higher when visitors clearly see real expertise and trustworthiness.</p>
      <div class="grid-2">
        {trust_html}
      </div>
    </section>

    <section class="section">
      <h2>Simple Next Steps (Top Priorities)</h2>
      <p class="lead">Focus on these top items first—you don't need to fix everything at once.</p>
      {actions_html}
    </section>

    <section class="section">
      <h2>Pages We Checked ({len(audit.pages)})</h2>
      <p class="lead">Summary of your live website pages reviewed during this check.</p>
      <table>
        <thead>
          <tr>
            <th>Page &amp; Title</th>
            <th class="num">Status</th>
            <th class="num">Load Speed</th>
            <th class="num">Words</th>
            <th>Health</th>
          </tr>
        </thead>
        <tbody>
          {page_rows}
        </tbody>
      </table>
    </section>
  </div>
</body>
</html>"""
