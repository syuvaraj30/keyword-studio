"""Step C (and AI Expansion): Gemini API & pluggable strict-JSON LLM clients."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Optional, Protocol

import httpx
from google import genai

from app.config import Settings
from app.models import (
    BusinessInfoInput,
    ExpandedKeywordsResponse,
    LLMStrategyResponse,
    RawKeywordIdea,
)

logger = logging.getLogger(__name__)


class LLMClient(Protocol):
    """Protocol for pluggable strict-JSON clustering & strategy LLM providers."""

    async def cluster_keywords(
        self,
        business_info: BusinessInfoInput,
        top_keywords: list[RawKeywordIdea],
    ) -> LLMStrategyResponse: ...


class KeywordExpander(Protocol):
    """Protocol for generating/expanding keyword candidates from a business description."""

    async def expand_keywords(
        self,
        business_info: BusinessInfoInput,
        seed_keywords: list[str],
        max_keywords: int = 60,
    ) -> ExpandedKeywordsResponse: ...


def build_expansion_prompt(
    business_info: BusinessInfoInput,
    seed_keywords: list[str],
    max_keywords: int = 60,
) -> tuple[str, str]:
    """Build system and user prompts for Gemini keyword generation & semantic expansion."""
    services_json = json.dumps(business_info.services, ensure_ascii=False)
    seeds_json = json.dumps(seed_keywords, ensure_ascii=False)
    target_audience_str = (
        business_info.target_audience
        if isinstance(business_info.target_audience, str)
        else json.dumps(business_info.target_audience, ensure_ascii=False)
    )
    url_line = (
        f"Website URL (inspect if accessible): {business_info.existing_website_url}"
        if business_info.existing_website_url
        else "Website URL: Not provided"
    )

    system_prompt = (
        "You are an expert SEO and paid search keyword strategist. "
        "Generate realistic, high-intent search queries that real buyers or researchers actually "
        "type into Google for the given business. Never invent search volume, CPC, or competition "
        "numbers. Output ONLY JSON matching the requested schema."
    )

    user_prompt = f"""Analyze this business profile and generate up to {max_keywords} distinct, high-value keyword candidates in {business_info.language_code}.

Business Name: {business_info.business_name}
Industry: {business_info.industry}
Location: {business_info.location_city_region} ({business_info.location_country_code})
Language: {business_info.language_code}
Description: {business_info.business_description}
Services Provided: {services_json}
Target Audience: {target_audience_str}
{url_line}
Initial Seed Keywords: {seeds_json}

Requirements:
1. Extract 3-8 core service/product themes in `extracted_services`.
2. Generate diverse keyword phrases across these categories:
   - `core_service`: direct commercial/service searches
   - `local_intent`: city/region/"near me" modified searches (when business is local/regional)
   - `problem_question`: informational "how to", "cost of", "why", "symptoms", "guide" searches
   - `comparison`: "best", "top", "vs", "reviews", "pricing", "alternatives"
   - `long_tail`: specific high-conversion 4-7 word queries
3. Keep keywords natural (2-7 words), deduplicated, and strictly relevant to this business.
4. Do NOT fabricate metrics."""

    return system_prompt, user_prompt


def build_clustering_prompt(
    business_info: BusinessInfoInput,
    top_keywords: list[RawKeywordIdea],
) -> tuple[str, str]:
    """Build system and user prompts with the business profile & normalized keyword metrics."""
    services_json = json.dumps(business_info.services, ensure_ascii=False)
    target_audience_str = (
        business_info.target_audience
        if isinstance(business_info.target_audience, str)
        else json.dumps(business_info.target_audience, ensure_ascii=False)
    )
    raw_keyword_metrics_json = json.dumps(
        [
            {
                "keyword_text": kw.keyword_text,
                "avg_monthly_searches": kw.avg_monthly_searches,
                "volume_range": (
                    f"{kw.volume_min}-{kw.volume_max}"
                    if kw.volume_min is not None and kw.volume_max is not None
                    else None
                ),
                "competition": kw.competition_level.value,
                "competition_index": kw.competition_index,
                "keyword_difficulty": kw.keyword_difficulty,
                "cpc_avg": kw.cpc_avg,
                "low_top_of_page_bid_micros": kw.low_top_of_page_bid_micros,
                "high_top_of_page_bid_micros": kw.high_top_of_page_bid_micros,
                "metrics_verified": kw.metrics_verified,
            }
            for kw in top_keywords
        ],
        ensure_ascii=False,
    )

    system_prompt = (
        "You are an expert SEO & paid search strategist. Return ONLY valid JSON matching the "
        "exact schema requested. CRITICAL: Every `keyword_text` in `clusters[].keywords[]` MUST "
        "match a `keyword_text` from the provided raw_keyword_metrics_json verbatim—never invent, "
        "alter, or hallucinate keywords. Allowed `recommended_channel` values: "
        "SEO_BLOG, SEO_SERVICE_PAGE, GOOGLE_ADS, BOTH. Allowed `search_intent` values: "
        "informational, commercial, transactional, navigational. `priority_score` must be an "
        "integer from 1 to 100. Include every relevant keyword from the input list into an "
        "appropriate semantic cluster, and explain briefly in `rationale` why each keyword matters."
    )

    user_prompt = f"""Analyze the following business profile and keyword candidate metrics, and output a structured JSON strategy and keyword clusters.

Business Name: {business_info.business_name}
Industry: {business_info.industry}
Location: {business_info.location_city_region} ({business_info.location_country_code})
Description: {business_info.business_description}
Services: {services_json}
Target Audience: {target_audience_str}

