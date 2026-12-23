import { apiJson, getStoredAccessKey } from "./api";
import type {
  SeoAuditJobStatus,
  SeoAuditRequest,
  SeoAuditResult,
  SeoAuditSummaryItem,
} from "./seoAuditTypes";

export function startSeoAuditJob(payload: SeoAuditRequest): Promise<SeoAuditJobStatus> {
  return apiJson<SeoAuditJobStatus>("/api/v1/seo-audit/jobs", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function pollSeoAuditJob(jobId: string): Promise<SeoAuditJobStatus> {
  return apiJson<SeoAuditJobStatus>(`/api/v1/seo-audit/jobs/${jobId}`);
}

export function listSeoAudits(runId?: string): Promise<SeoAuditSummaryItem[]> {
  const qs = runId ? `?run_id=${encodeURIComponent(runId)}` : "";
  return apiJson<SeoAuditSummaryItem[]>(`/api/v1/seo-audit/audits${qs}`);
}

export function getSeoAuditDetail(auditId: string): Promise<SeoAuditResult> {
  return apiJson<SeoAuditResult>(`/api/v1/seo-audit/audits/${auditId}`);
}

export function deleteSeoAudit(auditId: string): Promise<{ deleted: boolean }> {
  return apiJson<{ deleted: boolean }>(`/api/v1/seo-audit/audits/${auditId}`, {
    method: "DELETE",
  });
}

export function getSeoAuditExportUrl(
  auditId: string,
  format: "pdf" | "html" | "xlsx" | "md" | "json"
): string {
  const accessKey = getStoredAccessKey();
  const base = `/api/v1/seo-audit/audits/${auditId}/export?format=${format}`;
  return accessKey ? `${base}&access_key=${encodeURIComponent(accessKey)}` : base;
}
