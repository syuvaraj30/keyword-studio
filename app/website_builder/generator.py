"""Step A: AI Core Page Generator for CUSTOM_BUILDER using Gemini API."""

from __future__ import annotations

import json
from typing import Optional, Protocol

from app.config import Settings
from app.llm_clustering import GeminiKeywordClient
from app.models import DesignThemeSpec, GeneratedPagesResponse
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
) -> tuple[str, str]:
    """Build system and user prompts injecting Stage 0/1 data and taste-skill rules."""
    services_json = json.dumps(services, ensure_ascii=False)
    target_keywords_by_service_json = json.dumps(
        target_keywords_by_service, ensure_ascii=False, indent=2
    )
    theme = design_theme or select_design_tokens(
        business_name=business_name,
        business_description=business_description,
        services=services,
    )
    taste_section = build_taste_prompt_section(theme)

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

    user_prompt = f"""Build a complete, trade-tailored multi-page business website for `{business_name}` in language `{language_code}`:

business_name: {business_name}
business_description: {business_description}
services_json: {services_json}
location_city_region: {location_city_region}
target_audience: {target_audience}
client_phone: {client_phone}
target_keywords_by_service_json:
{target_keywords_by_service_json}

{taste_section}

Generate the `pages` array covering ALL of the following:
1. One `HOME` page (`service_name`: null, `slug`: "index"):
   - Concrete value-proposition band introducing `{business_name}` in `{location_city_region}` for `{target_audience}` (`<section class="hero-intro">`).
   - Core strengths section with 3 `<div class="feature-card">` highlights inside `<div class="feature-grid">` (verb + object card headings, 1-2 factual sentences each).
   - "How We Work" 3-step project workflow inside `<div class="process-grid">` with `<div class="step-card">`.
   - Practical 3-question FAQ using `<div class="faq-list"><details><summary>Question?</summary><p>Direct answer.</p></details></div>`.
2. Dedicated `SERVICE` pages: exactly ONE `SERVICE` page per item in `services_json` (`service_name` MUST match the exact service string from `services_json`):
   - Concrete overview of how `{business_name}` delivers that service in `{location_city_region}`.
   - "Scope & Deliverables" (`<div class="feature-grid">` with 3-4 `<div class="feature-card">` items OR a crisp `<table>` comparing phases/deliverables).
   - "Who This Service Fits" tailored to `{target_audience}`.
   - 2-3 service-specific FAQs (`<div class="faq-list"><details>...`) and a consultation block with verb+object CTA linking to `tel:{client_phone}`.
3. One `ABOUT` page (`service_name`: null, `slug`: "about"):
   - Studio/company background, practical approach, and service commitment grounded strictly in `{business_description}` serving `{location_city_region}`.
4. One `CONTACT` page (`service_name`: null, `slug`: "contact"):
   - Direct inquiry section displaying exact phone `{client_phone}` (with `tel:` link), service area `{location_city_region}`, and what to prepare before calling.
5. One `PRIVACY_POLICY` page (`service_name`: null, `slug`: "privacy-policy"):
   - Clear standard privacy policy for `{business_name}` referencing `{client_phone}` and `{location_city_region}`.

Per-page JSON rules:
- `title`: clear SEO title (<= 65 chars).
- `meta_description`: plain factual SEO summary (120-160 chars).
- `slug`: URL-safe lowercase kebab-case slug.
- `primary_keyword`: primary target keyword from `target_keywords_by_service_json` (or service + location).
- `html_content`: concise, multi-section website body HTML (300-550 words per main/service page, plain human copy, zero banned cliché words)."""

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
        )
        schema = GeneratedPagesResponse.model_json_schema()
        interaction = await self._client._create_with_fallback(
            primary_model=self.primary_model,
            input_text=user_prompt,
            system_instruction=system_prompt,
            temperature=0.35,
            schema=schema,
        )
        self.last_used_model = self._client.last_used_model
        if not interaction.output_text:
            raise RuntimeError("Gemini returned empty output during website page generation.")
        return GeneratedPagesResponse.model_validate_json(interaction.output_text)
