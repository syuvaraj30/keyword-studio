import { apiJson, getStoredAccessKey } from "./api";

export function getAdsMediaUrl(publicUrl: string): string {
  const accessKey = getStoredAccessKey();
  if (!accessKey) return publicUrl;
  const sep = publicUrl.includes("?") ? "&" : "?";
  return `${publicUrl}${sep}access_key=${encodeURIComponent(accessKey)}`;
}
import type {
  AdAccountsStatusResponse,
  AdAutomationRequest,
  AdCampaignSummary,
  AdCampaignWorkspace,
  AdMediaPreference,
  AdPlatform,
  AdsJobStatus,
  AdsPortfolioOverview,
  ConnectedAdAccountPublic,
  PublishStatusMode,
} from "./adsTypes";

export function fetchAdAccountsStatus(): Promise<AdAccountsStatusResponse> {
  return apiJson<AdAccountsStatusResponse>("/api/v1/ads/accounts");
}

export function connectMetaAccount(payload: {
  account_name: string;
  ad_account_id: string;
  page_id: string;
  access_token: string;
}): Promise<ConnectedAdAccountPublic> {
  return apiJson<ConnectedAdAccountPublic>("/api/v1/ads/accounts/meta", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function connectGoogleAdsAccount(payload: {
  account_name: string;
  customer_id: string;
  login_customer_id: string;
  developer_token: string;
  access_token: string;
}): Promise<ConnectedAdAccountPublic> {
  return apiJson<ConnectedAdAccountPublic>("/api/v1/ads/accounts/google", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function disconnectAdAccount(platform: "meta" | "google"): Promise<{ disconnected: boolean }> {
  return apiJson<{ disconnected: boolean }>(`/api/v1/ads/accounts/${platform}`, {
    method: "DELETE",
  });
}

export function startAdsAutomation(payload: AdAutomationRequest): Promise<AdsJobStatus> {
  return apiJson<AdsJobStatus>("/api/v1/ads/automate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function pollAdsJob(jobId: string): Promise<AdsJobStatus> {
  return apiJson<AdsJobStatus>(`/api/v1/ads/jobs/${jobId}`);
}

export function listAdCampaigns(): Promise<AdCampaignSummary[]> {
  return apiJson<AdCampaignSummary[]>("/api/v1/ads/campaigns");
}

export function getAdCampaignDetail(campaignId: string): Promise<AdCampaignWorkspace> {
  return apiJson<AdCampaignWorkspace>(`/api/v1/ads/campaigns/${campaignId}`);
}

export function deleteAdCampaign(campaignId: string): Promise<{ deleted: boolean }> {
  return apiJson<{ deleted: boolean }>(`/api/v1/ads/campaigns/${campaignId}`, {
    method: "DELETE",
  });
}

export function generateAdCampaignMedia(
  campaignId: string,
  payload: {
    concept_id?: string;
    media_type: AdMediaPreference;
    aspect_ratio: "1:1" | "9:16" | "16:9" | "4:5";
  }
): Promise<AdCampaignWorkspace> {
  return apiJson<AdCampaignWorkspace>(`/api/v1/ads/campaigns/${campaignId}/generate-media`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function publishAdCampaign(
  campaignId: string,
  payload: {
    platforms: AdPlatform;
    launch_status: PublishStatusMode;
    concept_id?: string;
    asset_id?: string;
    destination_url?: string;
  }
): Promise<AdCampaignWorkspace> {
  return apiJson<AdCampaignWorkspace>(`/api/v1/ads/campaigns/${campaignId}/publish`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function pauseAdCampaignPlatform(
  campaignId: string,
  platform: "meta" | "google"
): Promise<AdCampaignWorkspace> {
  return apiJson<AdCampaignWorkspace>(`/api/v1/ads/campaigns/${campaignId}/pause/${platform}`, {
    method: "POST",
  });
}

export function syncAnalyzeAdResults(
  campaignId: string,
  manual?: {
    platform: "meta" | "google";
    impressions: number;
    clicks: number;
    spend: number;
    conversions: number;
    conversion_value: number;
    frequency?: number;
  }
): Promise<AdCampaignWorkspace> {
  return apiJson<AdCampaignWorkspace>(`/api/v1/ads/campaigns/${campaignId}/analyze-results`, {
    method: "POST",
    body: manual ? JSON.stringify(manual) : undefined,
  });
}

export function fetchAdsPortfolioOverview(): Promise<AdsPortfolioOverview> {
  return apiJson<AdsPortfolioOverview>("/api/v1/ads/overview");
}

export function runAllAdsMonitoring(): Promise<AdsPortfolioOverview> {
  return apiJson<AdsPortfolioOverview>("/api/v1/ads/monitor/run-all", {
    method: "POST",
  });
}

export function configureCampaignMonitoring(
  campaignId: string,
  payload: {
    enabled: boolean;
    interval_minutes: number;
    run_now?: boolean;
  }
): Promise<AdCampaignWorkspace> {
  return apiJson<AdCampaignWorkspace>(`/api/v1/ads/campaigns/${campaignId}/monitoring`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
