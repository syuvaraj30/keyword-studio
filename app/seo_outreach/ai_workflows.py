"""Separate structured Gemini AI workflows with JSON validation & retry logic for Stage 3."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
import re
from typing import Any, Callable, Optional, Protocol, TypeVar
from urllib.parse import quote_plus, urlparse
from uuid import UUID, uuid4

import httpx
from pydantic import BaseModel, Field

from app.config import Settings
from app.llm_clustering import GeminiKeywordClient
from app.seo_outreach.models import (
    ANCHOR_TYPES,
    CONTENT_FORMATS,
    OPPORTUNITY_CATEGORIES,
    AnchorStrategyItem,
    BacklinkCampaignProfile,
    BacklinkProspect,
    CompetitorIntelRecord,
    ContentAssetRecord,
    DataProvenanceTag,
    OutreachLifecycleStatus,
    QualityRubricBreakdown,
    WebsiteQualityAssessment,
)
from app.seo_outreach.service import inspect_target_site, validate_public_http_url
from app.website_builder.media import build_theme_svg_data_uri
from app.website_builder.taste_skill import select_design_tokens

logger = logging.getLogger(__name__)

TModel = TypeVar("TModel", bound=BaseModel)


# ---------------------------------------------------------------------------
# Strict Structured Output Schemas for Each Gemini Workflow
# ---------------------------------------------------------------------------


class _LLMBusinessProfileResp(BaseModel):
    business_category: str
    seo_positioning_summary: str
    ideal_publisher_types: list[str] = Field(default_factory=list)
    value_angles_for_outreach: list[str] = Field(default_factory=list)


class _LLMProspectDraft(BaseModel):
    website_name: str
    website_url: str
    discovery_query: str
    opportunity_category: str
    description: str
    relevance_to_industry: str
    suggested_backlink_type: str
    publishing_method: str
    reason_for_recommendation: str
    estimated_opportunity_score: int = Field(ge=1, le=100)


class _LLMProspectDiscoveryResp(BaseModel):
    prospects: list[_LLMProspectDraft] = Field(default_factory=list)


class _LLMQualityAssessmentResp(BaseModel):
    industry_relevance: int = Field(ge=0, le=25)
    organic_visibility: int = Field(ge=0, le=20)
    estimated_authority: int = Field(ge=0, le=15)
    content_quality: int = Field(ge=0, le=15)
    editorial_quality: int = Field(ge=0, le=10)
    spam_risk: int = Field(ge=0, le=10)
    indexability_indicators: int = Field(ge=0, le=5)
    estimated_domain_authority: int = Field(ge=1, le=99)
    estimated_monthly_traffic: str
    reasoning: str


class _LLMCompetitorItem(BaseModel):
    competitor_url: str
    competitor_name: str
    positioning_summary: str
    relevant_content_categories: list[str] = Field(default_factory=list)
    backlink_opportunity_searches: list[str] = Field(default_factory=list)
    shared_opportunity_suggestions: list[str] = Field(default_factory=list)
    recommended_client_actions: list[str] = Field(default_factory=list)


class _LLMCompetitorResp(BaseModel):
    competitors: list[_LLMCompetitorItem] = Field(default_factory=list)


class _LLMAnchorDraft(BaseModel):
    target_landing_page: str
    anchor_text: str
    anchor_type: str
    keyword_focus: str
    rationale: str


class _LLMAnchorStrategyResp(BaseModel):
    anchors: list[_LLMAnchorDraft] = Field(default_factory=list)


class _LLMContentStudioResp(BaseModel):
    headline: str
    body_content: str
    short_bio: str
    suggested_anchor_text: str
    destination_url: str
    meta_description: str
    image_prompt: str
    image_caption: str
    alt_text: str
    publishing_instructions: str
    quality_evaluation_notes: str


class _LLMOutreachEmailResp(BaseModel):
    email_subject: str
    email_body: str


class Stage3AIEngineProtocol(Protocol):
    async def generate_structured(
        self,
        *,
        system_instruction: str,
        prompt_text: str,
        schema_cls: type[TModel],
        temperature: float = 0.25,
    ) -> TModel: ...


class GeminiStage3Engine:
    """Runs structured Stage 3 AI workflows on the user's connected Gemini client with JSON validation & retry."""

    def __init__(self, api_key: str, settings: Optional[Settings] = None) -> None:
        self.settings = settings or Settings()
        self._client = GeminiKeywordClient(api_key=api_key, settings=self.settings)

    async def generate_structured(
        self,
        *,
        system_instruction: str,
        prompt_text: str,
        schema_cls: type[TModel],
        temperature: float = 0.25,
    ) -> TModel:
        schema = schema_cls.model_json_schema()
        last_err: Optional[Exception] = None
        for attempt in range(2):
            extra = (
                "\n\nPREVIOUS OUTPUT FAILED JSON SCHEMA VALIDATION. Return strictly valid JSON only."
                if attempt > 0
                else ""
            )
            try:
                interaction = await self._client._create_with_fallback(
                    primary_model=self.settings.gemini_model,
                    input_text=f"{prompt_text}{extra}",
                    system_instruction=system_instruction,
                    temperature=temperature,
                    schema=schema,
                )
                if not interaction.output_text:
                    raise ValueError("Empty Gemini output text")
                return schema_cls.model_validate_json(interaction.output_text)
            except Exception as exc:
                last_err = exc
                logger.warning("Stage 3 Gemini attempt %d failed (%s)", attempt + 1, exc)
        if last_err is not None:
            raise last_err
        raise RuntimeError("Stage 3 Gemini structured workflow failed")


