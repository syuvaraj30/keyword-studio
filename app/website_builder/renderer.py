"""Step C: Trade-tailored taste-skill HTML renderer, SEO schema, sitemap, and ZIP exporter."""

from __future__ import annotations

import html
import io
import re
from typing import Optional
import zipfile

from app.models import (
    DesignThemeSpec,
    ValidatedWebsitePage,
    WebsiteBuildOutput,
    WebsitePageType,
)
from app.website_builder.taste_skill import (
    build_clean_map_search_url,
    select_design_tokens,
)


def _compute_border_colors(is_dark: bool) -> tuple[str, str]:
    """Return subtle hairline and strong border tokens respecting dark vs light grounds."""
    if is_dark:
        return "rgba(255, 255, 255, 0.14)", "rgba(255, 255, 255, 0.24)"
    return "rgba(20, 20, 20, 0.12)", "rgba(20, 20, 20, 0.22)"


def build_sitemap_xml(website: WebsiteBuildOutput, base_origin: str = "") -> str:
    """Generate a clean XML sitemap for all published pages."""
    origin = base_origin.rstrip("/")
    urls = []
    for page in website.pages:
        loc = f"{origin}{page.url_path}" if origin else page.url_path
        priority = "1.0" if page.page_type == WebsitePageType.HOME else (
            "0.9" if page.page_type == WebsitePageType.SERVICE else "0.7"
        )
        urls.append(
            f"  <url>\n    <loc>{html.escape(loc)}</loc>\n    <priority>{priority}</priority>\n  </url>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(urls)
        + "\n</urlset>\n"
    )


def build_robots_txt(sitemap_url: str = "sitemap.xml") -> str:
    """Generate a clean robots.txt pointing crawlers to the site's sitemap."""
    return f"User-agent: *\nAllow: /\nSitemap: {sitemap_url}\n"


