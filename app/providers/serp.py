"""Live Google SERP providers for 'People also ask' and 'People also search for'."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Optional, Protocol

import httpx

from app.config import Settings
from app.localization import primary_language_subtag
from app.models import (
    PeopleAlsoAskItem,
    PeopleAlsoSearchForItem,
    SerpInsightsSummary,
)
from app.providers.dataforseo import COUNTRY_LOCATION_MAP

logger = logging.getLogger(__name__)


class SerpInsightsProvider(Protocol):
    """Protocol for pulling live Google PAA and PASF signals."""

    provider_name: str

    async def fetch_serp_insights(
        self,
        queries: list[str],
        country_code: str,
        language_code: str,
    ) -> SerpInsightsSummary: ...


def merge_serp_insights(
    summaries: list[SerpInsightsSummary],
    provider_name: str,
    verified: bool,
) -> SerpInsightsSummary:
    """Merge and deduplicate multiple SERP insight results cleanly."""
    queried_seeds: list[str] = []
    seen_seeds: set[str] = set()
    paa_items: list[PeopleAlsoAskItem] = []
    seen_paa: set[str] = set()
    pasf_items: list[PeopleAlsoSearchForItem] = []
    seen_pasf: set[str] = set()
    warnings: list[str] = []
    seen_warnings: set[str] = set()
    autocomplete: list[str] = []
    seen_ac: set[str] = set()

    for summary in summaries:
        for seed in summary.queried_seeds:
            norm = " ".join(seed.lower().split())
            if norm and norm not in seen_seeds:
                seen_seeds.add(norm)
                queried_seeds.append(seed)

        for item in summary.people_also_ask:
            norm_q = " ".join(item.question.lower().split())
            if norm_q and norm_q not in seen_paa:
                seen_paa.add(norm_q)
                paa_items.append(item)

        for item in summary.people_also_search_for:
            norm_rel = " ".join(item.query.lower().split())
            if norm_rel and norm_rel not in seen_pasf:
                seen_pasf.add(norm_rel)
                pasf_items.append(item)

        for sug in summary.autocomplete_suggestions:
            norm_s = " ".join(sug.lower().split())
            if norm_s and norm_s not in seen_ac:
                seen_ac.add(norm_s)
                autocomplete.append(sug)

        for w in summary.warnings:
            if w and w not in seen_warnings:
                seen_warnings.add(w)
                warnings.append(w)

    return SerpInsightsSummary(
        provider=provider_name,
        verified=verified,
        queried_seeds=queried_seeds,
        people_also_ask=paa_items,
        people_also_search_for=pasf_items,
        autocomplete_suggestions=autocomplete,
        warnings=warnings,
    )


async def fetch_google_autocomplete(
    http_client: httpx.AsyncClient,
    queries: list[str],
    country_code: str,
    language_code: str,
    max_results: int = 24,
) -> list[str]:
    """Fetch real Google Autocomplete suggestions concurrently with a short timeout."""
    gl = country_code.strip().lower() or "us"
    hl = primary_language_subtag(language_code)
    cleaned_queries = [q for q in (" ".join(raw.split()) for raw in queries[:3]) if q]
    if not cleaned_queries:
        return []

    async def _fetch_one(q: str) -> list[str]:
        try:
            resp = await http_client.get(
                "https://suggestqueries.google.com/complete/search",
                params={"client": "firefox", "q": q, "gl": gl, "hl": hl},
                timeout=3.5,
            )
            resp.raise_for_status()
            payload = resp.json()
            if isinstance(payload, list) and len(payload) > 1 and isinstance(payload[1], list):
                return [" ".join(item.split()) for item in payload[1] if isinstance(item, str) and item.strip()]
        except Exception as exc:
            logger.debug("Google Autocomplete lookup failed for %r: %s", q, exc)
        return []

    batches = await asyncio.gather(*(_fetch_one(q) for q in cleaned_queries))
    suggestions: list[str] = []
    seen: set[str] = set()
    for batch in batches:
        for s in batch:
            if s.lower() not in seen:
                seen.add(s.lower())
                suggestions.append(s)
                if len(suggestions) >= max_results:
                    return suggestions
    return suggestions


class NoSerpProvider:
    """Explicit unconfigured fallback when no SERP API key is set."""

    provider_name = "none"

    async def fetch_serp_insights(
        self,
        queries: list[str],
        country_code: str,
        language_code: str,
    ) -> SerpInsightsSummary:
        _ = (queries, country_code, language_code)
        return SerpInsightsSummary(
            provider="none",
            verified=False,
            queried_seeds=[],
            people_also_ask=[],
            people_also_search_for=[],
            warnings=[
                "No live Google SERP provider configured. Add SERPER_API_KEY (recommended), "
                "SERPAPI_API_KEY, or DATAFORSEO_LOGIN/PASSWORD to pull real 'People also ask' "
                "and 'People also search for' results from Google."
            ],
        )


class SerperSerpProvider:
    """Google SERP insights via Serper.dev (https://serper.dev)."""

    provider_name = "serper"

    def __init__(
        self,
        api_key: str,
        http_client: httpx.AsyncClient,
        settings: Optional[Settings] = None,
    ) -> None:
        self.api_key = api_key
        self.http_client = http_client
        self.settings = settings or Settings()

    async def fetch_serp_insights(
        self,
        queries: list[str],
        country_code: str,
        language_code: str,
    ) -> SerpInsightsSummary:
        cleaned = list(dict.fromkeys(" ".join(q.split()) for q in queries if q.strip()))
        if not cleaned:
            return SerpInsightsSummary(provider=self.provider_name, verified=True)

        url = f"{self.settings.serper_base_url.rstrip('/')}/search"
        headers = {
            "X-API-KEY": self.api_key,
            "Content-Type": "application/json",
        }
        gl = country_code.strip().lower()
        cc_upper = country_code.strip().upper()
        location_name = COUNTRY_LOCATION_MAP.get(cc_upper, (0, ""))[1]
        hl = primary_language_subtag(language_code)

        async def _query_one(q: str) -> SerpInsightsSummary:
            body: dict[str, Any] = {"q": q, "hl": hl}
            if gl and gl != "global":
                body["gl"] = gl
            if location_name:
                body["location"] = location_name
            resp = await self.http_client.post(
                url,
                json=body,
                headers=headers,
                timeout=12.0,
            )
            resp.raise_for_status()
            data = resp.json()
            logger.info("Serper response keys for %r (gl=%s, hl=%s): %s", q, gl, hl, list(data.keys()))

            raw_paa = data.get("peopleAlsoAsk") or data.get("relatedQuestions") or []
            paa = [
                PeopleAlsoAskItem(
                    question=(item.get("question") or "").strip(),
                    snippet=item.get("snippet"),
                    title=item.get("title"),
                    link=item.get("link"),
                    source_query=q,
                )
                for item in raw_paa
                if isinstance(item, dict) and (item.get("question") or "").strip()
            ]

            raw_pasf = data.get("relatedSearches") or data.get("peopleAlsoSearchFor") or []
            pasf: list[PeopleAlsoSearchForItem] = []
            for item in raw_pasf:
                rel_q = item.strip() if isinstance(item, str) else ((item.get("query") or item.get("title") or "").strip() if isinstance(item, dict) else "")
                if rel_q:
                    pasf.append(PeopleAlsoSearchForItem(query=rel_q, source_query=q))

            query_warnings: list[str] = []
            if not paa and not pasf:
                organic_count = len(data.get("organic") or [])
                query_warnings.append(
                    f"Serper returned 0 PAA and 0 relatedSearches for '{q}' "
                    f"(gl={gl or 'default'}, location={location_name or 'default'}, hl={hl}, keys={list(data.keys())}, organic={organic_count})."
                )

            return SerpInsightsSummary(
                provider=self.provider_name,
                verified=True,
                queried_seeds=[q],
                people_also_ask=paa,
                people_also_search_for=pasf,
                warnings=query_warnings,
            )

        summaries = list(await asyncio.gather(*(_query_one(q) for q in cleaned)))
        return merge_serp_insights(summaries, provider_name=self.provider_name, verified=True)


class SerpApiSerpProvider:
    """Google SERP insights via SerpApi (https://serpapi.com)."""

    provider_name = "serpapi"

    def __init__(
        self,
        api_key: str,
        http_client: httpx.AsyncClient,
        settings: Optional[Settings] = None,
    ) -> None:
        self.api_key = api_key
        self.http_client = http_client
        self.settings = settings or Settings()

    async def fetch_serp_insights(
        self,
        queries: list[str],
        country_code: str,
        language_code: str,
    ) -> SerpInsightsSummary:
        cleaned = list(dict.fromkeys(" ".join(q.split()) for q in queries if q.strip()))
        if not cleaned:
            return SerpInsightsSummary(provider=self.provider_name, verified=True)

        url = f"{self.settings.serpapi_base_url.rstrip('/')}/search.json"
        gl = country_code.strip().lower() or "us"
        cc_upper = country_code.strip().upper()
        location_name = COUNTRY_LOCATION_MAP.get(cc_upper, (0, ""))[1]
        hl = primary_language_subtag(language_code)

        async def _query_one(q: str) -> SerpInsightsSummary:
            params: dict[str, str] = {
                "engine": "google",
                "q": q,
                "hl": hl,
                "api_key": self.api_key,
            }
            if gl != "global":
                params["gl"] = gl
            if location_name:
                params["location"] = location_name
            resp = await self.http_client.get(
                url,
                params=params,
                timeout=15.0,
            )
            resp.raise_for_status()
            data = resp.json()

            paa = [
                PeopleAlsoAskItem(
                    question=(item.get("question") or "").strip(),
                    snippet=item.get("snippet"),
                    title=item.get("title"),
                    link=item.get("link"),
                    source_query=q,
                )
                for item in data.get("related_questions", [])
                if isinstance(item, dict) and (item.get("question") or "").strip()
            ]
            pasf = [
                PeopleAlsoSearchForItem(
                    query=(item.get("query") or "").strip(),
                    source_query=q,
                )
                for item in data.get("related_searches", [])
                if isinstance(item, dict) and (item.get("query") or "").strip()
            ]
            return SerpInsightsSummary(
                provider=self.provider_name,
                verified=True,
                queried_seeds=[q],
                people_also_ask=paa,
                people_also_search_for=pasf,
            )

        summaries = list(await asyncio.gather(*(_query_one(q) for q in cleaned)))
        return merge_serp_insights(summaries, provider_name=self.provider_name, verified=True)


class DataForSEOSerpProvider:
    """Google SERP insights via DataForSEO SERP Organic Live Advanced API."""

    provider_name = "dataforseo"

    def __init__(
        self,
        login: str,
        password: str,
        http_client: httpx.AsyncClient,
        settings: Optional[Settings] = None,
    ) -> None:
        self.login = login
        self.password = password
        self.http_client = http_client
        self.settings = settings or Settings()

    async def fetch_serp_insights(
        self,
        queries: list[str],
        country_code: str,
        language_code: str,
    ) -> SerpInsightsSummary:
        cleaned = list(dict.fromkeys(" ".join(q.split()) for q in queries if q.strip()))
        if not cleaned:
            return SerpInsightsSummary(provider=self.provider_name, verified=True)

        cc = country_code.strip().upper()
        loc_code = COUNTRY_LOCATION_MAP.get(cc, (2840, "United States"))[0]
        lang = primary_language_subtag(language_code)
        url = f"{self.settings.dataforseo_base_url.rstrip('/')}/serp/google/organic/live/advanced"

        summaries: list[SerpInsightsSummary] = []
        for q in cleaned:
            resp = await self.http_client.post(
                url,
                json=[{"keyword": q, "location_code": loc_code, "language_code": lang}],
                auth=(self.login, self.password),
            )
            resp.raise_for_status()
            data = resp.json()

            paa: list[PeopleAlsoAskItem] = []
            pasf: list[PeopleAlsoSearchForItem] = []
            warnings: list[str] = []

            for task in data.get("tasks", []):
                if task.get("status_code") and task["status_code"] >= 40000:
                    warnings.append(f"DataForSEO SERP warning: {task.get('status_message')}")
                    continue
                for res in task.get("result") or []:
                    for item in res.get("items") or []:
                        item_type = item.get("type")
                        if item_type == "people_also_ask":
                            for sub in item.get("items") or []:
                                question = (sub.get("title") or "").strip()
                                if not question:
                                    continue
                                expanded = sub.get("expanded_element") or []
                                first_exp = expanded[0] if isinstance(expanded, list) and expanded else {}
                                if not isinstance(first_exp, dict):
                                    first_exp = {}
                                paa.append(
                                    PeopleAlsoAskItem(
                                        question=question,
                                        snippet=first_exp.get("description"),
                                        title=first_exp.get("title"),
                                        link=first_exp.get("url"),
                                        source_query=q,
                                    )
                                )
                        elif item_type == "related_searches":
                            for rel in item.get("items") or []:
                                rel_q = rel if isinstance(rel, str) else (rel.get("title") if isinstance(rel, dict) else "")
                                if rel_q and rel_q.strip():
                                    pasf.append(
                                        PeopleAlsoSearchForItem(
                                            query=rel_q.strip(),
                                            source_query=q,
                                        )
                                    )

            summaries.append(
                SerpInsightsSummary(
                    provider=self.provider_name,
                    verified=True,
                    queried_seeds=[q],
                    people_also_ask=paa,
                    people_also_search_for=pasf,
                    warnings=warnings,
                )
            )

        return merge_serp_insights(summaries, provider_name=self.provider_name, verified=True)
