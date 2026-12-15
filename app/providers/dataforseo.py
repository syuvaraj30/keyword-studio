"""DataForSEO Keywords Data & Labs provider for verified search volume, CPC, and competition."""

from __future__ import annotations

import logging
from typing import Any, Optional

import httpx

from app.config import Settings
from app.localization import primary_language_subtag
from app.models import CompetitionLevel, MonthlySearchPoint, RawKeywordIdea
from app.providers.base import ProviderResult

logger = logging.getLogger(__name__)

# Common ISO 3166-1 alpha-2 -> DataForSEO location_code & location_name
COUNTRY_LOCATION_MAP: dict[str, tuple[int, str]] = {
    "US": (2840, "United States"),
    "GB": (2826, "United Kingdom"),
    "UK": (2826, "United Kingdom"),
    "CA": (2124, "Canada"),
    "AU": (2036, "Australia"),
    "IN": (2356, "India"),
    "DE": (2276, "Germany"),
    "FR": (2250, "France"),
    "ES": (2724, "Spain"),
    "IT": (2380, "Italy"),
    "NL": (2528, "Netherlands"),
    "BR": (2076, "Brazil"),
    "MX": (2484, "Mexico"),
    "JP": (2392, "Japan"),
    "SG": (2702, "Singapore"),
    "AE": (2784, "United Arab Emirates"),
    "NZ": (2554, "New Zealand"),
    "IE": (2372, "Ireland"),
    "ZA": (2710, "South Africa"),
    "PL": (2616, "Poland"),
    "SE": (2752, "Sweden"),
    "NO": (2578, "Norway"),
    "DK": (2208, "Denmark"),
    "CH": (2756, "Switzerland"),
    "AT": (2040, "Austria"),
    "BE": (2056, "Belgium"),
    "PT": (2620, "Portugal"),
    "ID": (2360, "Indonesia"),
    "PH": (2608, "Philippines"),
    "MY": (2458, "Malaysia"),
    "TH": (2764, "Thailand"),
    "VN": (2704, "Vietnam"),
    "KR": (2410, "South Korea"),
    "TR": (2792, "Turkey"),
    "SA": (2682, "Saudi Arabia"),
}


def _parse_competition_level(raw: Any) -> CompetitionLevel:
    if isinstance(raw, str):
        upper = raw.strip().upper()
        if upper in {"LOW", "MEDIUM", "HIGH"}:
            return CompetitionLevel(upper)
    return CompetitionLevel.UNSPECIFIED


def _parse_monthly_searches(items: Any) -> list[MonthlySearchPoint]:
    points: list[MonthlySearchPoint] = []
    if not isinstance(items, list):
        return points
    for entry in items:
        if not isinstance(entry, dict):
            continue
        year = entry.get("year")
        month = entry.get("month")
        vol = entry.get("search_volume")
        if isinstance(year, int) and isinstance(month, int) and isinstance(vol, int):
            points.append(MonthlySearchPoint(year=year, month=month, search_volume=vol))
    return points


def _to_micros(val: Optional[float]) -> Optional[int]:
    if val is None:
        return None
    return int(round(float(val) * 1_000_000))


