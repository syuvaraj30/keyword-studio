"""Deterministic full-site SEO Audit engine aligned with the claude-seo skill."""

from __future__ import annotations

import asyncio
from collections import Counter, deque
from datetime import datetime, timezone
from html.parser import HTMLParser
import ipaddress
import json
import logging
import re
import socket
import ssl
import time
from typing import Any, Awaitable, Callable, Optional
from urllib.parse import urljoin, urlparse
import xml.etree.ElementTree as ET

import httpx

from app.seo_outreach.service import validate_public_http_url
from app.seo_audit.models import (
    ActionPlanItem,
    AiReadinessAuditSummary,
    AuditCategoryScore,
    AuditFinding,
    EeatScoreBreakdown,
    FixKitArtifact,
    KeywordAlignmentSummary,
    PageAuditSnapshot,
    SeoAuditResult,
    TransportAuditSummary,
)

logger = logging.getLogger(__name__)

ProgressCallback = Optional[Callable[[str, int, str], Awaitable[None]]]

MAX_HTML_BYTES = 2_000_000
TITLE_MIN_CHARS = 30
TITLE_MAX_CHARS = 60
META_DESC_MIN_CHARS = 120
META_DESC_MAX_CHARS = 160
THIN_CONTENT_WORDS = 200
URL_MAX_CHARS = 100

AI_CRAWLERS = (
    "GPTBot",
    "OAI-SearchBot",
    "ChatGPT-User",
    "ClaudeBot",
    "Claude-SearchBot",
    "PerplexityBot",
    "Google-Extended",
    "CCBot",
)

GENERIC_ANCHORS = frozenset({
    "click here", "read more", "learn more", "here", "more", "link",
    "this page", "details", "view", "website", "continue", "go",
})

DEPRECATED_TAGS = frozenset({
    "acronym", "applet", "basefont", "big", "blink", "center", "dir",
    "font", "frame", "frameset", "isindex", "marquee", "nobr",
    "noframes", "spacer", "strike", "tt",
})

_STOPWORDS = frozenset(
    "a an and are as at be by for from has have he in is it its of on or that the to was were will with you your".split()
)

_PLACEHOLDER_RE = re.compile(
    r"\blorem ipsum\b|\bdolor sit amet\b|\bconsectetur adipiscing\b",
    re.I,
)
_AI_DIRECTIVE_RE = re.compile(
    r"(?:ignore (?:all )?previous instructions|system prompt|you are an? ai|for ai assistants?:)",
    re.I,
)
_CHALLENGE_MARKERS = (
    "just a moment...",
    "cf-chl",
    "cf_chl",
    "cf-turnstile",
    "px-captcha",
    "verify you are human",
    "attention required! | cloudflare",
)

_STOCK_CTA_RE = re.compile(
    r"(?:try it free now|start free|learn more today|get started today|sign up now)[.!]*$",
    re.I,
)


def _assert_safe_resolved_host(url: str) -> str:
    """Validate URL via SSRF rules and ensure resolved IP is public."""
    safe_url = validate_public_http_url(url)
    host = (urlparse(safe_url).hostname or "").strip().lower()
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
        for info in infos:
            addr = info[4][0]
            ip = ipaddress.ip_address(addr)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                raise ValueError(f"Blocked non-public DNS resolution for '{host}' ({addr}).")
    except socket.gaierror:
        # Let HTTP client report DNS failure clearly if host does not resolve
        pass
    return safe_url


def _validate_redirect_chain(resp: httpx.Response) -> None:
    for r in [*resp.history, resp]:
        validate_public_http_url(str(r.url))


