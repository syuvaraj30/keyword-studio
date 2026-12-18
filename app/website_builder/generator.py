"""Step A: AI Core Page Generator for CUSTOM_BUILDER using Gemini API."""

from __future__ import annotations

import json
from typing import Optional, Protocol

from app.config import Settings
from app.llm_clustering import GeminiKeywordClient
from app.models import (
    DesignThemeSpec,
    EcommerceConfig,
    GeneratedPagesResponse,
    WebsiteBusinessModel,
)
from app.website_builder.marketing_pagewell_skill import (
    build_marketing_pagewell_prompt_section,
)
from app.website_builder.taste_skill import (
    build_taste_prompt_section,
    select_design_tokens,
)


class WebsitePageGenerator(Protocol):
    """Protocol for pluggable Step A core website page generators."""

    async def generate_core_pages(
        self,
        *,
        business_name: str,
        business_description: str,
        services: list[str],
        location_city_region: str,
        target_keywords_by_service: dict[str, list[dict[str, str]]],
        target_audience: str,
        client_phone: str,
        language_code: str,
        design_theme: Optional[DesignThemeSpec] = None,
        business_model: WebsiteBusinessModel = WebsiteBusinessModel.INFORMATIONAL,
        ecommerce_config: Optional[EcommerceConfig] = None,
        blog_topics: Optional[list[str]] = None,
    ) -> GeneratedPagesResponse: ...