def render_full_page_html(
    *,
    page: ValidatedWebsitePage,
    all_pages: list[ValidatedWebsitePage],
    business_name: str,
    location_city_region: str,
    client_phone: str,
    language_code: str,
    relative_links: bool = False,
    design_theme: Optional[DesignThemeSpec] = None,
) -> str:
    """Wrap a validated HTML fragment into a taste-skill multi-section responsive website."""
    service_names = [p.service_name for p in all_pages if p.service_name]
    theme = design_theme or select_design_tokens(
        business_name=business_name,
        business_description=" ".join(p.meta_description for p in all_pages[:2]),
        services=service_names,
    )

    esc_name = html.escape(business_name)
    esc_title = html.escape(page.title)
    esc_desc = html.escape(page.meta_description, quote=True)
    esc_loc = html.escape(location_city_region)
    esc_phone = html.escape(client_phone)
    esc_lang = html.escape(language_code or "en")
    tel_digits = re.sub(r"[^0-9+]", "", client_phone) or client_phone

    def _href(target: ValidatedWebsitePage) -> str:
        if not relative_links:
            return target.url_path
        prefix = ""
        if page.page_type == WebsitePageType.SERVICE:
            prefix = "../../"
        elif page.page_type != WebsitePageType.HOME:
            prefix = "../"

        if target.page_type == WebsitePageType.HOME:
            return f"{prefix}index.html"
        if target.page_type == WebsitePageType.SERVICE:
            return f"{prefix}services/{target.slug}/index.html"
        return f"{prefix}{target.slug}/index.html"

    home_page = next((p for p in all_pages if p.page_type == WebsitePageType.HOME), page)
    about_page = next((p for p in all_pages if p.page_type == WebsitePageType.ABOUT), page)
    contact_page = next((p for p in all_pages if p.page_type == WebsitePageType.CONTACT), page)
    privacy_page = next((p for p in all_pages if p.page_type == WebsitePageType.PRIVACY_POLICY), page)
    service_pages = [p for p in all_pages if p.page_type == WebsitePageType.SERVICE]

    nav_links = [
        f'<a href="{html.escape(_href(home_page))}" class="{"active" if page.page_type == WebsitePageType.HOME else ""}">Home</a>',
        *[
            f'<a href="{html.escape(_href(sp))}" class="{"active" if page.slug == sp.slug and page.page_type == WebsitePageType.SERVICE else ""}">{html.escape(sp.service_name or sp.title)}</a>'
            for sp in service_pages[:5]
        ],
        f'<a href="{html.escape(_href(about_page))}" class="{"active" if page.page_type == WebsitePageType.ABOUT else ""}">About</a>',
        f'<a href="{html.escape(_href(contact_page))}" class="{"active" if page.page_type == WebsitePageType.CONTACT else ""}">Contact</a>',
    ]

    # Category-first headline following taste-skill copy rule #1
    hero_eyebrow = (
        esc_loc
        if page.page_type == WebsitePageType.HOME
        else html.escape(page.service_name or page.page_type.value.replace("_", " ").title())
    )
    primary_svc = (
        service_pages[0].service_name
        if service_pages and service_pages[0].service_name
        else "Services"
    )
    hero_headline = (
        f"{esc_name}: {html.escape(primary_svc)} in {esc_loc}"
        if page.page_type == WebsitePageType.HOME
        else esc_title.split("|")[0].split("—")[0].strip()
    )
    hero_sub = html.escape(page.meta_description)

    hero_facts = (
        f'<div class="hero-facts">'
        f'<span>Location: {esc_loc}</span>'
        f'<span>Phone: {esc_phone}</span>'
        f'<span>{len(service_pages)} core service{"" if len(service_pages) == 1 else "s"}</span>'
        f"</div>"
        if page.page_type == WebsitePageType.HOME
        else f'<div class="hero-facts"><span>{esc_loc}</span><span>{esc_phone}</span></div>'
    )

    hero_html = f"""
  <section class="site-hero">
    <div class="container hero-inner">
      <p class="hero-eyebrow">{hero_eyebrow}</p>
      <h1>{hero_headline}</h1>
      <p class="hero-sub">{hero_sub}</p>
      <div class="hero-actions">
        <a class="btn-primary" href="tel:{html.escape(tel_digits)}">Call {esc_phone}</a>
        <a class="btn-secondary" href="{html.escape(_href(contact_page))}">Request a Consultation</a>
      </div>
      {hero_facts}
    </div>
  </section>"""

    service_cards = "".join(
        f'<a class="svc-card" href="{html.escape(_href(sp))}">'
        f'<span class="svc-tag">Service</span>'
        f"<h3>{html.escape(sp.service_name or sp.title)}</h3>"
        f"<p>{html.escape(sp.meta_description)}</p>"
        f'<span class="svc-more">View {html.escape(sp.service_name or "Service")} &rarr;</span></a>'
        for sp in service_pages
    )
    services_band = (
        f"""
  <section class="band band-surface">
    <div class="container">
      <div class="section-head">
        <p class="eyebrow">Services</p>
        <h2>Core Services in {esc_loc}</h2>
      </div>
      <div class="svc-grid">{service_cards}</div>
    </div>
  </section>"""
        if service_pages
        else ""
    )

    map_url = build_clean_map_search_url(location_city_region)
    cta_band = f"""
  <section class="band cta-band">
    <div class="container cta-inner">
      <div>
        <h2>Talk with {esc_name}</h2>
        <p>Direct inquiries for {esc_loc}. Call {esc_phone} or review project details on our contact page.</p>
      </div>
      <div class="hero-actions">
        <a class="btn-primary" href="tel:{html.escape(tel_digits)}">Call {esc_phone}</a>
        <a class="btn-secondary" href="{html.escape(_href(contact_page))}">Contact {esc_name}</a>
      </div>
    </div>
  </section>"""

    footer_services = "".join(
        f'<li><a href="{html.escape(_href(sp))}">{html.escape(sp.service_name or sp.title)}</a></li>'
        for sp in service_pages[:6]
    )

    border_light, border_strong = _compute_border_colors(theme.is_dark)
    fonts_link = (
        f'<link rel="preconnect" href="https://fonts.googleapis.com" />\n'
        f'  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />\n'
        f'  <link rel="stylesheet" href="{html.escape(theme.fonts_url, quote=True)}" />'
        if theme.fonts_url
        else ""
    )

    display_stack = f'"{html.escape(theme.display_font)}", system-ui, -apple-system, sans-serif'
    body_stack = f'"{html.escape(theme.body_font)}", system-ui, -apple-system, "Segoe UI", sans-serif'
    if "Serif" in theme.display_font or theme.display_font in {"Fraunces", "Newsreader", "Source Serif 4", "EB Garamond", "Lora"}:
        display_stack = f'"{html.escape(theme.display_font)}", Georgia, serif'

    return f"""<!doctype html>
<html lang="{esc_lang}">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{esc_title}</title>
  <meta name="description" content="{esc_desc}" />
  {fonts_link}
  <style>
    :root {{
      --bg: {theme.bg};
      --surface: {theme.surface};
      --ink: {theme.ink};
      --muted: {theme.muted};
      --accent: {theme.accent};
      --accent-ink: {theme.accent_ink};
      --border: {border_light};
      --border-strong: {border_strong};
      --font-display: {display_stack};
      --font-body: {body_stack};
    }}
    * {{ box-sizing: border-box; }}
    html {{ scroll-behavior: smooth; }}
    body {{
      margin: 0;
      font-family: var(--font-body);
      background: var(--bg);
      color: var(--ink);
      line-height: 1.65;
      -webkit-font-smoothing: antialiased;
    }}
    a {{ color: var(--accent); text-decoration: none; }}
    a:hover {{ text-decoration: underline; text-underline-offset: 3px; }}
    .container {{
      max-width: 1120px;
      margin: 0 auto;
      padding: 0 1.5rem;
    }}
    .topbar {{
      background: var(--bg);
      border-bottom: 1px solid var(--border);
      position: sticky;
      top: 0;
      z-index: 30;
    }}
    .topbar-inner {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 1rem;
      padding-top: 0.95rem;
      padding-bottom: 0.95rem;
    }}
    .brand {{
      font-family: var(--font-display);
      font-weight: 700;
      font-size: 1.2rem;
      color: var(--ink);
      letter-spacing: -0.02em;
      white-space: nowrap;
    }}
    .nav {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 1.1rem;
      font-size: 0.92rem;
    }}
    .nav a {{
      color: var(--muted);
      font-weight: 500;
      transition: color 0.15s ease;
    }}
    .nav a.active, .nav a:hover {{
      color: var(--ink);
      text-decoration: none;
    }}
    .cta-phone {{
      background: var(--accent);
      color: var(--accent-ink) !important;
      padding: 0.5rem 0.95rem;
      border-radius: 6px;
      font-weight: 600;
      font-size: 0.85rem;
      transition: opacity 0.15s ease;
    }}
    .cta-phone:hover {{ opacity: 0.9; text-decoration: none; }}
    .mobile-nav {{ display: none; }}
    .mobile-nav summary {{
      list-style: none;
      cursor: pointer;
      padding: 0.45rem 0.8rem;
      border: 1px solid var(--border-strong);
      border-radius: 6px;
      font-size: 0.85rem;
      font-weight: 600;
      color: var(--ink);
    }}
    .mobile-nav summary::-webkit-details-marker {{ display: none; }}
    .mobile-menu {{
      position: absolute;
      left: 0;
      right: 0;
      top: 100%;
      background: var(--bg);
      border-bottom: 1px solid var(--border);
      padding: 1rem 1.5rem 1.25rem;
      display: grid;
      gap: 0.75rem;
    }}
    .mobile-menu a {{
      color: var(--ink);
      font-weight: 500;
      padding: 0.25rem 0;
    }}
    @media (max-width: 820px) {{
      .nav {{ display: none; }}
      .mobile-nav {{ display: block; }}
    }}
    .site-hero {{
      background: var(--surface);
      border-bottom: 1px solid var(--border);
      padding: 4rem 0 3.25rem;
    }}
    .hero-inner {{ max-width: 780px; margin-left: 0; }}
    .hero-eyebrow {{
      margin: 0 0 0.75rem;
      font-size: 0.8rem;
      font-weight: 600;
      letter-spacing: 0.04em;
      text-transform: uppercase;
      color: var(--accent);
    }}
    .site-hero h1 {{
      font-family: var(--font-display);
      font-size: clamp(2.1rem, 4.2vw, 3.25rem);
      line-height: 1.1;
      margin: 0 0 1rem;
      letter-spacing: -0.025em;
      color: var(--ink);
      font-weight: 600;
    }}
    .hero-sub {{
      font-size: 1.1rem;
      color: var(--muted);
      margin: 0 0 1.6rem;
      max-width: 62ch;
    }}
    .hero-actions {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.75rem;
    }}
    .btn-primary {{
      background: var(--accent);
      color: var(--accent-ink);
      padding: 0.78rem 1.35rem;
      border-radius: 6px;
      font-weight: 600;
      font-size: 0.94rem;
      display: inline-block;
      transition: opacity 0.15s ease, transform 0.15s ease;
    }}
    .btn-primary:hover {{ opacity: 0.92; text-decoration: none; transform: translateY(-1px); }}
    .btn-secondary {{
      background: var(--bg);
      color: var(--ink);
      border: 1px solid var(--border-strong);
      padding: 0.78rem 1.35rem;
      border-radius: 6px;
      font-weight: 600;
      font-size: 0.94rem;
      display: inline-block;
      transition: border-color 0.15s ease, transform 0.15s ease;
    }}
    .btn-secondary:hover {{ border-color: var(--accent); text-decoration: none; transform: translateY(-1px); }}
    .hero-facts {{
      display: flex;
      flex-wrap: wrap;
      gap: 1.25rem;
      margin-top: 1.75rem;
      padding-top: 1.25rem;
      border-top: 1px solid var(--border);
      font-size: 0.85rem;
      color: var(--muted);
    }}
    .band {{ padding: 3.5rem 0; }}
    .band-surface {{
      background: var(--surface);
      border-top: 1px solid var(--border);
      border-bottom: 1px solid var(--border);
    }}
    .section-head {{ margin-bottom: 1.75rem; }}
    .eyebrow {{
      margin: 0 0 0.35rem;
      font-size: 0.75rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--accent);
    }}
    .section-head h2 {{
      font-family: var(--font-display);
      font-size: 1.9rem;
      margin: 0;
      letter-spacing: -0.02em;
      color: var(--ink);
    }}
    .page-body h2 {{
      font-family: var(--font-display);
      font-size: 1.65rem;
      margin: 2.4rem 0 0.7rem;
      color: var(--ink);
      letter-spacing: -0.02em;
    }}
    .page-body > section:first-child h2,
    .page-body > h2:first-child {{
      margin-top: 0;
    }}
    .page-body h3 {{
      font-size: 1.12rem;
      margin: 1.3rem 0 0.4rem;
      color: var(--ink);
    }}
    .page-body p {{
      margin: 0 0 1rem;
      max-width: 68ch;
      color: var(--muted);
    }}
    .page-body ul, .page-body ol {{
      padding-left: 1.25rem;
      margin: 0.5rem 0 1.25rem;
      color: var(--muted);
      max-width: 66ch;
    }}
    .page-body li {{ margin-bottom: 0.4rem; }}
    .page-body strong {{ color: var(--ink); }}
    .hero-intro, .section {{
      margin-bottom: 2.25rem;
    }}
    .hero-intro {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 1.5rem 1.75rem;
    }}
    .feature-grid, .process-grid, .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
      gap: 1.15rem;
      margin: 1.35rem 0 2rem;
    }}
    .feature-card, .step-card, .card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 1.35rem;
      transition: transform 0.15s ease, border-color 0.15s ease;
    }}
    .feature-card:hover, .step-card:hover, .card:hover {{
      transform: translateY(-2px);
      border-color: var(--border-strong);
    }}
    .feature-card h3, .step-card h3, .card h3 {{ margin-top: 0; }}
    .feature-card p, .step-card p, .card p {{ margin-bottom: 0; }}
    .cta-box, .cta-panel, .contact-details {{
      background: var(--surface);
      border: 1px solid var(--border-strong);
      border-radius: 8px;
      padding: 1.5rem;
      margin: 1.75rem 0;
    }}
    .btn, .cta-link {{
      display: inline-block;
      background: var(--accent);
      color: var(--accent-ink) !important;
      padding: 0.65rem 1.15rem;
      border-radius: 6px;
      font-weight: 600;
      font-size: 0.9rem;
      margin-top: 0.4rem;
    }}
    .btn:hover, .cta-link:hover {{ opacity: 0.9; text-decoration: none; }}
    .faq-list {{
      display: grid;
      gap: 0.7rem;
      margin: 1.25rem 0;
    }}
    .faq-list details, .page-body details {{
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 0.95rem 1.15rem;
      background: var(--surface);
      margin-bottom: 0.65rem;
    }}
    .faq-list summary, .page-body summary {{
      cursor: pointer;
      font-weight: 600;
      color: var(--ink);
    }}
    .page-body table {{
      width: 100%;
      border-collapse: collapse;
      margin: 1.5rem 0;
      font-size: 0.92rem;
    }}
    .page-body th, .page-body td {{
      text-align: left;
      padding: 0.75rem 0.9rem;
      border-bottom: 1px solid var(--border);
    }}
    .page-body th {{
      color: var(--ink);
      font-weight: 600;
      background: var(--surface);
    }}
    .page-body td {{ color: var(--muted); }}
    .svc-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
      gap: 1.15rem;
    }}
    .svc-card {{
      display: flex;
      flex-direction: column;
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 1.4rem;
      color: inherit;
      transition: border-color 0.15s ease, transform 0.15s ease;
    }}
    .svc-card:hover {{
      border-color: var(--accent);
      transform: translateY(-2px);
      text-decoration: none;
    }}
    .svc-tag {{
      font-size: 0.72rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--accent);
      margin-bottom: 0.4rem;
    }}
    .svc-card h3 {{
      font-family: var(--font-display);
      margin: 0 0 0.45rem;
      color: var(--ink);
      font-size: 1.2rem;
    }}
    .svc-card p {{ margin: 0 0 1rem; font-size: 0.92rem; color: var(--muted); flex: 1; }}
    .svc-more {{ font-size: 0.86rem; font-weight: 600; color: var(--accent); }}
    .cta-band {{
      background: var(--surface);
      border-top: 1px solid var(--border);
    }}
    .cta-inner {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 1.5rem;
    }}
    .cta-band h2 {{
      font-family: var(--font-display);
      margin: 0 0 0.35rem;
      color: var(--ink);
      font-size: 1.75rem;
    }}
    .cta-band p {{ margin: 0; color: var(--muted); max-width: 560px; }}
    .site-footer {{
      background: var(--bg);
      color: var(--muted);
      border-top: 1px solid var(--border);
      padding: 3rem 0 2rem;
      font-size: 0.88rem;
    }}
    .footer-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
      gap: 2rem;
      margin-bottom: 2rem;
    }}
    .site-footer h4 {{ color: var(--ink); margin: 0 0 0.75rem; font-size: 0.95rem; }}
    .site-footer ul {{ list-style: none; padding: 0; margin: 0; display: grid; gap: 0.45rem; }}
    .site-footer a {{ color: var(--muted); }}
    .site-footer a:hover {{ color: var(--ink); }}
    .footer-bottom {{
      border-top: 1px solid var(--border);
      padding-top: 1.25rem;
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      gap: 0.75rem;
      font-size: 0.82rem;
    }}
  </style>
</head>
<body>
  <header class="topbar">
    <div class="container topbar-inner">
      <a class="brand" href="{html.escape(_href(home_page))}">{esc_name}</a>
      <nav class="nav">
        {"".join(nav_links)}
        <a class="cta-phone" href="tel:{html.escape(tel_digits)}">Call {esc_phone}</a>
      </nav>
      <details class="mobile-nav">
        <summary>Menu</summary>
        <div class="mobile-menu">
          {"".join(nav_links)}
          <a class="cta-phone" href="tel:{html.escape(tel_digits)}">Call {esc_phone}</a>
        </div>
      </details>
    </div>
  </header>

  {hero_html}

  <main class="band">
    <div class="container page-body">
      {page.html_content}
    </div>
  </main>

  {services_band if page.page_type == WebsitePageType.HOME else ""}
  {cta_band}

  <footer class="site-footer" itemscope itemtype="https://schema.org/LocalBusiness">
    <div class="container">
      <div class="footer-grid">
        <div>
          <h4 itemprop="name">{esc_name}</h4>
          <p style="margin:0 0 0.45rem;" itemprop="areaServed">{esc_loc}</p>
          <p style="margin:0 0 0.45rem;"><a href="tel:{html.escape(tel_digits)}" itemprop="telephone">{esc_phone}</a></p>
          <p style="margin:0;"><a href="{html.escape(map_url, quote=True)}" target="_blank" rel="noopener noreferrer">See the area</a></p>
        </div>
        <div>
          <h4>Services</h4>
          <ul>{footer_services}</ul>
        </div>
        <div>
          <h4>Pages</h4>
          <ul>
            <li><a href="{html.escape(_href(home_page))}">Home</a></li>
            <li><a href="{html.escape(_href(about_page))}">About</a></li>
            <li><a href="{html.escape(_href(contact_page))}">Contact</a></li>
            <li><a href="{html.escape(_href(privacy_page))}">Privacy Policy</a></li>
          </ul>
        </div>
      </div>
      <div class="footer-bottom">
        <span>&copy; {esc_name}</span>
        <span><a href="{html.escape(_href(privacy_page))}">Privacy Policy</a></span>
      </div>
    </div>
  </footer>
</body>
</html>
"""


def export_website_zip(website: WebsiteBuildOutput) -> bytes:
    """Package all pages, sitemap.xml, and robots.txt into a static multi-page ZIP bundle."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for page in website.pages:
            rel_html = render_full_page_html(
                page=page,
                all_pages=website.pages,
                business_name=website.business_name,
                location_city_region=website.location_city_region,
                client_phone=website.client_phone,
                language_code=website.language_code,
                relative_links=True,
                design_theme=website.design_theme,
            )
            if page.page_type == WebsitePageType.HOME:
                arcname = "index.html"
            elif page.page_type == WebsitePageType.SERVICE:
                arcname = f"services/{page.slug}/index.html"
            else:
                arcname = f"{page.slug}/index.html"
            zf.writestr(arcname, rel_html.encode("utf-8"))
        zf.writestr("sitemap.xml", build_sitemap_xml(website).encode("utf-8"))
        zf.writestr("robots.txt", build_robots_txt().encode("utf-8"))
    return buf.getvalue()
