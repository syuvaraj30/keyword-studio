"""Pydantic models for the Scratch-to-End AI Digital Marketing OS."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal, Optional
from uuid import uuid4

from pydantic import BaseModel, Field


MarketingBusinessModel = Literal[
    "SaaS",
    "E-commerce",
    "Local Service",
    "B2B Agency / Services",
    "Info Product / Course",
    "Mobile App",
    "Marketplace",
]

FunnelStage = Literal[
    "Acquisition",
    "Activation",
    "Retention",
    "Referral",
    "Revenue",
]

TaskStatus = Literal["todo", "in_progress", "done"]


class MarketingSkillInfo(BaseModel):
    slug: str
    title: str
    stage: str
    description: str
    sections: list[str] = Field(default_factory=list)
    reference_topics: list[str] = Field(default_factory=list)


class ProductMarketingContext(BaseModel):
    """Foundational brand positioning & ICP context shared by all 53 skills."""

    business_name: str
    website_url: str = ""
    industry: str = "SaaS"
    business_model: MarketingBusinessModel = "SaaS"
    target_market: str = "United States"
    monthly_budget: float = Field(default=2000.0, ge=0.0)
    currency: str = "USD"
    team_size: str = "Solo / Lean team"
    primary_goal: str = "Generate qualified leads & revenue from scratch"
    product_overview: str = ""
    ideal_customer_profile: str = ""
    core_problems: list[str] = Field(default_factory=list)
    positioning_statement: str = ""
    unique_differentiators: list[str] = Field(default_factory=list)
    competitor_alternatives: list[str] = Field(default_factory=list)
    key_objections: list[str] = Field(default_factory=list)
    proof_points: list[str] = Field(default_factory=list)
    offer_and_pricing: str = ""
    brand_voice: str = "Clear, credible, direct, zero fluff"
    competitor_urls: list[str] = Field(default_factory=list)
    goals_90_day: list[str] = Field(default_factory=list)


class LiveCompetitorProfile(BaseModel):
    name: str
    url: str = ""
    observed_positioning: str = ""
    pricing_or_offer_cues: str = ""
    key_gaps_we_can_win: list[str] = Field(default_factory=list)
    verified_from_crawl: bool = False


class InternetIntelReport(BaseModel):
    analyzed_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    research_focus: str = ""
    summary: str = ""
    own_site_audit: dict[str, str] = Field(default_factory=dict)
    competitors: list[LiveCompetitorProfile] = Field(default_factory=list)
    live_demand_signals: list[str] = Field(default_factory=list)
    ai_search_geo_snapshot: str = ""
    winning_opportunities: list[str] = Field(default_factory=list)
    sources_checked: list[str] = Field(default_factory=list)
    data_mode: str = "crawled_sites_and_autocomplete"
    llm_model: Optional[str] = None


class AarrrActionItem(BaseModel):
    task_id: str = Field(default_factory=lambda: str(uuid4())[:10])
    funnel_stage: FunnelStage
    title: str
    skill_slug: str
    channel: str
    impact: Literal["High", "Medium", "Low"] = "High"
    effort: Literal["Low", "Medium", "High"] = "Medium"
    status: TaskStatus = "todo"
    detail: str = ""


class MarketingPlanReport(BaseModel):
    generated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    executive_summary: str
    market_quality_gate: str
    positioning_summary: str
    aarrr_focus: dict[str, str] = Field(default_factory=dict)
    ninety_day_sprints: list[str] = Field(default_factory=list)
    budget_allocation: list[str] = Field(default_factory=list)
    growth_ideas: list[str] = Field(default_factory=list)
    measurement_and_loops: list[str] = Field(default_factory=list)


class CouncilAdvisorTake(BaseModel):
    advisor_name: str
    lens: str
    recommendation: str
    key_risk: str


class MarketingCouncilReport(BaseModel):
    session_id: str = Field(default_factory=lambda: str(uuid4())[:10])
    question: str
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    takes: list[CouncilAdvisorTake] = Field(default_factory=list)
    disagreements: list[str] = Field(default_factory=list)
    chair_synthesis: str = ""


class MarketingDeliverable(BaseModel):
    deliverable_id: str = Field(default_factory=lambda: str(uuid4())[:10])
    skill_slug: str
    skill_title: str
    stage: str
    prompt_input: str
    content_markdown: str
    key_actions: list[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class MarketingWorkspace(BaseModel):
    workspace_id: str = Field(default_factory=lambda: str(uuid4()))
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    linked_run_id: Optional[str] = None
    linked_campaign_id: Optional[str] = None
    context: ProductMarketingContext
    plan: Optional[MarketingPlanReport] = None
    council_sessions: list[MarketingCouncilReport] = Field(default_factory=list)
    deliverables: list[MarketingDeliverable] = Field(default_factory=list)
    funnel_tasks: list[AarrrActionItem] = Field(default_factory=list)
    internet_intel: Optional[InternetIntelReport] = None
    llm_model: Optional[str] = None


class MarketingWorkspaceSummary(BaseModel):
    workspace_id: str
    business_name: str
    industry: str
    business_model: str
    deliverables_count: int = 0
    tasks_done: int = 0
    tasks_total: int = 0
    has_plan: bool = False
    internet_analyzed: bool = False
    updated_at: str


class CreateMarketingWorkspaceRequest(BaseModel):
    business_name: str = Field(min_length=1, max_length=120)
    website_url: str = Field(default="", max_length=300)
    industry: str = Field(default="SaaS", max_length=80)
    business_model: MarketingBusinessModel = "SaaS"
    target_market: str = Field(default="United States", max_length=120)
    product_summary: str = Field(min_length=4, max_length=2000)
    target_audience: str = Field(default="Ideal buyers & decision makers", max_length=300)
    offer_and_pricing: str = Field(default="", max_length=500)
    monthly_budget: float = Field(default=2000.0, ge=0.0)
    currency: str = Field(default="USD", max_length=6)
    team_size: str = Field(default="Solo / Lean team", max_length=80)
    primary_goal: str = Field(default="Build pipeline & revenue from scratch", max_length=240)
    linked_run_id: Optional[str] = None
    linked_campaign_id: Optional[str] = None
    competitor_urls: list[str] = Field(default_factory=list)
    analyze_internet: bool = True
    auto_generate_plan: bool = True


class RunInternetIntelRequest(BaseModel):
    competitor_urls: list[str] = Field(default_factory=list)
    research_focus: str = Field(default="", max_length=600)


class GeneratePlanRequest(BaseModel):
    focus_notes: str = Field(default="", max_length=800)


class RunCouncilRequest(BaseModel):
    question: str = Field(min_length=5, max_length=1200)


class RunSkillRequest(BaseModel):
    skill_slug: str = Field(min_length=2, max_length=80)
    user_goal: str = Field(default="", max_length=2000)
    extra_context: str = Field(default="", max_length=2000)


class UpdateTaskStatusRequest(BaseModel):
    status: TaskStatus
