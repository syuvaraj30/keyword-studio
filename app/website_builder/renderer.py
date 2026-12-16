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
    """Wrap a validated HTML fragment into a modern multi-section responsive website."""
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

    hero_eyebrow = (
        f"Serving {esc_loc}"
        if page.page_type == WebsitePageType.HOME
        else (html.escape(page.service_name or page.page_type.value.replace("_", " ").title()))
    )
    hero_headline = (
        f"{esc_name} &mdash; Trusted {html.escape(service_pages[0].service_name if service_pages else 'Services')} in {esc_loc}"
        if page.page_type == WebsitePageType.HOME
        else esc_title.split("|")[0].strip()
    )
    hero_sub = html.escape(page.meta_description)

    hero_html = f"""
  <section class="site-hero">
    <div class="container hero-inner">
      <span class="hero-badge">{hero_eyebrow}</span>
      <h1>{hero_headline}</h1>
      <p class="hero-sub">{hero_sub}</p>
      <div class="hero-actions">
        <a class="btn-primary" href="tel:{html.escape(tel_digits)}">Call {esc_phone}</a>
        <a class="btn-secondary" href="{html.escape(_href(contact_page))}">Request a Consultation</a>
      </div>
    </div>
  </section>"""

    service_cards = "".join(
        f'<a class="svc-card" href="{html.escape(_href(sp))}">'
        f'<div class="svc-tag">Service</div>'
        f"<h3>{html.escape(sp.service_name or sp.title)}</h3>"
        f"<p>{html.escape(sp.meta_description)}</p>"
        f'<span class="svc-more">View details &rarr;</span></a>'
        for sp in service_pages
    )
    services_band = (
        f"""
  <section class="band band-alt">
    <div class="container">
      <div class="section-head">
        <span class="eyebrow">What We Do</span>
        <h2>Dedicated Services in {esc_loc}</h2>
      </div>
      <div class="svc-grid">{service_cards}</div>
    </div>
  </section>"""
        if service_pages
        else ""
    )

    cta_band = f"""
  <section class="cta-band">
    <div class="container cta-inner">
      <div>
        <h2>Ready to Get Started with {esc_name}?</h2>
        <p>Speak directly with our team serving {esc_loc} for tailored recommendations and transparent next steps.</p>
      </div>
      <div class="hero-actions">
        <a class="btn-primary" href="tel:{html.escape(tel_digits)}">Call {esc_phone}</a>
        <a class="btn-outline-light" href="{html.escape(_href(contact_page))}">Contact Us</a>
      </div>
    </div>
  </section>"""

    footer_services = "".join(
        f'<li><a href="{html.escape(_href(sp))}">{html.escape(sp.service_name or sp.title)}</a></li>'
        for sp in service_pages[:6]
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
      --bg: #ffffff;
      --bg-alt: #f8fafc;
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
    .container {{
      max-width: 1120px;
      margin: 0 auto;
      padding: 0 1.25rem;
    }}
    .topbar {{
      background: #0b1120;
      color: #f8fafc;
      position: sticky;
      top: 0;
      z-index: 30;
      border-bottom: 1px solid rgba(148, 163, 184, 0.16);
    }}
    .topbar-inner {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 0.75rem;
      padding-top: 0.9rem;
      padding-bottom: 0.9rem;
    }}
    .brand {{
      font-weight: 800;
      font-size: 1.1rem;
      color: #ffffff;
      letter-spacing: -0.02em;
    }}
    .nav {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 1rem;
      font-size: 0.9rem;
    }}
    .nav a {{ color: #cbd5e1; font-weight: 500; }}
    .nav a.active, .nav a:hover {{ color: #ffffff; text-decoration: none; }}
    .cta-phone {{
      background: var(--accent);
      color: #ffffff !important;
      padding: 0.5rem 0.95rem;
      border-radius: 0.6rem;
      font-weight: 600;
      font-size: 0.85rem;
      display: inline-block;
    }}
    .cta-phone:hover {{ background: var(--accent-dark); text-decoration: none; }}
    .site-hero {{
      background: radial-gradient(circle at top right, #312e81 0%, #0f172a 55%, #020617 100%);
      color: #ffffff;
      padding: 4rem 0 3.75rem;
    }}
    .hero-inner {{ max-width: 820px; margin-left: 0; }}
    .hero-badge {{
      display: inline-block;
      background: rgba(99, 102, 241, 0.2);
      border: 1px solid rgba(165, 180, 252, 0.35);
      color: #c7d2fe;
      padding: 0.25rem 0.75rem;
      border-radius: 999px;
      font-size: 0.78rem;
      font-weight: 600;
      letter-spacing: 0.02em;
      margin-bottom: 1rem;
    }}
    .site-hero h1 {{
      font-size: clamp(1.9rem, 3.6vw, 2.85rem);
      line-height: 1.15;
      margin: 0 0 1rem;
      letter-spacing: -0.025em;
      color: #ffffff;
    }}
    .hero-sub {{
      font-size: 1.08rem;
      color: #cbd5e1;
      margin: 0 0 1.75rem;
      max-width: 640px;
    }}
    .hero-actions {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.75rem;
    }}
    .btn-primary, .btn {{
      display: inline-block;
      background: var(--accent);
      color: #ffffff !important;
      padding: 0.7rem 1.3rem;
      border-radius: 0.65rem;
      font-weight: 600;
      font-size: 0.92rem;
    }}
    .btn-primary:hover, .btn:hover {{ background: var(--accent-dark); text-decoration: none; }}
    .btn-secondary {{
      display: inline-block;
      background: rgba(255, 255, 255, 0.1);
      border: 1px solid rgba(255, 255, 255, 0.25);
      color: #ffffff !important;
      padding: 0.7rem 1.3rem;
      border-radius: 0.65rem;
      font-weight: 600;
      font-size: 0.92rem;
    }}
    .btn-secondary:hover {{ background: rgba(255, 255, 255, 0.18); text-decoration: none; }}
    .btn-outline-light {{
      display: inline-block;
      border: 1px solid rgba(255, 255, 255, 0.4);
      color: #ffffff !important;
      padding: 0.7rem 1.3rem;
      border-radius: 0.65rem;
      font-weight: 600;
      font-size: 0.92rem;
    }}
    .band {{ padding: 3.25rem 0; }}
    .band-alt {{ background: var(--bg-alt); border-top: 1px solid var(--border); border-bottom: 1px solid var(--border); }}
    .section-head {{ margin-bottom: 1.75rem; }}
    .eyebrow {{
      display: block;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      font-size: 0.75rem;
      font-weight: 700;
      color: var(--accent);
      margin-bottom: 0.35rem;
    }}
    .page-body h1 {{ font-size: 1.85rem; margin-top: 0; letter-spacing: -0.02em; }}
    .page-body h2 {{ font-size: 1.45rem; margin-top: 2rem; margin-bottom: 0.75rem; }}
    .page-body h3 {{ font-size: 1.1rem; margin-top: 1.25rem; margin-bottom: 0.4rem; }}
    .page-body p, .page-body li {{ color: var(--muted); }}
    .feature-grid, .process-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
      gap: 1.1rem;
      margin: 1.5rem 0;
    }}
    .feature-card, .step-card {{
      background: var(--bg-alt);
      border: 1px solid var(--border);
      border-radius: 0.9rem;
      padding: 1.25rem;
    }}
    .feature-card h3, .step-card h3 {{ margin-top: 0; color: var(--ink); }}
    .faq-list {{
      display: grid;
      gap: 0.75rem;
      margin: 1.5rem 0;
    }}
    .faq-list details {{
      border: 1px solid var(--border);
      border-radius: 0.75rem;
      padding: 0.9rem 1.1rem;
      background: var(--bg);
    }}
    .faq-list summary {{
      cursor: pointer;
      font-weight: 600;
      color: var(--ink);
    }}
    .svc-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
      gap: 1.15rem;
    }}
    .svc-card {{
      display: flex;
      flex-direction: column;
      background: #ffffff;
      border: 1px solid var(--border);
      border-radius: 0.9rem;
      padding: 1.35rem;
      color: inherit;
      box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
      transition: border-color 0.15s ease, transform 0.15s ease;
    }}
    .svc-card:hover {{
      border-color: var(--accent);
      transform: translateY(-2px);
      text-decoration: none;
    }}
    .svc-tag {{
      font-size: 0.7rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--accent);
      margin-bottom: 0.4rem;
    }}
    .svc-card h3 {{ margin: 0 0 0.45rem; color: var(--ink); font-size: 1.1rem; }}
    .svc-card p {{ margin: 0 0 1rem; font-size: 0.9rem; color: var(--muted); flex: 1; }}
    .svc-more {{ font-size: 0.85rem; font-weight: 600; color: var(--accent); }}
    .cta-band {{
      background: linear-gradient(135deg, #312e81 0%, #1e1b4b 100%);
      color: #ffffff;
      padding: 3rem 0;
    }}
    .cta-inner {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 1.5rem;
    }}
    .cta-band h2 {{ margin: 0 0 0.4rem; color: #ffffff; }}
    .cta-band p {{ margin: 0; color: #c7d2fe; max-width: 560px; }}
    .site-footer {{
      background: #0b1120;
      color: #94a3b8;
      padding: 3rem 0 2rem;
      font-size: 0.88rem;
    }}
    .footer-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
      gap: 2rem;
      margin-bottom: 2rem;
    }}
    .site-footer h4 {{ color: #ffffff; margin: 0 0 0.75rem; font-size: 0.95rem; }}
    .site-footer ul {{ list-style: none; padding: 0; margin: 0; display: grid; gap: 0.45rem; }}
    .site-footer a {{ color: #cbd5e1; }}
    .footer-bottom {{
      border-top: 1px solid rgba(148, 163, 184, 0.18);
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

  <footer class="site-footer">
    <div class="container">
      <div class="footer-grid">
        <div>
          <h4>{esc_name}</h4>
          <p style="margin:0 0 0.5rem;">Serving {esc_loc}</p>
          <p style="margin:0;"><a href="tel:{html.escape(tel_digits)}">{esc_phone}</a></p>
        </div>
        <div>
          <h4>Services</h4>
          <ul>{footer_services}</ul>
        </div>
        <div>
          <h4>Company</h4>
          <ul>
            <li><a href="{html.escape(_href(home_page))}">Home</a></li>
            <li><a href="{html.escape(_href(about_page))}">About Us</a></li>
            <li><a href="{html.escape(_href(contact_page))}">Contact</a></li>
            <li><a href="{html.escape(_href(privacy_page))}">Privacy Policy</a></li>
          </ul>
        </div>
      </div>
      <div class="footer-bottom">
        <span>&copy; {esc_name}. All rights reserved.</span>
        <span><a href="{html.escape(_href(privacy_page))}">Privacy Policy</a></span>
      </div>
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
