"""Step B: Google Ads API v26 KeywordPlanIdeaService client with pagination and error handling."""

from __future__ import annotations

import asyncio
import logging
import random
from typing import Any, Optional

import httpx

from app.config import Settings
from app.models import CompetitionLevel, RawKeywordIdea

logger = logging.getLogger(__name__)


class GoogleAdsAPIError(Exception):
    """Base exception for Google Ads API errors."""

    def __init__(
        self,
        message: str,
        status_code: Optional[int] = None,
        request_id: Optional[str] = None,
        error_code: Optional[str] = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.request_id = request_id
        self.error_code = error_code


class CloudProjectNotApprovedError(GoogleAdsAPIError):
    """Raised on AuthorizationError.CLOUD_PROJECT_NOT_APPROVED_FOR_PRODUCTION."""


class UnsupportedVersionError(GoogleAdsAPIError):
    """Raised on UNSUPPORTED_VERSION."""


class RateLimitExceededError(GoogleAdsAPIError):
    """Raised when HTTP 429 persists after exponential backoff retries."""


def _parse_google_ads_error_codes(body: Any) -> list[str]:
    """Extract error code strings from Google Ads REST error JSON payload."""
    codes: list[str] = []
    if not isinstance(body, dict):
        return codes
    error_obj = body.get("error", {})
    for detail in error_obj.get("details", []):
        for err in detail.get("errors", []):
            err_code = err.get("errorCode", {})
            if isinstance(err_code, dict):
                for key, val in err_code.items():
                    codes.append(f"{key}.{val}")
                    codes.append(str(val))
    status = error_obj.get("status")
    if status:
        codes.append(str(status))
    return codes


def _build_seed_field(
    seed_keywords: list[str], existing_website_url: Optional[str]
) -> dict[str, Any]:
    """Set exactly one seed union field per Google Ads API v26 spec."""
    if seed_keywords and existing_website_url:
        return {
            "keywordAndUrlSeed": {
                "keywords": seed_keywords,
                "url": existing_website_url,
            }
        }
    if seed_keywords:
        return {"keywordSeed": {"keywords": seed_keywords}}
    if existing_website_url:
        return {"urlSeed": {"url": existing_website_url}}
    raise ValueError(
        "At least one of seed_keywords or existing_website_url must be provided."
    )


def _extract_raw_idea(item: dict[str, Any]) -> Optional[RawKeywordIdea]:
    text = (item.get("text") or "").strip()
    if not text:
        return None
    metrics = item.get("keywordIdeaMetrics") or {}
    comp_raw = metrics.get("competition", "UNSPECIFIED")
    try:
        competition = CompetitionLevel(comp_raw)
    except ValueError:
        competition = CompetitionLevel.UNSPECIFIED

    avg_searches = metrics.get("avgMonthlySearches")
    comp_index = metrics.get("competitionIndex")
    low_bid = metrics.get("lowTopOfPageBidMicros")
    high_bid = metrics.get("highTopOfPageBidMicros")

    return RawKeywordIdea(
        keyword_text=text,
        close_variants=[v for v in item.get("closeVariants", []) if isinstance(v, str)],
        avg_monthly_searches=int(avg_searches) if avg_searches is not None else None,
        competition_level=competition,
        competition_index=int(comp_index) if comp_index is not None else None,
        low_top_of_page_bid_micros=int(low_bid) if low_bid is not None else None,
        high_top_of_page_bid_micros=int(high_bid) if high_bid is not None else None,
    )


def deduplicate_and_select_top(
    ideas: list[RawKeywordIdea], top_n: int = 200
) -> list[RawKeywordIdea]:
    """
    Deduplicate keyword ideas (case-insensitive, normalized whitespace) and
    select the top 100-300 keywords ranked by avg_monthly_searches descending.
    """
    deduped: dict[str, RawKeywordIdea] = {}
    for idea in ideas:
        norm_key = " ".join(idea.keyword_text.lower().split())
        existing = deduped.get(norm_key)
        if existing is None:
            deduped[norm_key] = idea
        else:
            existing_vol = existing.avg_monthly_searches or -1
            new_vol = idea.avg_monthly_searches or -1
            if new_vol > existing_vol:
                deduped[norm_key] = idea

    sorted_ideas = sorted(
        deduped.values(),
        key=lambda x: (
            x.avg_monthly_searches if x.avg_monthly_searches is not None else -1,
            x.competition_index if x.competition_index is not None else -1,
        ),
        reverse=True,
    )
    return sorted_ideas[:top_n]


async def generate_keyword_ideas(
    http_client: httpx.AsyncClient,
    access_token: str,
    customer_id: str,
    seed_keywords: list[str],
    geo_target_constant_ids: list[str],
    language_constant_id: str,
    existing_website_url: Optional[str] = None,
    agency_mcc_id: Optional[str] = None,
    settings: Optional[Settings] = None,
) -> tuple[list[RawKeywordIdea], list[str]]:
    """
    Call Google Ads API v26 KeywordPlanIdeaService:generateKeywordIdeas,
    paginating with nextPageToken using identical request fields.

    Note: Does NOT send developer-token header (sunset Sept 9, 2026).
    Returns (raw_ideas, request_ids).
    """
    cfg = settings or Settings()
    url = (
        f"{cfg.google_ads_base_url}/customers/{customer_id}:generateKeywordIdeas"
    )

    headers: dict[str, str] = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }
    if agency_mcc_id:
        headers["login-customer-id"] = agency_mcc_id

    base_body: dict[str, Any] = {
        **_build_seed_field(seed_keywords, existing_website_url),
        "geoTargetConstants": geo_target_constant_ids,
        "language": language_constant_id,
        "keywordPlanNetwork": "GOOGLE_SEARCH",
        "includeAdultKeywords": False,
        "keywordAnnotation": ["KEYWORD_CONCEPT"],
        "historicalMetricsOptions": {"includeAverageCpc": True},
        "pageSize": cfg.default_page_size,
    }

    all_ideas: list[RawKeywordIdea] = []
    request_ids: list[str] = []
    page_token: Optional[str] = None

    while True:
        payload = dict(base_body)
        if page_token:
            payload["pageToken"] = page_token

        response = await _post_with_429_backoff(
            http_client=http_client,
            url=url,
            payload=payload,
            headers=headers,
            max_retries=cfg.max_retries_429,
            base_backoff=cfg.base_backoff_seconds,
        )

        request_id = response.headers.get("request-id", "")
        if request_id:
            request_ids.append(request_id)
        logger.info(
            "generateKeywordIdeas status=%s request-id=%s",
            response.status_code,
            request_id,
        )

        if response.status_code >= 400:
            _raise_for_google_ads_error(response, request_id)

        data = response.json()
        for item in data.get("results", []):
            idea = _extract_raw_idea(item)
            if idea is not None:
                all_ideas.append(idea)

        page_token = data.get("nextPageToken")
        if not page_token:
            break

    return all_ideas, request_ids


