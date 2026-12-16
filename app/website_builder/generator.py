"""Step A: AI Core Page Generator for CUSTOM_BUILDER using Gemini API."""

from __future__ import annotations

import json
from typing import Optional, Protocol

from app.config import Settings
from app.llm_clustering import GeminiKeywordClient
from app.models import GeneratedPagesResponse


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
) -> tuple[str, str]:
    """Build system and user prompts injecting all Stage 0 & Stage 1 variables."""
    services_json = json.dumps(services, ensure_ascii=False)
    target_keywords_by_service_json = json.dumps(
        target_keywords_by_service, ensure_ascii=False, indent=2
    )

    system_prompt = (
        "You are an expert conversion copywriter and technical SEO web architect building a "
        "complete, modern business website—NOT a raw keyword list or thin blog post. "
        "Write natural, persuasive, customer-facing website copy that weaves target keywords smoothly "
        "into headings and body copy. Return ONLY valid JSON matching the exact schema requested. "
        "Generate rich semantic HTML sections for `html_content` using ONLY safe tags "
        "(section, div, h1, h2, h3, p, ul, ol, li, strong, em, a, blockquote, span, details, summary). "
        "You may use these layout CSS classes: `hero-intro`, `feature-grid`, `feature-card`, "
        "`process-grid`, `step-card`, `faq-list`, `cta-box`, `btn`, `badge`. "
        "NEVER include <html>, <head>, <body>, <script>, <iframe>, <style>, or inline event handlers. "
        "Ground all facts strictly in the provided business profile—never invent fake awards, "
        "fake customer testimonials, or unverified numbers."
    )

    user_prompt = f"""Build a complete, agency-grade multi-page business website for `{business_name}` in language `{language_code}`:

business_name: {business_name}
business_description: {business_description}
services_json: {services_json}
location_city_region: {location_city_region}
target_audience: {target_audience}
client_phone: {client_phone}
target_keywords_by_service_json:
{target_keywords_by_service_json}

Generate the `pages` array covering ALL of the following:
1. One `HOME` page (`service_name`: null, `slug`: "index"):
   - Welcoming value-proposition section introducing `{business_name}` in `{location_city_region}` for `{target_audience}` (using `<section class="hero-intro">`).
   - "Why Choose {business_name}" section with 3 `<div class="feature-card">` highlights inside `<div class="feature-grid">`.
   - "How We Work" 3-step process inside `<div class="process-grid">` with `<div class="step-card">`.
   - Helpful 3-question FAQ using `<div class="faq-list"><details><summary>...</summary><p>...</p></details></div>`.
2. Dedicated `SERVICE` pages: exactly ONE `SERVICE` page per item in `services_json` (`service_name` MUST match the exact service string from `services_json`):
   - Clear customer-focused overview of that service in `{location_city_region}`.
   - "What's Included / Key Benefits" (`<div class="feature-grid">` with 3-4 `<div class="feature-card">` items).
   - "Who This Service Is For" tailored to `{target_audience}`.
   - 2-3 service-specific FAQs (`<div class="faq-list"><details>...`) and a consultation CTA linking to `tel:{client_phone}`.
3. One `ABOUT` page (`service_name`: null, `slug`: "about"):
   - Company mission, expertise, and client-first approach grounded strictly in `{business_description}` serving `{location_city_region}`.
4. One `CONTACT` page (`service_name`: null, `slug`: "contact"):
   - Consultation & inquiry section displaying exact phone `{client_phone}` (with `tel:` link), service area `{location_city_region}`, and what happens after a client reaches out.
5. One `PRIVACY_POLICY` page (`service_name`: null, `slug`: "privacy-policy"):
   - Clear standard privacy policy for `{business_name}` referencing `{client_phone}` and `{location_city_region}`.

Per-page JSON rules:
- `title`: crisp SEO title (<= 65 chars).
- `meta_description`: persuasive SEO summary (120-160 chars).
- `slug`: URL-safe lowercase kebab-case slug.
- `primary_keyword`: best target keyword from `target_keywords_by_service_json` (or service + location).
- `html_content`: rich, multi-section website body HTML (350-600 words per main/service page, natural human copy)."""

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
