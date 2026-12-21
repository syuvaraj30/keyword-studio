"""Integrated taste-skill design system, trade palettes, typography pairings, and copy guardrails."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Iterable, Optional
from urllib.parse import quote_plus

from app.models import DesignThemeSpec


@dataclass(frozen=True)
class TastePalette:
    id: str
    name: str
    trades: tuple[str, ...]
    bg: str
    surface: str
    ink: str
    muted: str
    accent: str
    accent_ink: str
    is_dark: bool = False


@dataclass(frozen=True)
class TasteTypePairing:
    id: str
    display_family: str
    body_family: str
    google_fonts_spec: str
    trades: tuple[str, ...]


# Curated trade-matched palettes distilled from taste-skill/library/palettes.json
TASTE_PALETTES: tuple[TastePalette, ...] = (
    TastePalette(
        id="warm-paper-walnut",
        name="Warm Paper & Walnut",
        trades=("interior", "studio", "architecture", "decor", "furniture", "wedding"),
        bg="#f7f3ec",
        surface="#ede6da",
        ink="#2a2622",
        muted="#665e55",
        accent="#7a4a2c",
        accent_ink="#ffffff",
    ),
    TastePalette(
        id="limewash-ochre",
        name="Limewash & Ochre",
        trades=("interior", "studio", "bakery", "hotel", "workshop"),
        bg="#f4efe5",
        surface="#e7dfcf",
        ink="#29251e",
        muted="#675e51",
        accent="#8c6418",
        accent_ink="#ffffff",
    ),
    TastePalette(
        id="three-stones",
        name="Three Stones Editorial",
        trades=("law", "consulting", "agency", "studio", "finance", "real-estate"),
        bg="#eeecea",
        surface="#e4e1dd",
        ink="#333231",
        muted="#6b6763",
        accent="#5c6b54",
        accent_ink="#ffffff",
    ),
    TastePalette(
        id="cool-white-slate",
        name="Cool White & Deep Slate",
        trades=("clinic", "dental", "medical", "healthcare", "wellness"),
        bg="#f7f9fa",
        surface="#ecf0f2",
        ink="#1f3038",
        muted="#5d6b72",
        accent="#0d7480",
        accent_ink="#ffffff",
    ),
    TastePalette(
        id="clay-pine",
        name="Clay & Pine",
        trades=("wellness", "spa", "yoga", "salon", "hotel", "landscaping"),
        bg="#efe9e0",
        surface="#e2d9cb",
        ink="#22261f",
        muted="#5f6158",
        accent="#2e5b44",
        accent_ink="#ffffff",
    ),
    TastePalette(
        id="flour-terracotta",
        name="Flour & Terracotta",
        trades=("bakery", "cafe", "restaurant", "catering", "food"),
        bg="#f6f1e7",
        surface="#ebe3d4",
        ink="#2b241e",
        muted="#6a5f54",
        accent="#a3472b",
        accent_ink="#ffffff",
    ),
    TastePalette(
        id="steel-orange",
        name="Steel & Workshop Orange",
        trades=("workshop", "construction", "contractor", "plumbing", "electrical", "auto", "hardware", "manufacturing"),
        bg="#eeeeeb",
        surface="#e1e1dd",
        ink="#1c1d1f",
        muted="#5c5e62",
        accent="#c2501b",
        accent_ink="#ffffff",
    ),
    TastePalette(
        id="white-link-blue",
        name="Clean Paper & Cobalt",
        trades=("education", "retail"),
        bg="#ffffff",
        surface="#f4f4f4",
        ink="#111111",
        muted="#5c5c5c",
        accent="#1a4be0",
        accent_ink="#ffffff",
    ),
    TastePalette(
        id="cool-grey-cobalt",
        name="Obsidian Glass & Electric Indigo",
        trades=("devtool", "ai", "saas", "software", "engineering", "cloud", "fintech"),
        bg="#090d16",
        surface="#111827",
        ink="#f8fafc",
        muted="#94a3b8",
        accent="#6366f1",
        accent_ink="#ffffff",
        is_dark=True,
    ),
    TastePalette(
        id="linen-harbour",
        name="Linen & Harbour Blue",
        trades=("travel", "hotel", "logistics", "cleaning", "education"),
        bg="#f3f1ec",
        surface="#e6e2d9",
        ink="#1d2530",
        muted="#5a6270",
        accent="#2c5877",
        accent_ink="#ffffff",
    ),
)


TASTE_TYPE_PAIRINGS: tuple[TasteTypePairing, ...] = (
    TasteTypePairing(
        id="instrument-serif",
        display_family="Instrument Serif",
        body_family="Instrument Sans",
        google_fonts_spec="Instrument+Sans:wght@400;500;600;700&family=Instrument+Serif:ital@0;1",
        trades=("interior", "architecture", "studio", "decor", "wedding", "fashion", "hotel"),
    ),
    TasteTypePairing(
        id="hanken",
        display_family="Hanken Grotesk",
        body_family="Hanken Grotesk",
        google_fonts_spec="Hanken+Grotesk:wght@400;500;600;700",
        trades=("clinic", "dental", "medical", "healthcare", "law", "consulting", "agency", "wellness"),
    ),
    TasteTypePairing(
        id="fraunces",
        display_family="Fraunces",
        body_family="Figtree",
        google_fonts_spec="Figtree:wght@400;500;600;700&family=Fraunces:opsz,wght@9..144,500;9..144,600",
        trades=("bakery", "cafe", "restaurant", "catering", "food", "retail"),
    ),
    TasteTypePairing(
        id="albert",
        display_family="Albert Sans",
        body_family="Albert Sans",
        google_fonts_spec="Albert+Sans:wght@400;500;600;700",
        trades=("workshop", "construction", "contractor", "plumbing", "electrical", "auto", "hardware", "manufacturing", "cleaning", "logistics"),
    ),
    TasteTypePairing(
        id="newsreader",
        display_family="Newsreader",
        body_family="Hanken Grotesk",
        google_fonts_spec="Hanken+Grotesk:wght@400;500;600;700&family=Newsreader:opsz,wght@6..72,500;6..72,600",
        trades=("law", "finance", "real-estate", "education"),
    ),
    TasteTypePairing(
        id="plex",
        display_family="Space Grotesk",
        body_family="Plus Jakarta Sans",
        google_fonts_spec="Plus+Jakarta+Sans:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700",
        trades=("saas", "software", "devtool", "ai", "fintech", "cloud", "engineering"),
    ),
    TasteTypePairing(
        id="host",
        display_family="Space Grotesk",
        body_family="Plus Jakarta Sans",
        google_fonts_spec="Plus+Jakarta+Sans:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700",
        trades=("agency", "studio", "default"),
    ),
)


TRADE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "interior": ("interior", "architect", "renovation", "modular kitchen", "wardrobe", "home decor", "space planning", "fit-out", "fitout", "turnkey interior"),
    "clinic": ("clinic", "dental", "dentist", "doctor", "hospital", "physio", "dermatolog", "orthopedic", "diagnostic", "medical", "healthcare"),
    "wellness": ("spa", "yoga", "salon", "massage", "ayurved", "skincare", "pilates", "fitness", "gym"),
    "bakery": ("bakery", "bakehouse", "pastry", "cake", "bread", "patisserie"),
    "cafe": ("cafe", "coffee", "roaster", "tea house", "bistro"),
    "restaurant": ("restaurant", "dining", "kitchen", "catering", "biryani", "diner", "eatery"),
    "law": ("law", "legal", "advocate", "attorney", "solicitor", "litigation", "notary"),
    "finance": ("accounting", "tax", "chartered accountant", "audit", "bookkeeping", "wealth", "insurance", "fintech"),
    "real-estate": ("real estate", "property", "realtor", "builder", "apartment", "villa", "commercial space"),
    "workshop": ("plumb", "electric", "carpenter", "hvac", "roofing", "painting", "repair", "fabrication", "mechanic", "auto", "garage", "construction", "contractor"),
    "saas": ("saas", "software", "platform", "crm", "erp", "analytics", "automation", "app", "cloud"),
    "ai": ("ai ", "artificial intelligence", "machine learning", "llm", "agentic"),
    "devtool": ("developer", "api", "sdk", "devops", "infrastructure", "cli"),
    "agency": ("marketing", "seo", "branding", "digital agency", "creative agency", "web design", "advertising"),
    "education": ("school", "academy", "coaching", "tuition", "training", "course", "institute"),
    "retail": ("store", "shop", "boutique", "ecommerce", "retail", "jewel", "showroom"),
}


SITE_KIND_BY_TRADE: dict[str, str] = {
    "bakery": "place",
    "cafe": "place",
    "restaurant": "place",
    "hotel": "place",
    "retail": "place",
    "saas": "software",
    "software": "software",
    "ai": "tech",
    "devtool": "tech",
    "fintech": "software",
}


# Anti-slop lexical checks distilled from taste-skill/references/copy-tells.md and copy.md
BANNED_SLOP_WORDS: tuple[str, ...] = (
    "elevate",
    "unlock",
    "unleash",
    "seamless",
    "seamlessly",
    "effortless",
    "effortlessly",
    "bespoke",
    "cutting-edge",
    "revolutionary",
    "world-class",
    "holistic",
    "robust",
    "synergy",
    "tapestry",
    "testament",
    "game-changing",
    "transformative",
    "next-level",
    "paradigm",
    "delve",
    "empower",
    "paramount",
    "delve",
    "game-changing",
    "next-generation",
    "supercharge",
    "reimagine",
)

VAGUE_CTA_LABELS: tuple[str, ...] = (
    "learn more",
    "read more",
    "discover more",
    "explore more",
    "click here",
)


def detect_trade_and_site_kind(
    business_name: str,
    business_description: str,
    services: Iterable[str],
) -> tuple[str, str]:
    """Classify a Stage 0 business profile into (trade, site_kind)."""
    haystack = " ".join([business_name, business_description, *services]).lower()
    best_trade = "studio"
    best_hits = 0

    for trade, terms in TRADE_KEYWORDS.items():
        hits = sum(1 for term in terms if term in haystack)
        if hits > best_hits:
            best_hits = hits
            best_trade = trade

    site_kind = SITE_KIND_BY_TRADE.get(best_trade, "service")
    return best_trade, site_kind


def select_design_tokens(
    *,
    business_name: str,
    business_description: str,
    services: Iterable[str],
) -> DesignThemeSpec:
    """Deterministically pick a curated taste-skill color palette and font pairing for a trade."""
    trade, site_kind = detect_trade_and_site_kind(
        business_name=business_name,
        business_description=business_description,
        services=services,
    )

    palette = next(
        (p for p in TASTE_PALETTES if trade in p.trades),
        TASTE_PALETTES[2],  # Three Stones Editorial as quiet default
    )
    pairing = next(
        (t for t in TASTE_TYPE_PAIRINGS if trade in t.trades),
        TASTE_TYPE_PAIRINGS[-1],  # Host Grotesk
    )
    fonts_url = (
        f"https://fonts.googleapis.com/css2?family={pairing.google_fonts_spec}&display=swap"
        if pairing.google_fonts_spec
        else ""
    )

    return DesignThemeSpec(
        palette_id=palette.id,
        palette_name=palette.name,
        trade=trade,
        site_kind=site_kind,
        bg=palette.bg,
        surface=palette.surface,
        ink=palette.ink,
        muted=palette.muted,
        accent=palette.accent,
        accent_ink=palette.accent_ink,
        is_dark=palette.is_dark,
        display_font=pairing.display_family,
        body_font=pairing.body_family,
        fonts_url=fonts_url,
    )


def build_taste_prompt_section(theme: DesignThemeSpec) -> str:
    """Return concrete, concise taste-skill copy and layout instructions for the LLM."""
    banned_sample = ", ".join(BANNED_SLOP_WORDS[:16])
    return (
        "DESIGN & COPY STANDARDS (taste-skill):\n"
        f"- Site kind: {theme.site_kind} | Trade: {theme.trade} | Palette: {theme.palette_name} "
        f"(display font: {theme.display_font}, body font: {theme.body_font}).\n"
        "- Category-first clarity: Lead every H1 with what the business does and where it operates "
        "(2 to 8 plain words, e.g. 'Residential & Commercial Interior Design in Coimbatore'). "
        "Never use riddles, slogans, or vague metaphors.\n"
        "- Grounded facts only: Use only facts present in the business description, services, "
        "location, and phone number. NEVER invent testimonials, customer quotes, awards, press badges, "
        "star ratings, fake client names, fake employee counts, fake pricing, or unverified statistics.\n"
        f"- Banned AI filler words (NEVER write these): {banned_sample}.\n"
        "- Plain spoken sentences: Write crisp, concrete prose a customer understands in five seconds. "
        "No exclamation marks in body paragraphs. No 'Here are 3 reasons' throat-clearing.\n"
        "- Action-specific CTAs: Every button or link label (`<a class='cta-link'>` or inline link) must "
        "use a concrete verb + object (e.g. 'Call +91-...', 'Request a Consultation', 'View Modular Kitchens', "
        "'See Contact Details'). NEVER use 'Learn more', 'Read more', 'Discover', 'Explore', or 'Click here'.\n"
        "- Layout structure per `html_content` fragment (outer container, header, and footer are rendered automatically):\n"
        "  1. Opening `<section class='section intro-band'>` with one clear `<h2>`, 1-2 short grounded sentences, "
        "and factual scope highlights (using `<ul class='fact-list'>` or a 2-3 column `<div class='grid'>` of `<article class='card'>`).\n"
        "  2. Dedicated deliverables / process `<section class='section'>` using `<div class='grid'>` cards OR a clean "
        "`<table>` (<thead>/<tbody>) outlining real workflow stages, materials, or scope.\n"
        "  3. Service/topic FAQ `<section class='section'>` using native `<details><summary>Question?</summary><p>Direct factual answer.</p></details>` accordions.\n"
        "  4. Service-specific or page-specific next-step `<section class='section cta-panel'>` with real internal links (`/services/...` or `/contact`) or `tel:` link.\n"
        "- Never include `<script>`, `<style>`, `<iframe>`, `<form>`, inline `on*` attributes, `<h1>` (renderer supplies the single page `<h1>`), placeholder text (`lorem ipsum`, `TODO`, `[...]`), or `href='#'`."
    )


def check_copy_quality(html_fragment: str, page_label: str) -> list[str]:
    """Run non-blocking anti-slop checks on generated HTML text."""
    warnings: list[str] = []
    plain = re.sub(r"<[^>]+>", " ", html_fragment)
    lowered = plain.lower()

    found_slop = sorted(
        {word for word in BANNED_SLOP_WORDS if re.search(rf"\b{re.escape(word)}\b", lowered)}
    )
    if found_slop:
        warnings.append(
            f"taste-skill copy note on {page_label}: contains AI cliché word(s): {', '.join(found_slop[:5])}."
        )

    anchor_texts = re.findall(r"<a\b[^>]*>(.*?)</a>", html_fragment, flags=re.IGNORECASE | re.DOTALL)
    for raw_text in anchor_texts:
        cleaned = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", raw_text)).strip().lower()
        if cleaned in VAGUE_CTA_LABELS:
            warnings.append(
                f"taste-skill copy note on {page_label}: replace vague link label '{cleaned}' with a specific verb + object."
            )
            break

    return warnings


def build_clean_map_search_url(location_city_region: str) -> str:
    """Return a clean OpenStreetMap search URL (no embedded iframe or fake coordinates)."""
    return f"https://www.openstreetmap.org/search?query={quote_plus(location_city_region)}"