async def _run_with_fallback(
    engine: Optional[Stage3AIEngineProtocol],
    *,
    system_instruction: str,
    prompt_text: str,
    schema_cls: type[TModel],
    fallback_fn: Callable[[], TModel],
    temperature: float = 0.25,
) -> TModel:
    if engine is None:
        return fallback_fn()
    try:
        return await engine.generate_structured(
            system_instruction=system_instruction,
            prompt_text=prompt_text,
            schema_cls=schema_cls,
            temperature=temperature,
        )
    except Exception as exc:
        logger.warning("Falling back deterministically after Gemini error: %s", exc)
        return fallback_fn()


# ---------------------------------------------------------------------------
# 1. Business Analysis Workflow
# ---------------------------------------------------------------------------


async def analyze_business_profile_ai(
    *,
    profile: BacklinkCampaignProfile,
    engine: Optional[Stage3AIEngineProtocol],
) -> BacklinkCampaignProfile:
    def _fallback() -> _LLMBusinessProfileResp:
        cat = profile.business_category or (
            profile.products_services[0] if profile.products_services else "Local & Specialty Business"
        )
        return _LLMBusinessProfileResp(
            business_category=cat,
            seo_positioning_summary=(
                f"{profile.business_name} operates in {profile.target_country}, serving customers seeking "
                f"{', '.join(profile.products_services[:3]) or cat}."
            ),
            ideal_publisher_types=[
                f"{cat} trade directories",
                "Local business & regional commerce guides",
                f"Consumer lifestyle & {cat.lower()} blogs",
                "Supplier & chamber of commerce directories",
            ],
            value_angles_for_outreach=[
                f"Practical buyer guides for {profile.target_keywords[0] if profile.target_keywords else cat}",
                f"Regional sourcing & selection insights in {profile.target_country}",
                "How-to checklists and visual comparison resources",
            ],
        )

    parsed = await _run_with_fallback(
        engine,
        system_instruction=(
            "You are a senior SEO strategist analyzing a client business for white-hat backlink outreach. "
            "Ground all insights strictly in the supplied facts. Never invent certifications, years in business, or awards."
        ),
        prompt_text=(
            f"Analyze this business strictly using the provided fields:\n"
            f"Business Name: {profile.business_name}\nWebsite: {profile.website_url}\n"
            f"Category hint: {profile.business_category}\nDescription: {profile.business_description}\n"
            f"Products/Services: {', '.join(profile.products_services)}\nCountry: {profile.target_country}\n"
            f"Target Keywords: {', '.join(profile.target_keywords[:12])}\n"
            f"Landing Pages: {', '.join(profile.target_landing_pages[:8])}\n"
            f"Competitors: {', '.join(profile.competitors[:6])}"
        ),
        schema_cls=_LLMBusinessProfileResp,
        fallback_fn=_fallback,
    )
    if not profile.business_category:
        profile.business_category = parsed.business_category
    profile.seo_positioning_summary = parsed.seo_positioning_summary
    profile.ideal_publisher_types = parsed.ideal_publisher_types
    profile.value_angles_for_outreach = parsed.value_angles_for_outreach
    profile.updated_at = datetime.now(timezone.utc)
    return profile


# ---------------------------------------------------------------------------
# 2. Prospect Discovery (Live Serper Web Search + AI-Suggested Fallback)
# ---------------------------------------------------------------------------


def _normalize_pub_method(raw: str) -> str:
    val = (raw or "").lower()
    if "wordpress" in val:
        return "WordPress publishing"
    if "api" in val:
        return "Authorized API"
    if "email" in val or "outreach" in val or "pitch" in val:
        return "Email outreach"
    return "Manual"


