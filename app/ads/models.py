"""Pydantic models for the separated Ads Automation & Analytics module."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal, Optional
from uuid import uuid4

from pydantic import BaseModel, Field

AdPlatform = Literal["meta", "google", "both"]
AdMediaPreference = Literal["image", "video", "both"]
AdObjective = Literal["LEADS", "SALES", "TRAFFIC", "AWARENESS"]
AdIndustry = Literal[
    "SaaS",
    "E-commerce",
    "Local Service",
    "B2B Enterprise",
    "Healthcare",
    "Finance",
    "Agency",
    "Real Estate",
    "Info Products",
    "Mobile App",
    "Generic",
]
PublishStatusMode = Literal["PAUSED", "ACTIVE"]


# ---------------------------------------------------------------------------
# Connected Ad Accounts (Meta Ads & Google Ads)
# ---------------------------------------------------------------------------


class MetaAccountConnectRequest(BaseModel):
    account_name: str = Field(default="Meta Ad Account", max_length=120)
    ad_account_id: str = Field(..., min_length=3, max_length=80)  # act_123456789
    page_id: str = Field(default="", max_length=80)
    instagram_actor_id: str = Field(default="", max_length=80)
    access_token: str = Field(..., min_length=10, max_length=2000)


class GoogleAccountConnectRequest(BaseModel):
    account_name: str = Field(default="Google Ads Account", max_length=120)
    customer_id: str = Field(..., min_length=6, max_length=40)  # 123-456-7890
    login_customer_id: str = Field(default="", max_length=40)
    developer_token: str = Field(..., min_length=6, max_length=500)
    access_token: str = Field(..., min_length=10, max_length=4000)


class ConnectedAdAccountPublic(BaseModel):
    """Public representation of connected ad accounts (secrets redacted)."""

    platform: Literal["meta", "google"]
    connected: bool
    account_name: str = ""
    account_identifier: str = ""  # act_... or 123-456-7890
    secondary_identifier: str = ""  # page_id or login_customer_id
    currency: str = "USD"
    verified: bool = False
    verification_message: str = ""
    token_masked: str = ""
    updated_at: str = ""


class AdAccountsStatusResponse(BaseModel):
    meta: ConnectedAdAccountPublic
    google: ConnectedAdAccountPublic


# ---------------------------------------------------------------------------
# Campaign Input & Full Automation Flow
# ---------------------------------------------------------------------------


class AdAutomationRequest(BaseModel):
    business_name: str = Field(..., min_length=2, max_length=120)
    website_url: str = Field(default="", max_length=500)
    offer_summary: str = Field(..., min_length=10, max_length=2000)
    industry: AdIndustry = "Generic"
    objective: AdObjective = "LEADS"
    platforms: AdPlatform = "both"
    media_preference: AdMediaPreference = "both"
    daily_budget: float = Field(default=50.0, ge=1.0, le=100000.0)
    currency: str = Field(default="USD", min_length=3, max_length=6)
    target_country: str = Field(default="US", min_length=2, max_length=4)
    target_region: str = Field(default="United States", max_length=120)
    target_audience: str = Field(default="Prospective buyers actively looking for this solution", max_length=400)
    auto_generate_media: bool = True
    auto_publish: bool = False
    publish_status: PublishStatusMode = "PAUSED"


# ---------------------------------------------------------------------------
# Analysis, Brand DNA, Math, Concepts & Media Assets
# ---------------------------------------------------------------------------


class BrandDnaProfile(BaseModel):
    brand_name: str
    website_url: str = ""
    offer_clarity: str
    value_proposition: str
    proof_points: list[str] = Field(default_factory=list)
    objections_to_address: list[str] = Field(default_factory=list)
    visual_style: str
    brand_colors: list[str] = Field(default_factory=list)
    landing_page_readiness: str = "Not checked"
    landing_page_issues: list[str] = Field(default_factory=list)


class AdLeadRange(BaseModel):
    conservative: float
    expected: float
    optimistic: float


class AdPlatformSimulationBreakdown(BaseModel):
    platform: Literal["meta", "google"]
    attribution_window: str
    daily_spend: float
    monthly_spend: float
    budget_share_pct: float
    estimated_cpc: float
    estimated_ctr_pct: float
    estimated_cvr_pct: float
    estimated_impressions_monthly: int
    estimated_clicks_monthly: int
    estimated_leads_monthly: AdLeadRange
    estimated_cpl: AdLeadRange
    calibration_note: str


class AdSimulationCurvePoint(BaseModel):
    daily_budget: float
    monthly_budget: float
    conservative_leads: float
    expected_leads: float
    optimistic_leads: float
    expected_cpl: float


class AdBudgetScenario(BaseModel):
    tier: str
    label: str
    daily_budget: float
    monthly_budget: float
    expected_clicks_monthly: int
    expected_leads_monthly: AdLeadRange
    expected_cpl: float
    estimated_customers_monthly: Optional[float] = None
    estimated_revenue_monthly: Optional[float] = None


class AdLeadSimulationResult(BaseModel):
    currency: str
    industry: str
    objective: AdObjective
    platforms: AdPlatform
    target_country: str
    daily_budget: float
    monthly_budget: float
    calibration_source: Literal["industry_benchmark", "live_campaign_metrics", "custom_override"]
    calibration_label: str
    estimated_impressions_monthly: int
    estimated_clicks_monthly: int
    estimated_ctr_pct: float
    estimated_cpc: float
    estimated_cvr_pct: float
    estimated_leads_daily: AdLeadRange
    estimated_leads_monthly: AdLeadRange
    estimated_cpl: AdLeadRange
    target_leads_monthly: Optional[int] = None
    recommended_daily_budget_for_target: Optional[AdLeadRange] = None
    recommended_monthly_budget_for_target: Optional[AdLeadRange] = None
    close_rate_pct: Optional[float] = None
    avg_deal_value: Optional[float] = None
    estimated_customers_monthly: Optional[AdLeadRange] = None
    estimated_revenue_monthly: Optional[AdLeadRange] = None
    estimated_roas: Optional[float] = None
    platform_breakdown: list[AdPlatformSimulationBreakdown] = Field(default_factory=list)
    spend_curve: list[AdSimulationCurvePoint] = Field(default_factory=list)
    scenarios: list[AdBudgetScenario] = Field(default_factory=list)
    assumptions_summary: list[str] = Field(default_factory=list)
    disclaimer: str


class AdLeadSimulationRequest(BaseModel):
    industry: AdIndustry = "Generic"
    objective: AdObjective = "LEADS"
    platforms: AdPlatform = "both"
    daily_budget: float = Field(default=50.0, ge=1.0, le=100000.0)
    currency: str = Field(default="USD", min_length=3, max_length=6)
    target_country: str = Field(default="US", min_length=2, max_length=4)
    target_leads_monthly: Optional[int] = Field(default=None, ge=1, le=100000)
    custom_cpc: Optional[float] = Field(default=None, gt=0.0, le=50000.0)
    custom_cvr_pct: Optional[float] = Field(default=None, gt=0.0, le=80.0)
    close_rate_pct: Optional[float] = Field(default=None, gt=0.0, le=100.0)
    avg_deal_value: Optional[float] = Field(default=None, ge=0.0, le=10000000.0)
    campaign_id: Optional[str] = None


class UnitEconomicsPlan(BaseModel):
    daily_budget: float
    monthly_budget_estimate: float
    currency: str
    meta_daily_split: float
    google_daily_split: float
    recommended_bidding_meta: str
    recommended_bidding_google: str
    learning_phase_note: str
    break_even_note: str
    lead_simulation: Optional[AdLeadSimulationResult] = None


class AdConceptSpec(BaseModel):
    concept_id: str = Field(default_factory=lambda: str(uuid4())[:8])
    title: str
    angle: str
    hook: str
    promise: str
    proof: str
    cta_text: str
    meta_primary_text: str
    meta_headline: str
    meta_description: str
    google_headlines: list[str] = Field(default_factory=list)  # <=30 chars each
    google_descriptions: list[str] = Field(default_factory=list)  # <=90 chars each
    google_keywords: list[str] = Field(default_factory=list)
    google_negative_keywords_note: str = ""
    image_prompt: str
    video_prompt: str
    video_storyboard: list[str] = Field(default_factory=list)


class GeneratedAdAsset(BaseModel):
    asset_id: str = Field(default_factory=lambda: str(uuid4()))
    campaign_id: str
    concept_id: str
    media_type: Literal["image", "video"]
    aspect_ratio: str
    platform_target: Literal["meta", "google", "both"]
    provider: str
    model: str
    mime_type: str
    file_name: str
    public_url: str
    width: int = 1080
    height: int = 1080
    duration_seconds: Optional[int] = None
    is_fallback_preview: bool = False
    status_note: str = ""
    approved_for_publish: bool = True
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class PlatformPublishReceipt(BaseModel):
    platform: Literal["meta", "google"]
    status: Literal["published", "draft_only", "blocked", "failed"]
    launch_mode: PublishStatusMode = "PAUSED"
    remote_campaign_id: Optional[str] = None
    remote_adset_or_group_id: Optional[str] = None
    remote_creative_id: Optional[str] = None
    remote_ad_id: Optional[str] = None
    message: str
    rollback_action: str = ""
    published_at: Optional[str] = None


class PlatformPerformanceSnapshot(BaseModel):
    platform: Literal["meta", "google"]
    attribution_window: str
    data_source: Literal["live_api", "manual_import", "none"]
    impressions: int = 0
    clicks: int = 0
    spend: float = 0.0
    conversions: float = 0.0
    conversion_value: float = 0.0
    ctr_pct: float = 0.0
    cpc: float = 0.0
    cpa: Optional[float] = None
    roas: Optional[float] = None
    frequency: Optional[float] = None
    fetched_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    notes: str = ""


class AdsHealthControlFinding(BaseModel):
    control_id: str
    platform: Literal["meta", "google", "cross_platform"]
    title: str
    severity: Literal["critical", "high", "medium", "informational"]
    status: Literal["pass", "fail", "unknown"]
    observation: str
    recommendation: str


class AdsOptimizationAction(BaseModel):
    title: str
    platform: Literal["meta", "google", "cross_platform"]
    priority: Literal["Critical", "High", "Medium", "Low"]
    action: str
    conversion_lag_gate: str
    sample_size_gate: str
    counter_hypothesis: str
    boundary_conditions: str
    rollback_step: str


class AdsResultsAnalysis(BaseModel):
    analyzed_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    meta_health_score: Optional[int] = None
    meta_coverage_pct: int = 0
    meta_coverage_status: Literal["graded", "provisional", "insufficient_evidence"] = "insufficient_evidence"
    google_health_score: Optional[int] = None
    google_coverage_pct: int = 0
    google_coverage_status: Literal["graded", "provisional", "insufficient_evidence"] = "insufficient_evidence"
    executive_summary: str
    snapshots: list[PlatformPerformanceSnapshot] = Field(default_factory=list)
    controls: list[AdsHealthControlFinding] = Field(default_factory=list)
    optimizations: list[AdsOptimizationAction] = Field(default_factory=list)


class AdsMonitoringConfig(BaseModel):
    """Regular background monitoring schedule per campaign."""

    enabled: bool = True
    interval_minutes: int = Field(default=60, ge=5, le=10080)
    last_checked_at: Optional[str] = None
    next_check_at: Optional[str] = None
    last_status: str = "Scheduled"
    checks_completed: int = 0


class AdsMonitoringAlert(BaseModel):
    """Anomaly, fatigue, delivery, or tracking alert raised during regular monitoring."""

    alert_id: str = Field(default_factory=lambda: str(uuid4())[:10])
    campaign_id: str
    business_name: str
    platform: Literal["meta", "google", "cross_platform"]
    severity: Literal["Critical", "Warning", "Info"]
    category: Literal["Delivery", "Creative Fatigue", "Efficiency", "Tracking", "Pacing"]
    title: str
    detail: str
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class AdsMonitoringHistoryPoint(BaseModel):
    """Time-series snapshot captured during scheduled or manual monitoring checks."""

    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    meta_spend: float = 0.0
    meta_clicks: int = 0
    meta_impressions: int = 0
    meta_conversions: float = 0.0
    meta_ctr_pct: float = 0.0
    google_spend: float = 0.0
    google_clicks: int = 0
    google_impressions: int = 0
    google_conversions: float = 0.0
    google_ctr_pct: float = 0.0
    meta_health_score: Optional[int] = None
    google_health_score: Optional[int] = None
    trigger: Literal["scheduled", "manual", "automation"] = "scheduled"


class AdsMonitoringUpdateRequest(BaseModel):
    enabled: bool
    interval_minutes: int = Field(default=60, ge=5, le=10080)
    run_now: bool = False


class AdCampaignWorkspace(BaseModel):
    campaign_id: str = Field(default_factory=lambda: str(uuid4()))
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    request: AdAutomationRequest
    stage: Literal["analyzed", "media_ready", "published", "results_analyzed"] = "analyzed"
    brand_dna: BrandDnaProfile
    unit_economics: UnitEconomicsPlan
    concepts: list[AdConceptSpec] = Field(default_factory=list)
    assets: list[GeneratedAdAsset] = Field(default_factory=list)
    publish_receipts: list[PlatformPublishReceipt] = Field(default_factory=list)
    results_analysis: Optional[AdsResultsAnalysis] = None
    monitoring: AdsMonitoringConfig = Field(default_factory=AdsMonitoringConfig)
    monitoring_history: list[AdsMonitoringHistoryPoint] = Field(default_factory=list)
    monitoring_alerts: list[AdsMonitoringAlert] = Field(default_factory=list)
    llm_model: Optional[str] = None


class AdsPortfolioOverview(BaseModel):
    """Unified overview across all Ads campaigns, creatives, accounts, and scheduled monitoring."""

    total_campaigns: int = 0
    published_campaigns: int = 0
    active_monitors: int = 0
    total_creatives: int = 0
    meta_spend_7d: float = 0.0
    meta_clicks_7d: int = 0
    meta_conversions_7d: float = 0.0
    google_spend_7d: float = 0.0
    google_clicks_7d: int = 0
    google_conversions_7d: float = 0.0
    avg_meta_health: Optional[int] = None
    avg_google_health: Optional[int] = None
    alerts: list[AdsMonitoringAlert] = Field(default_factory=list)
    campaigns: list["AdCampaignSummary"] = Field(default_factory=list)
    recent_timeline: list[dict[str, str]] = Field(default_factory=list)
    scheduler_interval_seconds: int = 60


class AdCampaignSummary(BaseModel):
    campaign_id: str
    business_name: str
    platforms: AdPlatform
    objective: AdObjective
    stage: str
    daily_budget: float
    currency: str
    assets_count: int
    published_platforms: list[str] = Field(default_factory=list)
    monitoring_enabled: bool = True
    monitoring_interval_minutes: int = 60
    last_checked_at: Optional[str] = None
    alerts_count: int = 0
    meta_health_score: Optional[int] = None
    google_health_score: Optional[int] = None
    updated_at: str


class PublishCampaignRequest(BaseModel):
    platforms: AdPlatform = "both"
    launch_status: PublishStatusMode = "PAUSED"
    concept_id: Optional[str] = None
    asset_id: Optional[str] = None
    destination_url: Optional[str] = None


class GenerateMediaRequest(BaseModel):
    concept_id: Optional[str] = None
    media_type: AdMediaPreference = "both"
    aspect_ratio: Literal["1:1", "9:16", "16:9", "4:5"] = "1:1"


class ManualMetricsImportRequest(BaseModel):
    platform: Literal["meta", "google"]
    impressions: int = Field(ge=0)
    clicks: int = Field(ge=0)
    spend: float = Field(ge=0.0)
    conversions: float = Field(ge=0.0, default=0.0)
    conversion_value: float = Field(ge=0.0, default=0.0)
    frequency: Optional[float] = Field(default=None, ge=0.0)


class AdsJobStatus(BaseModel):
    job_id: str
    status: Literal["queued", "running", "completed", "failed"]
    stage: str
    progress: int = Field(ge=0, le=100)
    message: str
    campaign_id: Optional[str] = None
    error: Optional[str] = None
    created_at: str
    updated_at: str
    result: Optional[AdCampaignWorkspace] = None