Keyword Metrics JSON (note: when `metrics_verified` is false, numeric metrics are null—score priority based on commercial relevance, buyer intent, and topical fit without guessing volume):
{raw_keyword_metrics_json}"""

    return system_prompt, user_prompt


class GeminiKeywordClient:
    """Async Gemini API client using the official google-genai Interactions API."""

    def __init__(
        self,
        api_key: str,
        settings: Optional[Settings] = None,
    ) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is required for GeminiKeywordClient.")
        self.settings = settings or Settings()
        self.client = genai.Client(
            api_key=api_key,
            http_options={
                "timeout": min(25000, int(self.settings.request_timeout_seconds * 1000)),
                "retry_options": {"attempts": 1},
            },
        )
        self.last_used_model: str = self.settings.gemini_model

    def _model_candidates(self, primary_model: str) -> list[str]:
        candidates = [primary_model, *self.settings.gemini_fallback_models]
        return list(dict.fromkeys(m for m in candidates if m))

    async def _create_with_fallback(
        self,
        *,
        primary_model: str,
        input_text: str,
        system_instruction: str,
        temperature: float,
        schema: dict[str, Any],
        tools: Optional[list[dict[str, str]]] = None,
    ):
        last_exc: Optional[Exception] = None
        candidates = self._model_candidates(primary_model)
        # Pass 1 tries full candidate chain; Pass 2 retries fast flash-lite models once after brief pause
        passes = [candidates, [m for m in ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite") if m in candidates] or candidates[:2]]

        for pass_idx, model_list in enumerate(passes):
            if pass_idx > 0:
                await asyncio.sleep(1.5)
            for model_name in model_list:
                try:
                    res = await self.client.aio.interactions.create(
                        model=model_name,
                        input=input_text,
                        system_instruction=system_instruction,
                        generation_config={"temperature": temperature},
                        response_format={
                            "type": "text",
                            "mime_type": "application/json",
                            "schema": schema,
                        },
                        tools=tools,
                        store=False,
                    )
                    self.last_used_model = model_name
                    return res
                except Exception as exc:
                    last_exc = exc
                    err_str = str(exc)
                    if tools:
                        logger.warning(
                            "Gemini call with url_context on %s failed (%s); retrying without tools.",
                            model_name,
                            exc,
                        )
                        try:
                            res = await self.client.aio.interactions.create(
                                model=model_name,
                                input=input_text,
                                system_instruction=system_instruction,
                                generation_config={"temperature": temperature},
                                response_format={
                                    "type": "text",
                                    "mime_type": "application/json",
                                    "schema": schema,
                                },
                                store=False,
                            )
                            self.last_used_model = model_name
                            return res
                        except Exception as no_tool_exc:
                            last_exc = no_tool_exc
                            err_str = str(no_tool_exc)

                    if any(code in err_str for code in ("503", "429", "service_unavailable", "high demand", "timed out")):
                        logger.warning("Model %s unavailable (%s); trying fallback model.", model_name, exc)
                        continue
                    raise

        if last_exc is not None:
            raise last_exc
        raise RuntimeError("No Gemini models configured.")

    async def expand_keywords(
        self,
        business_info: BusinessInfoInput,
        seed_keywords: list[str],
        max_keywords: int = 60,
    ) -> ExpandedKeywordsResponse:
        system_prompt, user_prompt = build_expansion_prompt(
            business_info=business_info,
            seed_keywords=seed_keywords,
            max_keywords=max_keywords,
        )
        schema = ExpandedKeywordsResponse.model_json_schema()

        tools: Optional[list[dict[str, str]]] = None
        if business_info.existing_website_url and self.settings.gemini_use_url_context:
            tools = [{"type": "url_context"}]

        interaction = await self._create_with_fallback(
            primary_model=self.settings.gemini_expansion_model,
            input_text=user_prompt,
            system_instruction=system_prompt,
            temperature=0.3,
            schema=schema,
            tools=tools,
        )

        if not interaction.output_text:
            raise RuntimeError("Gemini returned empty output during keyword expansion.")
        return ExpandedKeywordsResponse.model_validate_json(interaction.output_text)

    async def cluster_keywords(
        self,
        business_info: BusinessInfoInput,
        top_keywords: list[RawKeywordIdea],
    ) -> LLMStrategyResponse:
        system_prompt, user_prompt = build_clustering_prompt(
            business_info=business_info,
            top_keywords=top_keywords,
        )
        schema = LLMStrategyResponse.model_json_schema()
        interaction = await self._create_with_fallback(
            primary_model=self.settings.gemini_model,
            input_text=user_prompt,
            system_instruction=system_prompt,
            temperature=0.1,
            schema=schema,
        )
        if not interaction.output_text:
            raise RuntimeError("Gemini returned empty output during keyword clustering.")
        return LLMStrategyResponse.model_validate_json(interaction.output_text)


class OpenAICompatibleLLMClient:
    """Legacy async OpenAI-compatible strict JSON-mode LLM client using httpx."""

    def __init__(
        self,
        api_key: str,
        http_client: httpx.AsyncClient,
        settings: Optional[Settings] = None,
    ) -> None:
        self.api_key = api_key
        self.http_client = http_client
        self.settings = settings or Settings()

    async def cluster_keywords(
        self,
        business_info: BusinessInfoInput,
        top_keywords: list[RawKeywordIdea],
    ) -> LLMStrategyResponse:
        system_prompt, user_prompt = build_clustering_prompt(
            business_info, top_keywords
        )
        url = f"{self.settings.llm_base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": self.settings.llm_model,
            "response_format": {"type": "json_object"},
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }

        response = await self.http_client.post(url, json=payload, headers=headers)
        response.raise_for_status()
        data = response.json()
        content = data["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        return LLMStrategyResponse.model_validate(parsed)