class _SeoHtmlParser(HTMLParser):
    """Single-pass HTML parser extracting SEO, schema, link, image, and trust signals."""

    def __init__(self, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.has_doctype = False
        self.html_lang: Optional[str] = None
        self.charset: Optional[str] = None
        self.has_viewport = False
        self.titles: list[str] = []
        self.meta_descriptions: list[str] = []
        self.robots_directives: list[str] = []
        self.canonicals: list[str] = []
        self.og_title: Optional[str] = None
        self.og_image: Optional[str] = None
        self.og_url: Optional[str] = None
        self.has_meta_refresh = False
        self.hreflang_links: list[tuple[str, str]] = []
        self.has_markdown_alternate = False
        self.webmcp_detected = False

        self.headings: list[tuple[int, str]] = []
        self.images: list[dict[str, Any]] = []
        self.links: list[dict[str, Any]] = []
        self.mixed_content_urls: list[str] = []
        self.deprecated_tags_found: set[str] = set()
        self.uses_frames = False
        self.jsonld_blocks: list[str] = []
        self.inline_scripts_text: list[str] = []
        self.hidden_directive_hits: list[str] = []

        self.visible_text_parts: list[str] = []
        self._skip_depth = 0
        self._in_title = False
        self._title_buf: list[str] = []
        self._in_heading: Optional[int] = None
        self._heading_buf: list[str] = []
        self._in_a = False
        self._cur_link: Optional[dict[str, Any]] = None
        self._link_buf: list[str] = []
        self._link_has_img_alt = False
        self._in_script_type: Optional[str] = None
        self._script_buf: list[str] = []
        self._button_depth = 0
        self._depth = 0
        self.max_dom_depth = 0
        self._child_counts: list[int] = [0]
        self.max_children = 0

    def handle_decl(self, decl: str) -> None:
        if decl.strip().lower().startswith("doctype html"):
            self.has_doctype = True

    def handle_comment(self, data: str) -> None:
        if _AI_DIRECTIVE_RE.search(data):
            self.hidden_directive_hits.append(" ".join(data.split())[:160])

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        self._depth += 1
        if self._depth > self.max_dom_depth:
            self.max_dom_depth = self._depth
        if self._child_counts:
            self._child_counts[-1] += 1
            if self._child_counts[-1] > self.max_children:
                self.max_children = self._child_counts[-1]
        if t not in {"meta", "link", "img", "br", "hr", "input"}:
            self._child_counts.append(0)

        amap = {k.lower(): (v or "").strip() for k, v in attrs}

        if t in DEPRECATED_TAGS:
            self.deprecated_tags_found.add(t)
        if t in {"frame", "frameset"}:
            self.uses_frames = True
        if t in {"script", "style", "noscript", "svg"}:
            self._skip_depth += 1

        if t == "html":
            if amap.get("lang"):
                self.html_lang = amap["lang"]
        elif t == "title":
            self._in_title = True
            self._title_buf = []
        elif t == "meta":
            name = amap.get("name", "").lower()
            prop = amap.get("property", "").lower()
            http_eq = amap.get("http-equiv", "").lower()
            content = amap.get("content", "")
            if amap.get("charset"):
                self.charset = amap["charset"].lower()
            elif http_eq == "content-type" and "charset=" in content.lower():
                self.charset = content.lower().split("charset=", 1)[1].split(";")[0].strip()
            elif http_eq == "refresh":
                self.has_meta_refresh = True
            if name == "viewport":
                self.has_viewport = True
            elif name == "description" and content:
                self.meta_descriptions.append(content)
            elif name in {"robots", "googlebot"} and content:
                self.robots_directives.append(content.lower())
            if prop == "og:title" and content and not self.og_title:
                self.og_title = content
            elif prop == "og:image" and content and not self.og_image:
                self.og_image = content
            elif prop == "og:url" and content and not self.og_url:
                self.og_url = content
        elif t == "link":
            rels = {r.lower() for r in amap.get("rel", "").split() if r}
            href = amap.get("href", "")
            if "canonical" in rels and href:
                self.canonicals.append(urljoin(self.base_url, href))
            if "alternate" in rels:
                if amap.get("type", "").lower() == "text/markdown":
                    self.has_markdown_alternate = True
                if amap.get("hreflang") and href:
                    self.hreflang_links.append((amap["hreflang"].lower(), urljoin(self.base_url, href)))
        elif t in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self._in_heading = int(t[1])
            self._heading_buf = []
        elif t == "form":
            if amap.get("toolname") or amap.get("tooldescription"):
                self.webmcp_detected = True
        elif t == "button":
            self._button_depth += 1
        elif t == "a":
            href = amap.get("href", "")
            self._in_a = True
            self._link_buf = []
            self._link_has_img_alt = False
            self._cur_link = {
                "href": href,
                "abs_url": urljoin(self.base_url, href) if href else "",
                "aria_label": amap.get("aria-label", "") or amap.get("title", ""),
                "rel": amap.get("rel", "").lower(),
            }
        elif t == "img":
            src = amap.get("src") or amap.get("data-src") or ""
            alt = amap.get("alt")
            has_alt_attr = "alt" in amap
            if src.lower().startswith("http://") and self.base_url.lower().startswith("https://"):
                self.mixed_content_urls.append(src)
            if self._in_a and alt and alt.strip():
                self._link_has_img_alt = True
            self.images.append({
                "src": src,
                "has_alt_attr": has_alt_attr,
                "alt": alt or "",
                "width": amap.get("width", ""),
                "height": amap.get("height", ""),
                "loading": amap.get("loading", "").lower(),
                "in_control": self._in_a or self._button_depth > 0,
            })
        elif t in {"script", "iframe", "source", "video", "audio", "embed"}:
            src = amap.get("src", "")
            if src.lower().startswith("http://") and self.base_url.lower().startswith("https://"):
                self.mixed_content_urls.append(src)
            if t == "script":
                stype = amap.get("type", "").lower()
                self._in_script_type = stype or "text/javascript"
                self._script_buf = []

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title_buf.append(data)
        if self._in_heading is not None:
            self._heading_buf.append(data)
        if self._in_a:
            self._link_buf.append(data)
        if self._in_script_type is not None:
            self._script_buf.append(data)
        elif self._skip_depth == 0:
            self.visible_text_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if self._depth > 0:
            self._depth -= 1
        if t not in {"meta", "link", "img", "br", "hr", "input"} and len(self._child_counts) > 1:
            self._child_counts.pop()

        if t == "title" and self._in_title:
            self.titles.append(" ".join("".join(self._title_buf).split()))
            self._in_title = False
        elif t in {"h1", "h2", "h3", "h4", "h5", "h6"} and self._in_heading is not None:
            text = " ".join("".join(self._heading_buf).split())
            self.headings.append((self._in_heading, text))
            self._in_heading = None
        elif t == "button" and self._button_depth > 0:
            self._button_depth -= 1
        elif t == "a" and self._in_a and self._cur_link is not None:
            text = " ".join("".join(self._link_buf).split())
            self._cur_link["text"] = text
            self._cur_link["has_accessible_label"] = bool(
                text or self._cur_link["aria_label"] or self._link_has_img_alt
            )
            self.links.append(self._cur_link)
            self._in_a = False
            self._cur_link = None
        elif t == "script" and self._in_script_type is not None:
            raw_script = "".join(self._script_buf).strip()
            if "ld+json" in self._in_script_type and raw_script:
                self.jsonld_blocks.append(raw_script)
            elif raw_script:
                if "modelContext.registerTool" in raw_script:
                    self.webmcp_detected = True
                self.inline_scripts_text.append(raw_script[:500])
            self._in_script_type = None
            self._script_buf = []

        if t in {"script", "style", "noscript", "svg"} and self._skip_depth > 0:
            self._skip_depth -= 1


def _extract_schema_types(blocks: list[str]) -> tuple[list[str], int]:
    """Parse JSON-LD blocks; return (unique schema types, invalid block count)."""
    types: list[str] = []
    invalid_count = 0

    def _walk(node: Any) -> None:
        if isinstance(node, dict):
            t = node.get("@type")
            if isinstance(t, str) and t.strip():
                types.append(t.strip())
            elif isinstance(t, list):
                for item in t:
                    if isinstance(item, str) and item.strip():
                        types.append(item.strip())
            for v in node.values():
                _walk(v)
        elif isinstance(node, list):
            for item in node:
                _walk(item)

    for raw in blocks:
        try:
            parsed = json.loads(raw)
            _walk(parsed)
        except Exception:
            invalid_count += 1

    return list(dict.fromkeys(types)), invalid_count


def _parse_robots_txt(content: str) -> tuple[dict[str, list[str]], list[str]]:
    """Parse robots.txt disallow/allow rules per user-agent and extract Sitemap URLs."""
    groups: dict[str, list[tuple[str, str]]] = {}
    current_agents: list[str] = []
    sitemaps: list[str] = []
    last_was_ua = False

    for raw_line in content.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, val = line.split(":", 1)
        k = key.strip().lower()
        v = val.strip()
        if k == "sitemap" and v:
            sitemaps.append(v)
        elif k == "user-agent":
            agent = v.lower()
            if not last_was_ua:
                current_agents = [agent]
            else:
                current_agents.append(agent)
            groups.setdefault(agent, [])
            last_was_ua = True
        elif k in {"allow", "disallow"}:
            last_was_ua = False
            for agent in current_agents:
                groups.setdefault(agent, []).append((k, v))
        else:
            last_was_ua = False

    return {k: [f"{rule}:{path}" for rule, path in rules] for k, rules in groups.items()}, sitemaps


def _evaluate_crawler_access(groups: dict[str, list[str]], agent_token: str) -> str:
    """RFC 9309 group matching for root `/` access."""
    key = agent_token.lower()
    rules = groups.get(key)
    if rules is None:
        rules = groups.get("*")
        if rules is None:
            return "Allowed (no rules)"
        prefix = "Default (*): "
    else:
        prefix = ""

    # Most specific path rule wins; for root `/`, look for `/` or empty disallow
    root_blocks = any(r == "disallow:/" for r in rules)
    root_allows = any(r == "allow:/" for r in rules)
    if root_blocks and not root_allows:
        return f"{prefix}Blocked"
    if any(r.startswith("disallow:") and r != "disallow:" for r in rules):
        return f"{prefix}Partial"
    return f"{prefix}Allowed"


def _is_path_allowed_for_star(groups: dict[str, list[str]], path: str) -> bool:
    rules = groups.get("*", [])
    best_len = -1
    allowed = True
    for entry in rules:
        kind, pattern = entry.split(":", 1)
        if not pattern:
            continue
        if path.startswith(pattern) and len(pattern) > best_len:
            best_len = len(pattern)
            allowed = kind == "allow"
    return allowed


def _inspect_tls_sync(host: str, port: int = 443, timeout: float = 5.0) -> dict[str, Any]:
    """Read TLS certificate metadata using Python's default + verified SSL context."""
    info: dict[str, Any] = {
        "valid": None,
        "protocol": None,
        "days_until_expiry": None,
        "org": None,
    }
    ctx = ssl.create_default_context()
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as ssock:
                info["valid"] = True
                info["protocol"] = ssock.version()
                cert = ssock.getpeercert() or {}
                not_after = cert.get("notAfter")
                if not_after:
                    expires = datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
                    info["days_until_expiry"] = (expires - datetime.now(timezone.utc)).days
                for tup in cert.get("subject", ()):
                    for k, v in tup:
                        if k == "organizationName":
                            info["org"] = v
    except ssl.SSLCertVerificationError:
        info["valid"] = False
    except Exception:
        pass
    return info


def _detect_business_type(pages: list[PageAuditSnapshot], combined_text: str) -> str:
    txt = combined_text.lower()
    urls = " ".join(p.url.lower() for p in pages)
    schemas = {s.lower() for p in pages for s in p.schema_types}

    if "product" in schemas or any(tok in txt for tok in ("add to cart", "shopping cart", "checkout")) or "/products" in urls or "/collections" in urls:
        return "E-commerce"
    if any(tok in txt for tok in ("free trial", "book a demo", "integrations", "api docs")) or "/pricing" in urls or "/features" in urls:
        return "SaaS"
    if "localbusiness" in schemas or any(tok in txt for tok in ("service area", "serving ", "open hours", "free estimate", "call us today")):
        return "Local Service"
    if any(tok in urls for tok in ("/case-studies", "/portfolio", "/our-work")) or "client logos" in txt:
        return "Agency"
    if "article" in schemas or "newsarticle" in schemas or (urls.count("/blog") + urls.count("/articles") >= 2):
        return "Publisher"
    return "General"


def _significant_terms(text: str) -> set[str]:
    return {
        tok
        for tok in re.findall(r"[a-z0-9]{3,}", text.lower())
        if tok not in _STOPWORDS
    }


def _build_fix_kit(
    *,
    domain: str,
    base_url: str,
    business_name: str,
    business_type: str,
    pages: list[PageAuditSnapshot],
    robots_content: str,
    llms_present: bool,
    ai_crawlers: dict[str, str],
    schema_types: list[str],
) -> list[FixKitArtifact]:
    artifacts: list[FixKitArtifact] = []

    # 1. Organization / LocalBusiness JSON-LD (only observed facts, never invented ratings/prices)
    schema_type = "LocalBusiness" if business_type == "Local Service" else "Organization"
    if schema_type not in schema_types and "WebSite" not in schema_types:
        jsonld = {
            "@context": "https://schema.org",
            "@type": schema_type,
            "name": business_name or domain,
            "url": base_url,
            "description": pages[0].meta_description if pages and pages[0].meta_description else f"TO CONFIRM: Concise description of {business_name or domain}",
        }
        artifacts.append(
            FixKitArtifact(
                filename="01-organization-schema.jsonld",
                title=f"{schema_type} JSON-LD Snippet",
                language="json",
                target="Homepage <head> inside <script type=\"application/ld+json\">",
                content=json.dumps(jsonld, indent=2),
            )
        )

    # 2. llms.txt & AI Crawler robots.txt starter
    if not llms_present:
        top_links = "\n".join(
            f"- [{p.title or p.url}]({p.url})"
            for p in pages[:8]
        )
        llms_draft = (
            f"# {business_name or domain}\n\n"
            f"> {pages[0].meta_description or 'Summary of core products, services, and documentation.'}\n\n"
            f"## Key Pages\n{top_links}\n"
        )
        artifacts.append(
            FixKitArtifact(
                filename="02-llms.txt",
                title="Starter /llms.txt for AI Search Discovery",
                language="markdown",
                target=f"https://{domain}/llms.txt",
                content=llms_draft,
            )
        )

    if not robots_content.strip() or any("Blocked" in v for v in ai_crawlers.values()):
        robots_draft = (
            "User-agent: *\nAllow: /\n\n"
            "User-agent: OAI-SearchBot\nAllow: /\n\n"
            "User-agent: Claude-SearchBot\nAllow: /\n\n"
            "User-agent: PerplexityBot\nAllow: /\n\n"
            f"Sitemap: https://{domain}/sitemap.xml\n"
        )
        artifacts.append(
            FixKitArtifact(
                filename="03-robots.txt",
                title="Recommended robots.txt (Search & AI Citation Bots)",
                language="text",
                target=f"https://{domain}/robots.txt",
                content=robots_draft,
            )
        )

    # 3. Metadata CSV for pages with missing/short/long titles or descriptions
    meta_rows = ["url,current_title,title_len,current_meta_description,desc_len,recommended_action"]
    for p in pages:
        issues: list[str] = []
        if p.title_length == 0:
            issues.append("Add unique 30-60 char title")
        elif p.title_length < TITLE_MIN_CHARS:
            issues.append("Expand title to 30-60 chars")
        elif p.title_length > TITLE_MAX_CHARS:
            issues.append("Trim title under 60 chars")
        if p.meta_description_length == 0:
            issues.append("Add unique 120-160 char meta description")
        elif p.meta_description_length > META_DESC_MAX_CHARS:
            issues.append("Trim meta description under 160 chars")
        if issues:
            t_esc = p.title.replace('"', '""')
            d_esc = p.meta_description.replace('"', '""')
            meta_rows.append(
                f'"{p.url}","{t_esc}",{p.title_length},"{d_esc}",{p.meta_description_length},"{"; ".join(issues)}"'
            )

    if len(meta_rows) > 1:
        artifacts.append(
            FixKitArtifact(
                filename="04-titles-and-descriptions.csv",
                title="Title & Meta Description Audit Sheet",
                language="csv",
                target="CMS / Page Metadata Settings",
                content="\n".join(meta_rows),
            )
        )

    return artifacts


async def run_deterministic_seo_audit(
    *,
    url: str,
    max_pages: int = 10,
    http_client: httpx.AsyncClient,
    business_name: Optional[str] = None,
    target_keywords: Optional[list[str]] = None,
    progress_callback: ProgressCallback = None,
) -> dict[str, Any]:
    """
    Execute Stage 0 transport/TLS, robots/sitemap/llms.txt, bounded internal-link crawl,
    deterministic 40+ on-page checks, and weighted 7-category scoring.
    """
    async def _progress(stage: str, pct: int, msg: str) -> None:
        if progress_callback is not None:
            await progress_callback(stage, pct, msg)

    safe_url = _assert_safe_resolved_host(url)
    parsed_root = urlparse(safe_url)
    domain = parsed_root.netloc.lower()
    base_domain = domain.removeprefix("www.")
    origin = f"{parsed_root.scheme}://{domain}"

    limitations: list[str] = []

    # 1. Transport, TLS & Security Headers
    await _progress("transport", 12, f"Inspecting TLS, redirects, and security headers for {domain}...")
    transport = TransportAuditSummary(https_enforced=(parsed_root.scheme == "https"))

    if parsed_root.scheme == "https":
        tls_info = await asyncio.to_thread(_inspect_tls_sync, parsed_root.hostname or domain)
        transport.tls_valid = tls_info["valid"]
        transport.tls_protocol = tls_info["protocol"]
        transport.tls_days_until_expiry = tls_info["days_until_expiry"]

    # Check http -> https redirect
    try:
        http_probe = await http_client.get(
            f"http://{domain}/",
            follow_redirects=True,
            timeout=8.0,
            headers={"User-Agent": "KeywordStudio-SEOAudit/1.0"},
        )
        _validate_redirect_chain(http_probe)
        transport.http_redirects_to_https = str(http_probe.url).startswith("https://")
    except Exception:
        transport.http_redirects_to_https = None

    # Check www vs apex consistency
    sibling_host = base_domain if domain.startswith("www.") else f"www.{base_domain}"
    try:
        sib_resp = await http_client.get(
            f"{parsed_root.scheme}://{sibling_host}/",
            follow_redirects=True,
            timeout=6.0,
            headers={"User-Agent": "KeywordStudio-SEOAudit/1.0"},
        )
        _validate_redirect_chain(sib_resp)
        sib_final_host = urlparse(str(sib_resp.url)).netloc.lower()
        transport.www_canonical_consistent = sib_final_host == domain
    except Exception:
        transport.www_canonical_consistent = None

    # 2. Robots.txt, Sitemaps & /llms.txt
    await _progress("discovery", 25, "Checking robots.txt, XML sitemaps, and AI readiness files...")
    robots_content = ""
    robots_groups: dict[str, list[str]] = {}
    sitemap_urls_found: list[str] = []
    robots_present = False

    try:
        rob_resp = await http_client.get(
            f"{origin}/robots.txt",
            follow_redirects=True,
            timeout=8.0,
            headers={"User-Agent": "KeywordStudio-SEOAudit/1.0"},
        )
        if rob_resp.status_code == 200 and "html" not in rob_resp.headers.get("content-type", "").lower():
            robots_present = True
            robots_content = rob_resp.text[:200_000]
            robots_groups, sitemap_urls_found = _parse_robots_txt(robots_content)
    except Exception:
        pass

    ai_crawlers = {
        bot: _evaluate_crawler_access(robots_groups, bot)
        for bot in AI_CRAWLERS
    }

    # Sitemap check
    candidate_sitemaps = list(dict.fromkeys([
        *sitemap_urls_found,
        f"{origin}/sitemap.xml",
        f"{origin}/sitemap_index.xml",
    ]))
    sitemap_present = False
    sitemap_url_count = 0
    discovered_from_sitemap: list[str] = []

    for sm_url in candidate_sitemaps[:4]:
        try:
            sm_safe = _assert_safe_resolved_host(sm_url)
            sm_resp = await http_client.get(
                sm_safe,
                follow_redirects=True,
                timeout=8.0,
                headers={"User-Agent": "KeywordStudio-SEOAudit/1.0"},
            )
            if sm_resp.status_code == 200 and "<" in sm_resp.text[:400]:
                root_xml = ET.fromstring(sm_resp.text[:2_000_000].encode("utf-8", errors="ignore"))
                locs = [
                    el.text.strip()
                    for el in root_xml.iter()
                    if el.tag.endswith("loc") and el.text and el.text.strip().startswith(("http://", "https://"))
                ]
                if locs:
                    sitemap_present = True
                    sitemap_url_count += len(locs)
                    discovered_from_sitemap.extend(locs[:20])
                    break
        except Exception:
            continue

    # llms.txt check
    llms_present = False
    llms_valid_basics = False
    try:
        llms_resp = await http_client.get(
            f"{origin}/llms.txt",
            follow_redirects=True,
            timeout=6.0,
            headers={"User-Agent": "KeywordStudio-SEOAudit/1.0"},
        )
        ctype = llms_resp.headers.get("content-type", "").lower()
        if llms_resp.status_code == 200 and "text/html" not in ctype:
            llms_present = True
            txt = llms_resp.text[:100_000]
            llms_valid_basics = bool(re.search(r"^#\s+\S+", txt, re.M)) and ("http" in txt or "](" in txt)
    except Exception:
        pass

    # 3. Bounded BFS Internal-Link Crawl
    await _progress("crawling", 45, f"Crawling up to {max_pages} pages on {domain}...")
    queue: deque[str] = deque([safe_url])
    for sm_link in discovered_from_sitemap[:max_pages]:
        sm_host = urlparse(sm_link).netloc.lower().removeprefix("www.")
        if sm_host == base_domain and sm_link not in queue:
            queue.append(sm_link)

    visited: set[str] = set()
    crawled_pages: list[PageAuditSnapshot] = []
    parsed_records: list[tuple[str, _SeoHtmlParser, dict[str, str], int]] = []
    crawl_truncated = False
    combined_body_parts: list[str] = []
    all_schema_types: list[str] = []
    invalid_jsonld_pages: list[str] = []
    heading_skip_pages: list[str] = []
    generic_anchor_pages: list[str] = []
    mixed_content_pages: list[str] = []
    http_link_pages: list[str] = []
    placeholder_pages: list[str] = []
    ai_directive_pages: list[str] = []
    templated_meta_pages: list[str] = []
    missing_dims_pages: list[str] = []
    lazy_hero_pages: list[str] = []
    missing_og_pages: list[str] = []
    missing_viewport_pages: list[str] = []
    missing_lang_pages: list[str] = []
    deep_dom_pages: list[str] = []
    large_html_pages: list[str] = []
    markdown_alt = False
    webmcp_found = False

    while queue and len(crawled_pages) < max_pages:
        target = queue.popleft()
        norm_target = target.split("#", 1)[0].rstrip("/") or target
        if norm_target in visited:
            continue
        parsed_t = urlparse(target)
        if not _is_path_allowed_for_star(robots_groups, parsed_t.path or "/"):
            continue
        visited.add(norm_target)

        try:
            _assert_safe_resolved_host(target)
            t0 = time.perf_counter()
            resp = await http_client.get(
                target,
                follow_redirects=True,
                timeout=12.0,
                headers={"User-Agent": "KeywordStudio-SEOAudit/1.0 (+https://keywordstudio.local)"},
            )
            elapsed_ms = int((time.perf_counter() - t0) * 1000)
            _validate_redirect_chain(resp)
        except Exception as exc:
            if not crawled_pages:
                raise ValueError(f"Could not reach '{target}': {exc}") from exc
            continue

        # Capture homepage transport security headers
        if len(crawled_pages) == 0:
            hdrs = {k.lower(): v for k, v in resp.headers.items()}
            transport.hsts_present = "strict-transport-security" in hdrs
            transport.csp_present = "content-security-policy" in hdrs
            transport.x_content_type_options_ok = hdrs.get("x-content-type-options", "").lower() == "nosniff"
            xfo = hdrs.get("x-frame-options", "").lower()
            csp_val = hdrs.get("content-security-policy", "").lower()
            transport.frame_protection_ok = bool(xfo in {"deny", "sameorigin"} or "frame-ancestors" in csp_val)
            transport.referrer_policy = hdrs.get("referrer-policy")

        ctype = resp.headers.get("content-type", "").lower()
        if resp.status_code in {403, 429, 503} and any(m in resp.text[:20_000].lower() for m in _CHALLENGE_MARKERS):
            limitations.append(f"Anti-bot / WAF challenge encountered at {target} (HTTP {resp.status_code}); results reflect accessible pages only.")
            crawl_truncated = True
            break
        if "text/html" not in ctype and "application/xhtml" not in ctype:
            continue

        raw_html = resp.text[:MAX_HTML_BYTES + 100_000]
        html_bytes = len(resp.content)
        parser = _SeoHtmlParser(str(resp.url))
        try:
            parser.feed(raw_html)
            parser.close()
        except Exception:
            pass

        if parser.has_markdown_alternate:
            markdown_alt = True
        if parser.webmcp_detected:
            webmcp_found = True

        visible_text = " ".join(" ".join(parser.visible_text_parts).split())
        combined_body_parts.append(visible_text[:6000])
        words = re.findall(r"\b\w+\b", visible_text)
        word_count = len(words)

        title = parser.titles[0] if parser.titles else ""
        desc = parser.meta_descriptions[0] if parser.meta_descriptions else ""
        canonical = parser.canonicals[0] if parser.canonicals else None
        h1s = [txt for lvl, txt in parser.headings if lvl == 1]

        x_robots = resp.headers.get("x-robots-tag", "").lower()
        robots_all = " ".join(parser.robots_directives) + " " + x_robots
        is_noindex = "noindex" in robots_all

        schema_types, invalid_jsonld = _extract_schema_types(parser.jsonld_blocks)
        all_schema_types.extend(schema_types)
        if invalid_jsonld > 0:
            invalid_jsonld_pages.append(str(resp.url))

        # Heading level skips
        levels = [lvl for lvl, _ in parser.headings]
        for idx in range(1, len(levels)):
            if levels[idx] - levels[idx - 1] > 1:
                heading_skip_pages.append(str(resp.url))
                break

        # Images analysis (content vs control vs dimensions)
        missing_alt = 0
        missing_dims = False
        for img_idx, img in enumerate(parser.images):
            is_tracking_pixel = img["width"] == "1" and img["height"] == "1"
            if is_tracking_pixel:
                continue
            if not img["has_alt_attr"] or (not img["in_control"] and not img["alt"].strip()):
                # Content image missing meaningful alt
                if not img["has_alt_attr"]:
                    missing_alt += 1
            if not img["width"] or not img["height"]:
                missing_dims = True
            if img_idx == 0 and img["loading"] == "lazy":
                lazy_hero_pages.append(str(resp.url))

        if missing_dims:
            missing_dims_pages.append(str(resp.url))

        # Links analysis & queue expansion
        internal_links = 0
        external_links = 0
        has_generic_anchor = False
        has_http_link = False
        for lnk in parser.links:
            href = lnk["href"]
            abs_u = lnk["abs_url"]
            if not href or href.startswith(("#", "javascript:", "data:", "mailto:", "tel:")):
                continue
            l_parsed = urlparse(abs_u)
            l_host = l_parsed.netloc.lower().removeprefix("www.")
            if l_host == base_domain:
                internal_links += 1
                clean_u = abs_u.split("#", 1)[0]
                if len(queue) < max_pages * 3 and (clean_u.rstrip("/") or clean_u) not in visited:
                    queue.append(clean_u)
            elif l_parsed.scheme in {"http", "https"}:
                external_links += 1

            if l_parsed.scheme == "http" and str(resp.url).startswith("https://"):
                has_http_link = True
            if lnk["text"].lower() in GENERIC_ANCHORS:
                has_generic_anchor = True

        if has_generic_anchor:
            generic_anchor_pages.append(str(resp.url))
        if has_http_link:
            http_link_pages.append(str(resp.url))
        if parser.mixed_content_urls:
            mixed_content_pages.append(str(resp.url))
        if _PLACEHOLDER_RE.search(visible_text):
            placeholder_pages.append(str(resp.url))
        if parser.hidden_directive_hits:
            ai_directive_pages.append(str(resp.url))
        if title and desc and (desc.lower().startswith(title.lower()[:24]) or _STOCK_CTA_RE.search(desc)):
            templated_meta_pages.append(str(resp.url))
        if not parser.og_title or not parser.og_image:
            missing_og_pages.append(str(resp.url))
        if not parser.has_viewport:
            missing_viewport_pages.append(str(resp.url))
        if not parser.html_lang:
            missing_lang_pages.append(str(resp.url))
        if parser.max_dom_depth > 32 or parser.max_children > 60:
            deep_dom_pages.append(str(resp.url))
        if html_bytes > MAX_HTML_BYTES:
            large_html_pages.append(str(resp.url))

        page_issues: list[str] = []
        if resp.status_code >= 400:
            page_issues.append(f"HTTP {resp.status_code}")
        if not title:
            page_issues.append("Missing title")
        elif len(title) < TITLE_MIN_CHARS:
            page_issues.append("Short title")
        elif len(title) > TITLE_MAX_CHARS:
            page_issues.append("Long title (>60)")
        if not desc:
            page_issues.append("Missing meta desc")
        elif len(desc) > META_DESC_MAX_CHARS:
            page_issues.append("Long meta desc (>160)")
        if len(h1s) == 0:
            page_issues.append("Missing H1")
        elif len(h1s) > 1:
            page_issues.append("Multiple H1s")
        if not canonical:
            page_issues.append("Missing canonical")
        if is_noindex:
            page_issues.append("Noindex")
        if word_count < THIN_CONTENT_WORDS:
            page_issues.append(f"Thin content ({word_count}w)")
        if missing_alt > 0:
            page_issues.append(f"{missing_alt} img missing alt")

        crawled_pages.append(
            PageAuditSnapshot(
                url=str(resp.url),
                status_code=resp.status_code,
                title=title[:140],
                title_length=len(title),
                meta_description=desc[:200],
                meta_description_length=len(desc),
                h1_count=len(h1s),
                h1_texts=[h[:120] for h in h1s[:3]],
                word_count=word_count,
                canonical_url=canonical,
                is_noindex=is_noindex,
                schema_types=schema_types,
                images_total=len(parser.images),
                images_missing_alt=missing_alt,
                internal_links_count=internal_links,
                external_links_count=external_links,
                response_time_ms=elapsed_ms,
                html_bytes=html_bytes,
                issues_count=len(page_issues),
                top_issues=page_issues[:5],
            )
        )
        parsed_records.append((str(resp.url), parser, {k.lower(): v for k, v in resp.headers.items()}, elapsed_ms))

    if queue and len(crawled_pages) >= max_pages:
        crawl_truncated = True
        limitations.append(f"Crawl capped at {max_pages} pages; site-wide counts reflect the sampled pages.")

    # 4. Deterministic 7-Category Scoring & Findings
    await _progress("checks", 68, "Evaluating 7 SEO audit categories and quality gates...")
    combined_text = "\n".join(combined_body_parts)
    business_type = _detect_business_type(crawled_pages, combined_text)
    inferred_name = business_name or (crawled_pages[0].title.split("|")[0].split("-")[0].strip() if crawled_pages and crawled_pages[0].title else domain)

    tech_findings: list[AuditFinding] = []
    tech_works: list[str] = []
    content_findings: list[AuditFinding] = []
    content_works: list[str] = []
    onpage_findings: list[AuditFinding] = []
    onpage_works: list[str] = []
    schema_findings: list[AuditFinding] = []
    schema_works: list[str] = []
    perf_findings: list[AuditFinding] = []
    perf_works: list[str] = []
    ai_findings: list[AuditFinding] = []
    ai_works: list[str] = []
    img_findings: list[AuditFinding] = []
    img_works: list[str] = []

    # --- Technical SEO (22%) ---
    tech_score = 100
    if not transport.https_enforced:
        tech_score -= 25
        tech_findings.append(AuditFinding(
            id="https-not-enforced", category="Technical SEO", title="Site not served over HTTPS",
            severity="Critical", description="Target URL resolved over plain HTTP instead of HTTPS.",
            recommendation="Configure TLS certificate and force HTTPS across all endpoints.",
            effort="Medium", surface="Hosting/DNS", verify_check="Confirm https:// returns 200 and http:// redirects with 301/308.",
        ))
    else:
        tech_works.append("Site served over HTTPS.")
    if transport.tls_valid is False:
        tech_score -= 25
        tech_findings.append(AuditFinding(
            id="tls-invalid", category="Technical SEO", title="TLS certificate failed verification",
            severity="Critical", description="SSL/TLS handshake failed trust or hostname verification.",
            recommendation="Renew or reissue a valid TLS certificate covering the audited host.",
            effort="Medium", surface="Hosting/DNS", verify_check="Run SSL check and confirm trusted chain without warnings.",
        ))
    elif transport.tls_valid is True:
        tech_works.append(f"Valid TLS certificate ({transport.tls_protocol or 'TLS'}).")
    if transport.http_redirects_to_https is False:
        tech_score -= 12
        tech_findings.append(AuditFinding(
            id="http-no-https-redirect", category="Technical SEO", title="HTTP does not redirect to HTTPS",
            severity="High", description="Plain http:// requests did not redirect to https://.",
            recommendation="Add a permanent 301/308 redirect from http:// to https://.",
            effort="Low", surface="Hosting/DNS", verify_check="Fetch http:// URL and verify 301/308 Location points to https://.",
        ))
    if not robots_present:
        tech_score -= 8
        tech_findings.append(AuditFinding(
            id="missing-robots-txt", category="Technical SEO", title="Missing /robots.txt",
            severity="Medium", description="No valid robots.txt file was found at the root origin.",
            recommendation="Publish a robots.txt file declaring crawl rules and Sitemap location.",
            effort="Low", surface="Codebase/CMS", verify_check="Confirm GET /robots.txt returns HTTP 200 text/plain.",
        ))
    else:
        tech_works.append("robots.txt is present and accessible.")
    if not sitemap_present:
        tech_score -= 10
        tech_findings.append(AuditFinding(
            id="missing-xml-sitemap", category="Technical SEO", title="No valid XML sitemap discovered",
            severity="High", description="Could not locate a valid XML sitemap via robots.txt or /sitemap.xml.",
            recommendation="Generate an XML sitemap listing canonical indexable URLs and reference it in robots.txt.",
            effort="Low", surface="Codebase/CMS", verify_check="Fetch /sitemap.xml and verify valid XML <urlset> with HTTP 200.",
        ))
    else:
        tech_works.append(f"XML sitemap discovered ({sitemap_url_count} URLs listed).")

    noindex_pages = [p.url for p in crawled_pages if p.is_noindex]
    if noindex_pages:
        sev = "Critical" if safe_url in noindex_pages or len(noindex_pages) == len(crawled_pages) else "Medium"
        tech_score -= 25 if sev == "Critical" else 8
        tech_findings.append(AuditFinding(
            id="noindex-detected", category="Technical SEO", title=f"Noindex directive found on {len(noindex_pages)} page(s)",
            severity=sev, description="Pages carry a robots noindex meta tag or X-Robots-Tag header.",
            recommendation="Verify whether noindex is intentional; remove it on pages meant to rank.",
            effort="Low", surface="Codebase/CMS", affected_urls=noindex_pages[:8],
            verify_check="Inspect page HTML <meta name='robots'> and response headers.",
        ))
    missing_canonicals = [p.url for p in crawled_pages if not p.canonical_url]
    if missing_canonicals:
        tech_score -= 8
        tech_findings.append(AuditFinding(
            id="missing-canonical", category="Technical SEO", title=f"Missing canonical tag on {len(missing_canonicals)} page(s)",
            severity="Medium", description="Pages lack <link rel='canonical'>, leaving preferred URL selection to search engines.",
            recommendation="Add self-referencing canonical link tags to every indexable HTML page.",
            effort="Low", surface="Codebase/CMS", affected_urls=missing_canonicals[:8],
            verify_check="Verify <link rel='canonical' href='...'> exists in <head>.",
        ))
    if not transport.hsts_present or not transport.x_content_type_options_ok:
        tech_score -= 5
        tech_findings.append(AuditFinding(
            id="security-headers-gaps", category="Technical SEO", title="Security header hardening gaps",
            severity="Low", description="Missing Strict-Transport-Security (HSTS) or X-Content-Type-Options: nosniff.",
            recommendation="Configure HSTS, X-Content-Type-Options: nosniff, and Referrer-Policy headers at the edge/server.",
            effort="Low", surface="Hosting/DNS", verify_check="Inspect HTTP response headers on homepage.",
        ))
    if mixed_content_pages:
        tech_score -= 10
        tech_findings.append(AuditFinding(
            id="mixed-content", category="Technical SEO", title=f"Mixed HTTP resources on {len(mixed_content_pages)} HTTPS page(s)",
            severity="High", description="HTTPS pages load scripts, images, or embeds over insecure http://.",
            recommendation="Update embedded resource URLs to https://.",
            effort="Low", surface="Codebase/CMS", affected_urls=mixed_content_pages[:8],
            verify_check="Verify zero http:// subresource requests in browser DevTools.",
        ))
    if missing_viewport_pages:
        tech_score -= 10
        tech_findings.append(AuditFinding(
            id="missing-viewport", category="Technical SEO", title=f"Missing mobile viewport meta on {len(missing_viewport_pages)} page(s)",
            severity="High", description="Pages lack <meta name='viewport'>, degrading mobile rendering.",
            recommendation="Add <meta name='viewport' content='width=device-width, initial-scale=1.0'>.",
            effort="Low", surface="Codebase/CMS", affected_urls=missing_viewport_pages[:8],
            verify_check="Inspect <head> for viewport meta tag.",
        ))

    # --- Content Quality (23%) ---
    content_score = 100
    thin_pages = [p.url for p in crawled_pages if p.word_count < THIN_CONTENT_WORDS]
    if thin_pages:
        ratio = len(thin_pages) / max(1, len(crawled_pages))
        content_score -= 22 if ratio > 0.5 else 12
        content_findings.append(AuditFinding(
            id="thin-content", category="Content Quality", title=f"Thin visible body copy (<{THIN_CONTENT_WORDS} words) on {len(thin_pages)} page(s)",
            severity="High" if ratio > 0.5 else "Medium",
            description="Pages fall below the 200-word thin-content floor, limiting topical depth and helpfulness.",
            recommendation="Expand core pages with concrete answers, proof points, FAQs, and service/product details.",
            effort="High", surface="Content/Copy", affected_urls=thin_pages[:8],
            verify_check="Re-crawl and verify core landing pages exceed 500-800 words.",
        ))
    else:
        content_works.append("All crawled pages exceed the 200-word baseline threshold.")
    if crawled_pages and crawled_pages[0].word_count < 500:
        content_score -= 8
        content_findings.append(AuditFinding(
            id="homepage-depth", category="Content Quality", title=f"Homepage copy is concise ({crawled_pages[0].word_count} words vs 500-word gate)",
            severity="Medium", description="Homepage visible text is below the 500-word quality gate for clear positioning.",
            recommendation="Add clear value-proposition copy, service overview blocks, and trust/proof elements.",
            effort="Medium", surface="Content/Copy", affected_urls=[crawled_pages[0].url],
            verify_check="Confirm homepage body text >= 500 words.",
        ))
    if placeholder_pages:
        content_score -= 20
        content_findings.append(AuditFinding(
            id="placeholder-text", category="Content Quality", title=f"Placeholder text ('lorem ipsum') found on {len(placeholder_pages)} page(s)",
            severity="Critical", description="Unfinished placeholder copy is live in visible page content.",
            recommendation="Replace all placeholder text with real, verified business copy immediately.",
            effort="Low", surface="Content/Copy", affected_urls=placeholder_pages[:8],
            verify_check="Search site HTML for 'lorem ipsum' and confirm zero matches.",
        ))
    if templated_meta_pages:
        content_score -= 8
        content_findings.append(AuditFinding(
            id="templated-metadata", category="Content Quality", title=f"Templated meta descriptions detected on {len(templated_meta_pages)} page(s)",
            severity="Medium", description="Descriptions echo the page title or end with a generic stock CTA.",
            recommendation="Write distinct, page-specific meta descriptions summarizing each page's unique offer.",
            effort="Medium", surface="Content/Copy", affected_urls=templated_meta_pages[:8],
            verify_check="Verify meta descriptions are unique and not title restatements.",
        ))

    # E-E-A-T heuristic checks from crawled text/links
    txt_lower = combined_text.lower()
    all_hrefs = " ".join(lnk["abs_url"].lower() for _, pr, _, _ in parsed_records for lnk in pr.links)
    has_contact = ("mailto:" in all_hrefs or "tel:" in all_hrefs or "contact" in all_hrefs)
    has_privacy = ("privacy" in all_hrefs)
    has_terms = ("terms" in all_hrefs)
    has_about = ("about" in all_hrefs)
    has_proof = any(w in txt_lower for w in ("testimonial", "review", "case study", "certified", "award", "years of experience"))

    eeat_signals: list[str] = []
    eeat_gaps: list[str] = []
    if has_contact:
        eeat_signals.append("Contact route or phone/email detected")
    else:
        eeat_gaps.append("No clear contact route, phone, or email link detected")
    if has_privacy:
        eeat_signals.append("Privacy policy link detected")
    else:
        eeat_gaps.append("Privacy policy link missing from crawled navigation/footer")
    if has_about:
        eeat_signals.append("About / company background route detected")
    else:
        eeat_gaps.append("No dedicated About / team page linked")
    if has_proof:
        eeat_signals.append("Social proof / credentials / case study signals present")
    else:
        eeat_gaps.append("Limited customer proof, reviews, or first-hand case studies")

    if not has_contact or not has_privacy:
        content_score -= 10
        content_findings.append(AuditFinding(
            id="eeat-trust-gaps", category="Content Quality", title="Missing core E-E-A-T trust pages/links",
            severity="High", description="Missing visible Contact or Privacy Policy links weakens Trustworthiness signals.",
            recommendation="Link Contact, About, Privacy Policy, and Terms clearly in site-wide footer navigation.",
            effort="Low", surface="Codebase/CMS", verify_check="Confirm footer links resolve to HTTP 200 trust pages.",
        ))

    # --- On-Page SEO (20%) ---
    onpage_score = 100
    missing_titles = [p.url for p in crawled_pages if p.title_length == 0]
    long_titles = [p.url for p in crawled_pages if p.title_length > TITLE_MAX_CHARS]
    short_titles = [p.url for p in crawled_pages if 0 < p.title_length < TITLE_MIN_CHARS]
    title_counts = Counter(p.title for p in crawled_pages if p.title)
    dup_titles = [t for t, c in title_counts.items() if c > 1]

    if missing_titles:
        onpage_score -= 22
        onpage_findings.append(AuditFinding(
            id="missing-title", category="On-Page SEO", title=f"Missing <title> tag on {len(missing_titles)} page(s)",
            severity="Critical", description="Pages have no HTML title tag.",
            recommendation="Add unique, keyword-relevant 30-60 character <title> tags to every page.",
            effort="Low", surface="Codebase/CMS", affected_urls=missing_titles[:8],
            verify_check="Inspect <title> in page HTML.",
        ))
    if dup_titles:
        onpage_score -= 12
        onpage_findings.append(AuditFinding(
            id="duplicate-titles", category="On-Page SEO", title=f"{len(dup_titles)} duplicate title tag(s) across crawled pages",
            severity="High", description="Multiple URLs share the exact same <title> tag, diluting relevance.",
            recommendation="Give every indexable URL a unique title reflecting its primary topic.",
            effort="Medium", surface="Content/Copy", evidence=", ".join(dup_titles[:4]),
            verify_check="Re-crawl and verify 0 duplicate titles.",
        ))
    if long_titles or short_titles:
        onpage_score -= 8
        onpage_findings.append(AuditFinding(
            id="title-length-heuristic", category="On-Page SEO",
            title=f"Title length outside 30-60 char heuristic ({len(short_titles)} short, {len(long_titles)} long)",
            severity="Medium", description="Titles shorter than 30 chars under-describe the topic; >60 chars may truncate in SERPs.",
            recommendation="Refine affected titles to 30-60 characters with the primary keyword near the front.",
            effort="Low", surface="Content/Copy", affected_urls=(short_titles + long_titles)[:8],
            verify_check="Check character length of updated <title> tags.",
        ))

    missing_descs = [p.url for p in crawled_pages if p.meta_description_length == 0]
    long_descs = [p.url for p in crawled_pages if p.meta_description_length > META_DESC_MAX_CHARS]
    if missing_descs:
        onpage_score -= 12
        onpage_findings.append(AuditFinding(
            id="missing-meta-description", category="On-Page SEO", title=f"Missing meta description on {len(missing_descs)} page(s)",
            severity="Medium", description="Pages omit <meta name='description'>, leaving search snippets entirely auto-generated.",
            recommendation="Add unique 120-160 character meta descriptions with a clear value proposition.",
            effort="Low", surface="Content/Copy", affected_urls=missing_descs[:8],
            verify_check="Inspect <meta name='description'> in <head>.",
        ))
    if long_descs:
        onpage_score -= 5
        onpage_findings.append(AuditFinding(
            id="long-meta-description", category="On-Page SEO", title=f"Meta description >160 chars on {len(long_descs)} page(s)",
            severity="Low", description="Descriptions longer than 160 characters may truncate in search snippets.",
            recommendation="Tighten descriptions to 120-160 characters.",
            effort="Low", surface="Content/Copy", affected_urls=long_descs[:8],
            verify_check="Check meta description character length.",
        ))

    missing_h1 = [p.url for p in crawled_pages if p.h1_count == 0]
    if missing_h1:
        onpage_score -= 14
        onpage_findings.append(AuditFinding(
            id="missing-h1", category="On-Page SEO", title=f"Missing H1 heading on {len(missing_h1)} page(s)",
            severity="High", description="No <h1> heading was found to clearly declare the page's main topic.",
            recommendation="Add one descriptive <h1> heading per page aligned with search intent.",
            effort="Low", surface="Codebase/CMS", affected_urls=missing_h1[:8],
            verify_check="Verify <h1> exists in main page body.",
        ))
    else:
        onpage_works.append("Every crawled page has an H1 heading.")
    if heading_skip_pages:
        onpage_score -= 4
        onpage_findings.append(AuditFinding(
            id="heading-level-skip", category="On-Page SEO", title=f"Heading hierarchy skips on {len(heading_skip_pages)} page(s)",
            severity="Low", description="Heading levels skip (e.g. H2 directly to H4), hurting accessibility and outline clarity.",
            recommendation="Use sequential heading levels (H1 -> H2 -> H3).",
            effort="Low", surface="Codebase/CMS", affected_urls=heading_skip_pages[:8],
            verify_check="Check heading outline order.",
        ))
    if generic_anchor_pages:
        onpage_score -= 5
        onpage_findings.append(AuditFinding(
            id="generic-anchor-text", category="On-Page SEO", title=f"Generic anchor text ('click here' / 'read more') on {len(generic_anchor_pages)} page(s)",
            severity="Low", description="Non-descriptive link text reduces topical context for users and crawlers.",
            recommendation="Replace generic links with descriptive keyword/topic anchor text.",
            effort="Low", surface="Content/Copy", affected_urls=generic_anchor_pages[:8],
            verify_check="Inspect anchor text of internal links.",
        ))
    if missing_og_pages:
        onpage_score -= 4
        onpage_findings.append(AuditFinding(
            id="missing-open-graph", category="On-Page SEO", title=f"Incomplete Open Graph tags on {len(missing_og_pages)} page(s)",
            severity="Low", description="Pages lack og:title or og:image for social and AI preview cards.",
            recommendation="Add og:title, og:description, og:image, and og:url in <head>.",
            effort="Low", surface="Codebase/CMS", affected_urls=missing_og_pages[:8],
            verify_check="Verify Open Graph meta tags in <head>.",
        ))

    # --- Schema / Structured Data (10%) ---
    schema_score = 100
    unique_schemas = list(dict.fromkeys(all_schema_types))
    if not unique_schemas:
        schema_score = 35
        schema_findings.append(AuditFinding(
            id="missing-jsonld-schema", category="Schema / Structured Data", title="No JSON-LD structured data detected",
            severity="High", description="None of the crawled pages contained valid JSON-LD Schema.org markup.",
            recommendation="Deploy Organization/LocalBusiness, WebSite, and page-specific schema (Service, Product, or Article) in JSON-LD.",
            effort="Low", surface="Codebase/CMS", verify_check="Validate homepage in Google Rich Results Test.",
        ))
    else:
        schema_works.append(f"Detected Schema.org types: {', '.join(unique_schemas[:8])}.")
    if invalid_jsonld_pages:
        schema_score -= 30
        schema_findings.append(AuditFinding(
            id="invalid-jsonld", category="Schema / Structured Data", title=f"Malformed JSON-LD on {len(invalid_jsonld_pages)} page(s)",
            severity="High", description="A <script type='application/ld+json'> block failed JSON parsing.",
            recommendation="Fix trailing commas, unescaped quotes, or syntax errors in JSON-LD blocks.",
            effort="Low", surface="Codebase/CMS", affected_urls=invalid_jsonld_pages[:8],
            verify_check="Parse JSON-LD cleanly and pass Schema Markup Validator.",
        ))
    if "HowTo" in unique_schemas:
        schema_score -= 10
        schema_findings.append(AuditFinding(
            id="deprecated-howto-schema", category="Schema / Structured Data", title="Deprecated HowTo schema detected",
            severity="Low", description="Google deprecated HowTo rich results in September 2023.",
            recommendation="Do not rely on HowTo schema for rich results; focus on Article/Guide markup.",
            effort="Low", surface="Codebase/CMS", verify_check="Review schema types.",
        ))
    if "FAQPage" in unique_schemas:
        schema_findings.append(AuditFinding(
            id="retired-faqpage-schema", category="Schema / Structured Data", title="FAQPage schema present (FAQ rich results retired)",
            severity="Info", description="Google retired FAQ rich results for all sites; existing FAQPage markup is harmless but no longer earns SERP rich snippets.",
            recommendation="Keep helpful visible FAQs on the page; no need to add new FAQPage schema for SERP features.",
            effort="Low", surface="Codebase/CMS", verify_check="Confirm visible Q&A content remains clear.",
        ))

    # --- Performance & Speed (10%) ---
    perf_score = 100
    avg_ttfb = round(
        sum(p.response_time_ms for p in crawled_pages if p.response_time_ms is not None)
        / max(1, sum(1 for p in crawled_pages if p.response_time_ms is not None))
    ) if crawled_pages else 0
    if avg_ttfb > 1500:
        perf_score -= 30
        perf_findings.append(AuditFinding(
            id="slow-server-response", category="Performance & Speed", title=f"Slow average HTML response time ({avg_ttfb} ms)",
            severity="High", description="Server response time exceeds 1.5s, hurting TTFB and LCP.",
            recommendation="Enable full-page caching/CDN edge caching and optimize backend queries.",
            effort="Medium", surface="Hosting/DNS", verify_check="Re-measure TTFB under 600ms.",
        ))
    elif avg_ttfb > 700:
        perf_score -= 15
        perf_findings.append(AuditFinding(
            id="moderate-server-response", category="Performance & Speed", title=f"Moderate HTML response time ({avg_ttfb} ms)",
            severity="Medium", description="TTFB is above 700ms; improving edge caching will boost Core Web Vitals (LCP/INP).",
            recommendation="Add CDN caching and preload critical fonts/hero assets.",
            effort="Medium", surface="Hosting/DNS", verify_check="Target TTFB < 500ms.",
        ))
    else:
        perf_works.append(f"Fast average HTML response time ({avg_ttfb} ms).")

    if large_html_pages:
        perf_score -= 20
        perf_findings.append(AuditFinding(
            id="html-over-2mb", category="Performance & Speed", title=f"HTML payload exceeds 2 MB on {len(large_html_pages)} page(s)",
            severity="High", description="Googlebot processes the first 2 MB of HTML; oversized documents risk truncation and slow parsing.",
            recommendation="Remove inline base64 blobs/large state payloads from SSR HTML.",
            effort="Medium", surface="Codebase/CMS", affected_urls=large_html_pages[:8],
            verify_check="Verify uncompressed HTML size < 2 MB.",
        ))
    if deep_dom_pages:
        perf_score -= 10
        perf_findings.append(AuditFinding(
            id="deep-or-wide-dom", category="Performance & Speed", title=f"Complex DOM depth/width on {len(deep_dom_pages)} page(s)",
            severity="Low", description="DOM exceeds Lighthouse guidance (>32 depth or >60 sibling children), increasing layout and INP cost.",
            recommendation="Flatten nested wrapper divs and paginate or virtualize long lists.",
            effort="Medium", surface="Codebase/CMS", affected_urls=deep_dom_pages[:8],
            verify_check="Check DOM node depth in Lighthouse.",
        ))
    limitations.append("Core Web Vitals field telemetry (CrUX/PSI) requires browser lab/field integration; Performance reflects server TTFB, HTML weight, DOM complexity, and image CLS signals.")

    # --- AI Search Readiness / GEO (10%) ---
    ai_score = 100
    blocked_search_bots = [
        bot for bot in ("OAI-SearchBot", "Claude-SearchBot", "PerplexityBot")
        if "Blocked" in ai_crawlers.get(bot, "")
    ]
    if blocked_search_bots:
        ai_score -= 30
        ai_findings.append(AuditFinding(
            id="ai-search-bots-blocked", category="AI Search Readiness",
            title=f"AI search crawlers blocked in robots.txt: {', '.join(blocked_search_bots)}",
            severity="High", description="Blocking AI search citation bots prevents your site from appearing in ChatGPT Search, Claude, and Perplexity citations.",
            recommendation="Allow OAI-SearchBot, Claude-SearchBot, and PerplexityBot in robots.txt (while optionally keeping training bots separate).",
            effort="Low", surface="Codebase/CMS", verify_check="Inspect /robots.txt directives.",
        ))
    else:
        ai_works.append("AI search citation bots are not blocked in robots.txt.")

    if not llms_present:
        ai_score -= 20
        ai_findings.append(AuditFinding(
            id="missing-llms-txt", category="AI Search Readiness", title="No /llms.txt discovery file found",
            severity="Medium", description="Publishing /llms.txt gives AI agents and LLM crawlers a clean, curated index of your key pages.",
            recommendation="Deploy the starter /llms.txt from the Fix Kit at the root domain.",
            effort="Low", surface="Codebase/CMS", verify_check="Confirm GET /llms.txt returns 200 text/markdown or text/plain.",
        ))
    elif llms_valid_basics:
        ai_works.append("/llms.txt is present and well-structured.")
    else:
        ai_score -= 10
        ai_findings.append(AuditFinding(
            id="llms-txt-incomplete", category="AI Search Readiness", title="/llms.txt exists but lacks standard Markdown heading/links",
            severity="Low", description="/llms.txt should start with an H1 site title and Markdown links to key resources.",
            recommendation="Update /llms.txt with an `# Title`, summary blockquote, and `##` link sections.",
            effort="Low", surface="Codebase/CMS", verify_check="Inspect /llms.txt formatting.",
        ))

    if ai_directive_pages:
        ai_score -= 20
        ai_findings.append(AuditFinding(
            id="hidden-ai-directives", category="AI Search Readiness", title=f"Hidden AI-directed instructions detected on {len(ai_directive_pages)} page(s)",
            severity="High", description="HTML comments or hidden blocks contain prompt-like directives aimed at AI assistants.",
            recommendation="Remove hidden prompt-injection text immediately to maintain search & AI integrity.",
            effort="Low", surface="Codebase/CMS", affected_urls=ai_directive_pages[:8],
            verify_check="Inspect HTML comments and hidden text.",
        ))
    if not markdown_alt and not webmcp_found:
        ai_score -= 5
        ai_findings.append(AuditFinding(
            id="agentic-discovery-opportunity", category="AI Search Readiness", title="No Markdown alternate or WebMCP agent hooks detected",
            severity="Info", description="Site does not yet expose `rel='alternate' type='text/markdown'` or declarative WebMCP tool attributes.",
            recommendation="Optional: expose Markdown endpoints for documentation/blog pages to improve agent ingestion.",
            effort="Medium", surface="Codebase/CMS", verify_check="Check <link rel='alternate' type='text/markdown'>.",
        ))

    # --- Images (5%) ---
    img_score = 100
    total_imgs = sum(p.images_total for p in crawled_pages)
    total_missing_alt = sum(p.images_missing_alt for p in crawled_pages)
    if total_imgs == 0:
        img_works.append("No broken image tags detected (0 images on sampled HTML).")
    elif total_missing_alt > 0:
        miss_ratio = total_missing_alt / max(1, total_imgs)
        img_score -= 35 if miss_ratio > 0.3 else 18
        img_findings.append(AuditFinding(
            id="images-missing-alt", category="Images",
            title=f"{total_missing_alt} of {total_imgs} images missing alt attributes",
            severity="Medium" if miss_ratio <= 0.3 else "High",
            description="Images without alt attributes harm accessibility and image search indexing.",
            recommendation="Add descriptive 10-125 char alt text to content images, and alt=\"\" on purely decorative icons.",
            effort="Low", surface="Codebase/CMS",
            verify_check="Confirm all content <img> elements include descriptive alt attributes.",
        ))
    else:
        img_works.append(f"All {total_imgs} sampled images carry alt attributes.")

    if missing_dims_pages:
        img_score -= 15
        img_findings.append(AuditFinding(
            id="images-missing-dimensions", category="Images",
            title=f"Images missing explicit width/height on {len(missing_dims_pages)} page(s)",
            severity="Medium", description="Omitting width and height attributes can cause Cumulative Layout Shift (CLS) while images load.",
            recommendation="Set explicit width and height attributes (or CSS aspect-ratio) on <img> tags.",
            effort="Low", surface="Codebase/CMS", affected_urls=missing_dims_pages[:8],
            verify_check="Inspect <img> tags for width and height attributes.",
        ))
    if lazy_hero_pages:
        img_score -= 15
        img_findings.append(AuditFinding(
            id="first-image-lazy-loaded", category="Images",
            title=f"First image uses loading='lazy' on {len(lazy_hero_pages)} page(s)",
            severity="Medium", description="Lazy-loading the first above-the-fold image delays Largest Contentful Paint (LCP).",
            recommendation="Remove loading='lazy' on hero/LCP images and consider fetchpriority='high'.",
            effort="Low", surface="Codebase/CMS", affected_urls=lazy_hero_pages[:8],
            verify_check="Confirm hero <img> loads eagerly.",
        ))

    def _clamp(val: int) -> int:
        return max(0, min(100, val))

    category_specs = [
        ("technical", "Technical SEO", 22, _clamp(tech_score), tech_works, tech_findings),
        ("content", "Content Quality", 23, _clamp(content_score), content_works, content_findings),
        ("on_page", "On-Page SEO", 20, _clamp(onpage_score), onpage_works, onpage_findings),
        ("schema", "Schema / Structured Data", 10, _clamp(schema_score), schema_works, schema_findings),
        ("performance", "Performance & Speed", 10, _clamp(perf_score), perf_works, perf_findings),
        ("ai_readiness", "AI Search Readiness", 10, _clamp(ai_score), ai_works, ai_findings),
        ("images", "Images", 5, _clamp(img_score), img_works, img_findings),
    ]

    categories = [
        AuditCategoryScore(
            key=k,
            name=name,
            weight=w,
            score=sc,
            weighted_points=round(sc * w / 100.0, 2),
            what_works=works,
            findings=finds,
        )
        for k, name, w, sc, works, finds in category_specs
    ]

    health_score = round(sum(c.weighted_points for c in categories))
    health_grade: str = (
        "Excellent" if health_score >= 85
        else "Good" if health_score >= 70
        else "Needs Work" if health_score >= 50
        else "Critical"
    )

    # E-E-A-T baseline
    exp_score = 72 if has_proof else 48
    expertise_score = 75 if (crawled_pages and max(p.word_count for p in crawled_pages) >= 600) else 52
    auth_score = 70 if (unique_schemas and has_about) else 45
    trust_score = 88 if (transport.https_enforced and has_contact and has_privacy) else 55
    overall_eeat = round(exp_score * 0.20 + expertise_score * 0.25 + auth_score * 0.25 + trust_score * 0.30)

    eeat = EeatScoreBreakdown(
        experience=exp_score,
        expertise=expertise_score,
        authoritativeness=auth_score,
        trustworthiness=trust_score,
        overall_eeat=overall_eeat,
        signals_found=eeat_signals,
        gaps=eeat_gaps,
    )

    # Keyword alignment (if target keywords from research run provided)
    matched_kws: list[str] = []
    missing_kws: list[str] = []
    kw_recs: list[str] = []
    if target_keywords:
        search_corpus = (
            " ".join(f"{p.title} {' '.join(p.h1_texts)} {p.meta_description}" for p in crawled_pages)
            + " "
            + combined_text
        ).lower()
        for kw in target_keywords[:30]:
            cleaned = kw.strip()
            if not cleaned:
                continue
            if cleaned.lower() in search_corpus:
                matched_kws.append(cleaned)
            else:
                missing_kws.append(cleaned)
        if missing_kws:
            kw_recs.append(
                f"{len(missing_kws)} target keyword(s) from your research run were not found on the crawled pages; assign them to dedicated landing pages or blog guides."
            )
        if matched_kws:
            kw_recs.append(
                f"{len(matched_kws)} target keyword(s) already appear across your site's titles, headings, or body copy."
            )

    # Action Plan deterministic baseline
    all_findings = [f for cat in categories for f in cat.findings]
    sev_rank = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3, "Info": 4}
    all_findings.sort(key=lambda f: sev_rank.get(f.severity, 5))

    action_plan: list[ActionPlanItem] = []
    for f in all_findings[:12]:
        if f.severity in {"Critical", "High"} and f.effort == "Low":
            phase = "Quick Wins (Days 1-7)"
            impact = "High"
        elif f.severity in {"Critical", "High"}:
            phase = "High-Impact Fixes (Weeks 2-3)"
            impact = "High"
        elif f.severity == "Medium":
            phase = "Content & Authority (Month 2)"
            impact = "Medium"
        else:
            phase = "Monitoring & Iteration"
            impact = "Low"
        action_plan.append(
            ActionPlanItem(
                priority=f.severity,
                phase=phase,  # type: ignore[arg-type]
                title=f.title,
                surface=f.surface,
                effort=f.effort,
                impact=impact,  # type: ignore[arg-type]
                action=f.recommendation,
                verify_check=f.verify_check or "Re-run SEO Audit to verify resolution.",
            )
        )

    fix_kit = _build_fix_kit(
        domain=domain,
        base_url=safe_url,
        business_name=inferred_name,
        business_type=business_type,
        pages=crawled_pages,
        robots_content=robots_content,
        llms_present=llms_present,
        ai_crawlers=ai_crawlers,
        schema_types=unique_schemas,
    )

    top_blocker = all_findings[0].title if all_findings else "Continue publishing authoritative, intent-aligned content"
    verdict = (
        f"{inferred_name} ({domain}) scored {health_score}/100 ({health_grade}) across {len(crawled_pages)} crawled page(s) "
        f"as a detected {business_type} site. "
        + (
            f"Priority focus should be resolving {sum(1 for f in all_findings if f.severity in {'Critical', 'High'})} Critical/High issue(s), starting with '{top_blocker}'."
            if any(f.severity in {"Critical", "High"} for f in all_findings)
            else "Core technical foundations are solid; focus on content depth, schema coverage, and AI search discoverability."
        )
    )

    ai_readiness = AiReadinessAuditSummary(
        robots_txt_present=robots_present,
        sitemap_present=sitemap_present,
        sitemap_urls_count=sitemap_url_count,
        llms_txt_present=llms_present,
        llms_txt_valid_basics=llms_valid_basics,
        markdown_alternate_present=markdown_alt,
        webmcp_detected=webmcp_found,
        ai_crawlers=ai_crawlers,
        citability_notes=[
            f"Detected {len(unique_schemas)} Schema.org type(s) across crawled pages." if unique_schemas else "No JSON-LD structured data detected for entity grounding.",
            "/llms.txt is active for AI agent discovery." if llms_present else "Add /llms.txt to improve AI assistant discovery and summarization.",
        ],
    )

    return {
        "url": safe_url,
        "domain": domain,
        "business_name": inferred_name,
        "health_score": health_score,
        "health_grade": health_grade,
        "business_type": business_type,
        "executive_verdict": verdict,
        "biggest_lever": top_blocker,
        "pages_crawled": len(crawled_pages),
        "crawl_truncated": crawl_truncated,
        "categories": categories,
        "pages": crawled_pages,
        "transport": transport,
        "ai_readiness": ai_readiness,
        "eeat": eeat,
        "keyword_alignment": KeywordAlignmentSummary(
            matched_keywords=matched_kws,
            missing_keywords=missing_kws,
            recommendations=kw_recs,
        ),
        "action_plan": action_plan,
        "fix_kit": fix_kit,
        "limitations": limitations,
        "combined_text_sample": combined_text[:8000],
    }
