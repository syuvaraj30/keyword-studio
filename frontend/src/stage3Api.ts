import { getStoredAccessKey, setStoredAccessKey, UnauthorizedError } from "./api";
import type {
  AnchorStrategyItem,
  BacklinkCampaignProfile,
  BacklinkProspect,
  BacklinkRecord,
  CampaignWorkspaceState,
  CompetitorIntelRecord,
  ContentAssetRecord,
  OutreachPublishRecord,
  Stage3JobStatus,
} from "./stage3Types";

async function stage3Fetch<T>(url: string, init?: RequestInit): Promise<T> {
  const accessKey = getStoredAccessKey();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...((init?.headers as Record<string, string>) || {}),
  };
  if (accessKey) {
    headers["X-App-Access-Key"] = accessKey;
  }
  const res = await fetch(url, { ...init, headers });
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

export function listStage3Campaigns(runId?: string): Promise<BacklinkCampaignProfile[]> {
  const q = runId ? `?run_id=${encodeURIComponent(runId)}` : "";
  return stage3Fetch<BacklinkCampaignProfile[]>(`/api/v1/stage3/campaigns${q}`);
}

export function getStage3Workspace(campaignId: string): Promise<CampaignWorkspaceState> {
  return stage3Fetch<CampaignWorkspaceState>(`/api/v1/stage3/campaigns/${campaignId}/workspace`);
}

export function createSatviDemoWorkspace(runId?: string): Promise<CampaignWorkspaceState> {
  const q = runId ? `?run_id=${encodeURIComponent(runId)}` : "";
  return stage3Fetch<CampaignWorkspaceState>(`/api/v1/stage3/campaigns/demo-satvi${q}`, {
    method: "POST",
  });
}

