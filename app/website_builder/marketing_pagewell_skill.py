"""Integrated marketingskills (Copywriting, CRO, Schema) + pagewell (SEO/GEO, Title CTR, Claim Check, llms.txt) rules."""

from __future__ import annotations

import re
from typing import Iterable

from app.models import ValidatedWebsitePage, WebsiteBuildOutput, WebsiteBusinessModel, WebsitePageType

RISKY_CLAIM_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"#1\b|\bno\.?\s*1\b", "unsupported '#1' superlative"),
    (r"\bguaranteed\b", "unverified 'guaranteed' claim"),
    (r"\b100%\s*(satisfaction|success|money[- ]back|results)\b", "unverified '100%' outcome claim"),
    (r"\b(fastest|cheapest|best[- ]in[- ]class)\b", "unsupported comparative superlative"),
    (r"\bthousands of\b|\b10,000\+\b|\b50,000\+\b", "ungrounded customer volume claim"),
)

GENERIC_TITLES = {"home", "welcome", "overview", "untitled", "page", "index", "services", "shop", "about", "contact"}


def build_marketing_pagewell_prompt_section(
    *,
    business_name: str,
    location_city_region: str,
    business_model: WebsiteBusinessModel,
) -> str:
    """Return distilled marketingskills + pagewell instructions for Stage 2 page generation."""
    model_note = (
        "Ecommerce CRO: clarify product specifications, shipping expectations, return window, and payment choices cleanly."
        if business_model == WebsiteBusinessModel.ECOMMERCE
        else "Service CRO: clarify scope, ideal buyer fit, delivery process, and direct consultation next steps."
    )
    return (
        "CONVERSION COPY, CRO & SEO/GEO STANDARDS (marketingskills + pagewell):\n"
        "- 5-Second Clarity & Three-Question Gate (marketingskills/copywriting):\n"
        "  1. Picture it: use concrete nouns and real service deliverables in customer language, not corporate abstractions.\n"
        "  2. Falsifiable: state factual scope, location, or service workflows grounded in the brief; never write 'best-in-class', '#1', or unverified stats.\n"
        f"  3. Passes the swap test: anchor copy specifically to `{business_name}` in `{location_city_region}` so a competitor could not paste it unchanged.\n"
        "- Benefits over Features & One Idea per Section (marketingskills/cro): lead each section heading with a clear buyer outcome, followed by concise scannable copy (1-3 sentences or bulleted facts) and one logical next step.\n"
        f"- {model_note}\n"
        "- Title & CTR Rules (pagewell/title-ctr-rules): aim for 35-60 characters on every page `title`. "
        "On inner SERVICE/CATEGORY/BLOG pages, lead with the core keyword and benefit without wasting characters on generic words ('Home', 'Welcome', 'Overview') or redundant brand stuffing. Keep every page title and meta description 100% unique.\n"
        "- AI/GEO Answer Blocks (pagewell/seo-geo-rules): open every main/service/blog page with a crisp 1-2 sentence direct answer covering what the offering is, who it is for, and where it is delivered—factual and easy for search engines and AI assistants to cite.\n"
        "- Claim-Check Guardrail (pagewell/claim-check): NEVER write '#1', 'guaranteed results', fake awards, fake review ratings, or unverified customer counts. Use balanced qualification language ('Designed for...', 'Built for...', 'Best suited when...')."
    )


def audit_page_seo_cro_claims(pages: Iterable[ValidatedWebsitePage]) -> list[str]:
    """Run non-blocking Pagewell Claim Check, Title CTR, and CRO clarity audits across pages."""
    warnings: list[str] = []
    seen_titles: set[str] = set()

    for page in pages:
        label = page.service_name or page.page_type.value
        title_clean = page.title.strip()
        title_lower = title_clean.lower()

        if title_lower in GENERIC_TITLES:
            warnings.append(
                f"pagewell title-ctr note on {label}: avoid generic page title '{title_clean}'."
            )
        if title_lower in seen_titles:
            warnings.append(
                f"pagewell title-ctr note on {label}: duplicate title '{title_clean}' across pages."
            )
        seen_titles.add(title_lower)

        if len(title_clean) > 65:
            warnings.append(
                f"pagewell title-ctr note on {label}: title is {len(title_clean)} chars (recommended <= 65 chars)."
            )

        plain_text = re.sub(r"<[^>]+>", " ", page.html_content)
        combined = f"{title_clean} {plain_text}"
        for pattern, reason in RISKY_CLAIM_PATTERNS:
            if re.search(pattern, combined, flags=re.IGNORECASE):
                warnings.append(
                    f"pagewell claim-check note on {label}: detected {reason}; verify against brief facts."
                )

    return warnings


def build_llms_txt(website: WebsiteBuildOutput, base_origin: str = "") -> str:
    """Generate a factual Pagewell-style llms.txt discovery index for AI search & crawlers."""
    origin = base_origin.rstrip("/")
    services = [p.service_name for p in website.pages if p.service_name]

    def _full_url(url_path: str) -> str:
        return f"{origin}{url_path}" if origin else url_path

    lines = [
        f"# {website.business_name}",
        "",
        f"> Official {website.business_model.value.lower()} website for {website.business_name} serving {website.location_city_region}.",
        "",
        "## Business Facts",
        f"- Business Name: {website.business_name}",
        f"- Business Model: {website.business_model.value}",
        f"- Service Area: {website.location_city_region}",
        f"- Phone: {website.client_phone}",
        f"- Language: {website.language_code}",
    ]
    if services:
        lines.append(f"- Offerings: {', '.join(services)}")

    if website.business_model == WebsiteBusinessModel.ECOMMERCE:
        lines.extend(
            [
                f"- Currency: {website.ecommerce_config.currency_code}",
                f"- Payment Gateways: {', '.join(website.ecommerce_config.payment_gateways)}",
                f"- Returns: {website.ecommerce_config.return_window_days} days",
            ]
        )

    lines.extend(["", "## Key Pages"])
    for page in website.pages:
        label = page.service_name or page.page_type.value.replace("_", " ").title()
        if page.page_type == WebsitePageType.HOME:
            label = "Home"
        lines.append(f"- [{label}]({_full_url(page.url_path)}): {page.meta_description}")

    return "\n".join(lines) + "\n"
