export type MarketingBusinessModel =
  | "SaaS"
  | "E-commerce"
  | "Local Service"
  | "B2B Agency / Services"
  | "Info Product / Course"
  | "Mobile App"
  | "Marketplace";

export type FunnelStage =
  | "Acquisition"
  | "Activation"
  | "Retention"
  | "Referral"
  | "Revenue";

export type TaskStatus = "todo" | "in_progress" | "done";

export interface MarketingSkillInfo {
  slug: string;
  title: string;
  stage: string;
  description: string;
  sections: string[];
  reference_topics: string[];
}

export interface ProductMarketingContext {
  business_name: string;
  website_url: string;
  industry: string;
  business_model: MarketingBusinessModel;
  target_market: string;
  monthly_budget: number;
  currency: string;
  team_size: string;
  primary_goal: string;
  product_overview: string;
  ideal_customer_profile: string;
  core_problems: string[];
  positioning_statement: string;
  unique_differentiators: string[];
  competitor_alternatives: string[];
  key_objections: string[];
  proof_points: string[];
  offer_and_pricing: string;
  brand_voice: string;
  goals_90_day: string[];
}

export interface AarrrActionItem {
  task_id: string;
  funnel_stage: FunnelStage;
  title: string;
  skill_slug: string;
  channel: string;
  impact: "High" | "Medium" | "Low";
  effort: "Low" | "Medium" | "High";
  status: TaskStatus;
  detail: string;
}

export interface MarketingPlanReport {
  generated_at: string;
  executive_summary: string;
  market_quality_gate: string;
  positioning_summary: string;
  aarrr_focus: Record<string, string>;
  ninety_day_sprints: string[];
  budget_allocation: string[];
  growth_ideas: string[];
  measurement_and_loops: string[];
}

export interface CouncilAdvisorTake {
  advisor_name: string;
  lens: string;
  recommendation: string;
  key_risk: string;
}

export interface MarketingCouncilReport {
  session_id: string;
  question: string;
  created_at: string;
  takes: CouncilAdvisorTake[];
  disagreements: string[];
  chair_synthesis: string;
}

export interface MarketingDeliverable {
  deliverable_id: string;
  skill_slug: string;
  skill_title: string;
  stage: string;
  prompt_input: string;
  content_markdown: string;
  key_actions: string[];
  created_at: string;
}

export interface MarketingWorkspace {
  workspace_id: string;
  created_at: string;
  updated_at: string;
  linked_run_id: string | null;
  linked_campaign_id: string | null;
  context: ProductMarketingContext;
  plan: MarketingPlanReport | null;
  council_sessions: MarketingCouncilReport[];
  deliverables: MarketingDeliverable[];
  funnel_tasks: AarrrActionItem[];
  llm_model: string | null;
}

export interface MarketingWorkspaceSummary {
  workspace_id: string;
  business_name: string;
  industry: string;
  business_model: string;
  deliverables_count: number;
  tasks_done: number;
  tasks_total: number;
  has_plan: boolean;
  updated_at: string;
}

export interface CreateMarketingWorkspaceRequest {
  business_name: string;
  website_url: string;
  industry: string;
  business_model: MarketingBusinessModel;
  target_market: string;
  product_summary: string;
  target_audience: string;
  offer_and_pricing: string;
  monthly_budget: number;
  currency: string;
  team_size: string;
  primary_goal: string;
  linked_run_id?: string;
  linked_campaign_id?: string;
  auto_generate_plan: boolean;
}
