"""Step C: Responsive multi-page HTML renderer and static ZIP exporter."""

from __future__ import annotations

import html
import io
import re
import zipfile

from app.models import ValidatedWebsitePage, WebsiteBuildOutput, WebsitePageType


def render_full_page_html(
    *,
    page: ValidatedWebsitePage,
    all_pages: list[ValidatedWebsitePage],
    business_name: str,
    location_city_region: str,
    client_phone: str,
    language_code: str,
    relative_links: bool = False,
) -> str:
    """Wrap a validated HTML fragment into a responsive standalone HTML5 document."""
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

    service_cards = "".join(
        f'<a class="svc-card" href="{html.escape(_href(sp))}">'
        f"<h3>{html.escape(sp.service_name or sp.title)}</h3>"
        f"<p>{html.escape(sp.meta_description)}</p>"
        f'<span class="svc-more">Explore service &rarr;</span></a>'
        for sp in service_pages
    )
    services_grid_html = (
        f'<section class="services-strip"><h2>Our Core Services in {esc_loc}</h2>'
        f'<div class="svc-grid">{service_cards}</div></section>'
        if (page.page_type == WebsitePageType.HOME and service_pages)
        else ""
    )

    return f"""<!doctype html>
<html lang="{esc_lang}">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{esc_title}</title>
  <meta name="description" content="{esc_desc}" />
  <style>
    :root {{
      --bg: #f8fafc;
      --surface: #ffffff;
      --ink: #0f172a;
      --muted: #475569;
      --accent: #4f46e5;
      --accent-dark: #4338ca;
      --border: #e2e8f0;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--ink);
      line-height: 1.65;
    }}
    a {{ color: var(--accent); text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}
    .topbar {{
      background: #0f172a;
      color: #f8fafc;
      position: sticky;
      top: 0;
      z-index: 20;
      border-bottom: 1px solid #1e293b;
    }}
    .topbar-inner {{
      max-width: 1120px;
      margin: 0 auto;
      padding: 0.9rem 1.25rem;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 0.75rem;
    }}
    .brand {{
      font-weight: 800;
      font-size: 1.05rem;
      color: #ffffff;
      letter-spacing: -0.01em;
    }}
    .nav {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 0.9rem;
      font-size: 0.9rem;
    }}
    .nav a {{ color: #cbd5e1; font-weight: 500; }}
    .nav a.active, .nav a:hover {{ color: #ffffff; text-decoration: none; }}
    .cta-phone {{
      background: var(--accent);
      color: #ffffff !important;
      padding: 0.45rem 0.9rem;
      border-radius: 0.6rem;
      font-weight: 600;
      font-size: 0.85rem;
      display: inline-block;
    }}
    .cta-phone:hover {{ background: var(--accent-dark); text-decoration: none; }}
    main {{
      max-width: 960px;
      margin: 2rem auto;
      padding: 0 1.25rem;
    }}
    .card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 1rem;
      padding: 2rem;
      box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
    }}
    h1 {{
      font-size: clamp(1.75rem, 3vw, 2.4rem);
      line-height: 1.2;
      margin-top: 0;
      letter-spacing: -0.02em;
    }}
    h2 {{ font-size: 1.4rem; margin-top: 1.75rem; }}
    h3 {{ font-size: 1.1rem; margin-top: 1.25rem; }}
    p, li {{ color: var(--muted); }}
    ul, ol {{ padding-left: 1.25rem; }}
    .btn {{
      display: inline-block;
      margin-top: 0.75rem;
      background: var(--accent);
      color: #ffffff;
      padding: 0.65rem 1.2rem;
      border-radius: 0.65rem;
      font-weight: 600;
    }}
    .btn:hover {{ background: var(--accent-dark); text-decoration: none; }}
    .services-strip {{ margin-top: 2rem; }}
    .svc-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
      gap: 1rem;
      margin-top: 1rem;
    }}
    .svc-card {{
      display: block;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 0.85rem;
      padding: 1.25rem;
      color: inherit;
      transition: border-color 0.15s ease, transform 0.15s ease;
    }}
    .svc-card:hover {{
      border-color: var(--accent);
      transform: translateY(-2px);
      text-decoration: none;
    }}
    .svc-card h3 {{ margin: 0 0 0.4rem 0; color: var(--ink); }}
    .svc-card p {{ margin: 0 0 0.75rem 0; font-size: 0.9rem; }}
    .svc-more {{ font-size: 0.85rem; font-weight: 600; color: var(--accent); }}
    .site-footer {{
      border-top: 1px solid var(--border);
      margin-top: 3rem;
      padding: 1.5rem 1.25rem;
      text-align: center;
      font-size: 0.85rem;
      color: var(--muted);
    }}
    @media (max-width: 640px) {{
      .card {{ padding: 1.25rem; }}
    }}
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <a class="brand" href="{html.escape(_href(home_page))}">{esc_name}</a>
      <nav class="nav">
        {"".join(nav_links)}
        <a class="cta-phone" href="tel:{html.escape(tel_digits)}">Call {esc_phone}</a>
      </nav>
    </div>
  </header>

  <main>
    <article class="card">
      {page.html_content}
    </article>
    {services_grid_html}
  </main>

  <footer class="site-footer">
    <div><strong>{esc_name}</strong> &bull; {esc_loc} &bull; <a href="tel:{html.escape(tel_digits)}">{esc_phone}</a></div>
    <div style="margin-top:0.4rem;">
      <a href="{html.escape(_href(about_page))}">About</a> &middot;
      <a href="{html.escape(_href(contact_page))}">Contact</a> &middot;
      <a href="{html.escape(_href(privacy_page))}">Privacy Policy</a>
    </div>
  </footer>
</body>
</html>
"""


def export_website_zip(website: WebsiteBuildOutput) -> bytes:
    """Package all pages into a static multi-page ZIP bundle with relative links."""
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
            )
            if page.page_type == WebsitePageType.HOME:
                arcname = "index.html"
            elif page.page_type == WebsitePageType.SERVICE:
                arcname = f"services/{page.slug}/index.html"
            else:
                arcname = f"{page.slug}/index.html"
            zf.writestr(arcname, rel_html.encode("utf-8"))
    return buf.getvalue()
