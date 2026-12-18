"""Step B: Deterministic HTML sanitization and page metadata validation."""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from typing import Optional

from app.models import (
    EcommerceConfig,
    GeneratedPageDraft,
    GeneratedPagesResponse,
    ValidatedWebsitePage,
    WebsiteBusinessModel,
    WebsitePageType,
)
from app.website_builder.marketing_pagewell_skill import audit_page_seo_cro_claims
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
    if page_type == WebsitePageType.SERVICES_HUB:
        return f"{prefix}/services"
    if page_type == WebsitePageType.PRODUCT_CATEGORY:
        return f"{prefix}/shop/{slug}"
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
    ecommerce_config: Optional[EcommerceConfig] = None,
    services: Optional[list[str]] = None,
    blog_topics: Optional[list[str]] = None,
) -> GeneratedPageDraft:
    esc_name = html.escape(business_name)
    esc_desc = html.escape(business_description)
    esc_loc = html.escape(location_city_region)
    esc_phone = html.escape(client_phone)
    tel_digits = re.sub(r"[^0-9+]", "", client_phone) or client_phone
    ecom = ecommerce_config or EcommerceConfig()

    if page_type == WebsitePageType.HOME:
        return GeneratedPageDraft(
            page_type=WebsitePageType.HOME,
            service_name=None,
            title=f"{business_name} | {primary_keyword}"[:65],
            meta_description=f"{business_name} in {location_city_region}. {business_description}"[:160],
            slug="index",
            primary_keyword=primary_keyword,
            html_content=(
                f'<section class="hero-intro"><h2>{esc_name} in {esc_loc}</h2>'
                f"<p>{esc_desc}</p>"
                f'<p><a class="btn" href="tel:{html.escape(tel_digits)}">Call {esc_phone}</a></p></section>'
            ),
        )
    if page_type == WebsitePageType.SERVICES_HUB:
        svc_items = "".join(
            f'<article class="card"><h3>{html.escape(s)}</h3>'
            f"<p>Dedicated {html.escape(s)} by {esc_name} in {esc_loc}.</p></article>"
            for s in (services or [])
        )
        return GeneratedPageDraft(
            page_type=WebsitePageType.SERVICES_HUB,
            service_name=None,
            title=f"Services | {business_name} in {location_city_region}"[:65],
            meta_description=f"Explore core services offered by {business_name} in {location_city_region}."[:160],
            slug="services",
            primary_keyword=primary_keyword,
            html_content=(
                f"<section><h2>Services in {esc_loc}</h2><p>{esc_desc}</p>"
                f'<div class="grid">{svc_items}</div></section>'
            ),
        )
    if page_type == WebsitePageType.SERVICE and service_name:
        esc_svc = html.escape(service_name)
        return GeneratedPageDraft(
            page_type=WebsitePageType.SERVICE,
            service_name=service_name,
            title=f"{service_name} in {location_city_region} | {business_name}"[:65],
            meta_description=f"Focused {service_name} by {business_name} serving {location_city_region}."[:160],
            slug=slugify(service_name),
            primary_keyword=primary_keyword,
            html_content=(
                f"<section><h2>{esc_svc} in {esc_loc}</h2>"
                f"<p>{esc_name} provides {esc_svc} for clients in {esc_loc}.</p>"
                f"<p>{esc_desc}</p>"
                f'<p><a class="btn" href="tel:{html.escape(tel_digits)}">Call {esc_phone}</a></p></section>'
            ),
        )
    if page_type == WebsitePageType.BLOG:
        topics = (blog_topics or [])[:3] or [
            f"Choosing {services[0] if services else business_name} in {location_city_region}",
            f"Planning timeline and scope in {location_city_region}",
            f"Questions to ask before booking {business_name}",
        ]
        articles_html = "".join(
            f'<article class="card"><h3>{html.escape(t)}</h3>'
            f"<p>Practical notes from {esc_name} for clients evaluating {html.escape(t.lower())} in {esc_loc}.</p>"
            f"</article>"
            for t in topics
        )
        return GeneratedPageDraft(
            page_type=WebsitePageType.BLOG,
            service_name=None,
            title=f"Blog & Guides | {business_name}"[:65],
            meta_description=f"Buyer guides and project articles from {business_name} in {location_city_region}."[:160],
            slug="blog",
            primary_keyword=primary_keyword,
            html_content=f'<section><h2>Guides & Articles</h2><div class="grid">{articles_html}</div></section>',
        )
    if page_type == WebsitePageType.SHOP:
        gateways_text = ", ".join(ecom.payment_gateways) or "Online Payments"
        return GeneratedPageDraft(
            page_type=WebsitePageType.SHOP,
            service_name=None,
            title=f"Shop Online | {business_name}"[:65],
            meta_description=f"Browse and order {business_name} catalog items in {ecom.currency_code} across {location_city_region}."[:160],
            slug="shop",
            primary_keyword=primary_keyword,
            html_content=(
                f"<section><h2>Catalog & Online Ordering</h2>"
                f"<p>{esc_desc}</p>"
                f"<p><strong>Accepted Payment Gateways:</strong> {html.escape(gateways_text)} ({html.escape(ecom.currency_code)}).</p>"
                f"<p><strong>Shipping:</strong> {html.escape(ecom.shipping_summary)}</p></section>"
            ),
        )
    if page_type == WebsitePageType.PRODUCT_CATEGORY and service_name:
        esc_cat = html.escape(service_name)
        return GeneratedPageDraft(
            page_type=WebsitePageType.PRODUCT_CATEGORY,
            service_name=service_name,
            title=f"Buy {service_name} | {business_name}"[:65],
            meta_description=f"Shop {service_name} from {business_name} in {location_city_region}."[:160],
            slug=slugify(service_name),
            primary_keyword=primary_keyword,
            html_content=(
                f"<section><h2>{esc_cat}</h2>"
                f"<p>Explore {esc_cat} from {esc_name}. {html.escape(ecom.shipping_summary)}</p>"
                f'<p><a class="btn" href="tel:{html.escape(tel_digits)}">Order Support: {esc_phone}</a></p></section>'
            ),
        )
    if page_type == WebsitePageType.ABOUT:
        return GeneratedPageDraft(
            page_type=WebsitePageType.ABOUT,
            service_name=None,
            title=f"About {business_name} | {location_city_region}"[:65],
            meta_description=f"Background and service standards for {business_name} in {location_city_region}."[:160],
            slug="about",
            primary_keyword=primary_keyword,
            html_content=(
                f"<section><h2>About {esc_name}</h2>"
                f"<p>{esc_desc}</p>"
                f"<p>Serving clients across {esc_loc}.</p></section>"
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
                f"<section><h2>Contact {esc_name}</h2>"
                f"<p>Service Area: <strong>{esc_loc}</strong></p>"
                f'<p>Phone: <a href="tel:{html.escape(tel_digits)}">{esc_phone}</a></p></section>'
            ),
        )
    if page_type == WebsitePageType.SHIPPING_POLICY:
        return GeneratedPageDraft(
            page_type=WebsitePageType.SHIPPING_POLICY,
            service_name=None,
            title=f"Shipping Policy | {business_name}"[:65],
            meta_description=f"Shipping & dispatch policy for {business_name} orders."[:160],
            slug="shipping-policy",
            primary_keyword=f"{business_name} shipping policy",
            html_content=(
                f"<section><h2>Shipping Policy</h2>"
                f"<p>{html.escape(ecom.shipping_summary)}</p>"
                f"<p>Delivery support: <a href=\"tel:{html.escape(tel_digits)}\">{esc_phone}</a> ({esc_loc}).</p></section>"
            ),
        )
    if page_type == WebsitePageType.RETURN_POLICY:
        return GeneratedPageDraft(
            page_type=WebsitePageType.RETURN_POLICY,
            service_name=None,
            title=f"Return & Refund Policy | {business_name}"[:65],
            meta_description=f"{ecom.return_window_days}-day return & refund terms for {business_name}."[:160],
            slug="return-policy",
            primary_keyword=f"{business_name} return policy",
            html_content=(
                f"<section><h2>Return & Refund Policy</h2>"
                f"<p>Eligible returns are accepted within {ecom.return_window_days} days of delivery in original condition.</p>"
                f"<p>Refunds are processed back to the original payment gateway ({html.escape(', '.join(ecom.payment_gateways))}). Contact {esc_phone} to initiate a return.</p></section>"
            ),
        )
    if page_type == WebsitePageType.TERMS_CONDITIONS:
        return GeneratedPageDraft(
            page_type=WebsitePageType.TERMS_CONDITIONS,
            service_name=None,
            title=f"Terms & Conditions | {business_name}"[:65],
            meta_description=f"Terms and conditions for shopping with {business_name}."[:160],
            slug="terms-conditions",
            primary_keyword=f"{business_name} terms and conditions",
            html_content=(
                f"<section><h2>Terms & Conditions</h2>"
                f"<p>All orders placed with {esc_name} ({esc_loc}) are processed in {html.escape(ecom.currency_code)} via verified payment gateways ({html.escape(', '.join(ecom.payment_gateways))}).</p>"
                f"<p>For order inquiries call {esc_phone}.</p></section>"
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
            f"<section><h2>Privacy Policy</h2>"
            f"<p>{esc_name} respects your privacy. Information submitted via phone ({esc_phone}) or "
            f"inquiry/checkout channels is used solely to fulfill your request in {esc_loc}.</p></section>"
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
    business_model: WebsiteBusinessModel = WebsiteBusinessModel.INFORMATIONAL,
    ecommerce_config: Optional[EcommerceConfig] = None,
    blog_topics: Optional[list[str]] = None,
) -> tuple[list[ValidatedWebsitePage], list[str]]:
    """
    Deterministically validate, sanitize, deduplicate slugs, and ensure complete
    page coverage for either INFORMATIONAL or ECOMMERCE business models.
    """
    warnings: list[str] = []
    service_lookup = {s.strip().lower(): s.strip() for s in services if s.strip()}

    item_page_type = (
        WebsitePageType.PRODUCT_CATEGORY
        if business_model == WebsiteBusinessModel.ECOMMERCE
        else WebsitePageType.SERVICE
    )

    by_fixed_type: dict[WebsitePageType, GeneratedPageDraft] = {}
    by_service_name: dict[str, GeneratedPageDraft] = {}

    for draft in generated.pages:
        if draft.page_type in (WebsitePageType.SERVICE, WebsitePageType.PRODUCT_CATEGORY):
            raw_svc = (draft.service_name or "").strip()
            canonical = service_lookup.get(raw_svc.lower())
            if canonical is None and services:
                for svc_lower, svc_exact in service_lookup.items():
                    if svc_lower in raw_svc.lower() or svc_lower in draft.title.lower():
                        canonical = svc_exact
                        break
            if canonical:
                draft.page_type = item_page_type
                by_service_name.setdefault(canonical, draft)
            else:
                warnings.append(
                    f"Dropped unmatched {draft.page_type.value} page '{draft.service_name or draft.title}' not in Stage 0 list."
                )
        else:
            by_fixed_type.setdefault(draft.page_type, draft)

    ordered_drafts: list[GeneratedPageDraft] = []

    def _add_required_fixed(req_type: WebsitePageType, pk: str) -> None:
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
                    primary_keyword=pk,
                    ecommerce_config=ecommerce_config,
                    services=services,
                    blog_topics=blog_topics,
                )
            )

    first_kw = next(
        (items[0]["keyword_text"] for items in target_keywords_by_service.values() if items),
        f"{business_name} {location_city_region}",
    )

    # 1. HOME
    _add_required_fixed(WebsitePageType.HOME, first_kw)

    # 2. Storefront / Services Hub
    if business_model == WebsiteBusinessModel.ECOMMERCE:
        _add_required_fixed(WebsitePageType.SHOP, f"{business_name} shop online")
    else:
        _add_required_fixed(WebsitePageType.SERVICES_HUB, f"{business_name} services {location_city_region}")

    # 3. Dedicated SERVICE / PRODUCT_CATEGORY pages
    for svc in services:
        svc_clean = svc.strip()
        if svc_clean in by_service_name:
            draft = by_service_name[svc_clean]
            draft.service_name = svc_clean
            draft.page_type = item_page_type
            ordered_drafts.append(draft)
        else:
            warnings.append(f"LLM omitted {item_page_type.value} page for '{svc_clean}'; generated grounded fallback.")
            svc_kws = target_keywords_by_service.get(svc_clean, [])
            pk = svc_kws[0]["keyword_text"] if svc_kws else f"{svc_clean} {location_city_region}"
            ordered_drafts.append(
                _fallback_page(
                    page_type=item_page_type,
                    service_name=svc_clean,
                    business_name=business_name,
                    business_description=business_description,
                    location_city_region=location_city_region,
                    client_phone=client_phone,
                    primary_keyword=pk,
                    ecommerce_config=ecommerce_config,
                    services=services,
                    blog_topics=blog_topics,
                )
            )

    # 4. Business-model fixed pages
    if business_model == WebsiteBusinessModel.ECOMMERCE:
        fixed_tail = (
            WebsitePageType.ABOUT,
            WebsitePageType.CONTACT,
            WebsitePageType.SHIPPING_POLICY,
            WebsitePageType.RETURN_POLICY,
            WebsitePageType.TERMS_CONDITIONS,
            WebsitePageType.PRIVACY_POLICY,
        )
    else:
        fixed_tail = (
            WebsitePageType.BLOG,
            WebsitePageType.ABOUT,
            WebsitePageType.CONTACT,
            WebsitePageType.PRIVACY_POLICY,
        )

    for req_type in fixed_tail:
        _add_required_fixed(
            req_type,
            f"{business_name} {req_type.value.lower().replace('_', ' ')}",
        )

    # Sanitize HTML, normalize slugs, and ground CONTACT details
    used_slugs: set[str] = set()
    validated: list[ValidatedWebsitePage] = []
    tel_digits = re.sub(r"[^0-9+]", "", client_phone) or client_phone

    fixed_slug_map = {
        WebsitePageType.HOME: "index",
        WebsitePageType.SERVICES_HUB: "services",
        WebsitePageType.BLOG: "blog",
        WebsitePageType.SHOP: "shop",
        WebsitePageType.ABOUT: "about",
        WebsitePageType.CONTACT: "contact",
        WebsitePageType.SHIPPING_POLICY: "shipping-policy",
        WebsitePageType.RETURN_POLICY: "return-policy",
        WebsitePageType.TERMS_CONDITIONS: "terms-conditions",
        WebsitePageType.PRIVACY_POLICY: "privacy-policy",
    }

    for draft in ordered_drafts:
        if draft.page_type in fixed_slug_map:
            slug = fixed_slug_map[draft.page_type]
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
                service_name=(
                    draft.service_name
                    if draft.page_type in (WebsitePageType.SERVICE, WebsitePageType.PRODUCT_CATEGORY)
                    else None
                ),
                title=title_clean,
                meta_description=meta_clean,
                slug=slug,
                url_path=url_path,
                primary_keyword=" ".join(draft.primary_keyword.split()),
                html_content=safe_html,
                full_html="",
            )
        )

    warnings.extend(audit_page_seo_cro_claims(validated))
    return validated, warnings