def build_core_pages_prompt(
    *,
    business_name: str,
    business_description: str,
    services: list[str],
    location_city_region: str,
    target_keywords_by_service: dict[str, list[dict[str, str]]],
    target_audience: str,
    client_phone: str,
    language_code: str,
    design_theme: Optional[DesignThemeSpec] = None,
    business_model: WebsiteBusinessModel = WebsiteBusinessModel.INFORMATIONAL,
    ecommerce_config: Optional[EcommerceConfig] = None,
    blog_topics: Optional[list[str]] = None,
) -> tuple[str, str]:
    """Build system and user prompts injecting Stage 0/1 data, business model, and taste-skill rules."""
    services_json = json.dumps(services, ensure_ascii=False)
    target_keywords_by_service_json = json.dumps(
        target_keywords_by_service, ensure_ascii=False, indent=2
    )
    blog_topics_json = json.dumps((blog_topics or [])[:8], ensure_ascii=False)
    ecom = ecommerce_config or EcommerceConfig()
    theme = design_theme or select_design_tokens(
        business_name=business_name,
        business_description=business_description,
        services=services,
    )
    taste_section = build_taste_prompt_section(theme)
    marketing_pagewell_section = build_marketing_pagewell_prompt_section(
        business_name=business_name,
        location_city_region=location_city_region,
        business_model=business_model,
    )

    system_prompt = (
        "You are an editorial web architect and plain-spoken conversion copywriter building a "
        "complete, modern business website—NOT a raw keyword dump or AI-cliché brochure. "
        "Write clear, human, category-first customer copy that uses target keywords naturally in "
        "headings and paragraphs. Return ONLY valid JSON matching the exact schema requested. "
        "Generate clean semantic HTML sections for `html_content` using ONLY safe tags "
        "(section, div, article, h2, h3, h4, p, ul, ol, li, dl, dt, dd, strong, em, a, blockquote, "
        "span, details, summary, table, thead, tbody, tr, th, td). "
        "Use layout CSS classes: `hero-intro`, `feature-grid`, `feature-card`, "
        "`process-grid`, `step-card`, `faq-list`, `cta-box`, `fact-list`, `btn`, `badge`. "
        "NEVER include <html>, <head>, <body>, <h1> (added by the page shell), <script>, "
        "<iframe>, <form>, <style>, or inline event handlers. "
        "Ground all facts strictly in the provided business profile—never invent fake awards, "
        "fake customer quotes/testimonials, invented street numbers, fake stats, or unverified numbers."
    )

    if business_model == WebsiteBusinessModel.ECOMMERCE:
        model_pages_spec = f"""Generate the `pages` array for an **ECOMMERCE STOREFRONT** covering ALL of the following:
1. One `HOME` page (`service_name`: null, `slug`: "index"):
   - Concrete storefront value proposition introducing `{business_name}` in `{location_city_region}` for `{target_audience}` (`<section class="hero-intro">`).
   - Product category strengths (`<div class="feature-grid">` with 3 `<div class="feature-card">` items highlighting craftsmanship, ordering clarity, and dispatch).
   - How Ordering & Delivery Works (`<div class="process-grid">` with 3 `<div class="step-card">` steps referencing payment methods `{", ".join(ecom.payment_gateways)}` in currency `{ecom.currency_code}`).
   - 3-question buyer FAQ (`<div class="faq-list"><details>...`).
2. One `SHOP` catalog overview page (`service_name`: null, `slug`: "shop"):
   - Storefront buyer guide explaining product categories in `services_json`, ordering steps, accepted gateways ({", ".join(ecom.payment_gateways)}), and dispatch timeline ({ecom.shipping_summary}).
3. Dedicated `PRODUCT_CATEGORY` pages: exactly ONE `PRODUCT_CATEGORY` page per item in `services_json` (`service_name` MUST match the exact category string from `services_json`):
   - Clear customer-focused catalog overview for that category in `{location_city_region}`.
   - Product Highlights & Specifications (`<div class="feature-grid">` or clean `<table>` comparing options, materials, or sizing).
   - 2-3 buyer FAQs (`<div class="faq-list"><details>...`) and link to `/contact` or `tel:{client_phone}`.
4. One `ABOUT` page (`service_name`: null, `slug`: "about"): Store story & quality standards grounded strictly in `{business_description}`.
5. One `CONTACT` page (`service_name`: null, `slug`: "contact"): Order support phone `{client_phone}` (`tel:` link), area `{location_city_region}`, and order assistance hours.
6. One `SHIPPING_POLICY` page (`service_name`: null, `slug`: "shipping-policy"): Grounded shipping policy matching `{ecom.shipping_summary}`, delivery timelines, tracking, and contact `{client_phone}`.
7. One `RETURN_POLICY` page (`service_name`: null, `slug`: "return-policy"): Grounded {ecom.return_window_days}-day return/exchange & refund policy referencing payment methods ({", ".join(ecom.payment_gateways)}).
8. One `TERMS_CONDITIONS` page (`service_name`: null, `slug`: "terms-conditions"): Standard e-commerce terms covering pricing in `{ecom.currency_code}`, payment gateways, and order acceptance.
9. One `PRIVACY_POLICY` page (`service_name`: null, `slug`: "privacy-policy"): Clear privacy & checkout data policy referencing `{client_phone}` and `{location_city_region}`."""
    else:
        model_pages_spec = f"""Generate the `pages` array for an **INFORMATIONAL BUSINESS WEBSITE** (`Home, Services, About Us, Blog, Contact Us, Privacy Policy`) covering ALL of the following:
1. One `HOME` page (`service_name`: null, `slug`: "index"):
   - Concrete value-proposition band introducing `{business_name}` in `{location_city_region}` for `{target_audience}` (`<section class="hero-intro">`).
   - Core strengths section with 3 `<div class="feature-card">` highlights inside `<div class="feature-grid">`.
   - "How We Work" 3-step project workflow inside `<div class="process-grid">` with `<div class="step-card">`.
   - Practical 3-question FAQ using `<div class="faq-list"><details><summary>Question?</summary><p>Direct answer.</p></details></div>`.
2. One `SERVICES_HUB` overview page (`service_name`: null, `slug`: "services"):
   - Editorial overview of all services in `services_json`, how they fit `{target_audience}`, and a crisp comparison `<table>` of service scopes and deliverables.
3. Dedicated `SERVICE` pages: exactly ONE `SERVICE` page per item in `services_json` (`service_name` MUST match the exact service string from `services_json`):
   - Concrete overview of how `{business_name}` delivers that service in `{location_city_region}`.
   - "Scope & Deliverables" (`<div class="feature-grid">` with 3-4 `<div class="feature-card">` items OR a crisp `<table>`).
   - "Who This Service Fits" tailored to `{target_audience}`.
   - 2-3 service-specific FAQs (`<div class="faq-list"><details>...`) and a consultation CTA linking to `tel:{client_phone}`.
4. One `BLOG` resource page (`service_name`: null, `slug`: "blog"):
   - Practical Insights & Buyer Guides Hub covering 3 concise `<article class="card">` guides tailored to `{location_city_region}` and grounded in these target topics/questions: {blog_topics_json}.
   - Each article block has an `<h2>` title, reading focus, 2-3 practical paragraphs, and internal link to `/contact` or relevant service.
5. One `ABOUT` page (`service_name`: null, `slug`: "about"):
   - Studio/company background, practical approach, and service commitment grounded strictly in `{business_description}` serving `{location_city_region}`.
6. One `CONTACT` page (`service_name`: null, `slug`: "contact"):
   - Direct inquiry section displaying exact phone `{client_phone}` (with `tel:` link), service area `{location_city_region}`, and what to prepare before calling.
7. One `PRIVACY_POLICY` page (`service_name`: null, `slug`: "privacy-policy"):
   - Clear standard privacy policy for `{business_name}` referencing `{client_phone}` and `{location_city_region}`."""

    user_prompt = f"""Build a complete, trade-tailored multi-page {business_model.value} website for `{business_name}` in language `{language_code}`:

business_name: {business_name}
business_model: {business_model.value}
business_description: {business_description}
services_json: {services_json}
location_city_region: {location_city_region}
target_audience: {target_audience}
client_phone: {client_phone}
target_keywords_by_service_json:
{target_keywords_by_service_json}

{taste_section}

{marketing_pagewell_section}

{model_pages_spec}

Per-page JSON rules:
- `title`: clear SEO title (<= 65 chars).
- `meta_description`: plain factual SEO summary (120-160 chars).
- `slug`: URL-safe lowercase kebab-case slug.
- `primary_keyword`: primary target keyword from `target_keywords_by_service_json` (or service + location).
- `html_content`: concise, multi-section website body HTML (300-550 words per main/service/blog page, plain human copy, zero banned cliché words)."""

    return system_prompt, user_prompt


