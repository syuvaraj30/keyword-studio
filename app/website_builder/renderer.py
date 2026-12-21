"""Step C: Trade-tailored taste-skill HTML renderer with sample media, Ecommerce checkout, widgets, sitemap & ZIP export."""

from __future__ import annotations

import html
import io
import json
import re
from typing import Optional
from urllib.parse import quote
import zipfile

from app.models import (
    DesignThemeSpec,
    EcommerceConfig,
    ValidatedWebsitePage,
    WebsiteBuildOutput,
    WebsiteBusinessModel,
    WebsiteMediaAsset,
    WebsitePageType,
    WebsiteWidgetsConfig,
)
from app.website_builder.marketing_pagewell_skill import build_llms_txt
from app.website_builder.media import build_theme_svg_data_uri
from app.website_builder.taste_skill import (
    build_clean_map_search_url,
    select_design_tokens,
)


def _compute_border_colors(is_dark: bool) -> tuple[str, str]:
    """Return subtle hairline and strong border tokens respecting dark vs light grounds."""
    if is_dark:
        return "rgba(255, 255, 255, 0.14)", "rgba(255, 255, 255, 0.24)"
    return "rgba(20, 20, 20, 0.12)", "rgba(20, 20, 20, 0.22)"


def _slug_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "item"


def _currency_symbol(currency_code: str) -> str:
    code = (currency_code or "INR").upper()
    return {"INR": "Rs.", "USD": "$", "EUR": "EUR ", "GBP": "£", "AED": "AED "}.get(code, f"{code} ")


def build_sitemap_xml(website: WebsiteBuildOutput, base_origin: str = "") -> str:
    """Generate a clean XML sitemap for all published pages."""
    origin = base_origin.rstrip("/")
    urls = []
    for page in website.pages:
        loc = f"{origin}{page.url_path}" if origin else page.url_path
        priority = "1.0" if page.page_type == WebsitePageType.HOME else (
            "0.9"
            if page.page_type
            in (
                WebsitePageType.SERVICE,
                WebsitePageType.SERVICES_HUB,
                WebsitePageType.SHOP,
                WebsitePageType.PRODUCT_CATEGORY,
            )
            else "0.7"
        )
        urls.append(
            f"  <url>\n    <loc>{html.escape(loc)}</loc>\n    <priority>{priority}</priority>\n  </url>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(urls)
        + "\n</urlset>\n"
    )


def build_robots_txt(sitemap_url: str = "sitemap.xml") -> str:
    """Generate a clean robots.txt pointing crawlers to the site's sitemap."""
    return f"User-agent: *\nAllow: /\nSitemap: {sitemap_url}\n"


def _render_widgets_html(
    *,
    widgets: WebsiteWidgetsConfig,
    business_name: str,
    location_city_region: str,
    client_phone: str,
    tel_digits: str,
    contact_href: str,
) -> str:
    items: list[str] = []
    esc_name = html.escape(business_name)
    esc_phone = html.escape(client_phone)
    esc_loc = html.escape(location_city_region)

    if widgets.calendly_enabled:
        cal_url = (widgets.calendly_url or "").strip()
        href = (
            cal_url
            if cal_url.startswith(("https://", "http://"))
            else contact_href
        )
        label = html.escape(widgets.calendly_label or "Schedule a Consultation")
        target_attr = ' target="_blank" rel="noopener noreferrer"' if cal_url.startswith(("https://", "http://")) else ""
        items.append(
            f'<a class="widget-pill widget-calendly" href="{html.escape(href, quote=True)}"{target_attr}>'
            f'<span class="widget-dot"></span>{label}</a>'
        )

    if widgets.whatsapp_enabled:
        raw_num = widgets.whatsapp_number or client_phone
        wa_digits = re.sub(r"[^0-9]", "", raw_num)
        default_msg = widgets.whatsapp_message or f"Hi {business_name}, I would like to discuss your services."
        wa_url = (
            f"https://wa.me/{wa_digits}?text={quote(default_msg)}"
            if wa_digits
            else contact_href
        )
        items.append(
            f'<a class="widget-pill widget-wa" href="{html.escape(wa_url, quote=True)}" target="_blank" rel="noopener noreferrer">'
            f"WhatsApp Chat</a>"
        )

    if widgets.live_chat_enabled:
        greeting = html.escape(
            widgets.live_chat_greeting
            or f"Welcome to {business_name}. Ask a question or reach our {location_city_region} desk."
        )
        provider_badge = (
            f"Connected: {html.escape(widgets.live_chat_provider)}"
            if widgets.live_chat_provider != "BUILTIN"
            else "Live Desk"
        )
        items.append(
            f"""<details class="widget-chat">
  <summary class="widget-pill widget-chat-btn">Live Chat</summary>
  <div class="chat-panel">
    <div class="chat-head">
      <strong>{esc_name}</strong>
      <span>{provider_badge}</span>
    </div>
    <div class="chat-body">
      <p class="chat-msg">{greeting}</p>
      <div class="chat-quick">
        <a href="{html.escape(contact_href)}">Request Callback</a>
        <a href="tel:{html.escape(tel_digits)}">Call {esc_phone}</a>
        <span>Area: {esc_loc}</span>
      </div>
    </div>
  </div>
</details>"""
        )

    if not items:
        return ""
    return f'<aside class="floating-widgets" aria-label="Customer assistance">{"".join(items)}</aside>'