async def discover_backlink_prospects(
    *,
    campaign: BacklinkCampaignProfile,
    categories: list[str],
    custom_seed_urls: list[str],
    max_prospects: int,
    use_live_search: bool,
    settings: Settings,
    http_client: Optional[httpx.AsyncClient],
    engine: Optional[Stage3AIEngineProtocol],
) -> list[BacklinkProspect]:
    selected_cats = [c for c in categories if c in OPPORTUNITY_CATEGORIES] or list(OPPORTUNITY_CATEGORIES[:6])
    prospects: list[BacklinkProspect] = []
    seen_urls: set[str] = set()

    # 1. User-supplied custom seed URLs first (100% real user records)
    for raw_u in custom_seed_urls:
        try:
            clean_u = validate_public_http_url(raw_u)
        except ValueError:
            continue
        if clean_u.lower() in seen_urls:
            continue
        seen_urls.add(clean_u.lower())
        info = await inspect_target_site(clean_u, http_client=http_client)
        prospects.append(
            BacklinkProspect(
                campaign_id=campaign.campaign_id,
                agency_id=campaign.agency_id,
                client_id=campaign.client_id,
                website_name=info["site_title"] or info["domain"],
                website_url=clean_u,
                discovery_query="User provided URL",
                opportunity_category=selected_cats[0],
                description=info["site_description"] or f"User-supplied outreach target ({info['domain']}).",
                relevance_to_industry=f"Directly added by operator for {campaign.business_category or campaign.business_name}.",
                suggested_backlink_type="Editorial / Profile Backlink",
                publishing_method="Manual",
                reason_for_recommendation="Explicitly targeted by campaign manager.",
                estimated_opportunity_score=72,
                discovery_source="USER_ADDED",
                discovered_verified=True,
                data_origin=DataProvenanceTag.REAL_RECORD,
            )
        )

    # 2. Optional live web search via SERPER_API_KEY (never claims AI guesses are live!)
    if use_live_search and settings.serper_api_key and http_client is not None:
        main_kw = campaign.target_keywords[0] if campaign.target_keywords else (campaign.business_category or campaign.business_name)
        queries = [
            (selected_cats[0], f'"{main_kw}" {campaign.target_country} directory'),
            (selected_cats[min(1, len(selected_cats) - 1)], f'"{campaign.business_category or main_kw}" "write for us" OR "guest post"'),
        ]
        for cat_label, q in queries:
            try:
                resp = await http_client.post(
                    f"{settings.serper_base_url.rstrip('/')}/search",
                    json={"q": q, "gl": campaign.target_country.lower()[:2] or "in", "num": 6},
                    headers={"X-API-KEY": settings.serper_api_key, "Content-Type": "application/json"},
                    timeout=8.0,
                )
                resp.raise_for_status()
                for org in resp.json().get("organic") or []:
                    link = org.get("link") or ""
                    title = org.get("title") or ""
                    snippet = org.get("snippet") or ""
                    if not link or link.lower() in seen_urls:
                        continue
                    try:
                        valid_link = validate_public_http_url(link)
                    except ValueError:
                        continue
                    seen_urls.add(valid_link.lower())
                    prospects.append(
                        BacklinkProspect(
                            campaign_id=campaign.campaign_id,
                            agency_id=campaign.agency_id,
                            client_id=campaign.client_id,
                            website_name=title[:90] or urlparse(valid_link).netloc,
                            website_url=valid_link,
                            discovery_query=q,
                            opportunity_category=cat_label,
                            description=snippet[:260] or "Discovered via live Serper web search.",
                            relevance_to_industry=f"Returned for live query on {main_kw} ({campaign.target_country}).",
                            suggested_backlink_type="Contextual / Directory Citation",
                            publishing_method="Email outreach" if "write for us" in q else "Manual",
                            reason_for_recommendation="Live SERP organic match for campaign keywords.",
                            estimated_opportunity_score=74,
                            discovery_source="LIVE_SEARCH",
                            discovered_verified=True,
                            data_origin=DataProvenanceTag.REAL_RECORD,
                        )
                    )
                    if len(prospects) >= max_prospects:
                        break
            except Exception as exc:
                logger.warning("Serper prospect discovery query failed (%s): %s", q, exc)

    # 3. AI-Suggested Prospects (strictly labeled AI_SUGGESTED, discovered_verified=False)
    remaining = max(0, max_prospects - len(prospects))
    if remaining > 0:
        kw_sample = ", ".join(campaign.target_keywords[:8]) or campaign.business_category or campaign.business_name

        def _fallback_prospects() -> _LLMProspectDiscoveryResp:
            cat_defaults = [
                ("Business directories", "IndiaMART Business Directory", "https://www.indiamart.com", "Verified B2B & retail catalog profile with website citation."),
                ("Local directories", "Justdial Local Business Listings", "https://www.justdial.com", "High-intent regional directory for local consumer search."),
                ("Industry blogs", "Medium Industry Editorial", "https://medium.com", "Long-form story publishing with contextual anchor links."),
                ("Social publishing platforms", "LinkedIn Company & Articles", "https://www.linkedin.com", "Professional company page & long-form thought leadership articles."),
                ("Resource pages", f"{campaign.business_category or 'Industry'} Buyer Resource Roundups", f"https://www.google.com/search?q={quote_plus(f'{kw_sample} resources')}", "Targeted Google discovery query to find curated industry resource links."),
                ("Guest posting websites", f"{campaign.business_category or 'Lifestyle'} Guest Editorial Query", f"https://www.google.com/search?q={quote_plus(f'{campaign.business_category or campaign.business_name} write for us')}", "Search query to locate editorial publications accepting expert guest posts."),
                ("Forums and communities", "Reddit Industry Discussions", "https://www.reddit.com", "Topic-focused community participation and helpful resource answers."),
                ("Digital PR opportunities", "Regional Press & Founder Q&A", f"https://www.google.com/search?q={quote_plus(f'{campaign.target_country} {campaign.business_category} interview')}", "Digital PR search query for brand features and commentary."),
            ]
            drafts: list[_LLMProspectDraft] = []
            for idx in range(remaining):
                cat_choice = selected_cats[idx % len(selected_cats)]
                base_cat, name, url, desc = cat_defaults[idx % len(cat_defaults)]
                drafts.append(
                    _LLMProspectDraft(
                        website_name=name if idx < len(cat_defaults) else f"{cat_choice} Target #{idx + 1}",
                        website_url=url,
                        discovery_query=f"{campaign.business_category or campaign.business_name} {cat_choice.lower()} {campaign.target_country}",
                        opportunity_category=cat_choice if cat_choice in selected_cats else base_cat,
                        description=desc,
                        relevance_to_industry=f"Supports {kw_sample} visibility in {campaign.target_country}.",
                        suggested_backlink_type="Profile / Contextual Editorial Link",
                        publishing_method="Email outreach" if "blog" in cat_choice.lower() or "pr" in cat_choice.lower() else "Manual",
                        reason_for_recommendation=f"Matches {cat_choice} channel strategy for {campaign.business_name}.",
                        estimated_opportunity_score=max(48, 82 - idx * 3),
                    )
                )
            return _LLMProspectDiscoveryResp(prospects=drafts)

        ai_resp = await _run_with_fallback(
            engine,
            system_instruction=(
                "You are an SEO prospect researcher. Generate AI-suggested backlink opportunities tailored to the client's "
                "country, category, and keywords. Never claim a prospect was crawled/verified. When unsure of an exact third-party URL, "
                "provide a legitimate well-known platform homepage OR a Google Search discovery query URL (`https://www.google.com/search?q=...`)."
            ),
            prompt_text=(
                f"Generate {remaining} backlink prospect suggestions across categories: {', '.join(selected_cats)}.\n"
                f"Client: {campaign.business_name} ({campaign.website_url})\nCategory: {campaign.business_category}\n"
                f"Country: {campaign.target_country}\nKeywords: {kw_sample}\n"
                f"Competitors: {', '.join(campaign.competitors[:5])}"
            ),
            schema_cls=_LLMProspectDiscoveryResp,
            fallback_fn=_fallback_prospects,
            temperature=0.3,
        )

        for draft in ai_resp.prospects[:remaining]:
            try:
                safe_url = validate_public_http_url(draft.website_url)
            except ValueError:
                safe_url = f"https://www.google.com/search?q={quote_plus(draft.discovery_query or draft.website_name)}"
            if safe_url.lower() in seen_urls and "google.com/search" not in safe_url:
                continue
            seen_urls.add(safe_url.lower())
            cat_val = draft.opportunity_category if draft.opportunity_category in OPPORTUNITY_CATEGORIES else selected_cats[0]
            prospects.append(
                BacklinkProspect(
                    campaign_id=campaign.campaign_id,
                    agency_id=campaign.agency_id,
                    client_id=campaign.client_id,
                    website_name=draft.website_name,
                    website_url=safe_url,
                    discovery_query=draft.discovery_query,
                    opportunity_category=cat_val,
                    description=draft.description,
                    relevance_to_industry=draft.relevance_to_industry,
                    suggested_backlink_type=draft.suggested_backlink_type,
                    publishing_method=_normalize_pub_method(draft.publishing_method),  # type: ignore[arg-type]
                    reason_for_recommendation=draft.reason_for_recommendation,
                    estimated_opportunity_score=draft.estimated_opportunity_score,
                    discovery_source="AI_SUGGESTED",
                    discovered_verified=False,
                    data_origin=DataProvenanceTag.AI_SUGGESTED,
                )
            )

    return prospects