export function analyzeBusinessProfile(payload: Record<string, unknown>): Promise<CampaignWorkspaceState> {
  return stage3Fetch<CampaignWorkspaceState>("/api/v1/stage3/business-analysis", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateBusinessProfile(
  campaignId: string,
  patch: Record<string, unknown>
): Promise<BacklinkCampaignProfile> {
  return stage3Fetch<BacklinkCampaignProfile>(`/api/v1/stage3/campaigns/${campaignId}/profile`, {
    method: "PATCH",
    body: JSON.stringify(patch),
  });
}

export function discoverProspects(
  campaignId: string,
  payload: {
    categories: string[];
    custom_seed_urls: string[];
    max_prospects: number;
    use_live_search: boolean;
  }
): Promise<BacklinkProspect[]> {
  return stage3Fetch<BacklinkProspect[]>(`/api/v1/stage3/campaigns/${campaignId}/discover`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function bulkUpdateProspects(
  campaignId: string,
  payload: { prospect_ids: string[]; selected?: boolean; saved?: boolean; status?: string }
): Promise<BacklinkProspect[]> {
  return stage3Fetch<BacklinkProspect[]>(
    `/api/v1/stage3/campaigns/${campaignId}/prospects/bulk-update`,
    { method: "POST", body: JSON.stringify(payload) }
  );
}

export function assessProspects(
  campaignId: string,
  prospectIds: string[]
): Promise<BacklinkProspect[]> {
  return stage3Fetch<BacklinkProspect[]>(`/api/v1/stage3/campaigns/${campaignId}/assess-quality`, {
    method: "POST",
    body: JSON.stringify({ prospect_ids: prospectIds }),
  });
}

export function analyzeCompetitors(
  campaignId: string,
  competitorUrls: string[]
): Promise<CompetitorIntelRecord[]> {
  return stage3Fetch<CompetitorIntelRecord[]>(
    `/api/v1/stage3/campaigns/${campaignId}/competitors`,
    { method: "POST", body: JSON.stringify({ competitor_urls: competitorUrls }) }
  );
}

export function generateAnchors(
  campaignId: string,
  targetLandingPages: string[],
  keywords: string[]
): Promise<AnchorStrategyItem[]> {
  return stage3Fetch<AnchorStrategyItem[]>(
    `/api/v1/stage3/campaigns/${campaignId}/anchors/generate`,
    {
      method: "POST",
      body: JSON.stringify({ target_landing_pages: targetLandingPages, keywords }),
    }
  );
}

export function updateAnchor(
  anchorId: string,
  patch: Partial<AnchorStrategyItem>
): Promise<AnchorStrategyItem> {
  return stage3Fetch<AnchorStrategyItem>(`/api/v1/stage3/anchors/${anchorId}`, {
    method: "PATCH",
    body: JSON.stringify(patch),
  });
}

export function generateContentKits(
  campaignId: string,
  payload: {
    prospect_ids: string[];
    content_format: string;
    anchor_text?: string;
    destination_url?: string;
  }
): Promise<ContentAssetRecord[]> {
  return stage3Fetch<ContentAssetRecord[]>(
    `/api/v1/stage3/campaigns/${campaignId}/content/generate`,
    { method: "POST", body: JSON.stringify(payload) }
  );
}

export function updateContentAsset(
  assetId: string,
  patch: Partial<ContentAssetRecord>
): Promise<ContentAssetRecord> {
  return stage3Fetch<ContentAssetRecord>(`/api/v1/stage3/content/${assetId}`, {
    method: "PATCH",
    body: JSON.stringify(patch),
  });
}

export function regenerateContentSection(
  assetId: string,
  section: "headline" | "body_content" | "short_bio" | "image_prompt" | "publishing_instructions"
): Promise<ContentAssetRecord> {
  return stage3Fetch<ContentAssetRecord>(
    `/api/v1/stage3/content/${assetId}/regenerate-section`,
    { method: "POST", body: JSON.stringify({ section }) }
  );
}

export function updateOutreachRecord(
  outreachId: string,
  patch: { status?: string; publishing_method?: string; published_url?: string; notes?: string }
): Promise<OutreachPublishRecord> {
  return stage3Fetch<OutreachPublishRecord>(`/api/v1/stage3/outreach/${outreachId}`, {
    method: "PATCH",
    body: JSON.stringify(patch),
  });
}

export function publishViaAuthorizedApi(
  outreachId: string,
  payload: {
    mode: "wordpress" | "webhook";
    endpoint_url: string;
    username?: string;
    application_password?: string;
    bearer_token?: string;
  }
): Promise<OutreachPublishRecord> {
  return stage3Fetch<OutreachPublishRecord>(`/api/v1/stage3/outreach/${outreachId}/publish`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function verifyPublishedBacklinkUrl(
  campaignId: string,
  payload: {
    published_url: string;
    target_url?: string;
    prospect_id?: string;
    outreach_id?: string;
    website_name?: string;
  }
): Promise<BacklinkRecord> {
  return stage3Fetch<BacklinkRecord>(`/api/v1/stage3/campaigns/${campaignId}/verify`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function recheckBacklinkRecord(backlinkId: string): Promise<BacklinkRecord> {
  return stage3Fetch<BacklinkRecord>(`/api/v1/stage3/backlinks/${backlinkId}/recheck`, {
    method: "POST",
  });
}

export function startStage3BatchJob(
  campaignId: string,
  jobType: "assess_all" | "recheck_all"
): Promise<Stage3JobStatus> {
  return stage3Fetch<Stage3JobStatus>(`/api/v1/stage3/campaigns/${campaignId}/jobs`, {
    method: "POST",
    body: JSON.stringify({ job_type: jobType }),
  });
}

export function pollStage3Job(jobId: string): Promise<Stage3JobStatus> {
  return stage3Fetch<Stage3JobStatus>(`/api/v1/stage3/jobs/${jobId}`);
}

export function getStage3ExportUrl(
  campaignId: string,
  kind: "prospects" | "content" | "report_csv" | "report_html"
): string {
  const accessKey = getStoredAccessKey();
  const base = `/api/v1/stage3/campaigns/${campaignId}/export?kind=${kind}`;
  return accessKey ? `${base}&access_key=${encodeURIComponent(accessKey)}` : base;
}
