export type CompetitionLevel = "LOW" | "MEDIUM" | "HIGH" | "UNSPECIFIED";
export type RecommendedChannel = "SEO_BLOG" | "SEO_SERVICE_PAGE" | "GOOGLE_ADS" | "BOTH";
export type SearchIntent = "informational" | "commercial" | "transactional" | "navigational";
export type DataOrigin = "verified_provider" | "ai_expanded_verified" | "ai_only_unverified";

export interface MonthlySearchPoint {
  year: number;
  month: number;
  search_volume: number;
}

export interface KeywordOutputItem {
  keyword_id: string;
  keyword_text: string;
  avg_monthly_searches: number | null;
  volume_min: number | null;
  volume_max: number | null;
  competition_level: CompetitionLevel;
  competition_index: number | null;
  keyword_difficulty: number | null;
  cpc_low: number | null;
  cpc_high: number | null;
  cpc_avg: number | null;
  low_top_of_page_bid_micros: number | null;
  high_top_of_page_bid_micros: number | null;
  monthly_searches: MonthlySearchPoint[];
  close_variants: string[];
  search_intent: SearchIntent;
  priority_score: number;
  is_selected: boolean;
  cluster_name: string;
  recommended_channel: RecommendedChannel;
  rationale: string | null;
  data_origin: DataOrigin;
  metrics_provider: string | null;
  metrics_verified: boolean;
}

export interface LLMClusterKeyword {
  keyword_text: string;
  search_intent: SearchIntent;
  priority_score: number;
  is_selected: boolean;
  rationale: string | null;
}

export interface LLMCluster {
  cluster_name: string;
  recommended_channel: RecommendedChannel;
  keywords: LLMClusterKeyword[];
}

export interface StrategySummary {
  seo_pillars: string[];
  ppc_targets: string[];
  rationale: string | null;
  quick_wins: string[];
}

export interface LocalizationSummary {
  seed_keywords: string[];
  ai_expanded_keywords: string[];
  country_code: string;
  city_region: string;
  language_code: string;
}

export interface PipelineMetadata {
  run_id: string;
  created_at: string;
  total_raw_ideas: number;
  deduplicated_count: number;
  sent_to_llm_count: number;
  validated_count: number;
  rejected_hallucinations: string[];
  llm_provider: string;
  llm_model: string;
  metrics_provider: string;
  metrics_verified: boolean;
  verified_keyword_count: number;
  unverified_keyword_count: number;
  cached_hits: number;
  provider_warnings: string[];
}

export interface PeopleAlsoAskItem {
  question: string;
  snippet: string | null;
  title: string | null;
  link: string | null;
  source_query: string;
}

export interface PeopleAlsoSearchForItem {
  query: string;
  source_query: string;
}

export interface SerpInsightsSummary {
  provider: string;
  verified: boolean;
  queried_seeds: string[];
  people_also_ask: PeopleAlsoAskItem[];
  people_also_search_for: PeopleAlsoSearchForItem[];
  autocomplete_suggestions?: string[];
  warnings: string[];
}

export interface KeywordSearchOutput {
  client_id: string | null;
  business_name: string;
  localization: LocalizationSummary;
  strategy_summary: StrategySummary;
  clusters: LLMCluster[];
  keywords: KeywordOutputItem[];
  metadata: PipelineMetadata;
  serp_insights?: SerpInsightsSummary;
}

export interface ResearchJobStatus {
  job_id: string;
  status: "queued" | "running" | "completed" | "failed";
  stage: string;
  progress: number;
  message: string;
  run_id: string | null;
  error: string | null;
  created_at: string;
  updated_at: string;
  result: KeywordSearchOutput | null;
}

export interface RunSummaryItem {
  run_id: string;
  business_name: string;
  industry: string;
  country_code: string;
  city_region: string;
  keyword_count: number;
  verified_keyword_count: number;
  metrics_provider: string;
  metrics_verified: boolean;
  created_at: string;
}

export interface ProvidersStatus {
  gemini: {
    configured: boolean;
    model: string;
    expansion_model: string;
    url_context_enabled: boolean;
  };
  metrics: {
    active_provider: string;
    verified_metrics_available: boolean;
    available_providers: {
      dataforseo: boolean;
      keywords_everywhere: boolean;
    };
  };
  serp?: {
    active_provider: string;
    verified_serp_available: boolean;
    available_providers: {
      serper: boolean;
      serpapi: boolean;
      dataforseo: boolean;
    };
  };
}

export interface DecisionBucketSummary {
  bucket_name: string;
  focus: string;
  recommended_timeline: string;
  keyword_count: number;
  avg_priority_score: number;
  verified_monthly_volume: number | null;
  avg_verified_cpc: number | null;
  top_keywords: string[];
}

export interface DecisionClusterRecommendation {
  cluster_name: string;
  recommended_channel: RecommendedChannel;
  verdict: string;
  keyword_count: number;
  avg_priority_score: number;
  verified_monthly_volume: number | null;
  avg_verified_cpc: number | null;
  landing_page_type: string;
  recommended_action: string;
  top_keywords: string[];
}

export interface DecisionReportData {
  run_id: string;
  business_name: string;
  city_region: string;
  country_code: string;
  metrics_verified: boolean;
  metrics_provider: string;
  total_keywords: number;
  organic_keyword_count: number;
  paid_keyword_count: number;
  dual_channel_count: number;
  blog_keyword_count: number;
  executive_summary: string;
  buckets: DecisionBucketSummary[];
  cluster_recommendations: DecisionClusterRecommendation[];
  decision_rules: string[];
}

export type WebsiteBusinessModel = "INFORMATIONAL" | "ECOMMERCE";

