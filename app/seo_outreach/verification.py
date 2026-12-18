"""Real backend Backlink Verification Engine & Longitudinal Monitoring service."""

from __future__ import annotations

from datetime import datetime, timezone
from html.parser import HTMLParser
import ipaddress
import logging
from typing import Optional
from urllib.parse import urljoin, urlparse

import httpx

from app.seo_outreach.models import (
    BacklinkRecord,
    DataProvenanceTag,
    MonitoringHistoryEntry,
    OutreachLifecycleStatus,
    VerificationCheckLog,
    VerificationResultStatus,
)
from app.seo_outreach.service import validate_public_http_url
from app.seo_outreach.store import Stage3Store

logger = logging.getLogger(__name__)

_CHALLENGE_MARKERS = (
    "g-recaptcha",
    "hcaptcha",
    "cf-turnstile",
    "challenge-platform",
    "verify you are human",
    "attention required! | cloudflare",
)


class _BacklinkHTMLParser(HTMLParser):
    """Parses <a> links, rel attributes, anchor text, canonical URL, and robots meta."""

    def __init__(self, base_url: str) -> None:
        super().__init__()
        self.base_url = base_url
        self.canonical_url: Optional[str] = None
        self.meta_robots: Optional[str] = None
        self.anchors: list[tuple[str, list[str], str]] = []  # abs_href, rel_tokens, text
        self._in_a = False
        self._cur_href = ""
        self._cur_rel: list[str] = []
        self._text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        amap = {k.lower(): (v or "").strip() for k, v in attrs}
        if t == "link" and "canonical" in amap.get("rel", "").lower().split():
            href = amap.get("href", "")
            if href and not self.canonical_url:
                self.canonical_url = urljoin(self.base_url, href)
        elif t == "meta" and amap.get("name", "").lower() == "robots":
            content = amap.get("content", "")
            if content:
                self.meta_robots = content.lower()
        elif t == "a":
            href = amap.get("href", "")
            if href:
                self._in_a = True
                self._cur_href = urljoin(self.base_url, href)
                self._cur_rel = [tok.lower() for tok in amap.get("rel", "").split() if tok.strip()]
                self._text_parts = []

    def handle_data(self, data: str) -> None:
        if self._in_a:
            self._text_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._in_a:
            anchor_text = " ".join("".join(self._text_parts).split())
            self.anchors.append((self._cur_href, self._cur_rel, anchor_text))
            self._in_a = False


def _validate_redirect_chain(resp: httpx.Response) -> None:
    """Validate every redirect hop and final URL against SSRF rules."""
    urls_to_check = [str(r.url) for r in resp.history] + [str(resp.url)]
    for u in urls_to_check:
        validate_public_http_url(u)
        host = (urlparse(u).hostname or "").strip().lower()
        try:
            ip = ipaddress.ip_address(host)
            if ip.is_private or ip.is_loopback or ip.is_link_local:
                raise ValueError(f"Blocked unsafe redirect destination IP: {host}")
        except ValueError as exc:
            if "Blocked unsafe redirect" in str(exc):
                raise


def _norm_url_for_compare(url: str) -> tuple[str, str]:
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower().removeprefix("www.")
    path = (parsed.path or "/").rstrip("/") or "/"
    return host, path


def _classify_link_type(rel_tokens: list[str]) -> tuple[str, bool, bool, bool]:
    rels = {r.lower() for r in rel_tokens}
    is_sponsored = "sponsored" in rels
    is_ugc = "ugc" in rels
    is_nofollow = "nofollow" in rels
    if is_sponsored:
        return "Sponsored", is_nofollow, is_sponsored, is_ugc
    if is_ugc:
        return "UGC", is_nofollow, is_sponsored, is_ugc
    if is_nofollow:
        return "Nofollow", is_nofollow, is_sponsored, is_ugc
    return "Dofollow", False, False, False


