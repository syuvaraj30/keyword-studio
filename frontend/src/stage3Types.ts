export const OPPORTUNITY_CATEGORIES = [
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
] as const;

export const CONTENT_FORMATS = [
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
] as const;

export const OUTREACH_STATUSES = [
  "Discovered",
  "Qualified",
  "Content generated",
  "Ready to publish",
  "Outreach sent",
  "Awaiting response",
  "Accepted",
  "Published",
  "Verified",
  "Rejected",
] as const;

export interface BacklinkCampaignProfile {
  campaign_id: string;
  agency_id: string;
  client_id: string;
  run_id: string | null;
  website_id: string | null;
  is_demo: boolean;
  business_name: string;
  website_url: string;
  business_category: string;
  business_description: string;
  products_services: string[];
  target_country: string;
  target_keywords: string[];
  target_landing_pages: string[];
  competitors: string[];
  seo_positioning_summary: string;
  ideal_publisher_types: string[];
  value_angles_for_outreach: string[];
  data_origin: string;
  created_at: string;
  updated_at: string;
}

export interface QualityRubricBreakdown {
  industry_relevance: number;
  organic_visibility: number;
  estimated_authority: number;
  content_quality: number;
  editorial_quality: number;
  spam_risk: number;
  indexability_indicators: number;
}

export interface WebsiteQualityAssessment {
  assessment_id: string;
  prospect_id: string;
  campaign_id: string;
  is_demo_estimate: boolean;
  estimate_label: string;
  rubric: QualityRubricBreakdown;
  total_score: number;
  classification: "High priority" | "Potential" | "Review required" | "Low priority";
  estimated_domain_authority: number;
  estimated_monthly_traffic: string;
  reasoning: string;
  live_evidence_used: boolean;
  supporting_evidence: string;
  assessed_at: string;
}

export interface BacklinkProspect {
  prospect_id: string;
  campaign_id: string;
  website_name: string;
  website_url: string;
  discovery_query: string;
  opportunity_category: string;
  description: string;
  relevance_to_industry: string;
  suggested_backlink_type: string;
  publishing_method: "Manual" | "Email outreach" | "Authorized API" | "WordPress publishing";
  reason_for_recommendation: string;
  estimated_opportunity_score: number;
  discovery_source: "LIVE_SEARCH" | "AI_SUGGESTED" | "USER_ADDED" | "DEMO_SAMPLE";
  discovered_verified: boolean;
  data_origin: string;
  selected: boolean;
  saved: boolean;
  status: string;
  assessment: WebsiteQualityAssessment | null;
  created_at: string;
  updated_at: string;
}

export interface CompetitorIntelRecord {
  competitor_id: string;
  campaign_id: string;
  competitor_url: string;
  competitor_name: string;
  positioning_summary: string;
  relevant_content_categories: string[];
  backlink_opportunity_searches: string[];
  shared_opportunity_suggestions: string[];
  recommended_client_actions: string[];
  data_origin: string;
  created_at: string;
}

export interface AnchorStrategyItem {
  anchor_id: string;
  campaign_id: string;
  target_landing_page: string;
  anchor_text: string;
  anchor_type: string;
  keyword_focus: string;
  rationale: string;
  approved: boolean;
  usage_count: number;
  repetition_warning: string | null;
  data_origin: string;
}

export interface ContentAssetRecord {
  asset_id: string;
  campaign_id: string;
  prospect_id: string;
  website_name: string;
  content_format: string;
  headline: string;
  body_content: string;
  short_bio: string;
  suggested_anchor_text: string;
  destination_url: string;
  meta_description: string;
  image_prompt: string;
  image_caption: string;
  alt_text: string;
  svg_data_uri: string;
  publishing_instructions: string;
  quality_evaluation_notes: string;
  approved: boolean;
  updated_at: string;
}

export interface OutreachPublishRecord {
  outreach_id: string;
  campaign_id: string;
  prospect_id: string;
  asset_id: string | null;
  website_name: string;
  website_url: string;
  opportunity_category: string;
  target_url: string;
  anchor_text: string;
  publishing_method: "Manual" | "Email outreach" | "Authorized API" | "WordPress publishing";
  status: string;
  email_subject: string;
  email_body: string;
  published_url: string | null;
  external_post_id: string | null;
  api_response_note: string;
  notes: string;
  updated_at: string;
}

export interface BacklinkRecord {
  backlink_id: string;
  campaign_id: string;
  prospect_id: string | null;
  outreach_id: string | null;
  website_name: string;
  published_url: string;
  target_url: string;
  observed_destination_url: string | null;
  extracted_anchor_text: string | null;
  http_status: number | null;
  rel_attributes: string[];
  link_type: string;
  is_nofollow: boolean;
  is_sponsored: boolean;
  is_ugc: boolean;
  canonical_url: string | null;
  meta_robots: string | null;
  x_robots_tag: string | null;
  indexable_indicator: string;
  verification_status: string;
  is_active: boolean;
  has_changed: boolean;
  change_summary: string;
  data_origin: string;
  last_checked_at: string;
}

export interface VerificationCheckLog {
  log_id: string;
  backlink_id: string;
  published_url: string;
  target_url: string;
  http_status: number | null;
  verification_status: string;
  extracted_anchor_text: string | null;
  observed_destination_url: string | null;
  rel_attributes: string[];
  canonical_url: string | null;
  indexable_indicator: string;
  error_detail: string | null;
  checked_at: string;
}

export interface MonitoringHistoryEntry {
  history_id: string;
  backlink_id: string;
  published_url: string;
  previous_status: string | null;
  current_status: string;
  change_detected: boolean;
  change_details: string[];
  http_status: number | null;
  extracted_anchor_text: string | null;
  link_type: string;
  canonical_url: string | null;
  checked_at: string;
}

export interface BacklinkDashboardSummary {
  campaign_id: string;
  is_demo: boolean;
  total_prospects: number;
  qualified_prospects: number;
  ai_content_kits_generated: number;
  outreach_campaigns_active: number;
  published_backlinks: number;
  verified_backlinks: number;
  lost_backlinks: number;
  changed_backlinks: number;
  pending_verification: number;
  avg_opportunity_score: number;
  quality_chart: Array<{ label: string; count: number }>;
  status_chart: Array<{ label: string; count: number }>;
  category_chart: Array<{ label: string; count: number }>;
  recent_activities: string[];
}

export interface CampaignWorkspaceState {
  campaign: BacklinkCampaignProfile;
  summary: BacklinkDashboardSummary;
  prospects: BacklinkProspect[];
  competitors: CompetitorIntelRecord[];
  anchors: AnchorStrategyItem[];
  content_assets: ContentAssetRecord[];
  outreach_records: OutreachPublishRecord[];
  backlinks: BacklinkRecord[];
  verification_logs: VerificationCheckLog[];
  monitoring_history: MonitoringHistoryEntry[];
}

export interface Stage3JobStatus {
  job_id: string;
  campaign_id: string;
  job_type: string;
  status: "queued" | "running" | "completed" | "failed";
  progress: number;
  message: string;
  processed_count: number;
  total_count: number;
  error: string | null;
}
