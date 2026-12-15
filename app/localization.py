"""Step A: Seed keyword generation, locale mapping, and optional legacy geo resolution."""

from __future__ import annotations

import logging
import re
from typing import Optional

import httpx

from app.config import Settings

logger = logging.getLogger(__name__)

# Google Ads Language Constants (BCP-47 primary subtag / full tag -> languageConstants/{id})
LANGUAGE_CONSTANT_MAP: dict[str, str] = {
    "ar": "languageConstants/1019",
    "bg": "languageConstants/1020",
    "bn": "languageConstants/1056",
    "ca": "languageConstants/1038",
    "cs": "languageConstants/1021",
    "da": "languageConstants/1009",
    "de": "languageConstants/1001",
    "el": "languageConstants/1022",
    "en": "languageConstants/1000",
    "es": "languageConstants/1003",
    "et": "languageConstants/1043",
    "fa": "languageConstants/1064",
    "fi": "languageConstants/1011",
    "fr": "languageConstants/1002",
    "gu": "languageConstants/1072",
    "he": "languageConstants/1027",
    "hi": "languageConstants/1023",
    "hr": "languageConstants/1039",
    "hu": "languageConstants/1024",
    "id": "languageConstants/1025",
    "it": "languageConstants/1004",
    "ja": "languageConstants/1005",
    "kn": "languageConstants/1086",
    "ko": "languageConstants/1012",
    "lt": "languageConstants/1029",
    "lv": "languageConstants/1028",
    "ml": "languageConstants/1098",
    "mr": "languageConstants/1101",
    "ms": "languageConstants/1102",
    "nl": "languageConstants/1010",
    "no": "languageConstants/1013",
    "pa": "languageConstants/1110",
    "pl": "languageConstants/1030",
    "pt": "languageConstants/1014",
    "ro": "languageConstants/1032",
    "ru": "languageConstants/1031",
    "sk": "languageConstants/1033",
    "sl": "languageConstants/1034",
    "sr": "languageConstants/1035",
    "sv": "languageConstants/1015",
    "ta": "languageConstants/1130",
    "te": "languageConstants/1131",
    "th": "languageConstants/1044",
    "tl": "languageConstants/1042",
    "tr": "languageConstants/1037",
    "uk": "languageConstants/1036",
    "ur": "languageConstants/1041",
    "vi": "languageConstants/1040",
    "zh-cn": "languageConstants/1017",
    "zh-hans": "languageConstants/1017",
    "zh-tw": "languageConstants/1018",
    "zh-hant": "languageConstants/1018",
    "zh": "languageConstants/1017",
}


def map_language_code(language_code: str) -> str:
    """Map a BCP-47 language tag (e.g. 'en-US') to a Google Ads languageConstants/{id}."""
    normalized = language_code.strip().lower().replace("_", "-")
    if normalized in LANGUAGE_CONSTANT_MAP:
        return LANGUAGE_CONSTANT_MAP[normalized]
    primary = normalized.split("-")[0]
    if primary in LANGUAGE_CONSTANT_MAP:
        return LANGUAGE_CONSTANT_MAP[primary]
    raise ValueError(f"Unsupported BCP-47 language_code for Google Ads: {language_code}")


def primary_language_subtag(language_code: str) -> str:
    """Extract normalized primary subtag (e.g. 'en-US' -> 'en') for provider APIs."""
    return language_code.strip().lower().replace("_", "-").split("-")[0] or "en"


def derive_seed_keywords(
    services: list[str],
    location_city_region: str,
    existing_website_url: Optional[str] = None,
    max_seeds: int = 20,
) -> list[str]:
    """
    Derive 1-20 seed keywords by combining services with location_city_region.
    If services is empty and existing_website_url is supplied, returns [] so urlSeed is used.
    """
    if not services:
        if existing_website_url:
            return []
        return []

    city_only = location_city_region.split(",")[0].strip()
    region_clean = location_city_region.strip()

    candidates: list[str] = []
    seen: set[str] = set()

    def _add(term: str) -> None:
        cleaned = " ".join(term.split())
        key = cleaned.lower()
        if cleaned and key not in seen and len(candidates) < max_seeds:
            seen.add(key)
            candidates.append(cleaned)

    # Primary: service + city (e.g., "Dental Implants Austin")
    if city_only and city_only.lower() not in {"united states", "global", "worldwide", "remote"}:
        for service in services:
            _add(f"{service} {city_only}")

    # Secondary: service + full city/region if distinct
    if (
        region_clean
        and region_clean.lower() != city_only.lower()
        and region_clean.lower() not in {"united states", "global", "worldwide", "remote"}
    ):
        for service in services:
            _add(f"{service} {region_clean}")

    # Tertiary: base service terms
    for service in services:
        _add(service)

    return candidates[:max_seeds]


def derive_fallback_seeds(
    business_name: str,
    industry: str,
    business_description: str,
    location_city_region: str,
    max_seeds: int = 10,
) -> list[str]:
    """Generate deterministic fallback seeds when a user submits only a business description."""
    city_only = location_city_region.split(",")[0].strip()
    industry_clean = re.sub(r"[/|]+", " ", industry).strip()
    seeds: list[str] = []
    seen: set[str] = set()

    def _add(term: str) -> None:
        cleaned = " ".join(term.split())
        key = cleaned.lower()
        if cleaned and key not in seen and len(seeds) < max_seeds:
            seen.add(key)
            seeds.append(cleaned)

    if industry_clean and industry_clean.lower() not in {"general business", "general", "other"}:
        if city_only and city_only.lower() not in {"united states", "global", "worldwide", "remote"}:
            _add(f"{industry_clean} {city_only}")
        _add(industry_clean)

    # Extract concise multi-word phrases or nouns from description as backup seeds
    words = [w.strip(".,;:!?()[]{}\"'") for w in business_description.split()]
    meaningful = [w for w in words if len(w) > 3 and w.isalpha()]
    if len(meaningful) >= 2:
        _add(" ".join(meaningful[:3]))

    if business_name.strip():
        _add(business_name.strip())

    return seeds


async def resolve_geo_target_constants(
    http_client: httpx.AsyncClient,
    access_token: str,
    country_code: str,
    city_region: str,
    agency_mcc_id: Optional[str] = None,
    settings: Optional[Settings] = None,
) -> tuple[list[str], list[str]]:
    """
    Legacy Google Ads GeoTargetConstantService lookup (used only if Google Ads mode is invoked).
    """
    cfg = settings or Settings()
    url = f"{cfg.google_ads_base_url}/geoTargetConstants:suggest"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }
    if agency_mcc_id:
        headers["login-customer-id"] = agency_mcc_id

    payload = {
        "locale": "en",
        "countryCode": country_code.upper(),
        "locationNames": {"names": [city_region.strip()]},
    }

    response = await http_client.post(url, json=payload, headers=headers)
    request_id = response.headers.get("request-id", "")
    request_ids = [request_id] if request_id else []
    logger.info(
        "GeoTargetConstantService suggest status=%s request-id=%s",
        response.status_code,
        request_id,
    )
    response.raise_for_status()

    data = response.json()
    suggestions = data.get("geoTargetConstantSuggestions", [])

    geo_ids: list[str] = []
    seen: set[str] = set()
    for item in suggestions:
        gtc = item.get("geoTargetConstant", {})
        resource_name = gtc.get("resourceName")
        if resource_name and resource_name not in seen:
            seen.add(resource_name)
            geo_ids.append(resource_name)
        if len(geo_ids) >= cfg.max_geo_targets:
            break

    return geo_ids, request_ids
