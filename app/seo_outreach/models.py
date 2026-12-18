"""Stage 3: AI Backlink Intelligence & Acquisition Engine Pydantic v2 models."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Literal, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

OPPORTUNITY_CATEGORIES: tuple[str, ...] = (
    "Business directories",
    "Local directories",
    "Industry directories",
    "Guest posting websites",
    "Industry blogs",
    "Editorial publications",
    "Business associations",
    "Resource pages",
    "Forums and communities",
    "Social publishing platforms",
    "Supplier directories",
    "Digital PR opportunities",
)

CONTENT_FORMATS: tuple[str, ...] = (
    "Guest blog articles",
    "Business directory listings",
    "Company profiles",
    "Industry articles",
    "Resource page pitches",
    "Expert contributions",
    "Infographic content",
    "Social media posts",
    "Professional profiles",
    "Press releases",
    "Outreach emails",
    "Video scripts",
)

ANCHOR_TYPES: tuple[str, ...] = (
    "Branded",
    "Brand + keyword",
    "Exact-match",
    "Partial-match",
    "Natural contextual",
    "Generic",
    "Naked URL",
)


class OutreachLifecycleStatus(str, Enum):
    DISCOVERED = "Discovered"
    QUALIFIED = "Qualified"
    CONTENT_GENERATED = "Content generated"
    READY_TO_PUBLISH = "Ready to publish"
    OUTREACH_SENT = "Outreach sent"
    AWAITING_RESPONSE = "Awaiting response"
    ACCEPTED = "Accepted"
    PUBLISHED = "Published"
    VERIFIED = "Verified"
    REJECTED = "Rejected"


class VerificationResultStatus(str, Enum):
    VERIFIED_LIVE = "Verified live"
    LINK_NOT_FOUND = "Link not found"
    INCORRECT_DESTINATION = "Incorrect destination"
    PAGE_UNAVAILABLE = "Page unavailable"
    BLOCKED = "Blocked"
    VERIFICATION_FAILED = "Verification failed"
    LOST = "Lost"


class DataProvenanceTag(str, Enum):
    REAL_RECORD = "REAL_RECORD"
    AI_SUGGESTED = "AI_SUGGESTED"
    DEMO_AI_ESTIMATED = "DEMO_AI_ESTIMATED"
    BACKEND_VERIFIED = "BACKEND_VERIFIED"


# ---------------------------------------------------------------------------
# Module 1: Business Analysis
# ---------------------------------------------------------------------------


class BacklinkCampaignProfile(BaseModel):
    campaign_id: UUID = Field(default_factory=uuid4)
    agency_id: str = "default-agency"
    client_id: str = "default-client"
    run_id: Optional[UUID] = None
    website_id: Optional[UUID] = None
    is_demo: bool = False
    business_name: str = Field(..., min_length=1, max_length=255)
    website_url: str = Field(..., min_length=4, max_length=500)
    business_category: str = ""
    business_description: str = ""
    products_services: list[str] = Field(default_factory=list)
    target_country: str = "IN"
    target_keywords: list[str] = Field(default_factory=list)
    target_landing_pages: list[str] = Field(default_factory=list)
    competitors: list[str] = Field(default_factory=list)
    seo_positioning_summary: str = ""
    ideal_publisher_types: list[str] = Field(default_factory=list)
    value_angles_for_outreach: list[str] = Field(default_factory=list)
    data_origin: DataProvenanceTag = DataProvenanceTag.REAL_RECORD
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class BusinessAnalyzeRequest(BaseModel):
    campaign_id: Optional[UUID] = None
    agency_id: str = "default-agency"
    client_id: str = "default-client"
    run_id: Optional[UUID] = None
    website_id: Optional[UUID] = None
    business_name: Optional[str] = None
    website_url: Optional[str] = None
    business_category: Optional[str] = None
    business_description: Optional[str] = None
    products_services: list[str] = Field(default_factory=list)
    target_country: Optional[str] = None
    target_keywords: list[str] = Field(default_factory=list)
    target_landing_pages: list[str] = Field(default_factory=list)
    competitors: list[str] = Field(default_factory=list)


class BusinessProfileUpdateRequest(BaseModel):
    business_name: Optional[str] = None
    website_url: Optional[str] = None
    business_category: Optional[str] = None
    business_description: Optional[str] = None
    products_services: Optional[list[str]] = None
    target_country: Optional[str] = None
    target_keywords: Optional[list[str]] = None
    target_landing_pages: Optional[list[str]] = None
    competitors: Optional[list[str]] = None
    seo_positioning_summary: Optional[str] = None
    ideal_publisher_types: Optional[list[str]] = None
    value_angles_for_outreach: Optional[list[str]] = None


# ---------------------------------------------------------------------------
# Module 2 & 3: Backlink Opportunity Discovery & Website Quality Assessment
# ---------------------------------------------------------------------------


class QualityRubricBreakdown(BaseModel):
    """Exact 100-point DEMO / AI-ESTIMATED website assessment rubric."""

    industry_relevance: int = Field(..., ge=0, le=25)
    organic_visibility: int = Field(..., ge=0, le=20)
    estimated_authority: int = Field(..., ge=0, le=15)
    content_quality: int = Field(..., ge=0, le=15)
    editorial_quality: int = Field(..., ge=0, le=10)
    spam_risk: int = Field(..., ge=0, le=10)
    indexability_indicators: int = Field(..., ge=0, le=5)


class WebsiteQualityAssessment(BaseModel):
    assessment_id: UUID = Field(default_factory=uuid4)
    prospect_id: UUID
    campaign_id: UUID
    is_demo_estimate: bool = True
    estimate_label: str = "DEMO / AI-ESTIMATED"
    rubric: QualityRubricBreakdown
    total_score: int = Field(..., ge=0, le=100)
    classification: Literal[
        "High priority",
        "Potential",
        "Review required",
        "Low priority",
    ]
    estimated_domain_authority: int = Field(default=35, ge=1, le=99)
    estimated_monthly_traffic: str = "N/A (AI estimate)"
    reasoning: str
    live_evidence_used: bool = False
    supporting_evidence: str = ""
    assessed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class BacklinkProspect(BaseModel):
    prospect_id: UUID = Field(default_factory=uuid4)
    campaign_id: UUID
    agency_id: str = "default-agency"
    client_id: str = "default-client"
    website_name: str
    website_url: str
    discovery_query: str = ""
    opportunity_category: str
    description: str
    relevance_to_industry: str
    suggested_backlink_type: str = "Contextual Editorial / Profile Link"
    publishing_method: Literal[
        "Manual",
        "Email outreach",
        "Authorized API",
        "WordPress publishing",
    ] = "Manual"
    reason_for_recommendation: str
    estimated_opportunity_score: int = Field(default=65, ge=1, le=100)
    discovery_source: Literal["LIVE_SEARCH", "AI_SUGGESTED", "USER_ADDED", "DEMO_SAMPLE"] = "AI_SUGGESTED"
    discovered_verified: bool = False
    data_origin: DataProvenanceTag = DataProvenanceTag.AI_SUGGESTED
    selected: bool = True
    saved: bool = True
    status: OutreachLifecycleStatus = OutreachLifecycleStatus.DISCOVERED
    assessment: Optional[WebsiteQualityAssessment] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class DiscoverProspectsRequest(BaseModel):
    categories: list[str] = Field(default_factory=list)
    custom_seed_urls: list[str] = Field(default_factory=list)
    max_prospects: int = Field(default=12, ge=3, le=30)
    use_live_search: bool = True


class ProspectBulkUpdateRequest(BaseModel):
    prospect_ids: list[UUID]
    selected: Optional[bool] = None
    saved: Optional[bool] = None
    status: Optional[OutreachLifecycleStatus] = None


# ---------------------------------------------------------------------------
# Module 4: Competitor Backlink Intelligence
# ---------------------------------------------------------------------------


class CompetitorIntelRecord(BaseModel):
    competitor_id: UUID = Field(default_factory=uuid4)
    campaign_id: UUID
    agency_id: str = "default-agency"
    client_id: str = "default-client"
    competitor_url: str
    competitor_name: str
    positioning_summary: str
    relevant_content_categories: list[str] = Field(default_factory=list)
    backlink_opportunity_searches: list[str] = Field(default_factory=list)
    shared_opportunity_suggestions: list[str] = Field(default_factory=list)
    recommended_client_actions: list[str] = Field(default_factory=list)
    data_origin: DataProvenanceTag = DataProvenanceTag.AI_SUGGESTED
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class CompetitorAnalyzeRequest(BaseModel):
    competitor_urls: list[str] = Field(..., min_length=1, max_length=10)


# ---------------------------------------------------------------------------
# Module 5: Anchor Text Strategy
# ---------------------------------------------------------------------------


class AnchorStrategyItem(BaseModel):
    anchor_id: UUID = Field(default_factory=uuid4)
    campaign_id: UUID
    agency_id: str = "default-agency"
    client_id: str = "default-client"
    target_landing_page: str
    anchor_text: str
    anchor_type: str
    keyword_focus: str = ""
    rationale: str = ""
    approved: bool = True
    usage_count: int = 0
    repetition_warning: Optional[str] = None
    data_origin: DataProvenanceTag = DataProvenanceTag.AI_SUGGESTED
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AnchorGenerateRequest(BaseModel):
    target_landing_pages: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)


class AnchorUpdateRequest(BaseModel):
    anchor_text: Optional[str] = None
    anchor_type: Optional[str] = None
    target_landing_page: Optional[str] = None
    approved: Optional[bool] = None
    usage_count: Optional[int] = None


# ---------------------------------------------------------------------------
# Module 6: AI Content Generation Studio
# ---------------------------------------------------------------------------


class ContentAssetRecord(BaseModel):
    asset_id: UUID = Field(default_factory=uuid4)
    campaign_id: UUID
    prospect_id: UUID
    agency_id: str = "default-agency"
    client_id: str = "default-client"
    website_name: str
    content_format: str
    headline: str
    body_content: str
    short_bio: str
    suggested_anchor_text: str
    destination_url: str
    meta_description: str = ""
    image_prompt: str = ""
    image_caption: str = ""
    alt_text: str = ""
    svg_data_uri: str = ""
    publishing_instructions: str = ""
    quality_evaluation_notes: str = ""
    approved: bool = False
    data_origin: DataProvenanceTag = DataProvenanceTag.AI_SUGGESTED
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ContentGenerateRequest(BaseModel):
    prospect_ids: list[UUID] = Field(..., min_length=1, max_length=25)
    content_format: str = "Guest blog articles"
    anchor_text: Optional[str] = None
    destination_url: Optional[str] = None


class ContentAssetUpdateRequest(BaseModel):
    headline: Optional[str] = None
    body_content: Optional[str] = None
    short_bio: Optional[str] = None
    suggested_anchor_text: Optional[str] = None
    destination_url: Optional[str] = None
    meta_description: Optional[str] = None
    image_prompt: Optional[str] = None
    image_caption: Optional[str] = None
    alt_text: Optional[str] = None
    publishing_instructions: Optional[str] = None
    approved: Optional[bool] = None


class ContentSectionRegenerateRequest(BaseModel):
    section: Literal["headline", "body_content", "short_bio", "image_prompt", "publishing_instructions"]


# ---------------------------------------------------------------------------
# Module 7: Outreach & Publishing Manager
# ---------------------------------------------------------------------------


class OutreachPublishRecord(BaseModel):
    outreach_id: UUID = Field(default_factory=uuid4)
    campaign_id: UUID
    prospect_id: UUID
    asset_id: Optional[UUID] = None
    agency_id: str = "default-agency"
    client_id: str = "default-client"
    website_name: str
    website_url: str
    opportunity_category: str
    target_url: str
    anchor_text: str
    publishing_method: Literal[
        "Manual",
        "Email outreach",
        "Authorized API",
        "WordPress publishing",
    ] = "Manual"
    status: OutreachLifecycleStatus = OutreachLifecycleStatus.READY_TO_PUBLISH
    email_subject: str = ""
    email_body: str = ""
    published_url: Optional[str] = None
    external_post_id: Optional[str] = None
    api_response_note: str = ""
    notes: str = ""
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class OutreachPublishUpdateRequest(BaseModel):
    status: Optional[OutreachLifecycleStatus] = None
    publishing_method: Optional[
        Literal["Manual", "Email outreach", "Authorized API", "WordPress publishing"]
    ] = None
    published_url: Optional[str] = None
    notes: Optional[str] = None


class AuthorizedPublishRequest(BaseModel):
    mode: Literal["wordpress", "webhook"]
    endpoint_url: str = Field(..., min_length=8)
    username: Optional[str] = None
    application_password: Optional[str] = None
    bearer_token: Optional[str] = None


# ---------------------------------------------------------------------------
# Module 8 & 9: Backlink Verification & Monitoring
# ---------------------------------------------------------------------------


class BacklinkRecord(BaseModel):
    backlink_id: UUID = Field(default_factory=uuid4)
    campaign_id: UUID
    prospect_id: Optional[UUID] = None
    outreach_id: Optional[UUID] = None
    agency_id: str = "default-agency"
    client_id: str = "default-client"
    website_name: str = ""
    published_url: str
    target_url: str
    observed_destination_url: Optional[str] = None
    extracted_anchor_text: Optional[str] = None
    http_status: Optional[int] = None
    rel_attributes: list[str] = Field(default_factory=list)
    link_type: str = "Unknown"  # Dofollow | Nofollow | Sponsored | UGC | Unknown
    is_nofollow: bool = False
    is_sponsored: bool = False
    is_ugc: bool = False
    canonical_url: Optional[str] = None
    meta_robots: Optional[str] = None
    x_robots_tag: Optional[str] = None
    indexable_indicator: str = "Unknown"
    verification_status: VerificationResultStatus = VerificationResultStatus.VERIFICATION_FAILED
    is_active: bool = False
    has_changed: bool = False
    change_summary: str = ""
    data_origin: DataProvenanceTag = DataProvenanceTag.BACKEND_VERIFIED
    last_checked_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class VerificationCheckLog(BaseModel):
    log_id: UUID = Field(default_factory=uuid4)
    backlink_id: UUID
    campaign_id: UUID
    published_url: str
    target_url: str
    http_status: Optional[int] = None
    verification_status: VerificationResultStatus
    extracted_anchor_text: Optional[str] = None
    observed_destination_url: Optional[str] = None
    rel_attributes: list[str] = Field(default_factory=list)
    canonical_url: Optional[str] = None
    indexable_indicator: str = "Unknown"
    error_detail: Optional[str] = None
    checked_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class MonitoringHistoryEntry(BaseModel):
    history_id: UUID = Field(default_factory=uuid4)
    backlink_id: UUID
    campaign_id: UUID
    published_url: str
    previous_status: Optional[VerificationResultStatus] = None
    current_status: VerificationResultStatus
    change_detected: bool = False
    change_details: list[str] = Field(default_factory=list)
    http_status: Optional[int] = None
    extracted_anchor_text: Optional[str] = None
    link_type: str = "Unknown"
    canonical_url: Optional[str] = None
    checked_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class VerifyBacklinkInput(BaseModel):
    published_url: str = Field(..., min_length=4, max_length=1000)
    target_url: Optional[str] = None
    prospect_id: Optional[UUID] = None
    outreach_id: Optional[UUID] = None
    website_name: Optional[str] = None


class Stage3JobStatus(BaseModel):
    job_id: UUID
    campaign_id: UUID
    job_type: str
    status: Literal["queued", "running", "completed", "failed"]
    progress: int = Field(ge=0, le=100)
    message: str = ""
    processed_count: int = 0
    total_count: int = 0
    error: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class BacklinkDashboardSummary(BaseModel):
    campaign_id: UUID
    is_demo: bool = False
    total_prospects: int = 0
    qualified_prospects: int = 0
    ai_content_kits_generated: int = 0
    outreach_campaigns_active: int = 0
    published_backlinks: int = 0
    verified_backlinks: int = 0
    lost_backlinks: int = 0
    changed_backlinks: int = 0
    pending_verification: int = 0
    avg_opportunity_score: float = 0.0
    quality_chart: list[dict[str, object]] = Field(default_factory=list)
    status_chart: list[dict[str, object]] = Field(default_factory=list)
    category_chart: list[dict[str, object]] = Field(default_factory=list)
    recent_activities: list[str] = Field(default_factory=list)


class CampaignWorkspaceState(BaseModel):
    campaign: BacklinkCampaignProfile
    summary: BacklinkDashboardSummary
    prospects: list[BacklinkProspect] = Field(default_factory=list)
    competitors: list[CompetitorIntelRecord] = Field(default_factory=list)
    anchors: list[AnchorStrategyItem] = Field(default_factory=list)
    content_assets: list[ContentAssetRecord] = Field(default_factory=list)
    outreach_records: list[OutreachPublishRecord] = Field(default_factory=list)
    backlinks: list[BacklinkRecord] = Field(default_factory=list)
    verification_logs: list[VerificationCheckLog] = Field(default_factory=list)
    monitoring_history: list[MonitoringHistoryEntry] = Field(default_factory=list)