class DataForSEOProvider:
    """Verified metrics provider backed by DataForSEO v3 APIs."""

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

    def _location_payload(self, country_code: str, language_code: str) -> dict[str, Any]:
        cc = country_code.strip().upper()
        lang = primary_language_subtag(language_code)
        loc = COUNTRY_LOCATION_MAP.get(cc)
        payload: dict[str, Any] = {"language_code": lang}
        if loc:
            payload["location_code"] = loc[0]
        else:
            payload["location_code"] = 2840  # Default US if unmapped country
        return payload

    def _parse_item(
        self, item: dict[str, Any], is_ai_expanded: bool
    ) -> Optional[RawKeywordIdea]:
        kw = (item.get("keyword") or "").strip()
        if not kw:
            return None

        avg_vol = item.get("search_volume")
        comp_level = _parse_competition_level(item.get("competition"))
        comp_idx = item.get("competition_index")
        cpc = item.get("cpc")
        low_bid = item.get("low_top_of_page_bid")
        high_bid = item.get("high_top_of_page_bid")

        return RawKeywordIdea(
            keyword_text=kw,
            avg_monthly_searches=int(avg_vol) if avg_vol is not None else None,
            competition_level=comp_level,
            competition_index=int(comp_idx) if comp_idx is not None else None,
            low_top_of_page_bid_micros=_to_micros(low_bid),
            high_top_of_page_bid_micros=_to_micros(high_bid),
            cpc_low=float(low_bid) if low_bid is not None else None,
            cpc_high=float(high_bid) if high_bid is not None else None,
            cpc_avg=float(cpc) if cpc is not None else None,
            monthly_searches=_parse_monthly_searches(item.get("monthly_searches")),
            metrics_provider=self.provider_name,
            metrics_verified=True,
            is_ai_expanded=is_ai_expanded,
        )

    async def _post_task(self, path: str, body: list[dict[str, Any]]) -> dict[str, Any]:
        url = f"{self.settings.dataforseo_base_url.rstrip('/')}{path}"
        response = await self.http_client.post(
            url,
            json=body,
            auth=(self.login, self.password),
        )
        response.raise_for_status()
        return response.json()

    async def fetch_keyword_metrics(
        self,
        keywords: list[str],
        country_code: str,
        language_code: str,
        include_related: bool = True,
    ) -> ProviderResult:
        cleaned_keywords = list(dict.fromkeys(" ".join(k.split()) for k in keywords if k.strip()))
        if not cleaned_keywords:
            return ProviderResult(ideas=[], provider_name=self.provider_name, verified=True)

        warnings: list[str] = []
        if country_code.strip().upper() not in COUNTRY_LOCATION_MAP:
            warnings.append(
                f"Country '{country_code}' not in built-in DataForSEO location map; defaulted to US (2840)."
            )

        base_loc = self._location_payload(country_code, language_code)
        ideas_by_key: dict[str, RawKeywordIdea] = {}

        # 1. Exact search volume & CPC lookup for candidate keywords (up to 1000 per call)
        sv_payload = [{**base_loc, "keywords": cleaned_keywords[:1000]}]
        sv_data = await self._post_task("/keywords_data/google_ads/search_volume/live", sv_payload)
        for task in sv_data.get("tasks", []):
            if task.get("status_code") and task["status_code"] >= 40000:
                warnings.append(f"DataForSEO search_volume warning: {task.get('status_message')}")
                continue
            for item in task.get("result") or []:
                parsed = self._parse_item(item, is_ai_expanded=True)
                if parsed:
                    ideas_by_key[parsed.keyword_text.lower()] = parsed

        # 2. Discover related keywords from top seed terms (up to 20 seeds per DataForSEO call)
        if include_related:
            try:
                rel_payload = [{**base_loc, "keywords": cleaned_keywords[:20]}]
                rel_data = await self._post_task(
                    "/keywords_data/google_ads/keywords_for_keywords/live", rel_payload
                )
                for task in rel_data.get("tasks", []):
                    if task.get("status_code") and task["status_code"] >= 40000:
                        warnings.append(
                            f"DataForSEO keywords_for_keywords warning: {task.get('status_message')}"
                        )
                        continue
                    for item in task.get("result") or []:
                        parsed = self._parse_item(item, is_ai_expanded=False)
                        if parsed and parsed.keyword_text.lower() not in ideas_by_key:
                            ideas_by_key[parsed.keyword_text.lower()] = parsed
            except Exception as exc:
                logger.warning("DataForSEO keywords_for_keywords skipped: %s", exc)
                warnings.append(f"Related keyword expansion from DataForSEO failed: {exc}")

        # 3. Best-effort Keyword Difficulty via DataForSEO Labs
        if ideas_by_key:
            try:
                kd_targets = list(ideas_by_key.keys())[:1000]
                kd_payload = [{**base_loc, "keywords": kd_targets}]
                kd_data = await self._post_task(
                    "/dataforseo_labs/google/bulk_keyword_difficulty/live", kd_payload
                )
                for task in kd_data.get("tasks", []):
                    for res in task.get("result") or []:
                        for item in res.get("items") or []:
                            kw_key = (item.get("keyword") or "").strip().lower()
                            kd = item.get("keyword_difficulty")
                            if kw_key in ideas_by_key and kd is not None:
                                ideas_by_key[kw_key].keyword_difficulty = int(kd)
            except Exception as exc:
                logger.info("DataForSEO Labs keyword difficulty unavailable: %s", exc)

        # Ensure every candidate keyword is retained (even if provider returned no record, keep unverified)
        for kw in cleaned_keywords:
            if kw.lower() not in ideas_by_key:
                ideas_by_key[kw.lower()] = RawKeywordIdea(
                    keyword_text=kw,
                    avg_monthly_searches=None,
                    competition_level=CompetitionLevel.UNSPECIFIED,
                    metrics_provider=None,
                    metrics_verified=False,
                    is_ai_expanded=True,
                )

        return ProviderResult(
            ideas=list(ideas_by_key.values()),
            provider_name=self.provider_name,
            verified=True,
            warnings=warnings,
        )
