"""Keywords Everywhere API provider for verified search volume, CPC, and competition."""

from __future__ import annotations

import logging
from typing import Any, Optional
from urllib.parse import urlencode

import httpx

from app.config import Settings
from app.models import CompetitionLevel, MonthlySearchPoint, RawKeywordIdea
from app.providers.base import ProviderResult

logger = logging.getLogger(__name__)

MONTH_NAME_MAP: dict[str, int] = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}


def _competition_from_float(val: Any) -> tuple[CompetitionLevel, Optional[int]]:
    if val is None:
        return CompetitionLevel.UNSPECIFIED, None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return CompetitionLevel.UNSPECIFIED, None
    idx = max(0, min(100, int(round(num * 100))))
    if num < 0.33:
        return CompetitionLevel.LOW, idx
    if num < 0.67:
        return CompetitionLevel.MEDIUM, idx
    return CompetitionLevel.HIGH, idx


def _parse_cpc(cpc_obj: Any) -> Optional[float]:
    if isinstance(cpc_obj, dict):
        raw_val = cpc_obj.get("value")
        try:
            return float(raw_val) if raw_val is not None else None
        except (TypeError, ValueError):
            return None
    return None


def _parse_trend(trend_items: Any) -> list[MonthlySearchPoint]:
    points: list[MonthlySearchPoint] = []
    if not isinstance(trend_items, list):
        return points
    for entry in trend_items:
        if not isinstance(entry, dict):
            continue
        month_raw = str(entry.get("month", "")).strip().lower()
        year = entry.get("year")
        val = entry.get("value")
        month_num = MONTH_NAME_MAP.get(month_raw)
        if month_num and isinstance(year, int) and isinstance(val, int):
            points.append(MonthlySearchPoint(year=year, month=month_num, search_volume=val))
    return points


class KeywordsEverywhereProvider:
    """Verified metrics provider backed by Keywords Everywhere REST API."""

    provider_name = "keywords_everywhere"

    def __init__(
        self,
        api_key: str,
        http_client: httpx.AsyncClient,
        settings: Optional[Settings] = None,
    ) -> None:
        self.api_key = api_key
        self.http_client = http_client
        self.settings = settings or Settings()

    async def fetch_keyword_metrics(
        self,
        keywords: list[str],
        country_code: str,
        language_code: str,
        include_related: bool = True,
    ) -> ProviderResult:
        _ = (language_code, include_related)
        cleaned = list(dict.fromkeys(" ".join(k.split()) for k in keywords if k.strip()))
        if not cleaned:
            return ProviderResult(ideas=[], provider_name=self.provider_name, verified=True)

        url = f"{self.settings.keywords_everywhere_base_url.rstrip('/')}/get_keyword_data"
        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/x-www-form-urlencoded",
        }
        country = country_code.strip().lower()

        ideas_by_key: dict[str, RawKeywordIdea] = {}
        # Keywords Everywhere accepts up to 100 keywords per request
        for i in range(0, len(cleaned), 100):
            batch = cleaned[i : i + 100]
            form_data: list[tuple[str, str]] = [
                ("country", country),
                ("currency", self.settings.keywords_everywhere_currency),
                ("dataSource", "gkp"),
            ]
            for kw in batch:
                form_data.append(("kw[]", kw))

            response = await self.http_client.post(
                url, content=urlencode(form_data), headers=headers
            )
            response.raise_for_status()
            payload = response.json()

            for item in payload.get("data", []):
                kw_text = (item.get("keyword") or "").strip()
                if not kw_text:
                    continue
                vol = item.get("vol")
                cpc_val = _parse_cpc(item.get("cpc"))
                comp_level, comp_idx = _competition_from_float(item.get("competition"))
                micros = int(round(cpc_val * 1_000_000)) if cpc_val is not None else None
                ideas_by_key[kw_text.lower()] = RawKeywordIdea(
                    keyword_text=kw_text,
                    avg_monthly_searches=int(vol) if vol is not None else None,
                    competition_level=comp_level,
                    competition_index=comp_idx,
                    low_top_of_page_bid_micros=micros,
                    high_top_of_page_bid_micros=micros,
                    cpc_avg=cpc_val,
                    cpc_low=cpc_val,
                    cpc_high=cpc_val,
                    monthly_searches=_parse_trend(item.get("trend")),
                    metrics_provider=self.provider_name,
                    metrics_verified=True,
                    is_ai_expanded=True,
                )

        for kw in cleaned:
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
        )
