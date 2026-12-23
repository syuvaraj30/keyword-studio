"""Pydantic models for the full-site SEO Audit engine and API."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal, Optional
from uuid import uuid4

from pydantic import BaseModel, Field

AuditSeverity = Literal["Critical", "High", "Medium", "Low", "Info"]
AuditEffort = Literal["Low", "Medium", "High"]
AuditSurface = Literal["Codebase/CMS", "Hosting/DNS", "Content/Copy", "Off-Site Accounts"]
ActionPhase = Literal[
    "Quick Wins (Days 1-7)",
    "High-Impact Fixes (Weeks 2-3)",
    "Content & Authority (Month 2)",
    "Monitoring & Iteration",
]


class SeoAuditRequest(BaseModel):
    """Input payload to start a full-site SEO Audit job."""

    url: str = Field(..., min_length=3, max_length=500)
    max_pages: int = Field(default=10, ge=1, le=25)
    run_id: Optional[str] = None
    business_name: Optional[str] = None
    industry: Optional[str] = None
    target_keywords: list[str] = Field(default_factory=list)
    include_ai_synthesis: bool = True


class AuditFinding(BaseModel):
    """Single evidence-backed finding discovered during the SEO audit."""

    id: str
    category: str
    title: str
    severity: AuditSeverity
    description: str
    recommendation: str
    effort: AuditEffort = "Medium"
    surface: AuditSurface = "Codebase/CMS"
    evidence: Optional[str] = None
    affected_urls: list[str] = Field(default_factory=list)
    verify_check: Optional[str] = None


class AuditCategoryScore(BaseModel):
    """Weighted score and findings for one of the 7 SEO audit categories."""

    key: str
    name: str
    weight: int
    score: int = Field(ge=0, le=100)
    weighted_points: float
    what_works: list[str] = Field(default_factory=list)
    findings: list[AuditFinding] = Field(default_factory=list)


class PageAuditSnapshot(BaseModel):
    """Deterministic on-page signals collected for one crawled URL."""

    url: str
    status_code: Optional[int] = None
    title: str = ""
    title_length: int = 0
    meta_description: str = ""
    meta_description_length: int = 0
    h1_count: int = 0
    h1_texts: list[str] = Field(default_factory=list)
    word_count: int = 0
    canonical_url: Optional[str] = None
    is_noindex: bool = False
    schema_types: list[str] = Field(default_factory=list)
    images_total: int = 0
    images_missing_alt: int = 0
    internal_links_count: int = 0
    external_links_count: int = 0
    response_time_ms: Optional[int] = None
    html_bytes: int = 0
    issues_count: int = 0
    top_issues: list[str] = Field(default_factory=list)


class TransportAuditSummary(BaseModel):
    """TLS, HTTP->HTTPS redirect, canonical host, and security header checks."""

    https_enforced: bool = False
    http_redirects_to_https: Optional[bool] = None
    tls_valid: Optional[bool] = None
    tls_protocol: Optional[str] = None
    tls_days_until_expiry: Optional[int] = None
    hsts_present: bool = False
    csp_present: bool = False
    x_content_type_options_ok: bool = False
    frame_protection_ok: bool = False
    referrer_policy: Optional[str] = None
    www_canonical_consistent: Optional[bool] = None


class AiReadinessAuditSummary(BaseModel):
    """AI search / GEO and agent-readiness HTTP checks."""

    robots_txt_present: bool = False
    sitemap_present: bool = False
    sitemap_urls_count: int = 0
    llms_txt_present: bool = False
    llms_txt_valid_basics: bool = False
    markdown_alternate_present: bool = False
    webmcp_detected: bool = False
    ai_crawlers: dict[str, str] = Field(default_factory=dict)
    citability_notes: list[str] = Field(default_factory=list)


class EeatScoreBreakdown(BaseModel):
    """E-E-A-T breakdown weighted per Quality Rater Guidelines framework."""

    experience: int = Field(ge=0, le=100)
    expertise: int = Field(ge=0, le=100)
    authoritativeness: int = Field(ge=0, le=100)
    trustworthiness: int = Field(ge=0, le=100)
    overall_eeat: int = Field(ge=0, le=100)
    signals_found: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)


class KeywordAlignmentSummary(BaseModel):
    """Comparison between target keywords (if provided) and crawled page content."""

    matched_keywords: list[str] = Field(default_factory=list)
    missing_keywords: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)


class ActionPlanItem(BaseModel):
    """Prioritized action item for the phased remediation roadmap."""

    priority: AuditSeverity
    phase: ActionPhase
    title: str
    surface: AuditSurface = "Codebase/CMS"
    effort: AuditEffort = "Medium"
    impact: Literal["High", "Medium", "Low"] = "Medium"
    action: str
    verify_check: str


class FixKitArtifact(BaseModel):
    """Ready-to-paste remediation snippet grounded in observed site facts."""

    filename: str
    title: str
    language: Literal["json", "text", "csv", "markdown"]
    target: str
    content: str


class SeoAuditResult(BaseModel):
    """Complete SEO Audit deliverable envelope."""

    audit_id: str = Field(default_factory=lambda: str(uuid4()))
    run_id: Optional[str] = None
    business_name: Optional[str] = None
    url: str
    domain: str
    audited_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    health_score: int = Field(ge=0, le=100)
    health_grade: Literal["Excellent", "Good", "Needs Work", "Critical"]
    business_type: str
    executive_verdict: str
    biggest_lever: str
    pages_crawled: int
    crawl_truncated: bool = False
    categories: list[AuditCategoryScore] = Field(default_factory=list)
    pages: list[PageAuditSnapshot] = Field(default_factory=list)
    transport: TransportAuditSummary = Field(default_factory=TransportAuditSummary)
    ai_readiness: AiReadinessAuditSummary = Field(default_factory=AiReadinessAuditSummary)
    eeat: EeatScoreBreakdown
    keyword_alignment: KeywordAlignmentSummary = Field(default_factory=KeywordAlignmentSummary)
    action_plan: list[ActionPlanItem] = Field(default_factory=list)
    fix_kit: list[FixKitArtifact] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    llm_model: Optional[str] = None


class SeoAuditSummaryItem(BaseModel):
    """Lightweight summary for saved SEO audit history lists."""

    audit_id: str
    run_id: Optional[str] = None
    domain: str
    url: str
    health_score: int
    health_grade: str
    business_type: str
    pages_crawled: int
    audited_at: str


class SeoAuditJobStatus(BaseModel):
    """Async polling status for a running SEO audit job."""

    job_id: str
    status: Literal["queued", "running", "completed", "failed"]
    stage: str
    progress: int = Field(ge=0, le=100)
    message: str
    audit_id: Optional[str] = None
    error: Optional[str] = None
    created_at: str
    updated_at: str
    result: Optional[SeoAuditResult] = None
