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
        "You are an expert conversion copywriter and technical SEO web architect. "
        "Return ONLY valid JSON matching the exact schema requested. "
        "Generate clean semantic HTML fragments for `html_content` using ONLY safe tags "
        "(section, h1, h2, h3, p, ul, ol, li, strong, em, a, div, article, blockquote, span). "
        "NEVER include <html>, <head>, <body>, <script>, <iframe>, <style>, or inline event handlers "
        "(onclick/onload). Ground all claims strictly in the provided business profile—never invent "
        "awards, fake testimonials, certifications, or fabricated stats."
    )

    user_prompt = f"""Build a complete, SEO-optimized multi-page website structure for the following business in language `{language_code}`:

business_name: {business_name}
business_description: {business_description}
services_json: {services_json}
location_city_region: {location_city_region}
target_audience: {target_audience}
client_phone: {client_phone}
target_keywords_by_service_json:
{target_keywords_by_service_json}

Generate the `pages` array covering ALL of the following:
1. One `HOME` page (`service_name`: null, `slug`: "index"): overview of `{business_name}`, location `{location_city_region}`, value proposition, and core services with clear CTAs.
2. Dedicated `SERVICE` pages: exactly ONE `SERVICE` page per item in `services_json` (`service_name` MUST match the exact service string from `services_json`), targeting that service's keywords naturally in headings and copy.
3. One `ABOUT` page (`service_name`: null, `slug`: "about"): company story & approach strictly grounded in `{business_description}` and serving `{target_audience}` in `{location_city_region}`.
4. One `CONTACT` page (`service_name`: null, `slug`: "contact"): clear contact section displaying the exact phone `{client_phone}` (with `tel:` link) and service area `{location_city_region}`.
5. One `PRIVACY_POLICY` page (`service_name`: null, `slug`: "privacy-policy"): standard website privacy policy referencing `{business_name}` and contact phone `{client_phone}` for data inquiries.

Formatting rules per page:
- `title`: compelling SEO title (under 65 chars) incorporating `primary_keyword` and `{business_name}` / `{location_city_region}` where natural.
- `meta_description`: persuasive SEO summary (120-160 chars).
- `slug`: URL-safe lowercase kebab-case slug.
- `primary_keyword`: exact target keyword from `target_keywords_by_service_json` (or service + location).
- `html_content`: rich, well-structured semantic HTML section content (`<h1>`, `<h2>`, `<p>`, `<ul><li>`, `<a href="...">`)."""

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
