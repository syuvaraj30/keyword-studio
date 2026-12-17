"""Relevant sample photography & theme-matched artwork resolver for Stage 2 websites."""

from __future__ import annotations

import asyncio
import html
import logging
import re
from typing import Optional
from urllib.parse import quote, urlparse

import httpx

from app.config import Settings
from app.models import DesignThemeSpec, WebsiteMediaAsset

logger = logging.getLogger(__name__)

_WATERMARKED_DOMAINS = (
    "shutterstock.com",
    "istockphoto.com",
    "gettyimages.com",
    "alamy.com",
    "123rf.com",
    "depositphotos.com",
    "dreamstime.com",
    "vecteezy.com",
    "freepik.com",
)


def _slug_slot(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return cleaned or "item"


def build_theme_svg_data_uri(
    *,
    theme: DesignThemeSpec,
    label: str,
    subtitle: str = "",
) -> str:
    """Create a crisp, zero-broken-link editorial SVG visual matched to the trade palette."""
    esc_label = html.escape(label[:42])
    esc_sub = html.escape(subtitle[:52])
    esc_trade = html.escape(theme.trade.upper())
    bg = theme.surface
    card = theme.bg
    ink = theme.ink
    muted = theme.muted
    accent = theme.accent

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 600" width="960" height="600">'
        f'<rect width="960" height="600" fill="{bg}"/>'
        f'<rect x="44" y="44" width="872" height="512" rx="18" fill="{card}" stroke="{accent}" stroke-opacity="0.22" stroke-width="2"/>'
        f'<rect x="88" y="96" width="136" height="28" rx="14" fill="{accent}" fill-opacity="0.14"/>'
        f'<text x="156" y="115" text-anchor="middle" font-family="system-ui, -apple-system, sans-serif" font-size="13" font-weight="700" fill="{accent}" letter-spacing="1.5">{esc_trade}</text>'
        f'<text x="88" y="182" font-family="Georgia, serif" font-size="38" font-weight="600" fill="{ink}">{esc_label}</text>'
        f'<text x="88" y="224" font-family="system-ui, -apple-system, sans-serif" font-size="20" fill="{muted}">{esc_sub}</text>'
        f'<rect x="88" y="276" width="460" height="216" rx="12" fill="{bg}" stroke="{ink}" stroke-opacity="0.1"/>'
        f'<rect x="116" y="308" width="220" height="16" rx="8" fill="{accent}" fill-opacity="0.85"/>'
        f'<rect x="116" y="344" width="380" height="12" rx="6" fill="{ink}" fill-opacity="0.18"/>'
        f'<rect x="116" y="370" width="330" height="12" rx="6" fill="{ink}" fill-opacity="0.14"/>'
        f'<rect x="116" y="418" width="144" height="36" rx="8" fill="{accent}"/>'
        f'<rect x="580" y="276" width="292" height="216" rx="12" fill="{accent}" fill-opacity="0.12"/>'
        f'<circle cx="726" cy="368" r="54" fill="{accent}" fill-opacity="0.22"/>'
        f'<circle cx="726" cy="368" r="24" fill="{accent}"/>'
        f'<rect x="634" y="446" width="184" height="12" rx="6" fill="{ink}" fill-opacity="0.24"/>'
        f"</svg>"
    )
    return f"data:image/svg+xml;charset=utf-8,{quote(svg)}"


def _is_clean_candidate_url(url: str) -> bool:
    if not url or not url.startswith("https://"):
        return False
    host = urlparse(url).netloc.lower()
    if any(bad in host for bad in _WATERMARKED_DOMAINS):
        return False
    return True


async def _validate_image_url(http_client: httpx.AsyncClient, url: str) -> bool:
    try:
        resp = await http_client.head(url, follow_redirects=True, timeout=2.5)
        if resp.status_code == 405:
            resp = await http_client.get(
                url,
                headers={"Range": "bytes=0-1024"},
                follow_redirects=True,
                timeout=2.5,
            )
        ctype = (resp.headers.get("content-type") or "").lower()
        return resp.status_code in (200, 206) and ctype.startswith("image/")
    except Exception:
        return False