# ---------------------------------------------------------------------------
# 3. Website Quality Assessment (100-Pt Rubric — DEMO / AI-ESTIMATED)
# ---------------------------------------------------------------------------


def _classify_total_score(total: int) -> str:
    if total >= 80:
        return "High priority"
    if total >= 60:
        return "Potential"
    if total >= 40:
        return "Review required"
    return "Low priority"


async def assess_prospect_quality(
    *,
    campaign: BacklinkCampaignProfile,
    prospect: BacklinkProspect,
    http_client: Optional[httpx.AsyncClient],
    engine: Optional[Stage3AIEngineProtocol],
) -> WebsiteQualityAssessment:
    live_evidence_used = False
    evidence_note = "Evaluated via AI estimation only (no live crawl evidence)."
    is_search_url = "google.com/search" in prospect.website_url.lower()

    if not is_search_url and http_client is not None:
        info = await inspect_target_site(prospect.website_url, http_client=http_client)
        if info.get("site_title") and info["site_title"] != info["domain"]:
            live_evidence_used = True
            evidence_note = f"Live page check observed title '{info['site_title']}' on {info['domain']}."

    def _fallback_assess() -> _LLMQualityAssessmentResp:
        rel = 21 if prospect.opportunity_category in ("Industry blogs", "Business directories", "Local directories", "Industry directories") else 18
        vis = 16 if live_evidence_used else 13
        auth = 12 if "linkedin" in prospect.website_url or "medium" in prospect.website_url or "indiamart" in prospect.website_url else 10
        cont = 12
        edit = 8
        spam = 8
        idx_s = 4
        total = rel + vis + auth + cont + edit + spam + idx_s
        return _LLMQualityAssessmentResp(
            industry_relevance=rel,
            organic_visibility=vis,
            estimated_authority=auth,
            content_quality=cont,
            editorial_quality=edit,
            spam_risk=spam,
            indexability_indicators=idx_s,
            estimated_domain_authority=min(88, max(22, total - 15)),
            estimated_monthly_traffic="15K–80K visits/mo (DEMO estimate)",
            reasoning=(
                f"DEMO / AI-ESTIMATED evaluation for {prospect.website_name}: scores {rel}/25 on relevance to "
                f"{campaign.business_category or campaign.business_name} and {spam}/10 for clean editorial profile."
            ),
        )

    parsed = await _run_with_fallback(
        engine,
        system_instruction=(
            "Evaluate a candidate backlink prospect using the exact 100-point rubric: "
            "industry_relevance (0-25), organic_visibility (0-20), estimated_authority (0-15), "
            "content_quality (0-15), editorial_quality (0-10), spam_risk safety (0-10 where 10=lowest risk), "
            "indexability_indicators (0-5). These are DEMO/AI-estimated metrics; never claim verified Ahrefs/Semrush data."
        ),
        prompt_text=(
            f"Client Industry: {campaign.business_category} ({campaign.target_country})\n"
            f"Prospect: {prospect.website_name} ({prospect.website_url})\nCategory: {prospect.opportunity_category}\n"
            f"Evidence Note: {evidence_note}\nDescription: {prospect.description}"
        ),
        schema_cls=_LLMQualityAssessmentResp,
        fallback_fn=_fallback_assess,
    )

    rubric = QualityRubricBreakdown(
        industry_relevance=parsed.industry_relevance,
        organic_visibility=parsed.organic_visibility,
        estimated_authority=parsed.estimated_authority,
        content_quality=parsed.content_quality,
        editorial_quality=parsed.editorial_quality,
        spam_risk=parsed.spam_risk,
        indexability_indicators=parsed.indexability_indicators,
    )
    total = (
        rubric.industry_relevance
        + rubric.organic_visibility
        + rubric.estimated_authority
        + rubric.content_quality
        + rubric.editorial_quality
        + rubric.spam_risk
        + rubric.indexability_indicators
    )

    return WebsiteQualityAssessment(
        prospect_id=prospect.prospect_id,
        campaign_id=campaign.campaign_id,
        is_demo_estimate=True,
        estimate_label="DEMO / AI-ESTIMATED",
        rubric=rubric,
        total_score=total,
        classification=_classify_total_score(total),  # type: ignore[arg-type]
        estimated_domain_authority=parsed.estimated_domain_authority,
        estimated_monthly_traffic=parsed.estimated_monthly_traffic,
        reasoning=parsed.reasoning,
        live_evidence_used=live_evidence_used,
        supporting_evidence=evidence_note,
    )


