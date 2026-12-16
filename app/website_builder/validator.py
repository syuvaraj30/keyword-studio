"""Step B: Deterministic HTML sanitization and page metadata validation."""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from typing import Optional

from app.models import (
    GeneratedPageDraft,
    GeneratedPagesResponse,
    ValidatedWebsitePage,
    WebsitePageType,
)
from app.website_builder.taste_skill import check_copy_quality

BLOCKED_TAGS = {
    "script",
    "iframe",
    "object",
    "embed",
    "style",
    "link",
    "meta",
    "base",
    "form",
    "svg",
    "math",
}

ALLOWED_TAGS = {
    "section",
    "article",
    "header",
    "footer",
    "div",
    "h1",
    "h2",
    "h3",
    "h4",
    "p",
    "ul",
    "ol",
    "li",
    "strong",
    "b",
    "em",
    "i",
    "u",
    "br",
    "hr",
    "a",
    "blockquote",
    "span",
    "dl",
    "dt",
    "dd",
    "details",
    "summary",
    "table",
    "thead",
    "tbody",
    "tr",
    "th",
    "td",
}

VOID_TAGS = {"br", "hr"}

ALLOWED_ATTRS: dict[str, set[str]] = {
    "a": {"href", "title", "target", "rel", "class"},
    "*": {"class", "id"},
}