async def _search_serper_image(
    http_client: httpx.AsyncClient,
    api_key: str,
    base_url: str,
    query: str,
) -> Optional[str]:
    try:
        resp = await http_client.post(
            f"{base_url.rstrip('/')}/images",
            json={"q": query, "num": 6},
            headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
            timeout=5.0,
        )
        resp.raise_for_status()
        images = resp.json().get("images") or []
        candidates = [
            item.get("imageUrl") or item.get("thumbnailUrl") or ""
            for item in images
            if isinstance(item, dict)
        ]
        # Prefer clean Unsplash / Pexels / Wikimedia URLs first, then any clean HTTPS URL
        prioritized = sorted(
            [c for c in candidates if _is_clean_candidate_url(c)],
            key=lambda u: (
                0
                if any(
                    d in u.lower()
                    for d in ("images.unsplash.com", "images.pexels.com", "upload.wikimedia.org")
                )
                else 1
            ),
        )
        for cand in prioritized[:4]:
            if await _validate_image_url(http_client, cand):
                return cand
    except Exception as exc:
        logger.debug("Serper image lookup failed for %r: %s", query, exc)
    return None


async def _search_wikimedia_image(
    http_client: httpx.AsyncClient,
    query: str,
) -> Optional[str]:
    try:
        resp = await http_client.get(
            "https://commons.wikimedia.org/w/api.php",
            params={
                "action": "query",
                "generator": "search",
                "gsrnamespace": "6",
                "gsrsearch": query,
                "gsrlimit": "4",
                "prop": "imageinfo",
                "iiprop": "url|mime",
                "iiurlwidth": "1200",
                "format": "json",
            },
            timeout=4.0,
        )
        resp.raise_for_status()
        pages = (resp.json().get("query") or {}).get("pages") or {}
        for page in pages.values():
            infos = page.get("imageinfo") or []
            if not infos:
                continue
            info = infos[0]
            mime = (info.get("mime") or "").lower()
            if mime in ("image/jpeg", "image/png", "image/webp"):
                thumb = info.get("thumburl") or info.get("url")
                if thumb and thumb.startswith("https://"):
                    return thumb
    except Exception as exc:
        logger.debug("Wikimedia image lookup failed for %r: %s", query, exc)
    return None


async def resolve_website_media_assets(
    *,
    business_name: str,
    business_description: str,
    services: list[str],
    location_city_region: str,
    theme: DesignThemeSpec,
    settings: Settings,
    http_client: Optional[httpx.AsyncClient] = None,
) -> list[WebsiteMediaAsset]:
    """
    Resolve relevant business & service sample images for a Stage 2 website build.
    Uses live Serper Images / Wikimedia Commons when network & HTTP client exist,
    and guarantees a theme-matched SVG visual fallback when offline or blocked.
    """
    slots: list[tuple[str, str, str]] = [
        (
            "hero",
            business_name,
            f"{services[0] if services else theme.trade} {theme.trade} showcase".strip(),
        ),
        (
            "about",
            f"About {business_name}",
            f"{theme.trade} workspace team {business_name}",
        ),
    ]
    for svc in services[:6]:
        slots.append((f"item:{_slug_slot(svc)}", svc, f"{svc} {theme.trade}"))

    async def _resolve_slot(slot: str, label: str, query: str) -> WebsiteMediaAsset:
        alt = f"{label} — {business_name} in {location_city_region}"
        if http_client is not None:
            if settings.serper_api_key:
                found = await _search_serper_image(
                    http_client=http_client,
                    api_key=settings.serper_api_key,
                    base_url=settings.serper_base_url,
                    query=f"{query} unsplash OR pexels",
                )
                if found:
                    return WebsiteMediaAsset(
                        slot=slot,
                        label=label,
                        url=found,
                        alt=alt,
                        source="serper_images",
                    )

            wiki_found = await _search_wikimedia_image(http_client, query)
            if wiki_found:
                return WebsiteMediaAsset(
                    slot=slot,
                    label=label,
                    url=wiki_found,
                    alt=alt,
                    source="wikimedia_commons",
                )

        fallback_uri = build_theme_svg_data_uri(
            theme=theme,
            label=label,
            subtitle=f"{business_name} • {location_city_region}",
        )
        return WebsiteMediaAsset(
            slot=slot,
            label=label,
            url=fallback_uri,
            alt=alt,
            source="theme_illustration",
        )

    return list(await asyncio.gather(*(_resolve_slot(s, l, q) for s, l, q in slots)))