# ---------------------------------------------------------------------------
# 4. Competitor Backlink Intelligence
# ---------------------------------------------------------------------------


async def analyze_competitors_ai(
    *,
    campaign: BacklinkCampaignProfile,
    competitor_urls: list[str],
    engine: Optional[Stage3AIEngineProtocol],
) -> list[CompetitorIntelRecord]:
    cleaned_urls = []
    for u in competitor_urls:
        try:
            cleaned_urls.append(validate_public_http_url(u))
        except ValueError:
            continue
    if not cleaned_urls:
        return []

    def _fallback_comps() -> _LLMCompetitorResp:
        items = []
        cat = campaign.business_category or "industry"
        for url in cleaned_urls:
            dom = urlparse(url).netloc
            brand = dom.split(".")[0].capitalize()
            items.append(
                _LLMCompetitorItem(
                    competitor_url=url,
                    competitor_name=brand,
                    positioning_summary=f"Regional competitor in {cat} competing for overlapping commercial search terms in {campaign.target_country}.",
                    relevant_content_categories=[f"{cat} buyer guides", "Seasonal lookbooks & comparisons", "Local store & brand directories"],
                    backlink_opportunity_searches=[f'"{brand}" interview OR feature', f'"{brand}" site:medium.com OR site:youtube.com', f'"{cat}" "stockists" OR "directory" {campaign.target_country}'],
                    shared_opportunity_suggestions=[
                        "National & city trade directories",
                        f"Editorial gift & shopping roundups in {campaign.target_country}",
                        "Community Q&A and buyer guides",
                    ],
                    recommended_client_actions=[
                        f"Pitch original visual & sizing guides where {brand}-like brands get featured.",
                        "Submit verified business listings across overlapping regional directories.",
                    ],
                )
            )
        return _LLMCompetitorResp(competitors=items)

    parsed = await _run_with_fallback(
        engine,
        system_instruction=(
            "You are a competitive SEO strategist. Analyze the listed competitor websites strictly as AI-generated opportunity "
            "suggestions. NEVER fabricate actual backlink counts, referring domain totals, or Ahrefs/Semrush metrics."
        ),
        prompt_text=(
            f"Client: {campaign.business_name} ({campaign.website_url}), Category: {campaign.business_category}, Country: {campaign.target_country}.\n"
            f"Competitors to analyze: {', '.join(cleaned_urls)}\nKeywords: {', '.join(campaign.target_keywords[:10])}"
        ),
        schema_cls=_LLMCompetitorResp,
        fallback_fn=_fallback_comps,
    )

    records: list[CompetitorIntelRecord] = []
    for item in parsed.competitors:
        records.append(
            CompetitorIntelRecord(
                campaign_id=campaign.campaign_id,
                agency_id=campaign.agency_id,
                client_id=campaign.client_id,
                competitor_url=item.competitor_url,
                competitor_name=item.competitor_name,
                positioning_summary=item.positioning_summary,
                relevant_content_categories=item.relevant_content_categories,
                backlink_opportunity_searches=item.backlink_opportunity_searches,
                shared_opportunity_suggestions=item.shared_opportunity_suggestions,
                recommended_client_actions=item.recommended_client_actions,
                data_origin=DataProvenanceTag.AI_SUGGESTED,
            )
        )
    return records