def slugify(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    return cleaned or "page"


def _is_safe_url(url: str) -> bool:
    stripped = url.strip()
    if not stripped:
        return False
    lower = stripped.lower()
    if lower.startswith(("javascript:", "vbscript:", "data:")):
        return False
    return (
        lower.startswith(("http://", "https://", "tel:", "mailto:", "/", "#"))
        or not ":" in lower.split("/")[0]
    )


class _SafeHTMLSanitizer(HTMLParser):
    """Allowlist HTML fragment sanitizer stripping dangerous tags and event attributes."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.chunks: list[str] = []
        self._blocked_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        tag_l = tag.lower()
        if tag_l in BLOCKED_TAGS:
            if tag_l not in VOID_TAGS:
                self._blocked_depth += 1
            return
        if self._blocked_depth > 0 or tag_l not in ALLOWED_TAGS:
            return

        allowed_for_tag = ALLOWED_ATTRS.get(tag_l, set()) | ALLOWED_ATTRS["*"]
        safe_attrs: list[str] = []
        for attr_name, attr_val in attrs:
            if not attr_name:
                continue
            attr_l = attr_name.lower()
            if attr_l.startswith("on") or attr_l not in allowed_for_tag:
                continue
            val = attr_val or ""
            if attr_l == "href" and not _is_safe_url(val):
                continue
            safe_attrs.append(f'{attr_l}="{html.escape(val, quote=True)}"')

        attr_str = (" " + " ".join(safe_attrs)) if safe_attrs else ""
        self.chunks.append(f"<{tag_l}{attr_str}>")

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if tag_l in BLOCKED_TAGS:
            if self._blocked_depth > 0:
                self._blocked_depth -= 1
            return
        if self._blocked_depth > 0 or tag_l not in ALLOWED_TAGS or tag_l in VOID_TAGS:
            return
        self.chunks.append(f"</{tag_l}>")

    def handle_data(self, data: str) -> None:
        if self._blocked_depth == 0:
            self.chunks.append(html.escape(data, quote=False))

    def handle_entityref(self, name: str) -> None:
        if self._blocked_depth == 0:
            self.chunks.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        if self._blocked_depth == 0:
            self.chunks.append(f"&#{name};")


def sanitize_html_fragment(raw_html: str) -> str:
    """Strip unsafe tags/scripts/handlers and return a clean HTML fragment."""
    parser = _SafeHTMLSanitizer()
    parser.feed(raw_html or "")
    parser.close()
    cleaned = "".join(parser.chunks).strip()
    return cleaned or "<section><p>Content unavailable.</p></section>"


def _url_path_for(page_type: WebsitePageType, slug: str, base_prefix: str) -> str:
    prefix = base_prefix.rstrip("/")
    if page_type == WebsitePageType.HOME:
        return f"{prefix}/"
    if page_type == WebsitePageType.SERVICE:
        return f"{prefix}/services/{slug}"
    return f"{prefix}/{slug}"


def _fallback_page(
    *,
    page_type: WebsitePageType,
    service_name: Optional[str],
    business_name: str,
    business_description: str,
    location_city_region: str,
    client_phone: str,
    primary_keyword: str,
) -> GeneratedPageDraft:
    esc_name = html.escape(business_name)
    esc_desc = html.escape(business_description)
    esc_loc = html.escape(location_city_region)
    esc_phone = html.escape(client_phone)
    tel_digits = re.sub(r"[^0-9+]", "", client_phone) or client_phone

    if page_type == WebsitePageType.HOME:
        return GeneratedPageDraft(
            page_type=WebsitePageType.HOME,
            service_name=None,
            title=f"{business_name} | {primary_keyword}"[:65],
            meta_description=f"{business_name} in {location_city_region}. {business_description}"[:160],
            slug="index",
            primary_keyword=primary_keyword,
            html_content=(
                f"<section><h1>{esc_name} in {esc_loc}</h1>"
                f"<p>{esc_desc}</p>"
                f'<p><a class="btn" href="tel:{html.escape(tel_digits)}">Call {esc_phone}</a></p></section>'
            ),
        )
    if page_type == WebsitePageType.SERVICE and service_name:
        esc_svc = html.escape(service_name)
        return GeneratedPageDraft(
            page_type=WebsitePageType.SERVICE,
            service_name=service_name,
            title=f"{service_name} in {location_city_region} | {business_name}"[:65],
            meta_description=f"Professional {service_name} by {business_name} serving {location_city_region}."[:160],
            slug=slugify(service_name),
            primary_keyword=primary_keyword,
            html_content=(
                f"<section><h1>{esc_svc} in {esc_loc}</h1>"
                f"<p>{esc_name} provides dedicated {esc_svc} tailored for clients in {esc_loc}.</p>"
                f"<p>{esc_desc}</p>"
                f'<p><a class="btn" href="tel:{html.escape(tel_digits)}">Call {esc_phone}</a></p></section>'
            ),
        )
    if page_type == WebsitePageType.ABOUT:
        return GeneratedPageDraft(
            page_type=WebsitePageType.ABOUT,
            service_name=None,
            title=f"About {business_name} | {location_city_region}"[:65],
            meta_description=f"Learn about {business_name} serving {location_city_region}."[:160],
            slug="about",
            primary_keyword=primary_keyword,
            html_content=(
                f"<section><h1>About {esc_name}</h1>"
                f"<p>{esc_desc}</p>"
                f"<p>Proudly serving clients across {esc_loc}.</p></section>"
            ),
        )
    if page_type == WebsitePageType.CONTACT:
        return GeneratedPageDraft(
            page_type=WebsitePageType.CONTACT,
            service_name=None,
            title=f"Contact {business_name} | {location_city_region}"[:65],
            meta_description=f"Contact {business_name} in {location_city_region} at {client_phone}."[:160],
            slug="contact",
            primary_keyword=primary_keyword,
            html_content=(
                f"<section><h1>Contact {esc_name}</h1>"
                f"<p>Service Area: <strong>{esc_loc}</strong></p>"
                f'<p>Phone: <a href="tel:{html.escape(tel_digits)}">{esc_phone}</a></p></section>'
            ),
        )
    return GeneratedPageDraft(
        page_type=WebsitePageType.PRIVACY_POLICY,
        service_name=None,
        title=f"Privacy Policy | {business_name}"[:65],
        meta_description=f"Privacy policy for {business_name} ({location_city_region})."[:160],
        slug="privacy-policy",
        primary_keyword=f"{business_name} privacy policy",
        html_content=(
            f"<section><h1>Privacy Policy</h1>"
            f"<p>{esc_name} respects your privacy. Information submitted via phone ({esc_phone}) or "
            f"inquiry channels is used solely to respond to your service request in {esc_loc}.</p></section>"
        ),
    )


def validate_and_normalize_pages(
    *,
    generated: GeneratedPagesResponse,
    services: list[str],
    business_name: str,
    business_description: str,
    location_city_region: str,
    client_phone: str,
    target_keywords_by_service: dict[str, list[dict[str, str]]],
    base_prefix: str,
) -> tuple[list[ValidatedWebsitePage], list[str]]:
    """
    Deterministically validate, sanitize, deduplicate slugs, and ensure
    HOME, SERVICE (per service), ABOUT, CONTACT, and PRIVACY_POLICY pages exist.
    """
    warnings: list[str] = []
    service_lookup = {s.strip().lower(): s.strip() for s in services if s.strip()}

    by_fixed_type: dict[WebsitePageType, GeneratedPageDraft] = {}
    by_service_name: dict[str, GeneratedPageDraft] = {}

    for draft in generated.pages:
        if draft.page_type == WebsitePageType.SERVICE:
            raw_svc = (draft.service_name or "").strip()
            canonical = service_lookup.get(raw_svc.lower())
            if canonical is None and services:
                # Try matching against title/slug if LLM omitted exact service_name
                for svc_lower, svc_exact in service_lookup.items():
                    if svc_lower in raw_svc.lower() or svc_lower in draft.title.lower():
                        canonical = svc_exact
                        break
            if canonical:
                by_service_name.setdefault(canonical, draft)
            else:
                warnings.append(
                    f"Dropped unmatched SERVICE page '{draft.service_name or draft.title}' not in Stage 0 services."
                )
        else:
            by_fixed_type.setdefault(draft.page_type, draft)

    ordered_drafts: list[GeneratedPageDraft] = []

    # 1. HOME
    if WebsitePageType.HOME in by_fixed_type:
        ordered_drafts.append(by_fixed_type[WebsitePageType.HOME])
    else:
        warnings.append("LLM omitted HOME page; generated grounded fallback HOME page.")
        first_kw = next(
            (items[0]["keyword_text"] for items in target_keywords_by_service.values() if items),
            f"{business_name} {location_city_region}",
        )
        ordered_drafts.append(
            _fallback_page(
                page_type=WebsitePageType.HOME,
                service_name=None,
                business_name=business_name,
                business_description=business_description,
                location_city_region=location_city_region,
                client_phone=client_phone,
                primary_keyword=first_kw,
            )
        )

    # 2. SERVICE pages (one per Stage 0 service)
    for svc in services:
        svc_clean = svc.strip()
        if svc_clean in by_service_name:
            draft = by_service_name[svc_clean]
            draft.service_name = svc_clean
            ordered_drafts.append(draft)
        else:
            warnings.append(f"LLM omitted SERVICE page for '{svc_clean}'; generated grounded fallback.")
            svc_kws = target_keywords_by_service.get(svc_clean, [])
            pk = svc_kws[0]["keyword_text"] if svc_kws else f"{svc_clean} {location_city_region}"
            ordered_drafts.append(
                _fallback_page(
                    page_type=WebsitePageType.SERVICE,
                    service_name=svc_clean,
                    business_name=business_name,
                    business_description=business_description,
                    location_city_region=location_city_region,
                    client_phone=client_phone,
                    primary_keyword=pk,
                )
            )

    # 3. ABOUT, CONTACT, PRIVACY_POLICY
    for req_type in (
        WebsitePageType.ABOUT,
        WebsitePageType.CONTACT,
        WebsitePageType.PRIVACY_POLICY,
    ):
        if req_type in by_fixed_type:
            ordered_drafts.append(by_fixed_type[req_type])
        else:
            warnings.append(f"LLM omitted {req_type.value} page; generated grounded fallback.")
            ordered_drafts.append(
                _fallback_page(
                    page_type=req_type,
                    service_name=None,
                    business_name=business_name,
                    business_description=business_description,
                    location_city_region=location_city_region,
                    client_phone=client_phone,
                    primary_keyword=f"{business_name} {req_type.value.lower().replace('_', ' ')}",
                )
            )

    # Sanitize HTML, normalize slugs, and ground CONTACT details
    used_slugs: set[str] = set()
    validated: list[ValidatedWebsitePage] = []
    tel_digits = re.sub(r"[^0-9+]", "", client_phone) or client_phone

    for draft in ordered_drafts:
        if draft.page_type == WebsitePageType.HOME:
            slug = "index"
        elif draft.page_type == WebsitePageType.ABOUT:
            slug = "about"
        elif draft.page_type == WebsitePageType.CONTACT:
            slug = "contact"
        elif draft.page_type == WebsitePageType.PRIVACY_POLICY:
            slug = "privacy-policy"
        else:
            base_slug = slugify(draft.service_name or draft.slug)
            slug = base_slug
            suffix = 2
            while slug in used_slugs:
                slug = f"{base_slug}-{suffix}"
                suffix += 1
        used_slugs.add(slug)

        safe_html = sanitize_html_fragment(draft.html_content)
        page_label = draft.service_name or draft.page_type.value
        warnings.extend(check_copy_quality(safe_html, page_label))

        # Ensure CONTACT page always contains exact phone & location
        if draft.page_type == WebsitePageType.CONTACT:
            additions: list[str] = []
            if client_phone not in safe_html:
                additions.append(
                    f'<p><strong>Phone:</strong> <a href="tel:{html.escape(tel_digits)}">{html.escape(client_phone)}</a></p>'
                )
            if location_city_region.lower() not in safe_html.lower():
                additions.append(
                    f"<p><strong>Location:</strong> {html.escape(location_city_region)}</p>"
                )
            if additions:
                safe_html = f'{safe_html}\n<section class="contact-details">{"".join(additions)}</section>'

        title_clean = " ".join(draft.title.split())[:120]
        meta_clean = " ".join(draft.meta_description.split())[:220]
        url_path = _url_path_for(draft.page_type, slug, base_prefix)

        validated.append(
            ValidatedWebsitePage(
                page_type=draft.page_type,
                service_name=draft.service_name if draft.page_type == WebsitePageType.SERVICE else None,
                title=title_clean,
                meta_description=meta_clean,
                slug=slug,
                url_path=url_path,
                primary_keyword=" ".join(draft.primary_keyword.split()),
                html_content=safe_html,
                full_html="",  # populated in Step C renderer
            )
        )

    return validated, warnings
