import type {
  BusinessFormPayload,
  DecisionReportData,
  KeywordSearchOutput,
  ProvidersStatus,
  ResearchJobStatus,
  RunSummaryItem,
  SearchIntent,
  RecommendedChannel,
  SeoOutreachGenerateRequest,
  SeoSiteSubmissionItem,
  SeoSubmissionStatus,
  WebsiteBuildOutput,
  WebsiteBuildRequest,
  WebsiteSummaryItem,
} from "./types";

const ACCESS_KEY_STORAGE = "keyword_studio_access_key";

export function getStoredAccessKey(): string {
  return sessionStorage.getItem(ACCESS_KEY_STORAGE) || "";
}

export function setStoredAccessKey(key: string): void {
  if (key) {
    sessionStorage.setItem(ACCESS_KEY_STORAGE, key);
  } else {
    sessionStorage.removeItem(ACCESS_KEY_STORAGE);
  }
}

export class UnauthorizedError extends Error {
  constructor(message = "Access key required or invalid") {
    super(message);
    this.name = "UnauthorizedError";
  }
}

export async function apiJson<T>(url: string, init?: RequestInit): Promise<T> {
  const accessKey = getStoredAccessKey();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...((init?.headers as Record<string, string>) || {}),
  };
  if (accessKey) {
    headers["X-App-Access-Key"] = accessKey;
  }

  const res = await fetch(url, {
    ...init,
    headers,
  });
  if (res.status === 401) {
    setStoredAccessKey("");
    throw new UnauthorizedError();
  }
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail || body);
    } catch {
      detail = await res.text();
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export function fetchAuthStatus(): Promise<{ auth_required: boolean; authenticated: boolean }> {
  return apiJson<{ auth_required: boolean; authenticated: boolean }>("/api/v1/auth/status");
}

export async function verifyAccessKey(accessKey: string): Promise<boolean> {
  const res = await fetch("/api/v1/auth/verify", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ access_key: accessKey }),
  });
  if (!res.ok) {
    return false;
  }
  setStoredAccessKey(accessKey);
  return true;
}

export function fetchProvidersStatus(): Promise<ProvidersStatus> {
  return apiJson<ProvidersStatus>("/api/v1/providers/status");
}