# ---------------------------------------------------------------------------
# 5. Intelligent Anchor Text Strategy + Repetition Checker
# ---------------------------------------------------------------------------


def evaluate_anchor_repetitions(anchors: list[AnchorStrategyItem]) -> list[AnchorStrategyItem]:
    """Identify unnatural or repetitive anchor text usage across a campaign."""
    counts: dict[str, int] = {}
    for a in anchors:
        norm = " ".join(a.anchor_text.lower().split())
        counts[norm] = counts.get(norm, 0) + max(1, a.usage_count)

    for a in anchors:
        norm = " ".join(a.anchor_text.lower().split())
        total_use = counts.get(norm, 1)
        if a.anchor_type == "Exact-match" and a.usage_count >= 3:
            a.repetition_warning = (
                f"High repetition ({a.usage_count} exact-match uses). Vary with Brand + keyword or Natural contextual anchors."
            )
        elif total_use > 2 and len([x for x in anchors if " ".join(x.anchor_text.lower().split()) == norm]) > 1:
            a.repetition_warning = "Duplicate anchor phrase detected across campaign; diversify natural phrasing."
        else:
            a.repetition_warning = None
    return anchors


async def generate_anchor_strategy_ai(
    *,
    campaign: BacklinkCampaignProfile,
    landing_pages: list[str],
    keywords: list[str],
    engine: Optional[Stage3AIEngineProtocol],
) -> list[AnchorStrategyItem]:
    pages = landing_pages or campaign.target_landing_pages or [campaign.website_url]
    kws = keywords or campaign.target_keywords or [campaign.business_category or campaign.business_name]

    def _fallback_anchors() -> _LLMAnchorStrategyResp:
        drafts: list[_LLMAnchorDraft] = []
        primary_page = pages[0]
        kw = kws[0]
        short_topic = " ".join(kw.split()[:3])
        presets = [
            ("Branded", campaign.business_name, "Safe brand identity signal for directories and bio links."),
            ("Brand + keyword", f"{campaign.business_name} {short_topic}", "Pairs brand trust with core topic context."),
            ("Exact-match", kw, "Use sparingly in high-relevance editorial resources."),
            ("Partial-match", f"Explore {short_topic.lower()} guides", "Natural editorial variation matching page intent."),
            ("Natural contextual", f"see curated {short_topic.lower()} options here", "Reads naturally inside guest article sentences."),
            ("Generic", "Visit website", "Balanced neutral CTA for profiles and citations."),
            ("Naked URL", primary_page, "Clean direct URL citation for listings and press notes."),
        ]
        for page_idx, lp in enumerate(pages[:3]):
            page_kw = kws[page_idx % len(kws)]
            for idx, (atype, atext, rat) in enumerate(presets):
                text = lp if atype == "Naked URL" else atext
                drafts.append(
                    _LLMAnchorDraft(
                        target_landing_page=lp,
                        anchor_text=text,
                        anchor_type=atype,
                        keyword_focus=page_kw,
                        rationale=rat,
                    )
                )
        return _LLMAnchorStrategyResp(anchors=drafts)

    parsed = await _run_with_fallback(
        engine,
        system_instruction=(
            f"Generate natural SEO anchor text variations covering ALL 7 types ({', '.join(ANCHOR_TYPES)}). "
            "Do not force arbitrary percentage ratios; keep wording natural for human editors."
        ),
        prompt_text=(
            f"Business: {campaign.business_name}\nLanding Pages: {', '.join(pages[:4])}\n"
            f"Target Keywords: {', '.join(kws[:6])}"
        ),
        schema_cls=_LLMAnchorStrategyResp,
        fallback_fn=_fallback_anchors,
    )

    items = [
        AnchorStrategyItem(
            campaign_id=campaign.campaign_id,
            agency_id=campaign.agency_id,
            client_id=campaign.client_id,
            target_landing_page=d.target_landing_page,
            anchor_text=d.anchor_text,
            anchor_type=d.anchor_type if d.anchor_type in ANCHOR_TYPES else "Natural contextual",
            keyword_focus=d.keyword_focus,
            rationale=d.rationale,
            approved=True,
        )
        for d in parsed.anchors
    ]
    return evaluate_anchor_repetitions(items)