def render_full_page_html(
    *,
    page: ValidatedWebsitePage,
    all_pages: list[ValidatedWebsitePage],
    business_name: str,
    location_city_region: str,
    client_phone: str,
    language_code: str,
    relative_links: bool = False,
    design_theme: Optional[DesignThemeSpec] = None,
    business_model: WebsiteBusinessModel = WebsiteBusinessModel.INFORMATIONAL,
    ecommerce_config: Optional[EcommerceConfig] = None,
    widgets: Optional[WebsiteWidgetsConfig] = None,
    media_assets: Optional[list[WebsiteMediaAsset]] = None,
) -> str:
    """Wrap a validated HTML fragment into a taste-skill multi-section responsive website."""
    service_names = [p.service_name for p in all_pages if p.service_name]
    theme = design_theme or select_design_tokens(
        business_name=business_name,
        business_description=" ".join(p.meta_description for p in all_pages[:2]),
        services=service_names,
    )
    ecom = ecommerce_config or EcommerceConfig()
    widget_cfg = widgets or WebsiteWidgetsConfig()
    assets_list = media_assets or []
    asset_map = {a.slot: a for a in assets_list}

    esc_name = html.escape(business_name)
    esc_title = html.escape(page.title)
    esc_desc = html.escape(page.meta_description, quote=True)
    esc_loc = html.escape(location_city_region)
    esc_phone = html.escape(client_phone)
    esc_lang = html.escape(language_code or "en")
    tel_digits = re.sub(r"[^0-9+]", "", client_phone) or client_phone

    def _href(target: ValidatedWebsitePage) -> str:
        if not relative_links:
            return target.url_path
        prefix = ""
        if page.page_type in (WebsitePageType.SERVICE, WebsitePageType.PRODUCT_CATEGORY):
            prefix = "../../"
        elif page.page_type != WebsitePageType.HOME:
            prefix = "../"

        if target.page_type == WebsitePageType.HOME:
            return f"{prefix}index.html"
        if target.page_type == WebsitePageType.SERVICE:
            return f"{prefix}services/{target.slug}/index.html"
        if target.page_type == WebsitePageType.PRODUCT_CATEGORY:
            return f"{prefix}shop/{target.slug}/index.html"
        return f"{prefix}{target.slug}/index.html"

    def _media_for(slot: str, fallback_label: str) -> WebsiteMediaAsset:
        if slot in asset_map:
            return asset_map[slot]
        if "hero" in asset_map and slot == "about":
            return asset_map["hero"]
        return WebsiteMediaAsset(
            slot=slot,
            label=fallback_label,
            url=build_theme_svg_data_uri(
                theme=theme,
                label=fallback_label,
                subtitle=f"{business_name} • {location_city_region}",
            ),
            alt=f"{fallback_label} — {business_name}",
            source="theme_illustration",
        )

    home_page = next((p for p in all_pages if p.page_type == WebsitePageType.HOME), page)
    services_hub = next((p for p in all_pages if p.page_type == WebsitePageType.SERVICES_HUB), None)
    blog_page = next((p for p in all_pages if p.page_type == WebsitePageType.BLOG), None)
    shop_page = next((p for p in all_pages if p.page_type == WebsitePageType.SHOP), None)
    about_page = next((p for p in all_pages if p.page_type == WebsitePageType.ABOUT), page)
    contact_page = next((p for p in all_pages if p.page_type == WebsitePageType.CONTACT), page)
    shipping_page = next((p for p in all_pages if p.page_type == WebsitePageType.SHIPPING_POLICY), None)
    return_page = next((p for p in all_pages if p.page_type == WebsitePageType.RETURN_POLICY), None)
    terms_page = next((p for p in all_pages if p.page_type == WebsitePageType.TERMS_CONDITIONS), None)
    privacy_page = next((p for p in all_pages if p.page_type == WebsitePageType.PRIVACY_POLICY), page)

    catalog_pages = [
        p
        for p in all_pages
        if p.page_type in (WebsitePageType.SERVICE, WebsitePageType.PRODUCT_CATEGORY)
    ]

    # Top Navigation tailored strictly to Customer Business Model
    if business_model == WebsiteBusinessModel.ECOMMERCE:
        nav_links = [
            f'<a href="{html.escape(_href(home_page))}" class="{"active" if page.page_type == WebsitePageType.HOME else ""}">Home</a>',
        ]
        if shop_page is not None:
            nav_links.append(
                f'<a href="{html.escape(_href(shop_page))}" class="{"active" if page.page_type == WebsitePageType.SHOP else ""}">Shop</a>'
            )
        for cp in catalog_pages[:3]:
            nav_links.append(
                f'<a href="{html.escape(_href(cp))}" class="{"active" if page.slug == cp.slug and page.page_type == WebsitePageType.PRODUCT_CATEGORY else ""}">{html.escape(cp.service_name or cp.title)}</a>'
            )
        nav_links.extend(
            [
                f'<a href="{html.escape(_href(about_page))}" class="{"active" if page.page_type == WebsitePageType.ABOUT else ""}">About Us</a>',
                f'<a href="{html.escape(_href(contact_page))}" class="{"active" if page.page_type == WebsitePageType.CONTACT else ""}">Contact Us</a>',
            ]
        )
    else:
        nav_links = [
            f'<a href="{html.escape(_href(home_page))}" class="{"active" if page.page_type == WebsitePageType.HOME else ""}">Home</a>',
        ]
        if services_hub is not None:
            nav_links.append(
                f'<a href="{html.escape(_href(services_hub))}" class="{"active" if page.page_type in (WebsitePageType.SERVICES_HUB, WebsitePageType.SERVICE) else ""}">Services</a>'
            )
        else:
            for cp in catalog_pages[:3]:
                nav_links.append(
                    f'<a href="{html.escape(_href(cp))}" class="{"active" if page.slug == cp.slug else ""}">{html.escape(cp.service_name or cp.title)}</a>'
                )
        nav_links.append(
            f'<a href="{html.escape(_href(about_page))}" class="{"active" if page.page_type == WebsitePageType.ABOUT else ""}">About Us</a>'
        )
        if blog_page is not None:
            nav_links.append(
                f'<a href="{html.escape(_href(blog_page))}" class="{"active" if page.page_type == WebsitePageType.BLOG else ""}">Blog</a>'
            )
        nav_links.append(
            f'<a href="{html.escape(_href(contact_page))}" class="{"active" if page.page_type == WebsitePageType.CONTACT else ""}">Contact Us</a>'
        )

    hero_slot = (
        f"item:{_slug_key(page.service_name)}"
        if page.service_name
        else ("about" if page.page_type == WebsitePageType.ABOUT else "hero")
    )
    hero_asset = _media_for(hero_slot, page.service_name or business_name)

    hero_eyebrow = (
        f"{esc_loc} • {'Online Store' if business_model == WebsiteBusinessModel.ECOMMERCE else 'Services'}"
        if page.page_type == WebsitePageType.HOME
        else html.escape(page.service_name or page.page_type.value.replace("_", " ").title())
    )
    primary_svc = (
        catalog_pages[0].service_name
        if catalog_pages and catalog_pages[0].service_name
        else ("Online Catalog" if business_model == WebsiteBusinessModel.ECOMMERCE else "Services")
    )
    hero_headline = (
        f"{esc_name}: {html.escape(primary_svc)} in {esc_loc}"
        if page.page_type == WebsitePageType.HOME
        else esc_title.split("|")[0].split("—")[0].strip()
    )
    hero_sub = html.escape(page.meta_description)

    primary_cta_label = (
        "Browse Catalog"
        if business_model == WebsiteBusinessModel.ECOMMERCE and shop_page is not None
        else f"Call {esc_phone}"
    )
    primary_cta_href = (
        _href(shop_page)
        if business_model == WebsiteBusinessModel.ECOMMERCE and shop_page is not None
        else f"tel:{tel_digits}"
    )
    secondary_cta_label = (
        html.escape(widget_cfg.calendly_label)
        if widget_cfg.calendly_enabled
        else "Request a Consultation"
    )
    secondary_cta_href = (
        widget_cfg.calendly_url.strip()
        if widget_cfg.calendly_enabled
        and widget_cfg.calendly_url
        and widget_cfg.calendly_url.strip().startswith(("https://", "http://"))
        else _href(contact_page)
    )

    hero_facts = (
        f'<div class="hero-facts">'
        f'<span>Location: {esc_loc}</span>'
        f'<span>Phone: {esc_phone}</span>'
        f'<span>{len(catalog_pages)} {"categories" if business_model == WebsiteBusinessModel.ECOMMERCE else "core services"}</span>'
        f"</div>"
    )

    hero_html = f"""
  <section class="site-hero">
    <div class="container hero-split">
      <div class="hero-inner">
        <p class="hero-eyebrow">{hero_eyebrow}</p>
        <h1>{hero_headline}</h1>
        <p class="hero-sub">{hero_sub}</p>
        <div class="hero-actions">
          <a class="btn-primary" href="{html.escape(primary_cta_href, quote=True)}">{primary_cta_label}</a>
          <a class="btn-secondary" href="{html.escape(secondary_cta_href, quote=True)}">{secondary_cta_label}</a>
        </div>
        {hero_facts}
      </div>
      <div class="hero-media">
        <img src="{html.escape(hero_asset.url, quote=True)}" alt="{html.escape(hero_asset.alt, quote=True)}" loading="eager" />
      </div>
    </div>
  </section>"""

    # Cards band for HOME / SERVICES_HUB / SHOP
    cards_list = []
    for sp in catalog_pages:
        label = sp.service_name or sp.title
        media = _media_for(f"item:{_slug_key(label)}", label)
        cards_list.append(
            f'<a class="svc-card" href="{html.escape(_href(sp))}">'
            f'<div class="svc-thumb"><img src="{html.escape(media.url, quote=True)}" alt="{html.escape(media.alt, quote=True)}" loading="lazy" /></div>'
            f'<div class="svc-body">'
            f'<span class="svc-tag">{"Category" if business_model == WebsiteBusinessModel.ECOMMERCE else "Service"}</span>'
            f"<h3>{html.escape(label)}</h3>"
            f"<p>{html.escape(sp.meta_description)}</p>"
            f'<span class="svc-more">{"Shop category" if business_model == WebsiteBusinessModel.ECOMMERCE else "View details"} &rarr;</span>'
            f"</div></a>"
        )

    services_band = (
        f"""
  <section class="band band-surface">
    <div class="container">
      <div class="section-head">
        <p class="eyebrow">{"Collections" if business_model == WebsiteBusinessModel.ECOMMERCE else "Services"}</p>
        <h2>{"Shop by Category" if business_model == WebsiteBusinessModel.ECOMMERCE else f"Core Services in {esc_loc}"}</h2>
      </div>
      <div class="svc-grid">{"".join(cards_list)}</div>
    </div>
  </section>"""
        if catalog_pages and page.page_type in (WebsitePageType.HOME, WebsitePageType.SERVICES_HUB)
        else ""
    )

    # Ecommerce Storefront Cart & Payment Gateway Band (only on ECOMMERCE HOME / SHOP / PRODUCT_CATEGORY)
    ecommerce_band = ""
    ecommerce_script = ""
    if business_model == WebsiteBusinessModel.ECOMMERCE and page.page_type in (
        WebsitePageType.HOME,
        WebsitePageType.SHOP,
        WebsitePageType.PRODUCT_CATEGORY,
    ):
        sym = html.escape(_currency_symbol(ecom.currency_code))
        sample_products = [
            {
                "id": f"sku-{idx + 1}",
                "name": cp.service_name or cp.title,
                "desc": cp.meta_description[:110],
                "price": (idx + 1) * 1499 if ecom.currency_code.upper() == "INR" else (idx + 1) * 49,
                "img": _media_for(f"item:{_slug_key(cp.service_name or cp.title)}", cp.service_name or cp.title).url,
            }
            for idx, cp in enumerate(catalog_pages or [page])
        ]
        product_cards_html = "".join(
            f'<article class="ecom-card" data-sku="{html.escape(prod["id"])}">'
            f'<div class="svc-thumb"><img src="{html.escape(str(prod["img"]), quote=True)}" alt="{html.escape(str(prod["name"]), quote=True)}" loading="lazy" /></div>'
            f'<div class="svc-body">'
            f'<h3>{html.escape(str(prod["name"]))}</h3>'
            f'<p>{html.escape(str(prod["desc"]))}</p>'
            f'<div class="ecom-price-row">'
            f'<span class="ecom-price">{sym}{prod["price"]}</span>'
            f'<button type="button" class="btn-primary add-to-cart-btn" data-id="{html.escape(str(prod["id"]))}" data-name="{html.escape(str(prod["name"]), quote=True)}" data-price="{prod["price"]}">Add to Cart</button>'
            f"</div></div></article>"
            for prod in sample_products
        )
        gateway_options = "".join(
            f'<label class="gateway-pill">'
            f'<input type="radio" name="payment_gateway" value="{html.escape(gw, quote=True)}" {"checked" if i == 0 else ""} />'
            f"<span>{html.escape(gw)}</span></label>"
            for i, gw in enumerate(ecom.payment_gateways or ["Razorpay", "UPI", "Cash on Delivery"])
        )
        shipping_link = (
            f'<a href="{html.escape(_href(shipping_page))}">Shipping Policy</a>' if shipping_page else ""
        )
        return_link = (
            f'<a href="{html.escape(_href(return_page))}">Return Policy ({ecom.return_window_days}d)</a>' if return_page else ""
        )
        terms_link = (
            f'<a href="{html.escape(_href(terms_page))}">Terms &amp; Conditions</a>' if terms_page else ""
        )

        ecommerce_band = f"""
  <section class="band band-surface" id="storefront-checkout">
    <div class="container">
      <div class="section-head">
        <p class="eyebrow">Storefront &amp; Checkout Preview</p>
        <h2>Order from {esc_name} ({html.escape(ecom.currency_code)})</h2>
      </div>
      <div class="ecom-layout">
        <div class="svc-grid">{product_cards_html}</div>
        <aside class="cart-box" aria-label="Cart and Payment Gateway">
          <h3>Your Order Bag</h3>
          <div id="cart-items" class="cart-items"><p class="cart-empty">Select an item to preview checkout.</p></div>
          <div class="cart-total-row">
            <span>Estimated Subtotal</span>
            <strong id="cart-subtotal">{sym}0</strong>
          </div>
          <div class="gateway-group">
            <p class="gateway-title">Select Payment Gateway</p>
            <div class="gateway-list">{gateway_options}</div>
          </div>
          <button type="button" id="checkout-btn" class="btn-primary" style="width:100%; border:none; cursor:pointer;">Proceed to Payment Preview</button>
          <p id="checkout-status" class="checkout-status"></p>
          <div class="policy-inline">{shipping_link} {return_link} {terms_link}</div>
        </aside>
      </div>
    </div>
  </section>"""

        # Note: deterministic interactive cart script ONLY attached for ECOMMERCE storefront preview
        ecommerce_script = f"""
<script>
(function() {{
  var cart = {{}};
  var sym = {json.dumps(sym)};
  var itemsEl = document.getElementById('cart-items');
  var totalEl = document.getElementById('cart-subtotal');
  var statusEl = document.getElementById('checkout-status');
  function renderCart() {{
    var keys = Object.keys(cart);
    if (!keys.length) {{
      itemsEl.innerHTML = '<p class="cart-empty">Select an item to preview checkout.</p>';
      totalEl.textContent = sym + '0';
      return;
    }}
    var sum = 0;
    itemsEl.innerHTML = keys.map(function(k) {{
      var item = cart[k];
      sum += item.price * item.qty;
      return '<div class="cart-line"><span>' + item.name + ' &times; ' + item.qty + '</span><strong>' + sym + (item.price * item.qty) + '</strong></div>';
    }}).join('');
    totalEl.textContent = sym + sum;
  }}
  document.querySelectorAll('.add-to-cart-btn').forEach(function(btn) {{
    btn.addEventListener('click', function() {{
      var id = btn.getAttribute('data-id');
      var name = btn.getAttribute('data-name');
      var price = Number(btn.getAttribute('data-price') || '0');
      if (!cart[id]) cart[id] = {{ name: name, price: price, qty: 0 }};
      cart[id].qty += 1;
      statusEl.textContent = '';
      renderCart();
    }});
  }});
  var checkoutBtn = document.getElementById('checkout-btn');
  if (checkoutBtn) {{
    checkoutBtn.addEventListener('click', function() {{
      var keys = Object.keys(cart);
      if (!keys.length) {{
        statusEl.textContent = 'Add at least one item before selecting checkout.';
        return;
      }}
      var sel = document.querySelector('input[name="payment_gateway"]:checked');
      var gw = sel ? sel.value : 'Online Payment';
      statusEl.textContent = 'Ready for ' + gw + ' checkout (' + totalEl.textContent + '). Contact {html.escape(client_phone)} to connect live merchant keys.';
    }});
  }}
}})();
</script>"""

    map_url = build_clean_map_search_url(location_city_region)
    cta_band = f"""
  <section class="band cta-band">
    <div class="container cta-inner">
      <div>
        <h2>Talk with {esc_name}</h2>
        <p>Direct inquiries for {esc_loc}. Call {esc_phone} or review details on our contact page.</p>
      </div>
      <div class="hero-actions">
        <a class="btn-primary" href="tel:{html.escape(tel_digits)}">Call {esc_phone}</a>
        <a class="btn-secondary" href="{html.escape(_href(contact_page))}">Contact {esc_name}</a>
      </div>
    </div>
  </section>"""

    footer_catalog = "".join(
        f'<li><a href="{html.escape(_href(sp))}">{html.escape(sp.service_name or sp.title)}</a></li>'
        for sp in catalog_pages[:6]
    )

    policy_links = [
        f'<li><a href="{html.escape(_href(home_page))}">Home</a></li>',
        f'<li><a href="{html.escape(_href(about_page))}">About Us</a></li>',
    ]
    if services_hub is not None:
        policy_links.append(f'<li><a href="{html.escape(_href(services_hub))}">Services</a></li>')
    if blog_page is not None:
        policy_links.append(f'<li><a href="{html.escape(_href(blog_page))}">Blog</a></li>')
    if shop_page is not None:
        policy_links.append(f'<li><a href="{html.escape(_href(shop_page))}">Shop</a></li>')
    policy_links.append(f'<li><a href="{html.escape(_href(contact_page))}">Contact Us</a></li>')
    if shipping_page is not None:
        policy_links.append(f'<li><a href="{html.escape(_href(shipping_page))}">Shipping Policy</a></li>')
    if return_page is not None:
        policy_links.append(f'<li><a href="{html.escape(_href(return_page))}">Return Policy</a></li>')
    if terms_page is not None:
        policy_links.append(f'<li><a href="{html.escape(_href(terms_page))}">Terms &amp; Conditions</a></li>')
    policy_links.append(f'<li><a href="{html.escape(_href(privacy_page))}">Privacy Policy</a></li>')

    border_light, border_strong = _compute_border_colors(theme.is_dark)
    fonts_link = (
        f'<link rel="preconnect" href="https://fonts.googleapis.com" />\n'
        f'  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />\n'
        f'  <link rel="stylesheet" href="{html.escape(theme.fonts_url, quote=True)}" />'
        if theme.fonts_url
        else ""
    )

    display_stack = f'"{html.escape(theme.display_font)}", system-ui, -apple-system, sans-serif'
    body_stack = f'"{html.escape(theme.body_font)}", system-ui, -apple-system, "Segoe UI", sans-serif'
    if "Serif" in theme.display_font or theme.display_font in {"Fraunces", "Newsreader", "Source Serif 4", "EB Garamond", "Lora"}:
        display_stack = f'"{html.escape(theme.display_font)}", Georgia, serif'

    widgets_html = _render_widgets_html(
        widgets=widget_cfg,
        business_name=business_name,
        location_city_region=location_city_region,
        client_phone=client_phone,
        tel_digits=tel_digits,
        contact_href=_href(contact_page),
    )

    # Pagewell BreadcrumbList Microdata on inner pages + Related Pages strip (zero orphan pages)
    breadcrumb_html = ""
    if page.page_type != WebsitePageType.HOME:
        crumbs = [
            f'<span itemprop="itemListElement" itemscope itemtype="https://schema.org/ListItem">'
            f'<a itemprop="item" href="{html.escape(_href(home_page))}"><span itemprop="name">Home</span></a>'
            f'<meta itemprop="position" content="1" /></span>'
        ]
        pos = 2
        if page.page_type == WebsitePageType.SERVICE and services_hub is not None:
            crumbs.append(
                f'<span itemprop="itemListElement" itemscope itemtype="https://schema.org/ListItem">'
                f'<a itemprop="item" href="{html.escape(_href(services_hub))}"><span itemprop="name">Services</span></a>'
                f'<meta itemprop="position" content="{pos}" /></span>'
            )
            pos += 1
        elif page.page_type == WebsitePageType.PRODUCT_CATEGORY and shop_page is not None:
            crumbs.append(
                f'<span itemprop="itemListElement" itemscope itemtype="https://schema.org/ListItem">'
                f'<a itemprop="item" href="{html.escape(_href(shop_page))}"><span itemprop="name">Shop</span></a>'
                f'<meta itemprop="position" content="{pos}" /></span>'
            )
            pos += 1
        current_crumb_label = html.escape(
            page.service_name or page.page_type.value.replace("_", " ").title()
        )
        crumbs.append(
            f'<span itemprop="itemListElement" itemscope itemtype="https://schema.org/ListItem">'
            f'<span itemprop="name">{current_crumb_label}</span>'
            f'<meta itemprop="position" content="{pos}" /></span>'
        )
        breadcrumb_html = (
            f'<nav class="breadcrumbs" aria-label="Breadcrumb" itemscope itemtype="https://schema.org/BreadcrumbList">'
            f'<div class="container">{" / ".join(crumbs)}</div></nav>'
        )

    related_candidates = [
        p
        for p in all_pages
        if p.page_id != page.page_id
        and p.page_type not in (WebsitePageType.PRIVACY_POLICY, WebsitePageType.TERMS_CONDITIONS)
    ][:5]
    related_strip_html = (
        '<section class="related-strip"><div class="container related-inner">'
        '<span class="related-label">Explore Related Pages:</span>'
        + "".join(
            f'<a href="{html.escape(_href(rp))}">{html.escape(rp.service_name or rp.page_type.value.replace("_", " ").title())}</a>'
            for rp in related_candidates
        )
        + "</div></section>"
        if related_candidates
        else ""
    )

    return f"""<!doctype html>
<html lang="{esc_lang}">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{esc_title}</title>
  <meta name="description" content="{esc_desc}" />
  {fonts_link}
  <style>
    :root {{
      --bg: {theme.bg};
      --surface: {theme.surface};
      --ink: {theme.ink};
      --muted: {theme.muted};
      --accent: {theme.accent};
      --accent-ink: {theme.accent_ink};
      --border: {border_light};
      --border-strong: {border_strong};
      --font-display: {display_stack};
      --font-body: {body_stack};
      --fs-xs: clamp(0.76rem, 0.72rem + 0.2vw, 0.85rem);
      --fs-sm: clamp(0.88rem, 0.84rem + 0.22vw, 0.96rem);
      --fs-base: clamp(0.98rem, 0.94rem + 0.25vw, 1.08rem);
      --fs-lg: clamp(1.15rem, 1.05rem + 0.5vw, 1.45rem);
      --fs-xl: clamp(1.55rem, 1.3rem + 1.1vw, 2.25rem);
      --fs-2xl: clamp(2.15rem, 1.6rem + 2.4vw, 3.45rem);
      --radius-md: 12px;
      --radius-lg: 18px;
    }}
    * {{ box-sizing: border-box; }}
    html {{ scroll-behavior: smooth; }}
    body {{
      margin: 0;
      font-family: var(--font-body);
      font-size: var(--fs-base);
      background:
        radial-gradient(900px 420px at 88% -8%, color-mix(in srgb, var(--accent) 13%, transparent), transparent 65%),
        radial-gradient(700px 360px at 8% 12%, color-mix(in srgb, var(--accent) 7%, transparent), transparent 60%),
        var(--bg);
      color: var(--ink);
      line-height: 1.65;
      -webkit-font-smoothing: antialiased;
    }}
    a {{ color: var(--accent); text-decoration: none; }}
    a:hover {{ text-decoration: underline; text-underline-offset: 3px; }}
    img {{ max-width: 100%; display: block; }}
    .container {{
      max-width: 1160px;
      margin: 0 auto;
      padding: 0 1.5rem;
    }}
    .topbar {{
      background: color-mix(in srgb, var(--bg) 82%, transparent);
      backdrop-filter: blur(18px) saturate(160%);
      -webkit-backdrop-filter: blur(18px) saturate(160%);
      border-bottom: 1px solid var(--border);
      position: sticky;
      top: 0;
      z-index: 30;
    }}
    .topbar-inner {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 1rem;
      padding-top: 0.95rem;
      padding-bottom: 0.95rem;
    }}
    .brand {{
      font-family: var(--font-display);
      font-weight: 700;
      font-size: 1.2rem;
      color: var(--ink);
      letter-spacing: -0.02em;
      white-space: nowrap;
    }}
    .nav {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 1.1rem;
      font-size: 0.92rem;
    }}
    .nav a {{
      color: var(--muted);
      font-weight: 500;
      transition: color 0.15s ease;
    }}
    .nav a.active, .nav a:hover {{
      color: var(--ink);
      text-decoration: none;
    }}
    .cta-phone {{
      background: var(--accent);
      color: var(--accent-ink) !important;
      padding: 0.5rem 0.95rem;
      border-radius: 6px;
      font-weight: 600;
      font-size: 0.85rem;
      transition: opacity 0.15s ease;
    }}
    .cta-phone:hover {{ opacity: 0.9; text-decoration: none; }}
    .mobile-nav {{ display: none; }}
    .mobile-nav summary {{
      list-style: none;
      cursor: pointer;
      padding: 0.45rem 0.8rem;
      border: 1px solid var(--border-strong);
      border-radius: 6px;
      font-size: 0.85rem;
      font-weight: 600;
      color: var(--ink);
    }}
    .mobile-nav summary::-webkit-details-marker {{ display: none; }}
    .mobile-menu {{
      position: absolute;
      left: 0;
      right: 0;
      top: 100%;
      background: var(--bg);
      border-bottom: 1px solid var(--border);
      padding: 1rem 1.5rem 1.25rem;
      display: grid;
      gap: 0.75rem;
    }}
    .mobile-menu a {{ color: var(--ink); font-weight: 500; padding: 0.25rem 0; }}
    @media (max-width: 820px) {{
      .nav {{ display: none; }}
      .mobile-nav {{ display: block; }}
    }}
    .site-hero {{
      position: relative;
      overflow: hidden;
      background:
        radial-gradient(640px 320px at 82% 20%, color-mix(in srgb, var(--accent) 16%, transparent), transparent 68%),
        color-mix(in srgb, var(--surface) 76%, var(--bg));
      border-bottom: 1px solid var(--border);
      padding: 4.5rem 0 4rem;
    }}
    .hero-split {{
      display: grid;
      grid-template-columns: 1.12fr 0.88fr;
      gap: 2.75rem;
      align-items: center;
    }}
    @media (max-width: 860px) {{
      .hero-split {{ grid-template-columns: 1fr; }}
    }}
    .hero-media {{
      border: 1px solid var(--border-strong);
      border-radius: var(--radius-lg);
      overflow: hidden;
      background: var(--bg);
      aspect-ratio: 16 / 10;
      box-shadow: 0 24px 60px -24px color-mix(in srgb, var(--ink) 28%, transparent);
      transform-style: preserve-3d;
      transition: transform 0.35s cubic-bezier(0.22, 1, 0.36, 1), border-color 0.25s ease;
    }}
    .hero-media img {{
      width: 100%;
      height: 100%;
      object-fit: cover;
    }}
    .hero-eyebrow {{
      display: inline-flex;
      align-items: center;
      gap: 0.45rem;
      margin: 0 0 1rem;
      padding: 0.35rem 0.8rem;
      border-radius: 999px;
      border: 1px solid var(--border-strong);
      background: color-mix(in srgb, var(--accent) 10%, var(--bg));
      font-size: var(--fs-xs);
      font-weight: 600;
      letter-spacing: 0.04em;
      text-transform: uppercase;
      color: var(--accent);
    }}
    .site-hero h1 {{
      font-family: var(--font-display);
      font-size: var(--fs-2xl);
      line-height: 1.06;
      margin: 0 0 1.1rem;
      letter-spacing: -0.032em;
      color: var(--ink);
      font-weight: 700;
    }}
    .hero-sub {{
      font-size: var(--fs-lg);
      color: var(--muted);
      margin: 0 0 1.75rem;
      max-width: 56ch;
      line-height: 1.55;
    }}
    .hero-actions {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.85rem;
    }}
    .btn-primary {{
      background: var(--accent);
      color: var(--accent-ink);
      padding: 0.85rem 1.5rem;
      border-radius: 10px;
      font-weight: 600;
      font-size: var(--fs-sm);
      display: inline-flex;
      align-items: center;
      box-shadow: 0 10px 26px -10px color-mix(in srgb, var(--accent) 60%, transparent);
      transition: opacity 0.2s ease, transform 0.25s cubic-bezier(0.22, 1, 0.36, 1), box-shadow 0.25s ease;
    }}
    .btn-primary:hover {{
      opacity: 0.94;
      text-decoration: none;
      transform: translateY(-2px);
      box-shadow: 0 16px 32px -12px color-mix(in srgb, var(--accent) 72%, transparent);
    }}
    .btn-secondary {{
      background: color-mix(in srgb, var(--bg) 86%, transparent);
      backdrop-filter: blur(10px);
      color: var(--ink);
      border: 1px solid var(--border-strong);
      padding: 0.85rem 1.5rem;
      border-radius: 10px;
      font-weight: 600;
      font-size: var(--fs-sm);
      display: inline-flex;
      align-items: center;
      transition: border-color 0.2s ease, transform 0.25s cubic-bezier(0.22, 1, 0.36, 1);
    }}
    .btn-secondary:hover {{ border-color: var(--accent); text-decoration: none; transform: translateY(-2px); }}
    .hero-facts {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.75rem 1.5rem;
      margin-top: 2rem;
      padding-top: 1.25rem;
      border-top: 1px solid var(--border);
      font-size: var(--fs-xs);
      color: var(--muted);
      font-variant-numeric: tabular-nums;
    }}
    .band {{ padding: 3.25rem 0; }}
    .band-surface {{
      background: var(--surface);
      border-top: 1px solid var(--border);
      border-bottom: 1px solid var(--border);
    }}
    .section-head {{ margin-bottom: 1.75rem; }}
    .eyebrow {{
      margin: 0 0 0.35rem;
      font-size: 0.75rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--accent);
    }}
    .section-head h2 {{
      font-family: var(--font-display);
      font-size: 1.85rem;
      margin: 0;
      letter-spacing: -0.02em;
      color: var(--ink);
    }}
    .page-body h2 {{
      font-family: var(--font-display);
      font-size: 1.6rem;
      margin: 2.25rem 0 0.7rem;
      color: var(--ink);
      letter-spacing: -0.02em;
    }}
    .page-body > section:first-child h2,
    .page-body > h2:first-child {{ margin-top: 0; }}
    .page-body h3 {{ font-size: 1.1rem; margin: 1.25rem 0 0.4rem; color: var(--ink); }}
    .page-body p {{ margin: 0 0 1rem; max-width: 68ch; color: var(--muted); }}
    .page-body ul, .page-body ol {{
      padding-left: 1.25rem;
      margin: 0.5rem 0 1.25rem;
      color: var(--muted);
      max-width: 66ch;
    }}
    .page-body li {{ margin-bottom: 0.4rem; }}
    .page-body strong {{ color: var(--ink); }}
    .hero-intro, .section {{ margin-bottom: 2.25rem; }}
    .hero-intro {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 1.5rem 1.75rem;
    }}
    .feature-grid, .process-grid, .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
      gap: 1.15rem;
      margin: 1.35rem 0 2rem;
    }}
    .feature-card, .step-card, .card {{
      background: color-mix(in srgb, var(--surface) 78%, var(--bg));
      border: 1px solid var(--border);
      border-radius: var(--radius-md);
      padding: 1.5rem;
      transition: transform 0.28s cubic-bezier(0.22, 1, 0.36, 1), border-color 0.25s ease, box-shadow 0.28s ease;
    }}
    .feature-card:hover, .step-card:hover, .card:hover {{
      transform: translateY(-3px);
      border-color: color-mix(in srgb, var(--accent) 45%, var(--border-strong));
      box-shadow: 0 18px 36px -22px color-mix(in srgb, var(--accent) 32%, transparent);
    }}
    .feature-card h3, .step-card h3, .card h3 {{ margin-top: 0; }}
    .feature-card p, .step-card p, .card p {{ margin-bottom: 0; }}
    .cta-box, .cta-panel, .contact-details {{
      background: var(--surface);
      border: 1px solid var(--border-strong);
      border-radius: 8px;
      padding: 1.5rem;
      margin: 1.75rem 0;
    }}
    .btn, .cta-link {{
      display: inline-block;
      background: var(--accent);
      color: var(--accent-ink) !important;
      padding: 0.65rem 1.15rem;
      border-radius: 6px;
      font-weight: 600;
      font-size: 0.9rem;
      margin-top: 0.4rem;
    }}
    .btn:hover, .cta-link:hover {{ opacity: 0.9; text-decoration: none; }}
    .faq-list {{ display: grid; gap: 0.7rem; margin: 1.25rem 0; }}
    .faq-list details, .page-body details {{
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 0.95rem 1.15rem;
      background: var(--surface);
      margin-bottom: 0.65rem;
    }}
    .faq-list summary, .page-body summary {{ cursor: pointer; font-weight: 600; color: var(--ink); }}
    .page-body table {{ width: 100%; border-collapse: collapse; margin: 1.5rem 0; font-size: 0.92rem; }}
    .page-body th, .page-body td {{ text-align: left; padding: 0.75rem 0.9rem; border-bottom: 1px solid var(--border); }}
    .page-body th {{ color: var(--ink); font-weight: 600; background: var(--surface); }}
    .page-body td {{ color: var(--muted); }}
    .svc-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
      gap: 1.15rem;
    }}
    .svc-card, .ecom-card {{
      display: flex;
      flex-direction: column;
      background: color-mix(in srgb, var(--bg) 92%, var(--surface));
      border: 1px solid var(--border);
      border-radius: var(--radius-lg);
      overflow: hidden;
      color: inherit;
      transform-style: preserve-3d;
      transition: border-color 0.25s ease, transform 0.3s cubic-bezier(0.22, 1, 0.36, 1), box-shadow 0.3s ease;
    }}
    .svc-card:hover, .ecom-card:hover {{
      border-color: var(--accent);
      transform: translateY(-4px);
      box-shadow: 0 22px 44px -24px color-mix(in srgb, var(--accent) 38%, transparent);
      text-decoration: none;
    }}
    .svc-thumb {{ aspect-ratio: 16 / 10; background: var(--surface); overflow: hidden; border-bottom: 1px solid var(--border); }}
    .svc-thumb img {{ width: 100%; height: 100%; object-fit: cover; }}
    .svc-body {{ padding: 1.25rem; display: flex; flex-direction: column; flex: 1; }}
    .svc-tag {{
      font-size: 0.72rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--accent);
      margin-bottom: 0.35rem;
    }}
    .svc-card h3, .ecom-card h3 {{ font-family: var(--font-display); margin: 0 0 0.45rem; color: var(--ink); font-size: 1.18rem; }}
    .svc-card p, .ecom-card p {{ margin: 0 0 1rem; font-size: 0.9rem; color: var(--muted); flex: 1; }}
    .svc-more {{ font-size: 0.86rem; font-weight: 600; color: var(--accent); }}
    .ecom-layout {{ display: grid; grid-template-columns: 1.6fr 1fr; gap: 1.5rem; align-items: start; }}
    @media (max-width: 900px) {{ .ecom-layout {{ grid-template-columns: 1fr; }} }}
    .ecom-price-row {{ display: flex; align-items: center; justify-content: space-between; gap: 0.75rem; margin-top: auto; }}
    .ecom-price {{ font-weight: 700; font-size: 1.05rem; color: var(--ink); }}
    .cart-box {{
      background: var(--bg);
      border: 1px solid var(--border-strong);
      border-radius: 8px;
      padding: 1.35rem;
      position: sticky;
      top: 5rem;
    }}
    .cart-box h3 {{ margin: 0 0 0.9rem; font-family: var(--font-display); font-size: 1.3rem; }}
    .cart-items {{ display: grid; gap: 0.5rem; margin-bottom: 1rem; font-size: 0.88rem; }}
    .cart-line {{ display: flex; justify-content: space-between; gap: 0.5rem; border-bottom: 1px solid var(--border); padding-bottom: 0.4rem; }}
    .cart-empty {{ margin: 0; color: var(--muted); }}
    .cart-total-row {{ display: flex; justify-content: space-between; padding: 0.65rem 0; border-top: 1px solid var(--border-strong); margin-bottom: 0.9rem; }}
    .gateway-title {{ margin: 0 0 0.45rem; font-size: 0.8rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); }}
    .gateway-list {{ display: grid; gap: 0.45rem; margin-bottom: 1rem; }}
    .gateway-pill {{ display: flex; align-items: center; gap: 0.5rem; border: 1px solid var(--border); border-radius: 6px; padding: 0.45rem 0.65rem; font-size: 0.85rem; cursor: pointer; }}
    .checkout-status {{ font-size: 0.82rem; color: var(--accent); margin: 0.75rem 0 0; }}
    .policy-inline {{ display: flex; flex-wrap: wrap; gap: 0.75rem; margin-top: 1rem; padding-top: 0.75rem; border-top: 1px solid var(--border); font-size: 0.78rem; }}
    .cta-band {{ background: var(--surface); border-top: 1px solid var(--border); }}
    .cta-inner {{ display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 1.5rem; }}
    .cta-band h2 {{ font-family: var(--font-display); margin: 0 0 0.35rem; color: var(--ink); font-size: 1.75rem; }}
    .cta-band p {{ margin: 0; color: var(--muted); max-width: 560px; }}
    .site-footer {{ background: var(--bg); color: var(--muted); border-top: 1px solid var(--border); padding: 3rem 0 2rem; font-size: 0.88rem; }}
    .footer-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 2rem; margin-bottom: 2rem; }}
    .site-footer h4 {{ color: var(--ink); margin: 0 0 0.75rem; font-size: 0.95rem; }}
    .site-footer ul {{ list-style: none; padding: 0; margin: 0; display: grid; gap: 0.45rem; }}
    .site-footer a {{ color: var(--muted); }}
    .site-footer a:hover {{ color: var(--ink); }}
    .footer-bottom {{
      border-top: 1px solid var(--border);
      padding-top: 1.25rem;
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      gap: 0.75rem;
      font-size: 0.82rem;
    }}
    .floating-widgets {{
      position: fixed;
      right: 1.15rem;
      bottom: 1.15rem;
      z-index: 40;
      display: flex;
      flex-direction: column;
      align-items: flex-end;
      gap: 0.55rem;
    }}
    .widget-pill {{
      display: inline-flex;
      align-items: center;
      gap: 0.45rem;
      padding: 0.6rem 0.95rem;
      border-radius: 999px;
      font-size: 0.82rem;
      font-weight: 600;
      box-shadow: 0 6px 18px rgba(0, 0, 0, 0.14);
      cursor: pointer;
      list-style: none;
    }}
    .widget-wa {{ background: #16a34a; color: #ffffff !important; }}
    .widget-calendly {{ background: var(--bg); color: var(--ink) !important; border: 1px solid var(--border-strong); }}
    .widget-dot {{ width: 8px; height: 8px; border-radius: 999px; background: var(--accent); }}
    .widget-chat-btn {{ background: var(--accent); color: var(--accent-ink); }}
    .widget-chat {{ position: relative; }}
    .chat-panel {{
      position: absolute;
      right: 0;
      bottom: 2.8rem;
      width: 285px;
      background: var(--bg);
      border: 1px solid var(--border-strong);
      border-radius: 10px;
      box-shadow: 0 12px 30px rgba(0, 0, 0, 0.18);
      overflow: hidden;
    }}
    .chat-head {{
      background: var(--surface);
      padding: 0.75rem 0.95rem;
      border-bottom: 1px solid var(--border);
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 0.82rem;
    }}
    .chat-head span {{ color: var(--accent); font-size: 0.72rem; font-weight: 600; }}
    .chat-body {{ padding: 0.9rem; font-size: 0.84rem; color: var(--muted); }}
    .chat-msg {{ margin: 0 0 0.75rem; color: var(--ink); }}
    .chat-quick {{ display: grid; gap: 0.45rem; font-size: 0.8rem; }}
    .chat-quick a {{
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 0.4rem 0.65rem;
      color: var(--ink);
      background: var(--surface);
    }}
    .breadcrumbs {{
      background: var(--bg);
      border-bottom: 1px solid var(--border);
      padding: 0.6rem 0;
      font-size: 0.8rem;
      color: var(--muted);
    }}
    .breadcrumbs a {{ color: var(--muted); font-weight: 500; }}
    .breadcrumbs a:hover {{ color: var(--ink); }}
    .related-strip {{
      border-top: 1px solid var(--border);
      background: var(--bg);
      padding: 1.15rem 0;
    }}
    .related-inner {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 0.65rem 1.15rem;
      font-size: 0.85rem;
    }}
    .related-label {{ font-weight: 600; color: var(--ink); }}
    .related-inner a {{
      border: 1px solid var(--border);
      background: var(--surface);
      padding: 0.3rem 0.7rem;
      border-radius: 999px;
      color: var(--ink);
      font-size: 0.8rem;
    }}
    .related-inner a:hover {{ border-color: var(--accent); text-decoration: none; }}
    .sr-hidden {{ opacity: 0; transform: translateY(14px); }}
    .sr-visible {{
      opacity: 1;
      transform: translateY(0);
      transition: opacity 0.55s cubic-bezier(0.22, 1, 0.36, 1), transform 0.55s cubic-bezier(0.22, 1, 0.36, 1);
    }}
    @media (prefers-reduced-motion: reduce) {{
      .sr-hidden {{ opacity: 1; transform: none; }}
      .sr-visible {{ transition: none; }}
      .svc-card, .hero-media, .feature-card, .card, .btn-primary, .btn-secondary {{ transition: none !important; }}
    }}
  </style>
</head>
<body>
  <header class="topbar">
    <div class="container topbar-inner">
      <a class="brand" href="{html.escape(_href(home_page))}">{esc_name}</a>
      <nav class="nav">
        {"".join(nav_links)}
        <a class="cta-phone" href="tel:{html.escape(tel_digits)}">Call {esc_phone}</a>
      </nav>
      <details class="mobile-nav">
        <summary>Menu</summary>
        <div class="mobile-menu">
          {"".join(nav_links)}
          <a class="cta-phone" href="tel:{html.escape(tel_digits)}">Call {esc_phone}</a>
        </div>
      </details>
    </div>
  </header>

  {hero_html}
  {breadcrumb_html}

  <main class="band">
    <div class="container page-body">
      {page.html_content}
    </div>
  </main>

  {ecommerce_band}
  {services_band}
  {related_strip_html}
  {cta_band}

  <footer class="site-footer" itemscope itemtype="https://schema.org/LocalBusiness">
    <div class="container">
      <div class="footer-grid">
        <div>
          <h4 itemprop="name">{esc_name}</h4>
          <p style="margin:0 0 0.45rem;" itemprop="areaServed">{esc_loc}</p>
          <p style="margin:0 0 0.45rem;"><a href="tel:{html.escape(tel_digits)}" itemprop="telephone">{esc_phone}</a></p>
          <p style="margin:0;"><a href="{html.escape(map_url, quote=True)}" target="_blank" rel="noopener noreferrer">See the area</a></p>
        </div>
        <div>
          <h4>{"Categories" if business_model == WebsiteBusinessModel.ECOMMERCE else "Services"}</h4>
          <ul>{footer_catalog}</ul>
        </div>
        <div>
          <h4>Pages &amp; Policies</h4>
          <ul>{"".join(policy_links)}</ul>
        </div>
      </div>
      <div class="footer-bottom">
        <span>&copy; {esc_name}</span>
        <span><a href="{html.escape(_href(privacy_page))}">Privacy Policy</a></span>
      </div>
    </div>
  </footer>
  {widgets_html}
  {ecommerce_script}
  <script>
    (function () {{
      if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
      var targets = document.querySelectorAll('.band .section, .svc-card, .feature-card, .step-card, .card');
      if ('IntersectionObserver' in window && targets.length) {{
        var obs = new IntersectionObserver(function (entries) {{
          entries.forEach(function (e) {{
            if (e.isIntersecting) {{
              e.target.classList.remove('sr-hidden');
              e.target.classList.add('sr-visible');
              obs.unobserve(e.target);
            }}
          }});
        }}, {{ threshold: 0.08 }});
        targets.forEach(function (el) {{
          var rect = el.getBoundingClientRect();
          if (rect.top > window.innerHeight * 0.92) {{
            el.classList.add('sr-hidden');
            obs.observe(el);
          }}
        }});
      }}
      var tiltEls = document.querySelectorAll('.hero-media, .svc-card');
      tiltEls.forEach(function (el) {{
        el.addEventListener('mousemove', function (ev) {{
          var r = el.getBoundingClientRect();
          var rx = ((ev.clientY - r.top) / r.height - 0.5) * -5;
          var ry = ((ev.clientX - r.left) / r.width - 0.5) * 6;
          el.style.transform = 'perspective(900px) rotateX(' + rx.toFixed(2) + 'deg) rotateY(' + ry.toFixed(2) + 'deg) translateY(-2px)';
        }});
        el.addEventListener('mouseleave', function () {{
          el.style.transform = '';
        }});
      }});
    }})();
  </script>
</body>
</html>
"""


