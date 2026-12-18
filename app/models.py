"""Pydantic v2 models and strict validators for Keyword Research."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal, Optional, Union
from uuid import UUID, uuid4

from pydantic import AnyHttpUrl, BaseModel, Field, field_validator


class CompetitionLevel(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    UNSPECIFIED = "UNSPECIFIED"


class RecommendedChannel(str, Enum):
    SEO_BLOG = "SEO_BLOG"
    SEO_SERVICE_PAGE = "SEO_SERVICE_PAGE"
    GOOGLE_ADS = "GOOGLE_ADS"
    BOTH = "BOTH"


class SearchIntent(str, Enum):
    INFORMATIONAL = "informational"
    COMMERCIAL = "commercial"
    TRANSACTIONAL = "transactional"
    NAVIGATIONAL = "navigational"


class DataOrigin(str, Enum):
    VERIFIED_PROVIDER = "verified_provider"
    AI_EXPANDED_VERIFIED = "ai_expanded_verified"
    AI_ONLY_UNVERIFIED = "ai_only_unverified"


class MonthlySearchPoint(BaseModel):
    year: int
    month: int
    search_volume: int


class BusinessInfoInput(BaseModel):
    """Business information input payload (Google Ads IDs are now optional)."""

    client_id: Optional[UUID] = Field(
        default=None, description="UUID string, optional if running standalone."
    )
    business_name: str = Field(..., min_length=1, max_length=255)
    business_description: str = Field(..., min_length=1)
    industry: str = Field(default="General Business", min_length=1, max_length=120)
    location_country_code: str = Field(
        default="US", description="ISO 3166-1 alpha-2 country code, e.g. 'US'."
    )
    location_city_region: str = Field(
        default="United States", min_length=1, description="City/region, e.g. 'Austin, Texas'."
    )
    services: list[str] = Field(
        default_factory=list,
        description="Optional list of services/products, e.g. ['Dental Implants', 'Invisalign'].",
    )
    target_audience: Union[str, dict[str, Any], list[Any]] = Field(
        default="Prospective customers searching online",
        description="Target audience as text or structured JSON.",
    )
    language_code: str = Field(
        default="en-US", description="BCP-47 language tag, default 'en-US'."
    )
    existing_website_url: Optional[AnyHttpUrl] = Field(
        default=None, description="Optional HTTPS URL."
    )
    google_ads_customer_id: Optional[str] = Field(
        default=None,
        description="Optional legacy 10-digit Google Ads customer ID without hyphens.",
    )
    agency_mcc_id: Optional[str] = Field(
        default=None,
        description="Optional legacy 10-digit agency MCC ID.",
    )
    metrics_provider_override: Optional[str] = Field(
        default=None,
        description="Optional override: 'auto', 'dataforseo', 'keywords_everywhere', or 'none'.",
    )

    @field_validator("location_country_code")
    @classmethod
    def validate_country_code(cls, v: str) -> str:
        code = v.strip().upper()
        if not re.fullmatch(r"[A-Z]{2}", code):
            raise ValueError(
                "location_country_code must be a 2-letter ISO 3166-1 alpha-2 code."
            )
        return code

    @field_validator("language_code")
    @classmethod
    def validate_bcp47(cls, v: str) -> str:
        tag = v.strip()
        if not re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", tag):
            raise ValueError("language_code must be a valid BCP-47 tag (e.g. 'en-US').")
        return tag

    @field_validator("existing_website_url", mode="before")
    @classmethod
    def empty_url_to_none(cls, v: Any) -> Any:
        if isinstance(v, str) and not v.strip():
            return None
        return v

    @field_validator("existing_website_url")
    @classmethod
    def validate_https_url(cls, v: Optional[AnyHttpUrl]) -> Optional[AnyHttpUrl]:
        if v is not None and v.scheme.lower() != "https":
            raise ValueError("existing_website_url must use the HTTPS scheme.")
        return v

    @field_validator("google_ads_customer_id")
    @classmethod
    def validate_customer_id(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        cleaned = v.strip()
        if not re.fullmatch(r"\d{10}", cleaned):
            raise ValueError(
                "google_ads_customer_id must be a 10-digit string without hyphens."
            )
        return cleaned

    @field_validator("agency_mcc_id")
    @classmethod
    def validate_mcc_id(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        cleaned = v.strip()
        if not re.fullmatch(r"\d{10}", cleaned):
            raise ValueError(
                "agency_mcc_id must be a 10-digit string without hyphens."
            )
        return cleaned

    @field_validator("services")
    @classmethod
    def clean_services(cls, v: list[str]) -> list[str]:
        return [s.strip() for s in v if s and s.strip()]


class RawKeywordIdea(BaseModel):
    """Normalized keyword idea from a metrics provider or AI candidate pool."""

    keyword_text: str
    close_variants: list[str] = Field(default_factory=list)
    avg_monthly_searches: Optional[int] = None
    volume_min: Optional[int] = None
    volume_max: Optional[int] = None
    competition_level: CompetitionLevel = CompetitionLevel.UNSPECIFIED
    competition_index: Optional[int] = Field(default=None, ge=0, le=100)
    keyword_difficulty: Optional[int] = Field(default=None, ge=0, le=100)
    low_top_of_page_bid_micros: Optional[int] = None
    high_top_of_page_bid_micros: Optional[int] = None
    cpc_low: Optional[float] = None
    cpc_high: Optional[float] = None
    cpc_avg: Optional[float] = None
    monthly_searches: list[MonthlySearchPoint] = Field(default_factory=list)
    metrics_provider: Optional[str] = None
    metrics_verified: bool = False
    is_ai_expanded: bool = False


class ExpandedKeywordCandidate(BaseModel):
    """Candidate keyword produced by Gemini before metrics enrichment."""

    keyword_text: str = Field(..., min_length=1)
    category: str = Field(
        default="core_service",
        description="One of: core_service, local_intent, problem_question, comparison, long_tail",
    )


class ExpandedKeywordsResponse(BaseModel):
    """Structured Gemini output for automated keyword generation & expansion."""

    extracted_services: list[str] = Field(default_factory=list)
    keywords: list[ExpandedKeywordCandidate] = Field(default_factory=list)


class LLMClusterKeyword(BaseModel):
    keyword_text: str
    search_intent: SearchIntent
    priority_score: int = Field(..., ge=1, le=100)
    is_selected: bool
    rationale: Optional[str] = None


class LLMCluster(BaseModel):
    cluster_name: str = Field(..., min_length=1)
    recommended_channel: RecommendedChannel
    keywords: list[LLMClusterKeyword] = Field(default_factory=list)


class StrategySummary(BaseModel):
    seo_pillars: list[str] = Field(default_factory=list)
    ppc_targets: list[str] = Field(default_factory=list)
    rationale: Optional[str] = None
    quick_wins: list[str] = Field(default_factory=list)


class LLMStrategyResponse(BaseModel):
    """Strict JSON schema expected from the clustering/strategy LLM call."""

    strategy_summary: StrategySummary
    clusters: list[LLMCluster] = Field(default_factory=list)


class KeywordOutputItem(BaseModel):
    """Final validated keyword item with strict metric provenance."""

    keyword_id: UUID = Field(default_factory=uuid4)
    keyword_text: str
    avg_monthly_searches: Optional[int] = None
    volume_min: Optional[int] = None
    volume_max: Optional[int] = None
    competition_level: CompetitionLevel = CompetitionLevel.UNSPECIFIED
    competition_index: Optional[int] = None
    keyword_difficulty: Optional[int] = None
    low_top_of_page_bid_micros: Optional[int] = None
    high_top_of_page_bid_micros: Optional[int] = None
    cpc_low: Optional[float] = None
    cpc_high: Optional[float] = None
    cpc_avg: Optional[float] = None
    monthly_searches: list[MonthlySearchPoint] = Field(default_factory=list)
    close_variants: list[str] = Field(default_factory=list)
    search_intent: SearchIntent
    priority_score: int = Field(..., ge=1, le=100)
    is_selected: bool
    cluster_name: str
    recommended_channel: RecommendedChannel
    rationale: Optional[str] = None
    data_origin: DataOrigin = DataOrigin.AI_ONLY_UNVERIFIED
    metrics_provider: Optional[str] = None
    metrics_verified: bool = False


class LocalizationSummary(BaseModel):
    seed_keywords: list[str] = Field(default_factory=list)
    ai_expanded_keywords: list[str] = Field(default_factory=list)
    country_code: str = "US"
    city_region: str = ""
    language_code: str = "en-US"
    geo_target_constant_ids: list[str] = Field(default_factory=list)
    language_constant_id: str = ""


class PipelineMetadata(BaseModel):
    run_id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    total_raw_ideas: int
    deduplicated_count: int
    sent_to_llm_count: int
    validated_count: int
    rejected_hallucinations: list[str] = Field(default_factory=list)
    google_ads_request_ids: list[str] = Field(default_factory=list)
    llm_provider: str = "gemini"
    llm_model: str = "gemini-4-hydrogen"
    metrics_provider: str = "none"
    metrics_verified: bool = False
    verified_keyword_count: int = 0
    unverified_keyword_count: int = 0
    cached_hits: int = 0
    provider_warnings: list[str] = Field(default_factory=list)


class PeopleAlsoAskItem(BaseModel):
    question: str
    snippet: Optional[str] = None
    title: Optional[str] = None
    link: Optional[str] = None
    source_query: str = ""


class PeopleAlsoSearchForItem(BaseModel):
    query: str
    source_query: str = ""


class SerpInsightsSummary(BaseModel):
    provider: str = "none"
    verified: bool = False
    queried_seeds: list[str] = Field(default_factory=list)
    people_also_ask: list[PeopleAlsoAskItem] = Field(default_factory=list)
    people_also_search_for: list[PeopleAlsoSearchForItem] = Field(default_factory=list)
    autocomplete_suggestions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class SerpLookupRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=255)
    country_code: Optional[str] = None
    language_code: Optional[str] = None
    dig_deeper: bool = False


class DecisionBucketSummary(BaseModel):
    bucket_name: str
    focus: str
    recommended_timeline: str
    keyword_count: int
    avg_priority_score: int
    verified_monthly_volume: Optional[int] = None
    avg_verified_cpc: Optional[float] = None
    top_keywords: list[str] = Field(default_factory=list)


class DecisionClusterRecommendation(BaseModel):
    cluster_name: str
    recommended_channel: RecommendedChannel
    verdict: str
    keyword_count: int
    avg_priority_score: int
    verified_monthly_volume: Optional[int] = None
    avg_verified_cpc: Optional[float] = None
    landing_page_type: str
    recommended_action: str
    top_keywords: list[str] = Field(default_factory=list)


class DecisionReportOutput(BaseModel):
    """Structured Organic vs Paid Decision-Making Report for a Stage 1 run."""

    run_id: UUID
    business_name: str
    city_region: str
    country_code: str
    metrics_verified: bool
    metrics_provider: str
    total_keywords: int
    organic_keyword_count: int
    paid_keyword_count: int
    dual_channel_count: int
    blog_keyword_count: int
    executive_summary: str
    buckets: list[DecisionBucketSummary] = Field(default_factory=list)
    cluster_recommendations: list[DecisionClusterRecommendation] = Field(default_factory=list)
    decision_rules: list[str] = Field(default_factory=list)


class KeywordSearchOutput(BaseModel):
    """Top-level structured JSON output for Keyword Research."""

    client_id: Optional[UUID] = None
    business_name: str
    localization: LocalizationSummary
    strategy_summary: StrategySummary
    clusters: list[LLMCluster]
    keywords: list[KeywordOutputItem]
    metadata: PipelineMetadata
    serp_insights: SerpInsightsSummary = Field(default_factory=SerpInsightsSummary)


class KeywordSelectionUpdate(BaseModel):
    is_selected: Optional[bool] = None
    cluster_name: Optional[str] = None
    search_intent: Optional[SearchIntent] = None
    recommended_channel: Optional[RecommendedChannel] = None


class ResearchJobStatus(BaseModel):
    job_id: UUID
    status: str  # queued | running | completed | failed
    stage: str
    progress: int = Field(ge=0, le=100)
    message: str = ""
    run_id: Optional[UUID] = None
    error: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    result: Optional[KeywordSearchOutput] = None


class RunSummaryItem(BaseModel):
    run_id: UUID
    business_name: str
    industry: str
    country_code: str
    city_region: str
    keyword_count: int
    verified_keyword_count: int
    metrics_provider: str
    metrics_verified: bool
    created_at: datetime


# ---------------------------------------------------------------------------
# Stage 2: Website Creation (CUSTOM_BUILDER) Models
# ---------------------------------------------------------------------------


class WebsiteBusinessModel(str, Enum):
    INFORMATIONAL = "INFORMATIONAL"
    ECOMMERCE = "ECOMMERCE"


class WebsitePageType(str, Enum):
    HOME = "HOME"
    SERVICES_HUB = "SERVICES_HUB"
    SERVICE = "SERVICE"
    BLOG = "BLOG"
    SHOP = "SHOP"
    PRODUCT_CATEGORY = "PRODUCT_CATEGORY"
    ABOUT = "ABOUT"
    CONTACT = "CONTACT"
    SHIPPING_POLICY = "SHIPPING_POLICY"
    RETURN_POLICY = "RETURN_POLICY"
    TERMS_CONDITIONS = "TERMS_CONDITIONS"
    PRIVACY_POLICY = "PRIVACY_POLICY"


class WebsiteWidgetsConfig(BaseModel):
    """Optional conversion & support widgets rendered on published website pages."""

    whatsapp_enabled: bool = False
    whatsapp_number: Optional[str] = None
    whatsapp_message: Optional[str] = None
    calendly_enabled: bool = False
    calendly_url: Optional[str] = None
    calendly_label: str = "Schedule a Consultation"
    live_chat_enabled: bool = False
    live_chat_provider: Literal["BUILTIN", "TAWK", "CRISP"] = "BUILTIN"
    live_chat_greeting: Optional[str] = None
    live_chat_widget_id: Optional[str] = None


class EcommerceConfig(BaseModel):
    """Storefront, payment gateway, and policy settings for ECOMMERCE builds."""

    currency_code: str = "INR"
    payment_gateways: list[str] = Field(
        default_factory=lambda: ["Razorpay", "UPI", "Cards & NetBanking", "Cash on Delivery"]
    )
    shipping_summary: str = "Standard shipping across our service region; orders dispatch within 2-3 business days."
    return_window_days: int = Field(default=7, ge=0, le=90)


class WebsiteMediaAsset(BaseModel):
    """Sample image or theme-matched editorial artwork attached to a website build."""

    slot: str  # "hero", "about", "blog", or service/category slug
    label: str
    url: str
    alt: str
    source: str = "theme_illustration"


class WebsiteKeywordInput(BaseModel):
    keyword_id: Optional[UUID] = None
    keyword_text: str = Field(..., min_length=1)
    keyword_cluster: str = Field(..., min_length=1)
    search_intent: SearchIntent = SearchIntent.COMMERCIAL
    recommended_channel: RecommendedChannel = RecommendedChannel.SEO_SERVICE_PAGE
    is_selected: bool = True


class WebsiteBuildInput(BaseModel):
    """Stage 2 input payload: either linked to a Stage 1 run_id or standalone Stage 0 + 1 data."""

    run_id: Optional[UUID] = Field(
        default=None,
        description="Optional Stage 1 run_id to auto-load business profile and selected keywords.",
    )
    client_id: Optional[UUID] = None
    agency_id: Optional[UUID] = None
    business_name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    business_description: Optional[str] = None
    services: list[str] = Field(default_factory=list)
    location_city_region: Optional[str] = None
    target_audience: Optional[Union[str, dict[str, Any], list[Any]]] = None
    client_phone: str = Field(default="+1-555-010-0000", min_length=3, max_length=64)
    language_code: str = Field(default="en-US")
    keywords: list[WebsiteKeywordInput] = Field(default_factory=list)
    blog_topics: list[str] = Field(default_factory=list)
    business_model: WebsiteBusinessModel = Field(default=WebsiteBusinessModel.INFORMATIONAL)
    widgets: WebsiteWidgetsConfig = Field(default_factory=WebsiteWidgetsConfig)
    ecommerce_config: EcommerceConfig = Field(default_factory=EcommerceConfig)
    website_mode: str = Field(default="CREATE_NEW")
    cms_type: str = Field(default="CUSTOM_BUILDER")


class GeneratedPageDraft(BaseModel):
    """Single page object returned by the Step A Core Page Generator LLM."""

    page_type: WebsitePageType
    service_name: Optional[str] = None
    title: str = Field(..., min_length=1)
    meta_description: str = Field(..., min_length=1)
    slug: str = Field(..., min_length=1)
    primary_keyword: str = Field(..., min_length=1)
    html_content: str = Field(..., min_length=1)


class GeneratedPagesResponse(BaseModel):
    """Strict JSON schema expected from the Step A Core Page Generator."""

    pages: list[GeneratedPageDraft] = Field(default_factory=list)


class ValidatedWebsitePage(BaseModel):
    """Validated, sanitized, and rendered page ready for serving and persistence."""

    page_id: UUID = Field(default_factory=uuid4)
    page_type: WebsitePageType
    service_name: Optional[str] = None
    title: str
    meta_description: str
    slug: str
    url_path: str
    primary_keyword: str
    html_content: str
    full_html: str


class WebsiteSummaryItem(BaseModel):
    website_id: UUID
    run_id: Optional[UUID] = None
    client_id: Optional[UUID] = None
    agency_id: Optional[UUID] = None
    business_name: str
    website_mode: str
    cms_type: str
    status: str
    base_url: str
    privacy_policy_url: str
    page_count: int
    created_at: datetime


class DesignThemeSpec(BaseModel):
    """Trade-matched design tokens selected via integrated taste-skill rules."""

    palette_id: str
    palette_name: str
    trade: str
    site_kind: str
    bg: str
    surface: str
    ink: str
    muted: str
    accent: str
    accent_ink: str
    is_dark: bool = False
    display_font: str
    body_font: str
    fonts_url: str = ""


class WebsiteBuildOutput(BaseModel):
    """Top-level structured output persisted in the `websites` table and returned by Stage 2."""

    website_id: UUID = Field(default_factory=uuid4)
    run_id: Optional[UUID] = None
    client_id: Optional[UUID] = None
    agency_id: Optional[UUID] = None
    business_name: str
    location_city_region: str
    client_phone: str
    language_code: str
    website_mode: str = "CREATE_NEW"
    cms_type: str = "CUSTOM_BUILDER"
    business_model: WebsiteBusinessModel = WebsiteBusinessModel.INFORMATIONAL
    widgets: WebsiteWidgetsConfig = Field(default_factory=WebsiteWidgetsConfig)
    ecommerce_config: EcommerceConfig = Field(default_factory=EcommerceConfig)
    media_assets: list[WebsiteMediaAsset] = Field(default_factory=list)
    status: str = "PUBLISHED"
    base_url: str
    home_url: str
    contact_url: str
    privacy_policy_url: str
    llm_model: str = "gemini-4-hydrogen"
    selected_keywords_count: int = 0
    design_theme: Optional[DesignThemeSpec] = None
    pages: list[ValidatedWebsitePage] = Field(default_factory=list)
    validation_warnings: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ---------------------------------------------------------------------------
# Stage 3: Off-Page SEO, Multi-Format Distribution & Backlink Tracking Models
# ---------------------------------------------------------------------------


class SeoSubmissionStatus(str, Enum):
    READY_TO_POST = "READY_TO_POST"
    MANUAL_VERIFICATION_REQUIRED = "MANUAL_VERIFICATION_REQUIRED"
    USER_POSTED = "USER_POSTED"
    BACKLINK_VERIFIED = "BACKLINK_VERIFIED"
    LINK_NOT_FOUND = "LINK_NOT_FOUND"


class OutreachVideoScene(BaseModel):
    timecode: str
    visual_direction: str
    voiceover_line: str
    on_screen_text: str


class OutreachTextPackage(BaseModel):
    headline: str
    summary_bio: str
    body_copy: str
    anchor_text: str
    target_url_with_utm: str
    html_snippet: str


class OutreachImagePackage(BaseModel):
    image_title: str
    alt_text: str
    caption: str
    design_brief: str
    svg_data_uri: str


class OutreachVideoPackage(BaseModel):
    video_title: str
    duration_seconds: int = 35
    hook_line: str
    scenes: list[OutreachVideoScene] = Field(default_factory=list)
    description_with_link: str
    hashtags: list[str] = Field(default_factory=list)


class LLMSiteKitResponse(BaseModel):
    """Strict JSON schema for Gemini per-site Text, Image, and Video outreach kit."""

    platform_type: str
    headline: str
    summary_bio: str
    body_copy: str
    image_title: str
    image_alt_text: str
    image_caption: str
    image_design_brief: str
    video_title: str
    video_hook: str
    video_scenes: list[OutreachVideoScene] = Field(default_factory=list)
    video_description: str
    hashtags: list[str] = Field(default_factory=list)


class SeoOutreachGenerateRequest(BaseModel):
    run_id: Optional[UUID] = None
    website_id: Optional[UUID] = None
    business_name: Optional[str] = None
    business_description: Optional[str] = None
    location_city_region: Optional[str] = None
    target_backlink_url: str = Field(..., min_length=4, max_length=500)
    target_sites: list[str] = Field(..., min_length=1, max_length=25)
    anchor_keywords: list[str] = Field(default_factory=list)
    include_text: bool = True
    include_image: bool = True
    include_video: bool = True


class SeoSubmissionUpdateRequest(BaseModel):
    status: Optional[SeoSubmissionStatus] = None
    published_url: Optional[str] = None
    notes: Optional[str] = None


class SeoVerifyBacklinkRequest(BaseModel):
    published_url: Optional[str] = None


class SeoSiteSubmissionItem(BaseModel):
    submission_id: UUID = Field(default_factory=uuid4)
    run_id: Optional[UUID] = None
    website_id: Optional[UUID] = None
    business_name: str
    target_site_url: str
    target_site_domain: str
    site_title: str = ""
    platform_type: str = "Web Directory / Community"
    requires_manual_signin: bool = True
    gate_notice: Optional[str] = None
    target_backlink_url: str
    anchor_text: str
    status: SeoSubmissionStatus = SeoSubmissionStatus.READY_TO_POST
    text_package: Optional[OutreachTextPackage] = None
    image_package: Optional[OutreachImagePackage] = None
    video_package: Optional[OutreachVideoPackage] = None
    published_url: Optional[str] = None
    verified_http_status: Optional[int] = None
    backlink_found: Optional[bool] = None
    rel_attribute: Optional[str] = None
    notes: str = ""
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