# ---------------------------------------------------------------------------
# 6. AI Content Generation Studio (12 Formats + Quality Evaluation + Section Regen)
# ---------------------------------------------------------------------------


async def generate_content_package_ai(
    *,
    campaign: BacklinkCampaignProfile,
    prospect: BacklinkProspect,
    content_format: str,
    anchor_text: str,
    destination_url: str,
    engine: Optional[Stage3AIEngineProtocol],
) -> ContentAssetRecord:
    fmt = content_format if content_format in CONTENT_FORMATS else "Guest blog articles"
    theme = select_design_tokens(
        business_name=campaign.business_name,
        business_description=campaign.business_description,
        services=campaign.products_services or [campaign.business_category or campaign.business_name],
    )

    def _fallback_content() -> _LLMContentStudioResp:
        cat = campaign.business_category or "industry services"
        return _LLMContentStudioResp(
            headline=f"{prospect.website_name}: Practical Guide to {anchor_text} ({campaign.business_name})",
            body_content=(
                f"### Overview\n\n"
                f"Prepared specifically for **{prospect.website_name}** ({prospect.opportunity_category}) readers in {campaign.target_country}.\n\n"
                f"Clients researching {anchor_text} often compare quality, transparent specifications, and regional support before deciding. "
                f"{campaign.business_name} focuses on {', '.join(campaign.products_services[:3]) or cat}.\n\n"
                f"**Helpful Resource:** [{anchor_text}]({destination_url})"
            ),
            short_bio=f"{campaign.business_name} ({campaign.website_url}) serves buyers in {campaign.target_country} with {cat.lower()}.",
            suggested_anchor_text=anchor_text,
            destination_url=destination_url,
            meta_description=f"{anchor_text} insights tailored for {prospect.website_name} readers by {campaign.business_name}."[:158],
            image_prompt=f"Editorial flatlay or workspace visual showcasing {anchor_text} in clean natural light matching {theme.palette_name} tones.",
            image_caption=f"Practical {anchor_text} overview from {campaign.business_name} ({campaign.target_country}).",
            alt_text=f"{anchor_text} visual prepared by {campaign.business_name}",
            publishing_instructions=(
                f"Open {prospect.website_url} ({prospect.publishing_method}), sign in or verify if prompted, paste the headline & body copy, "
                f"confirm the link points to {destination_url}, then submit the live URL to Backlink Verification."
            ),
            quality_evaluation_notes="Grounded strictly in provided business facts; no unverified awards, statistics, or stuffed keywords.",
        )

    parsed = await _run_with_fallback(
        engine,
        system_instruction=(
            "You are a senior SEO editor writing unique, platform-specific off-page content. "
            "Never invent awards, certifications, testimonials, or fake metrics. Avoid keyword stuffing."
        ),
        prompt_text=(
            f"Format: {fmt}\nTarget Publisher: {prospect.website_name} ({prospect.website_url}) — {prospect.opportunity_category}\n"
            f"Business: {campaign.business_name} | Category: {campaign.business_category} | Country: {campaign.target_country}\n"
            f"Description: {campaign.business_description}\n"
            f"Products/Services: {', '.join(campaign.products_services)}\n"
            f"Required Anchor Text: {anchor_text}\nDestination URL: {destination_url}"
        ),
        schema_cls=_LLMContentStudioResp,
        fallback_fn=_fallback_content,
        temperature=0.35,
    )

    svg_uri = build_theme_svg_data_uri(
        theme=theme,
        label=parsed.headline[:40],
        subtitle=f"{campaign.business_name} • {prospect.website_name}",
    )

    return ContentAssetRecord(
        campaign_id=campaign.campaign_id,
        prospect_id=prospect.prospect_id,
        agency_id=campaign.agency_id,
        client_id=campaign.client_id,
        website_name=prospect.website_name,
        content_format=fmt,
        headline=parsed.headline,
        body_content=parsed.body_content,
        short_bio=parsed.short_bio,
        suggested_anchor_text=anchor_text,
        destination_url=destination_url,
        meta_description=parsed.meta_description,
        image_prompt=parsed.image_prompt,
        image_caption=parsed.image_caption,
        alt_text=parsed.alt_text,
        svg_data_uri=svg_uri,
        publishing_instructions=parsed.publishing_instructions,
        quality_evaluation_notes=parsed.quality_evaluation_notes,
        approved=False,
    )


