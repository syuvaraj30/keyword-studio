"""Stage 3: User-directed Off-Page SEO content generator and public backlink verifier."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import html
from html.parser import HTMLParser
import ipaddress
import logging
import re
from typing import Any, Optional, Protocol
from urllib.parse import quote, urlencode, urlparse, urlunparse, parse_qsl
from uuid import uuid4

import httpx

from app.config import Settings
from app.llm_clustering import GeminiKeywordClient
from app.models import (
    DesignThemeSpec,
    LLMSiteKitResponse,
    OutreachImagePackage,
    OutreachTextPackage,
    OutreachVideoPackage,
    OutreachVideoScene,
    SeoOutreachGenerateRequest,
    SeoSiteSubmissionItem,
    SeoSubmissionStatus,
)
from app.storage.db import DatabaseStore
from app.website_builder.media import build_theme_svg_data_uri
from app.website_builder.taste_skill import select_design_tokens

logger = logging.getLogger(__name__)

_CHALLENGE_MARKERS = (
    "g-recaptcha",
    "hcaptcha",
    "cf-turnstile",
    "challenge-platform",
    "verify you are human",
    "attention required! | cloudflare",
    "captcha",
)


class OutreachKitGenerator(Protocol):
    """Protocol for generating per-site Text, Image, and Video outreach content."""

    async def generate_site_kit(
        self,
        *,
        business_name: str,
        business_description: str,
        location_city_region: str,
        target_site_url: str,
        site_title: str,
        site_description: str,
        platform_hint: str,
        anchor_text: str,
        target_backlink_url: str,
    ) -> LLMSiteKitResponse: ...


def validate_public_http_url(raw_url: str) -> str:
    """Normalize and validate an external public HTTP/HTTPS URL, blocking local/private hosts."""
    trimmed = raw_url.strip()
    if not trimmed:
        raise ValueError("URL cannot be empty.")
    if not trimmed.startswith(("http://", "https://")):
        trimmed = f"https://{trimmed}"

    parsed = urlparse(trimmed)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"Invalid HTTP/HTTPS URL: '{raw_url}'")

    hostname = (parsed.hostname or "").strip().lower()
    if not hostname or hostname in {"localhost", "127.0.0.1", "0.0.0.0", "::1"}:
        raise ValueError(f"Local or loopback URLs are not permitted: '{raw_url}'")
    if hostname.endswith((".local", ".internal", ".localhost")):
        raise ValueError(f"Internal hostnames are not permitted: '{raw_url}'")

    try:
        ip = ipaddress.ip_address(hostname)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ValueError(f"Private network IP addresses are not permitted: '{raw_url}'")
    except ValueError as exc:
        if "Private network" in str(exc):
            raise

    return trimmed


def append_utm_params(url: str, domain_source: str, anchor_slug: str) -> str:
    """Attach clean UTM tracking query parameters for backlink attribution."""
    parsed = urlparse(url)
    query_pairs = dict(parse_qsl(parsed.query))
    query_pairs.setdefault("utm_source", re.sub(r"[^a-z0-9.-]+", "", domain_source.lower()) or "outreach")
    query_pairs.setdefault("utm_medium", "referral")
    query_pairs.setdefault("utm_campaign", re.sub(r"[^a-z0-9_-]+", "-", anchor_slug.lower()).strip("-")[:40] or "seo")
    new_query = urlencode(query_pairs)
    return urlunparse(parsed._replace(query=new_query))


class _MetaAndLinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.in_title = False
        self.title_chunks: list[str] = []
        self.description = ""
        self.links: list[tuple[str, str, str]] = []  # href, rel, text
        self._in_a = False
        self._cur_href = ""
        self._cur_rel = ""
        self._a_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if t == "title":
            self.in_title = True
        elif t == "meta":
            name = (attr_map.get("name") or attr_map.get("property") or "").lower()
            if name in ("description", "og:description") and not self.description:
                self.description = attr_map.get("content", "").strip()
        elif t == "a":
            self._in_a = True
            self._cur_href = attr_map.get("href", "").strip()
            self._cur_rel = attr_map.get("rel", "").strip().lower()
            self._a_text = []

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title_chunks.append(data)
        if self._in_a:
            self._a_text.append(data)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "title":
            self.in_title = False
        elif t == "a" and self._in_a:
            self.links.append((self._cur_href, self._cur_rel, " ".join("".join(self._a_text).split())))
            self._in_a = False


def classify_platform_hint(site_url: str, title: str = "") -> str:
    combined = f"{site_url} {title}".lower()
    if any(k in combined for k in ("medium.com", "substack", "wordpress", "blogger", "blog", "dev.to", "hashnode")):
        return "Editorial Blog / Article Platform"
    if any(k in combined for k in ("youtube", "vimeo", "instagram", "tiktok", "reels", "shorts")):
        return "Video & Social Media Channel"
    if any(k in combined for k in ("linkedin", "facebook", "x.com", "twitter", "pinterest", "reddit", "quora")):
        return "Social / Community Network"
    if any(k in combined for k in ("justdial", "sulekha", "indiamart", "houzz", "yelp", "clutch", "trustpilot", "directory", "yellowpages")):
        return "Business Directory / Listing"
    return "Web Directory / Partner Publication"


async def inspect_target_site(
    url: str,
    http_client: Optional[httpx.AsyncClient] = None,
) -> dict[str, Any]:
    """
    Read-only inspection of a user-provided site URL.
    Never solves or bypasses CAPTCHAs or login walls; flags them transparently for the user.
    """
    parsed = urlparse(url)
    domain = parsed.netloc.lower()
    platform = classify_platform_hint(url)
    result: dict[str, Any] = {
        "domain": domain,
        "site_title": domain,
        "site_description": "",
        "platform_hint": platform,
        "challenge_detected": False,
        "gate_notice": (
            f"Human-in-the-loop required: Open {domain}, sign in and complete any CAPTCHA or verification yourself before posting."
        ),
    }

    if http_client is None:
        return result

    try:
        resp = await http_client.get(
            url,
            follow_redirects=True,
            timeout=6.0,
            headers={"User-Agent": "KeywordStudio-SEOBriefAssistant/1.0"},
        )
        body_lower = resp.text[:40000].lower()
        parser = _MetaAndLinkParser()
        parser.feed(resp.text[:40000])
        parsed_title = " ".join("".join(parser.title_chunks).split())[:140]
        if parsed_title:
            result["site_title"] = parsed_title
            result["platform_hint"] = classify_platform_hint(url, parsed_title)
        if parser.description:
            result["site_description"] = parser.description[:280]

        if resp.status_code in (401, 403, 429) or any(m in body_lower for m in _CHALLENGE_MARKERS):
            result["challenge_detected"] = True
            result["gate_notice"] = (
                f"Detected verification/CAPTCHA or login wall on {domain} (HTTP {resp.status_code}). "
                "Automatic submission is intentionally disabled—open the link directly in your browser to sign in, verify, and paste the post."
            )
    except Exception as exc:
        logger.debug("Read-only site inspection skipped for %s: %s", url, exc)

    return result


class GeminiOutreachGenerator:
    """Gemini-powered multi-format (Text, Image Brief, Video Script) outreach generator."""

    def __init__(
        self,
        api_key: str,
        settings: Optional[Settings] = None,
        primary_model: str = "gemini-3.5-flash-lite",
    ) -> None:
        self.settings = settings or Settings()
        self.primary_model = primary_model
        self._client = GeminiKeywordClient(api_key=api_key, settings=self.settings)

    async def generate_site_kit(
        self,
        *,
        business_name: str,
        business_description: str,
        location_city_region: str,
        target_site_url: str,
        site_title: str,
        site_description: str,
        platform_hint: str,
        anchor_text: str,
        target_backlink_url: str,
    ) -> LLMSiteKitResponse:
        system_prompt = (
            "You are an ethical white-hat SEO editor, social copywriter, and video producer. "
            "Create publication-ready Text, Image, and Video outreach kits tailored to the target site's "
            "format—never spammy, never fabricating fake reviews, fake awards, or fake statistics. "
            "Return strictly valid JSON matching the requested schema."
        )
        user_prompt = f"""Prepare a complete multi-format Off-Page SEO content kit for the site provided by the user:

Target Posting Site URL: {target_site_url}
Site Title / Context: {site_title} ({site_description or 'External publishing platform'})
Platform Category: {platform_hint}

Client Business Name: {business_name}
Location: {location_city_region}
Business Description: {business_description}
Anchor Text Keyword: {anchor_text}
Target Backlink URL: {target_backlink_url}

Deliver ALL of the following tailored naturally to `{platform_hint}`:
1. `platform_type`: refined platform classification string.
2. Text package (`headline`, `summary_bio` ~25-40 words, `body_copy` ~140-220 words incorporating the anchor phrase naturally without keyword stuffing).
3. Image package (`image_title`, `image_alt_text`, `image_caption`, `image_design_brief` describing an authentic visual aligned with {business_name}).
4. Video package (`video_title`, `video_hook` 3-second opening line, `video_scenes` array with 3-4 short scenes covering `timecode`, `visual_direction`, `voiceover_line`, `on_screen_text` totaling ~35s, `video_description` referencing {anchor_text} and {target_backlink_url}, plus 4-6 relevant `hashtags`)."""

        interaction = await self._client._create_with_fallback(
            primary_model=self.primary_model,
            input_text=user_prompt,
            system_instruction=system_prompt,
            temperature=0.35,
            schema=LLMSiteKitResponse.model_json_schema(),
        )
        if not interaction.output_text:
            raise RuntimeError("Gemini returned empty output during SEO outreach generation.")
        return LLMSiteKitResponse.model_validate_json(interaction.output_text)


def _deterministic_fallback_kit(
    *,
    business_name: str,
    business_description: str,
    location_city_region: str,
    platform_hint: str,
    anchor_text: str,
    target_backlink_url: str,
) -> LLMSiteKitResponse:
    """Grounded deterministic fallback when offline or LLM is temporarily unavailable."""
    return LLMSiteKitResponse(
        platform_type=platform_hint,
        headline=f"{anchor_text.title()} by {business_name} in {location_city_region}",
        summary_bio=f"{business_name} serves clients in {location_city_region}, specializing in {anchor_text}. {business_description[:140]}",
        body_copy=(
            f"Looking for dependable {anchor_text} in {location_city_region}? "
            f"{business_name} helps clients plan and deliver practical results grounded in clear timelines and transparent communication.\n\n"
            f"{business_description}\n\n"
            f"Explore full details and examples at {target_backlink_url}."
        ),
        image_title=f"{business_name} — {anchor_text.title()}",
        image_alt_text=f"{anchor_text} overview by {business_name} in {location_city_region}",
        image_caption=f"Serving {location_city_region}: explore {anchor_text} with {business_name}. Details: {target_backlink_url}",
        image_design_brief=f"Clean architectural/service card showing {business_name}, {anchor_text}, and {location_city_region} contact cue.",
        video_title=f"How {business_name} Approaches {anchor_text.title()} in {location_city_region}",
        video_hook=f"Planning {anchor_text} in {location_city_region}? Here are 3 things to check first.",
        video_scenes=[
            OutreachVideoScene(
                timecode="0:00-0:05",
                visual_direction="Opening wide shot introducing workspace and project setting",
                voiceover_line=f"If you're planning {anchor_text} in {location_city_region}, start with clear scope.",
                on_screen_text=anchor_text.title(),
            ),
            OutreachVideoScene(
                timecode="0:05-0:18",
                visual_direction="Walkthrough of core steps and material/service selection",
                voiceover_line=f"At {business_name}, every project begins with practical requirements before quoting.",
                on_screen_text="Step 1: Scope & Fit",
            ),
            OutreachVideoScene(
                timecode="0:18-0:32",
                visual_direction="Completed highlight and direct contact overlay",
                voiceover_line=f"Visit our page to review options for {location_city_region}.",
                on_screen_text=business_name,
            ),
        ],
        video_description=f"{business_name} shares practical tips on {anchor_text} in {location_city_region}. Learn details at {target_backlink_url}",
        hashtags=[
            f"#{re.sub(r'[^a-zA-Z0-9]+', '', business_name)}",
            f"#{re.sub(r'[^a-zA-Z0-9]+', '', anchor_text)}",
            f"#{re.sub(r'[^a-zA-Z0-9]+', '', location_city_region.split(',')[0])}",
            "#LocalSEO",
        ],
    )


async def generate_outreach_for_sites(
    *,
    payload: SeoOutreachGenerateRequest,
    db_store: DatabaseStore,
    settings: Settings,
    generator: Optional[OutreachKitGenerator] = None,
    http_client: Optional[httpx.AsyncClient] = None,
) -> list[SeoSiteSubmissionItem]:
    """Inspect user-supplied target sites and generate Text, Image & Video kits."""
    business_name = payload.business_name
    business_description = payload.business_description
    location_city_region = payload.location_city_region
    anchor_keywords = [k.strip() for k in payload.anchor_keywords if k.strip()]

    if payload.run_id is not None:
        run = await db_store.get_run(str(payload.run_id))
        if run is None:
            raise LookupError(f"Research run {payload.run_id} not found.")
        stored_biz = await db_store.get_run_business_info(str(payload.run_id))
        business_name = business_name or run.business_name
        location_city_region = location_city_region or run.localization.city_region
        if stored_biz is not None:
            business_description = business_description or stored_biz.business_description
        if not business_description:
            business_description = run.strategy_summary.rationale or f"{business_name} serving {location_city_region}."
        if not anchor_keywords:
            anchor_keywords = [
                kw.keyword_text
                for kw in run.keywords
                if kw.is_selected
            ][:10] or [kw.keyword_text for kw in run.keywords[:10]]

    if not business_name:
        raise ValueError("business_name or run_id is required.")
    business_description = business_description or f"{business_name} services."
    location_city_region = location_city_region or "Local Area"

    promoted_url = validate_public_http_url(payload.target_backlink_url)
    validated_targets = [validate_public_http_url(u) for u in payload.target_sites if u.strip()]
    if not validated_targets:
        raise ValueError("At least one valid target site URL is required.")

    theme: DesignThemeSpec = select_design_tokens(
        business_name=business_name,
        business_description=business_description,
        services=anchor_keywords[:4] or [business_name],
    )

    if generator is None and settings.gemini_api_key:
        generator = GeminiOutreachGenerator(api_key=settings.gemini_api_key, settings=settings)

    async def _process_site(idx: int, target_url: str) -> SeoSiteSubmissionItem:
        inspected = await inspect_target_site(target_url, http_client=http_client)
        anchor = (
            anchor_keywords[idx % len(anchor_keywords)]
            if anchor_keywords
            else f"{business_name} {location_city_region}"
        )
        utm_url = append_utm_params(promoted_url, inspected["domain"], anchor)

        kit: Optional[LLMSiteKitResponse] = None
        if generator is not None:
            try:
                kit = await generator.generate_site_kit(
                    business_name=business_name,
                    business_description=business_description,
                    location_city_region=location_city_region,
                    target_site_url=target_url,
                    site_title=inspected["site_title"],
                    site_description=inspected["site_description"],
                    platform_hint=inspected["platform_hint"],
                    anchor_text=anchor,
                    target_backlink_url=utm_url,
                )
            except Exception as exc:
                logger.warning("Gemini outreach kit failed for %s (%s); using grounded fallback.", target_url, exc)

        if kit is None:
            kit = _deterministic_fallback_kit(
                business_name=business_name,
                business_description=business_description,
                location_city_region=location_city_region,
                platform_hint=inspected["platform_hint"],
                anchor_text=anchor,
                target_backlink_url=utm_url,
            )

        status = (
            SeoSubmissionStatus.MANUAL_VERIFICATION_REQUIRED
            if inspected["challenge_detected"]
            else SeoSubmissionStatus.READY_TO_POST
        )

        text_pkg = (
            OutreachTextPackage(
                headline=kit.headline,
                summary_bio=kit.summary_bio,
                body_copy=kit.body_copy,
                anchor_text=anchor,
                target_url_with_utm=utm_url,
                html_snippet=f'<a href="{html.escape(utm_url, quote=True)}" rel="noopener">{html.escape(anchor)}</a>',
            )
            if payload.include_text
            else None
        )

        svg_uri = build_theme_svg_data_uri(
            theme=theme,
            label=kit.image_title or anchor.title(),
            subtitle=f"{business_name} • {location_city_region}",
        )
        img_pkg = (
            OutreachImagePackage(
                image_title=kit.image_title,
                alt_text=kit.image_alt_text,
                caption=kit.image_caption,
                design_brief=kit.image_design_brief,
                svg_data_uri=svg_uri,
            )
            if payload.include_image
            else None
        )

        vid_pkg = (
            OutreachVideoPackage(
                video_title=kit.video_title,
                duration_seconds=35,
                hook_line=kit.video_hook,
                scenes=kit.video_scenes,
                description_with_link=kit.video_description,
                hashtags=kit.hashtags,
            )
            if payload.include_video
            else None
        )

        return SeoSiteSubmissionItem(
            submission_id=uuid4(),
            run_id=payload.run_id,
            website_id=payload.website_id,
            business_name=business_name,
            target_site_url=target_url,
            target_site_domain=inspected["domain"],
            site_title=inspected["site_title"],
            platform_type=kit.platform_type or inspected["platform_hint"],
            requires_manual_signin=True,
            gate_notice=inspected["gate_notice"],
            target_backlink_url=utm_url,
            anchor_text=anchor,
            status=status,
            text_package=text_pkg,
            image_package=img_pkg,
            video_package=vid_pkg,
        )

    items = list(await asyncio.gather(*(_process_site(i, u) for i, u in enumerate(validated_targets))))
    await db_store.save_seo_submissions(items)
    return items


async def verify_published_backlink(
    *,
    submission: SeoSiteSubmissionItem,
    published_url: Optional[str],
    http_client: httpx.AsyncClient,
    db_store: DatabaseStore,
) -> SeoSiteSubmissionItem:
    """Safely check a user-submitted live URL to verify if the target domain link exists."""
    target_live = validate_public_http_url(published_url or submission.published_url or "")
    target_host = (urlparse(submission.target_backlink_url).hostname or "").lower().lstrip("www.")

    resp = await http_client.get(
        target_live,
        follow_redirects=True,
        timeout=8.0,
        headers={"User-Agent": "KeywordStudio-BacklinkVerifier/1.0"},
    )
    parser = _MetaAndLinkParser()
    parser.feed(resp.text)

    matched_rel: Optional[str] = None
    link_found = False
    for href, rel, _text in parser.links:
        href_l = href.lower()
        if target_host and target_host in href_l:
            link_found = True
            matched_rel = rel or "dofollow"
            break

    submission.published_url = target_live
    submission.verified_http_status = resp.status_code
    submission.backlink_found = link_found
    submission.rel_attribute = matched_rel
    submission.status = (
        SeoSubmissionStatus.BACKLINK_VERIFIED
        if (resp.status_code < 400 and link_found)
        else SeoSubmissionStatus.LINK_NOT_FOUND
    )
    submission.updated_at = datetime.now(timezone.utc)
    if resp.status_code in (403, 429) or any(m in resp.text[:30000].lower() for m in _CHALLENGE_MARKERS):
        submission.gate_notice = (
            f"Verification hit an anti-bot or login gate on {urlparse(target_live).netloc} (HTTP {resp.status_code}). Confirm visibility manually."
        )

    await db_store.save_seo_submissions([submission])
    return submission