export type WebsitePageType =
  | "HOME"
  | "SERVICES_HUB"
  | "SERVICE"
  | "BLOG"
  | "SHOP"
  | "PRODUCT_CATEGORY"
  | "ABOUT"
  | "CONTACT"
  | "SHIPPING_POLICY"
  | "RETURN_POLICY"
  | "TERMS_CONDITIONS"
  | "PRIVACY_POLICY";

export interface WebsiteWidgetsConfig {
  whatsapp_enabled: boolean;
  whatsapp_number?: string | null;
  whatsapp_message?: string | null;
  calendly_enabled: boolean;
  calendly_url?: string | null;
  calendly_label?: string;
  live_chat_enabled: boolean;
  live_chat_provider?: "BUILTIN" | "TAWK" | "CRISP";
  live_chat_greeting?: string | null;
  live_chat_widget_id?: string | null;
}

export interface EcommerceConfig {
  currency_code: string;
  payment_gateways: string[];
  shipping_summary: string;
  return_window_days: number;
}

export interface WebsiteMediaAsset {
  slot: string;
  label: string;
  url: string;
  alt: string;
  source: string;
}

export interface ValidatedWebsitePage {
  page_id: string;
  page_type: WebsitePageType;
  service_name: string | null;
  title: string;
  meta_description: string;
  slug: string;
  url_path: string;
  primary_keyword: string;
  html_content: string;
  full_html: string;
}

export interface WebsiteSummaryItem {
  website_id: string;
  run_id: string | null;
  client_id: string | null;
  agency_id: string | null;
  business_name: string;
  website_mode: string;
  cms_type: string;
  status: string;
  base_url: string;
  privacy_policy_url: string;
  page_count: number;
  created_at: string;
}

export interface DesignThemeSpec {
  palette_id: string;
  palette_name: string;
  trade: string;
  site_kind: string;
  bg: string;
  surface: string;
  ink: string;
  muted: string;
  accent: string;
  accent_ink: string;
  is_dark: boolean;
  display_font: string;
  body_font: string;
  fonts_url: string;
}

export interface WebsiteBuildOutput {
  website_id: string;
  run_id: string | null;
  client_id: string | null;
  agency_id: string | null;
  business_name: string;
  location_city_region: string;
  client_phone: string;
  language_code: string;
  website_mode: string;
  cms_type: string;
  business_model?: WebsiteBusinessModel;
  widgets?: WebsiteWidgetsConfig;
  ecommerce_config?: EcommerceConfig;
  media_assets?: WebsiteMediaAsset[];
  status: string;
  base_url: string;
  home_url: string;
  contact_url: string;
  privacy_policy_url: string;
  llm_model: string;
  selected_keywords_count: number;
  design_theme?: DesignThemeSpec | null;
  pages: ValidatedWebsitePage[];
  validation_warnings: string[];
  created_at: string;
}

export interface WebsiteBuildRequest {
  run_id?: string;
  business_name?: string;
  business_description?: string;
  services?: string[];
  location_city_region?: string;
  target_audience?: string;
  client_phone: string;
  language_code?: string;
  business_model?: WebsiteBusinessModel;
  widgets?: WebsiteWidgetsConfig;
  ecommerce_config?: EcommerceConfig;
  keywords?: Array<{
    keyword_id?: string;
    keyword_text: string;
    keyword_cluster: string;
    search_intent: SearchIntent;
    recommended_channel: RecommendedChannel;
    is_selected: boolean;
  }>;
}

export interface BusinessFormPayload {
  business_name: string;
  business_description: string;
  industry: string;
  location_country_code: string;
  location_city_region: string;
  services: string[];
  target_audience: string;
  language_code: string;
  existing_website_url: string | null;
  metrics_provider_override: string | null;
}

export type SeoSubmissionStatus =
  | "READY_TO_POST"
  | "MANUAL_VERIFICATION_REQUIRED"
  | "USER_POSTED"
  | "BACKLINK_VERIFIED"
  | "LINK_NOT_FOUND";

export interface OutreachVideoScene {
  timecode: string;
  visual_direction: string;
  voiceover_line: string;
  on_screen_text: string;
}

export interface OutreachTextPackage {
  headline: string;
  summary_bio: string;
  body_copy: string;
  anchor_text: string;
  target_url_with_utm: string;
  html_snippet: string;
}

export interface OutreachImagePackage {
  image_title: string;
  alt_text: string;
  caption: string;
  design_brief: string;
  svg_data_uri: string;
}

export interface OutreachVideoPackage {
  video_title: string;
  duration_seconds: number;
  hook_line: string;
  scenes: OutreachVideoScene[];
  description_with_link: string;
  hashtags: string[];
}

export interface SeoSiteSubmissionItem {
  submission_id: string;
  run_id: string | null;
  website_id: string | null;
  business_name: string;
  target_site_url: string;
  target_site_domain: string;
  site_title: string;
  platform_type: string;
  requires_manual_signin: boolean;
  gate_notice: string | null;
  target_backlink_url: string;
  anchor_text: string;
  status: SeoSubmissionStatus;
  text_package: OutreachTextPackage | null;
  image_package: OutreachImagePackage | null;
  video_package: OutreachVideoPackage | null;
  published_url: string | null;
  verified_http_status: number | null;
  backlink_found: boolean | null;
  rel_attribute: string | null;
  notes: string;
  created_at: string;
  updated_at: string;
}

export interface SeoOutreachGenerateRequest {
  run_id?: string;
  website_id?: string;
  business_name?: string;
  business_description?: string;
  location_city_region?: string;
  target_backlink_url: string;
  target_sites: string[];
  anchor_keywords?: string[];
  include_text: boolean;
  include_image: boolean;
  include_video: boolean;
}
