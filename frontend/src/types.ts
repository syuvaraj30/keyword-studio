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

export type WebsitePageType = "HOME" | "SERVICE" | "ABOUT" | "CONTACT" | "PRIVACY_POLICY";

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