async def generate_outreach_email_ai(
    *,
    campaign: BacklinkCampaignProfile,
    prospect: BacklinkProspect,
    asset: Optional[ContentAssetRecord],
    engine: Optional[Stage3AIEngineProtocol],
) -> _LLMOutreachEmailResp:
    topic = asset.headline if asset else f"{campaign.business_category or campaign.business_name} resource collaboration"

    def _fallback_email() -> _LLMOutreachEmailResp:
        return _LLMOutreachEmailResp(
            email_subject=f"Contributor idea for {prospect.website_name}: {topic[:55]}",
            email_body=(
                f"Hi {prospect.website_name} editorial team,\n\n"
                f"I follow your coverage in {prospect.opportunity_category.lower()} and wanted to pitch a grounded, practical piece on '{topic}'.\n\n"
                f"We represent {campaign.business_name} ({campaign.website_url}) in {campaign.target_country}, focused on "
                f"{', '.join(campaign.products_services[:3]) or campaign.business_category}.\n\n"
                f"Would you like me to share the full draft and supporting visual brief?\n\nBest regards,\n{campaign.business_name}"
            ),
        )

    return await _run_with_fallback(
        engine,
        system_instruction="Write a concise, respectful human outreach email pitching a genuine contribution. No hype or fake compliments.",
        prompt_text=(
            f"Pitch to {prospect.website_name} ({prospect.opportunity_category}) on behalf of {campaign.business_name} "
            f"({campaign.website_url}) in {campaign.target_country}. Topic/Draft Headline: {topic}"
        ),
        schema_cls=_LLMOutreachEmailResp,
        fallback_fn=_fallback_email,
    )