class GeminiWebsiteGenerator:
    """Core Page Generator powered by Gemini API (with automatic model fallback)."""

    def __init__(
        self,
        api_key: str,
        settings: Optional[Settings] = None,
        primary_model: str = "gemini-4-hydrogen",
    ) -> None:
        self.settings = settings or Settings()
        self.primary_model = primary_model
        self.last_used_model = primary_model
        self._client = GeminiKeywordClient(api_key=api_key, settings=self.settings)

    async def generate_core_pages(
        self,
        *,
        business_name: str,
        business_description: str,
        services: list[str],
        location_city_region: str,
        target_keywords_by_service: dict[str, list[dict[str, str]]],
        target_audience: str,
        client_phone: str,
        language_code: str,
        design_theme: Optional[DesignThemeSpec] = None,
        business_model: WebsiteBusinessModel = WebsiteBusinessModel.INFORMATIONAL,
        ecommerce_config: Optional[EcommerceConfig] = None,
        blog_topics: Optional[list[str]] = None,
    ) -> GeneratedPagesResponse:
        system_prompt, user_prompt = build_core_pages_prompt(
            business_name=business_name,
            business_description=business_description,
            services=services,
            location_city_region=location_city_region,
            target_keywords_by_service=target_keywords_by_service,
            target_audience=target_audience,
            client_phone=client_phone,
            language_code=language_code,
            design_theme=design_theme,
            business_model=business_model,
            ecommerce_config=ecommerce_config,
            blog_topics=blog_topics,
        )
        schema = GeneratedPagesResponse.model_json_schema()
        interaction = await self._client._create_with_fallback(
            primary_model=self.primary_model,
            input_text=user_prompt,
            system_instruction=system_prompt,
            temperature=0.2,
            schema=schema,
        )
        self.last_used_model = self._client.last_used_model or self.primary_model
        if not interaction.output_text:
            raise RuntimeError("Gemini returned empty output during website generation.")
        return GeneratedPagesResponse.model_validate_json(interaction.output_text)