export function startResearchJob(
  payload: BusinessFormPayload,
  topN: number
): Promise<ResearchJobStatus> {
  return apiJson<ResearchJobStatus>(`/api/v1/research/jobs?top_n=${topN}`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function pollResearchJob(jobId: string): Promise<ResearchJobStatus> {
  return apiJson<ResearchJobStatus>(`/api/v1/research/jobs/${jobId}`);
}

export function fetchSavedRuns(): Promise<RunSummaryItem[]> {
  return apiJson<RunSummaryItem[]>("/api/v1/research/runs");
}

export function fetchRunDetail(runId: string): Promise<KeywordSearchOutput> {
  return apiJson<KeywordSearchOutput>(`/api/v1/research/runs/${runId}`);
}

export function deleteSavedRun(runId: string): Promise<{ deleted: boolean }> {
  return apiJson<{ deleted: boolean }>(`/api/v1/research/runs/${runId}`, {
    method: "DELETE",
  });
}

export function updateRunKeyword(
  runId: string,
  keywordId: string,
  patch: {
    is_selected?: boolean;
    cluster_name?: string;
    search_intent?: SearchIntent;
    recommended_channel?: RecommendedChannel;
  }
): Promise<KeywordSearchOutput> {
  return apiJson<KeywordSearchOutput>(
    `/api/v1/research/runs/${runId}/keywords/${keywordId}`,
    {
      method: "PATCH",
      body: JSON.stringify(patch),
    }
  );
}

export function getExportUrl(runId: string, format: "csv" | "json" | "xlsx" | "pdf"): string {
  const accessKey = getStoredAccessKey();
  const base = `/api/v1/research/runs/${runId}/export?format=${format}`;
  return accessKey ? `${base}&access_key=${encodeURIComponent(accessKey)}` : base;
}

export function getSerpExportUrl(runId: string, format: "csv" | "json"): string {
  const accessKey = getStoredAccessKey();
  const base = `/api/v1/research/runs/${runId}/export-serp?format=${format}`;
  return accessKey ? `${base}&access_key=${encodeURIComponent(accessKey)}` : base;
}

export function fetchDecisionReport(runId: string): Promise<DecisionReportData> {
  return apiJson<DecisionReportData>(`/api/v1/research/runs/${runId}/decision-report`);
}

export function computeInlineDecisionReport(run: KeywordSearchOutput): Promise<DecisionReportData> {
  return apiJson<DecisionReportData>("/api/v1/research/decision-report", {
    method: "POST",
    body: JSON.stringify(run),
  });
}

export function getDecisionReportExportUrl(runId: string, format: "csv" | "html" | "xlsx" | "pdf"): string {
  const accessKey = getStoredAccessKey();
  const base = `/api/v1/research/runs/${runId}/export-report?format=${format}`;
  return accessKey ? `${base}&access_key=${encodeURIComponent(accessKey)}` : base;
}

export function lookupSerpForRun(
  runId: string,
  query: string,
  countryCode?: string,
  languageCode?: string,
  digDeeper = false
): Promise<KeywordSearchOutput> {
  return apiJson<KeywordSearchOutput>(`/api/v1/research/runs/${runId}/serp-lookup`, {
    method: "POST",
    body: JSON.stringify({
      query,
      country_code: countryCode,
      language_code: languageCode,
      dig_deeper: digDeeper,
    }),
  });
}

export function fetchStandaloneSerp(
  query: string,
  countryCode?: string,
  languageCode?: string,
  digDeeper = false
): Promise<import("./types").SerpInsightsSummary> {
  return apiJson<import("./types").SerpInsightsSummary>("/api/v1/serp/insights", {
    method: "POST",
    body: JSON.stringify({
      query,
      country_code: countryCode,
      language_code: languageCode,
      dig_deeper: digDeeper,
    }),
  });
}

export function generateWebsite(payload: WebsiteBuildRequest): Promise<WebsiteBuildOutput> {
  return apiJson<WebsiteBuildOutput>("/api/v1/websites/generate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listWebsites(runId?: string): Promise<WebsiteSummaryItem[]> {
  const query = runId ? `?run_id=${encodeURIComponent(runId)}` : "";
  return apiJson<WebsiteSummaryItem[]>(`/api/v1/websites${query}`);
}

export function fetchWebsiteDetail(websiteId: string): Promise<WebsiteBuildOutput> {
  return apiJson<WebsiteBuildOutput>(`/api/v1/websites/${websiteId}`);
}

export function getWebsiteZipUrl(websiteId: string): string {
  const accessKey = getStoredAccessKey();
  const base = `/api/v1/websites/${websiteId}/export`;
  return accessKey ? `${base}?access_key=${encodeURIComponent(accessKey)}` : base;
}

export function generateSeoOutreach(
  payload: SeoOutreachGenerateRequest
): Promise<SeoSiteSubmissionItem[]> {
  return apiJson<SeoSiteSubmissionItem[]>("/api/v1/seo-outreach/generate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listSeoSubmissions(runId?: string): Promise<SeoSiteSubmissionItem[]> {
  const query = runId ? `?run_id=${encodeURIComponent(runId)}` : "";
  return apiJson<SeoSiteSubmissionItem[]>(`/api/v1/seo-outreach/submissions${query}`);
}

export function updateSeoSubmission(
  submissionId: string,
  patch: {
    status?: SeoSubmissionStatus;
    published_url?: string;
    notes?: string;
  }
): Promise<SeoSiteSubmissionItem> {
  return apiJson<SeoSiteSubmissionItem>(`/api/v1/seo-outreach/submissions/${submissionId}`, {
    method: "PATCH",
    body: JSON.stringify(patch),
  });
}

export function verifySeoBacklink(
  submissionId: string,
  publishedUrl?: string
): Promise<SeoSiteSubmissionItem> {
  return apiJson<SeoSiteSubmissionItem>(
    `/api/v1/seo-outreach/submissions/${submissionId}/verify`,
    {
      method: "POST",
      body: JSON.stringify({ published_url: publishedUrl || undefined }),
    }
  );
}

export function deleteSeoSubmission(submissionId: string): Promise<{ deleted: boolean }> {
  return apiJson<{ deleted: boolean }>(`/api/v1/seo-outreach/submissions/${submissionId}`, {
    method: "DELETE",
  });
}

export function getSeoOutreachExportUrl(runId?: string): string {
  const accessKey = getStoredAccessKey();
  const params = new URLSearchParams();
  if (runId) params.set("run_id", runId);
  if (accessKey) params.set("access_key", accessKey);
  const qs = params.toString();
  return qs ? `/api/v1/seo-outreach/export?${qs}` : "/api/v1/seo-outreach/export";
}