async def run_backlink_verification(
    *,
    store: Stage3Store,
    campaign_id: str,
    agency_id: str,
    client_id: str,
    published_url: str,
    target_url: str,
    http_client: httpx.AsyncClient,
    existing_record: Optional[BacklinkRecord] = None,
    prospect_id: Optional[str] = None,
    outreach_id: Optional[str] = None,
    website_name: str = "",
) -> tuple[BacklinkRecord, VerificationCheckLog, MonitoringHistoryEntry]:
    """
    Fetch published_url safely, inspect HTTP status, redirects, HTML anchors, rel attributes,
    canonical URL, and indexability headers, then persist immutable verification & monitoring logs.
    Never simulates verification success.
    """
    safe_published_url = validate_public_http_url(published_url)
    expected_host, expected_path = _norm_url_for_compare(validate_public_http_url(target_url))

    previously_verified = bool(
        existing_record and existing_record.verification_status == VerificationResultStatus.VERIFIED_LIVE
    )

    http_status: Optional[int] = None
    verification_status = VerificationResultStatus.VERIFICATION_FAILED
    observed_dest: Optional[str] = None
    extracted_anchor: Optional[str] = None
    rel_attrs: list[str] = []
    link_type = "Unknown"
    is_nf = is_sp = is_ugc = False
    canonical_url: Optional[str] = None
    meta_robots: Optional[str] = None
    x_robots: Optional[str] = None
    indexable = "Unknown"
    error_detail: Optional[str] = None

    try:
        resp = await http_client.get(
            safe_published_url,
            follow_redirects=True,
            timeout=10.0,
            headers={"User-Agent": "KeywordStudio-BacklinkVerifier/2.0"},
        )
        _validate_redirect_chain(resp)
        http_status = resp.status_code
        x_robots = resp.headers.get("x-robots-tag")

        body_lower = resp.text[:40000].lower()
        if http_status in (401, 403, 429) or any(m in body_lower for m in _CHALLENGE_MARKERS):
            verification_status = VerificationResultStatus.BLOCKED
            error_detail = f"HTTP {http_status} / anti-bot or crawl block detected."
        elif http_status >= 400:
            verification_status = (
                VerificationResultStatus.LOST
                if previously_verified
                else VerificationResultStatus.PAGE_UNAVAILABLE
            )
            error_detail = f"Page returned HTTP {http_status}."
        else:
            parser = _BacklinkHTMLParser(str(resp.url))
            parser.feed(resp.text)
            canonical_url = parser.canonical_url
            meta_robots = parser.meta_robots

            robots_combined = f"{meta_robots or ''} {x_robots or ''}".lower()
            indexable = "Noindex detected" if "noindex" in robots_combined else "Indexable"

            host_matches: list[tuple[str, list[str], str]] = []
            exact_matches: list[tuple[str, list[str], str]] = []
            for href, rels, anchor in parser.anchors:
                ahost, apath = _norm_url_for_compare(href)
                if ahost == expected_host:
                    host_matches.append((href, rels, anchor))
                    if expected_path == "/" or apath == expected_path or apath.startswith(expected_path):
                        exact_matches.append((href, rels, anchor))

            if exact_matches:
                href, rel_attrs, extracted_anchor = exact_matches[0]
                observed_dest = href
                link_type, is_nf, is_sp, is_ugc = _classify_link_type(rel_attrs)
                verification_status = VerificationResultStatus.VERIFIED_LIVE
            elif host_matches:
                href, rel_attrs, extracted_anchor = host_matches[0]
                observed_dest = href
                link_type, is_nf, is_sp, is_ugc = _classify_link_type(rel_attrs)
                verification_status = VerificationResultStatus.INCORRECT_DESTINATION
                error_detail = f"Domain linked to '{href}' instead of expected '{target_url}'."
            else:
                verification_status = (
                    VerificationResultStatus.LOST
                    if previously_verified
                    else VerificationResultStatus.LINK_NOT_FOUND
                )
                error_detail = f"No link pointing to {expected_host} found in HTML."
    except httpx.TimeoutException:
        verification_status = VerificationResultStatus.PAGE_UNAVAILABLE
        error_detail = "Request timed out after 10s."
    except ValueError as exc:
        verification_status = VerificationResultStatus.VERIFICATION_FAILED
        error_detail = str(exc)
    except httpx.HTTPError as exc:
        verification_status = (
            VerificationResultStatus.LOST
            if previously_verified
            else VerificationResultStatus.PAGE_UNAVAILABLE
        )
        error_detail = str(exc)

    now = datetime.now(timezone.utc)
    changes: list[str] = []
    prev_status: Optional[VerificationResultStatus] = None
    if existing_record is not None:
        prev_status = existing_record.verification_status
        if existing_record.verification_status != verification_status:
            changes.append(f"Status: {existing_record.verification_status.value} -> {verification_status.value}")
        if (existing_record.extracted_anchor_text or "") != (extracted_anchor or "") and verification_status == VerificationResultStatus.VERIFIED_LIVE:
            changes.append(f"Anchor changed: '{existing_record.extracted_anchor_text}' -> '{extracted_anchor}'")
        if (existing_record.link_type or "") != link_type and verification_status == VerificationResultStatus.VERIFIED_LIVE:
            changes.append(f"Rel/Type changed: {existing_record.link_type} -> {link_type}")
        if (existing_record.observed_destination_url or "") != (observed_dest or "") and observed_dest:
            changes.append(f"Destination changed: {existing_record.observed_destination_url} -> {observed_dest}")
        if existing_record.http_status != http_status and http_status is not None:
            changes.append(f"HTTP status: {existing_record.http_status} -> {http_status}")
        if (existing_record.canonical_url or "") != (canonical_url or "") and canonical_url:
            changes.append(f"Canonical changed: {existing_record.canonical_url} -> {canonical_url}")

    record = BacklinkRecord(
        backlink_id=existing_record.backlink_id if existing_record else BacklinkRecord(
            campaign_id=campaign_id, published_url=safe_published_url, target_url=target_url  # type: ignore[arg-type]
        ).backlink_id,
        campaign_id=existing_record.campaign_id if existing_record else campaign_id,  # type: ignore[arg-type]
        prospect_id=existing_record.prospect_id if existing_record else (prospect_id or None),  # type: ignore[arg-type]
        outreach_id=existing_record.outreach_id if existing_record else (outreach_id or None),  # type: ignore[arg-type]
        agency_id=agency_id,
        client_id=client_id,
        website_name=website_name or (existing_record.website_name if existing_record else urlparse(safe_published_url).netloc),
        published_url=safe_published_url,
        target_url=target_url,
        observed_destination_url=observed_dest,
        extracted_anchor_text=extracted_anchor,
        http_status=http_status,
        rel_attributes=rel_attrs,
        link_type=link_type,
        is_nofollow=is_nf,
        is_sponsored=is_sp,
        is_ugc=is_ugc,
        canonical_url=canonical_url,
        meta_robots=meta_robots,
        x_robots_tag=x_robots,
        indexable_indicator=indexable,
        verification_status=verification_status,
        is_active=(verification_status == VerificationResultStatus.VERIFIED_LIVE),
        has_changed=bool(changes),
        change_summary="; ".join(changes),
        data_origin=DataProvenanceTag.BACKEND_VERIFIED,
        last_checked_at=now,
        created_at=existing_record.created_at if existing_record else now,
    )

    log = VerificationCheckLog(
        backlink_id=record.backlink_id,
        campaign_id=record.campaign_id,
        published_url=safe_published_url,
        target_url=target_url,
        http_status=http_status,
        verification_status=verification_status,
        extracted_anchor_text=extracted_anchor,
        observed_destination_url=observed_dest,
        rel_attributes=rel_attrs,
        canonical_url=canonical_url,
        indexable_indicator=indexable,
        error_detail=error_detail,
        checked_at=now,
    )

    history = MonitoringHistoryEntry(
        backlink_id=record.backlink_id,
        campaign_id=record.campaign_id,
        published_url=safe_published_url,
        previous_status=prev_status,
        current_status=verification_status,
        change_detected=bool(changes),
        change_details=changes,
        http_status=http_status,
        extracted_anchor_text=extracted_anchor,
        link_type=link_type,
        canonical_url=canonical_url,
        checked_at=now,
    )

    await store.save_backlink_record(record)
    await store.append_verification_log(log)
    await store.append_monitoring_history(history)

    # Sync outreach status cleanly if linked
    if record.outreach_id:
        outreach = await store.get_outreach_record(str(record.outreach_id))
        if outreach is not None:
            outreach.published_url = safe_published_url
            outreach.status = (
                OutreachLifecycleStatus.VERIFIED
                if verification_status == VerificationResultStatus.VERIFIED_LIVE
                else OutreachLifecycleStatus.PUBLISHED
            )
            outreach.updated_at = now
            await store.save_outreach_records([outreach])

    return record, log, history
