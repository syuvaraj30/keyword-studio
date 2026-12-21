export type AuditSeverity = "Critical" | "High" | "Medium" | "Low" | "Info";
export type AuditEffort = "Low" | "Medium" | "High";

export interface SeoAuditRequest {
  url: string;
  max_pages?: number;
  run_id?: string | null;
  business_name?: string | null;
  industry?: string | null;
  target_keywords?: string[];
  include_ai_synthesis?: boolean;
}

export interface AuditFinding {
  id: string;
  category: string;
  title: string;
  severity: AuditSeverity;
  description: string;
  recommendation: string;
  effort: AuditEffort;
  surface: string;
  evidence: string | null;
  affected_urls: string[];
  verify_check: string | null;
}

export interface AuditCategoryScore {
  key: string;
  name: string;
  weight: number;
  score: number;
  weighted_points: number;
  what_works: string[];
  findings: AuditFinding[];
}

export interface PageAuditSnapshot {
  url: string;
  status_code: number | null;
  title: string;
  title_length: number;
  meta_description: string;
  meta_description_length: number;
  h1_count: number;
  h1_texts: string[];
  word_count: number;
  canonical_url: string | null;
  is_noindex: boolean;
  schema_types: string[];
  images_total: number;
  images_missing_alt: number;
  internal_links_count: number;
  external_links_count: number;
  response_time_ms: number | null;
  html_bytes: number;
  issues_count: number;
  top_issues: string[];
}

export interface TransportAuditSummary {
  https_enforced: boolean;
  http_redirects_to_https: boolean | null;
  tls_valid: boolean | null;
  tls_protocol: string | null;
  tls_days_until_expiry: number | null;
  hsts_present: boolean;
  csp_present: boolean;
  x_content_type_options_ok: boolean;
  frame_protection_ok: boolean;
  referrer_policy: string | null;
  www_canonical_consistent: boolean | null;
}

export interface AiReadinessAuditSummary {
  robots_txt_present: boolean;
  sitemap_present: boolean;
  sitemap_urls_count: number;
  llms_txt_present: boolean;
  llms_txt_valid_basics: boolean;
  markdown_alternate_present: boolean;
  webmcp_detected: boolean;
  ai_crawlers: Record<string, string>;
  citability_notes: string[];
}

export interface EeatScoreBreakdown {
  experience: number;
  expertise: number;
  authoritativeness: number;
  trustworthiness: number;
  overall_eeat: number;
  signals_found: string[];
  gaps: string[];
}

export interface KeywordAlignmentSummary {
  matched_keywords: string[];
  missing_keywords: string[];
  recommendations: string[];
}

export interface ActionPlanItem {
  priority: AuditSeverity;
  phase:
    | "Quick Wins (Days 1-7)"
    | "High-Impact Fixes (Weeks 2-3)"
    | "Content & Authority (Month 2)"
    | "Monitoring & Iteration";
  title: string;
  surface: string;
  effort: AuditEffort;
  impact: "High" | "Medium" | "Low";
  action: string;
  verify_check: string;
}

export interface FixKitArtifact {
  filename: string;
  title: string;
  language: "json" | "text" | "csv" | "markdown";
  target: string;
  content: string;
}

export interface SeoAuditResult {
  audit_id: string;
  run_id: string | null;
  url: string;
  domain: string;
  audited_at: string;
  health_score: number;
  health_grade: "Excellent" | "Good" | "Needs Work" | "Critical";
  business_type: string;
  executive_verdict: string;
  biggest_lever: string;
  pages_crawled: number;
  crawl_truncated: boolean;
  categories: AuditCategoryScore[];
  pages: PageAuditSnapshot[];
  transport: TransportAuditSummary;
  ai_readiness: AiReadinessAuditSummary;
  eeat: EeatScoreBreakdown;
  keyword_alignment: KeywordAlignmentSummary;
  action_plan: ActionPlanItem[];
  fix_kit: FixKitArtifact[];
  limitations: string[];
  llm_model: string | null;
}

export interface SeoAuditSummaryItem {
  audit_id: string;
  run_id: string | null;
  domain: string;
  url: string;
  health_score: number;
  health_grade: string;
  business_type: string;
  pages_crawled: number;
  audited_at: string;
}

export interface SeoAuditJobStatus {
  job_id: string;
  status: "queued" | "running" | "completed" | "failed";
  stage: string;
  progress: number;
  message: string;
  audit_id: string | null;
  error: string | null;
  created_at: string;
  updated_at: string;
  result: SeoAuditResult | null;
}