def export_website_zip(website: WebsiteBuildOutput) -> bytes:
    """Package all pages, sitemap.xml, and robots.txt into a static multi-page ZIP bundle."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for page in website.pages:
            rel_html = render_full_page_html(
                page=page,
                all_pages=website.pages,
                business_name=website.business_name,
                location_city_region=website.location_city_region,
                client_phone=website.client_phone,
                language_code=website.language_code,
                relative_links=True,
                design_theme=website.design_theme,
                business_model=website.business_model,
                ecommerce_config=website.ecommerce_config,
                widgets=website.widgets,
                media_assets=website.media_assets,
            )
            if page.page_type == WebsitePageType.HOME:
                arcname = "index.html"
            elif page.page_type == WebsitePageType.SERVICE:
                arcname = f"services/{page.slug}/index.html"
            elif page.page_type == WebsitePageType.PRODUCT_CATEGORY:
                arcname = f"shop/{page.slug}/index.html"
            else:
                arcname = f"{page.slug}/index.html"
            zf.writestr(arcname, rel_html.encode("utf-8"))
        zf.writestr("sitemap.xml", build_sitemap_xml(website).encode("utf-8"))
        zf.writestr("robots.txt", build_robots_txt().encode("utf-8"))
        zf.writestr("llms.txt", build_llms_txt(website).encode("utf-8"))
    return buf.getvalue()