async def _post_with_429_backoff(
    http_client: httpx.AsyncClient,
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str],
    max_retries: int,
    base_backoff: float,
) -> httpx.Response:
    """Execute POST with exponential backoff + jitter on HTTP 429."""
    for attempt in range(max_retries + 1):
        response = await http_client.post(url, json=payload, headers=headers)
        request_id = response.headers.get("request-id", "")
        if response.status_code != 429:
            return response

        logger.warning(
            "HTTP 429 rate limited (attempt %s/%s) request-id=%s",
            attempt + 1,
            max_retries + 1,
            request_id,
        )
        if attempt >= max_retries:
            raise RateLimitExceededError(
                "Google Ads API rate limit (HTTP 429) exceeded after retries.",
                status_code=429,
                request_id=request_id,
                error_code="RESOURCE_EXHAUSTED",
            )
        retry_after = response.headers.get("Retry-After")
        if retry_after and retry_after.isdigit():
            delay = float(retry_after)
        else:
            delay = base_backoff * (2**attempt) + random.uniform(0.0, 0.25)
        await asyncio.sleep(delay)

    raise RateLimitExceededError("Exhausted retries on HTTP 429.", status_code=429)


def _raise_for_google_ads_error(response: httpx.Response, request_id: str) -> None:
    try:
        body = response.json()
    except Exception:
        body = {"raw_text": response.text}

    codes = _parse_google_ads_error_codes(body)
    joined_codes = ", ".join(codes)

    if any("CLOUD_PROJECT_NOT_APPROVED_FOR_PRODUCTION" in c for c in codes):
        raise CloudProjectNotApprovedError(
            "Google Cloud project is not approved for production Google Ads API access.",
            status_code=response.status_code,
            request_id=request_id,
            error_code="AuthorizationError.CLOUD_PROJECT_NOT_APPROVED_FOR_PRODUCTION",
        )

    if any("UNSUPPORTED_VERSION" in c for c in codes):
        raise UnsupportedVersionError(
            "Requested Google Ads API version is unsupported or sunset.",
            status_code=response.status_code,
            request_id=request_id,
            error_code="UNSUPPORTED_VERSION",
        )

    raise GoogleAdsAPIError(
        f"Google Ads API error ({response.status_code}): {joined_codes or response.text}",
        status_code=response.status_code,
        request_id=request_id,
        error_code=joined_codes or None,
    )
