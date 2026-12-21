export type AdPlatform = "meta" | "google" | "both";
export type AdMediaPreference = "image" | "video" | "both";
export type AdObjective = "LEADS" | "SALES" | "TRAFFIC" | "AWARENESS";
export type PublishStatusMode = "PAUSED" | "ACTIVE";

export interface ConnectedAdAccountPublic {
  platform: "meta" | "google";
  connected: boolean;
  account_name: string;
  account_identifier: string;
  secondary_identifier: string;
  currency: string;
  verified: boolean;
  verification_message: string;
  token_masked: string;
  updated_at: string;
}

export interface AdAccountsStatusResponse {
  meta: ConnectedAdAccountPublic;
  google: ConnectedAdAccountPublic;
}

export interface AdAutomationRequest {
  business_name: string;
  website_url: string;
  offer_summary: string;
  industry: string;
  objective: AdObjective;
  platforms: AdPlatform;
  media_preference: AdMediaPreference;
  daily_budget: number;
  currency: string;
  target_country: string;
  target_region: string;
  target_audience: string;
  auto_generate_media: boolean;
  auto_publish: boolean;
  publish_status: PublishStatusMode;
}

export interface BrandDnaProfile {
  brand_name: string;
  website_url: string;
  offer_clarity: string;
  value_proposition: string;
  proof_points: string[];
  objections_to_address: string[];
  visual_style: string;
  brand_colors: string[];
  landing_page_readiness: string;
  landing_page_issues: string[];
}

export interface UnitEconomicsPlan {
  daily_budget: number;
  monthly_budget_estimate: number;
  currency: string;
  meta_daily_split: number;
  google_daily_split: number;
  recommended_bidding_meta: string;
  recommended_bidding_google: string;
  learning_phase_note: string;
  break_even_note: string;
}

export interface AdConceptSpec {
  concept_id: string;
  title: string;
  angle: string;
  hook: string;
  promise: string;
  proof: string;
  cta_text: string;
  meta_primary_text: string;
  meta_headline: string;
  meta_description: string;
  google_headlines: string[];
  google_descriptions: string[];
  google_keywords: string[];
  google_negative_keywords_note: string;
  image_prompt: string;
  video_prompt: string;
  video_storyboard: string[];
}

export interface GeneratedAdAsset {
  asset_id: string;
  campaign_id: string;
  concept_id: string;
  media_type: "image" | "video";
  aspect_ratio: string;
  platform_target: AdPlatform;
  provider: string;
  model: string;
  mime_type: string;
  file_name: string;
  public_url: string;
  width: number;
  height: number;
  duration_seconds: number | null;
  is_fallback_preview: boolean;
  status_note: string;
  approved_for_publish: boolean;
  created_at: string;
}

export interface PlatformPublishReceipt {
  platform: "meta" | "google";
  status: "published" | "draft_only" | "blocked" | "failed";
  launch_mode: PublishStatusMode;
  remote_campaign_id: string | null;
  remote_adset_or_group_id: string | null;
  remote_creative_id: string | null;
  remote_ad_id: string | null;
  message: string;
  rollback_action: string;
  published_at: string | null;
}

export interface PlatformPerformanceSnapshot {
  platform: "meta" | "google";
  attribution_window: string;
  data_source: "live_api" | "manual_import" | "none";
  impressions: number;
  clicks: number;
  spend: number;
  conversions: number;
  conversion_value: number;
  ctr_pct: number;
  cpc: number;
  cpa: number | null;
  roas: number | null;
  frequency: number | null;
  fetched_at: string;
  notes: string;
}

export interface AdsHealthControlFinding {
  control_id: string;
  platform: "meta" | "google" | "cross_platform";
  title: string;
  severity: "critical" | "high" | "medium" | "informational";
  status: "pass" | "fail" | "unknown";
  observation: string;
  recommendation: string;
}

export interface AdsOptimizationAction {
  title: string;
  platform: "meta" | "google" | "cross_platform";
  priority: "Critical" | "High" | "Medium" | "Low";
  action: string;
  conversion_lag_gate: string;
  sample_size_gate: string;
  counter_hypothesis: string;
  boundary_conditions: string;
  rollback_step: string;
}

export interface AdsResultsAnalysis {
  analyzed_at: string;
  meta_health_score: number | null;
  meta_coverage_pct: number;
  meta_coverage_status: "graded" | "provisional" | "insufficient_evidence";
  google_health_score: number | null;
  google_coverage_pct: number;
  google_coverage_status: "graded" | "provisional" | "insufficient_evidence";
  executive_summary: string;
  snapshots: PlatformPerformanceSnapshot[];
  controls: AdsHealthControlFinding[];
  optimizations: AdsOptimizationAction[];
}

export interface AdCampaignWorkspace {
  campaign_id: string;
  created_at: string;
  updated_at: string;
  request: AdAutomationRequest;
  stage: "analyzed" | "media_ready" | "published" | "results_analyzed";
  brand_dna: BrandDnaProfile;
  unit_economics: UnitEconomicsPlan;
  concepts: AdConceptSpec[];
  assets: GeneratedAdAsset[];
  publish_receipts: PlatformPublishReceipt[];
  results_analysis: AdsResultsAnalysis | null;
  llm_model: string | null;
}

export interface AdCampaignSummary {
  campaign_id: string;
  business_name: string;
  platforms: AdPlatform;
  objective: AdObjective;
  stage: string;
  daily_budget: number;
  currency: string;
  assets_count: number;
  published_platforms: string[];
  updated_at: string;
}

export interface AdsJobStatus {
  job_id: string;
  status: "queued" | "running" | "completed" | "failed";
  stage: string;
  progress: number;
  message: string;
  campaign_id: string | null;
  error: string | null;
  created_at: string;
  updated_at: string;
  result: AdCampaignWorkspace | null;
}
