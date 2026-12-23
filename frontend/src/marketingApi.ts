import { apiJson, getStoredAccessKey } from "./api";
import type {
  CreateMarketingWorkspaceRequest,
  MarketingSkillInfo,
  MarketingWorkspace,
  MarketingWorkspaceSummary,
  ProductMarketingContext,
  TaskStatus,
} from "./marketingTypes";

export function fetchMarketingSkills(): Promise<MarketingSkillInfo[]> {
  return apiJson<MarketingSkillInfo[]>("/api/v1/marketing/skills");
}

export function listMarketingWorkspaces(): Promise<MarketingWorkspaceSummary[]> {
  return apiJson<MarketingWorkspaceSummary[]>("/api/v1/marketing/workspaces");
}

export function createMarketingWorkspace(
  payload: CreateMarketingWorkspaceRequest
): Promise<MarketingWorkspace> {
  return apiJson<MarketingWorkspace>("/api/v1/marketing/workspaces", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getMarketingWorkspace(workspaceId: string): Promise<MarketingWorkspace> {
  return apiJson<MarketingWorkspace>(`/api/v1/marketing/workspaces/${workspaceId}`);
}

export function updateMarketingContext(
  workspaceId: string,
  context: ProductMarketingContext
): Promise<MarketingWorkspace> {
  return apiJson<MarketingWorkspace>(`/api/v1/marketing/workspaces/${workspaceId}/context`, {
    method: "PUT",
    body: JSON.stringify(context),
  });
}

export function deleteMarketingWorkspace(workspaceId: string): Promise<{ deleted: boolean }> {
  return apiJson<{ deleted: boolean }>(`/api/v1/marketing/workspaces/${workspaceId}`, {
    method: "DELETE",
  });
}

export function generateMarketingPlan(
  workspaceId: string,
  focusNotes = ""
): Promise<MarketingWorkspace> {
  return apiJson<MarketingWorkspace>(`/api/v1/marketing/workspaces/${workspaceId}/generate-plan`, {
    method: "POST",
    body: JSON.stringify({ focus_notes: focusNotes }),
  });
}

export function runMarketingCouncil(
  workspaceId: string,
  question: string
): Promise<MarketingWorkspace> {
  return apiJson<MarketingWorkspace>(`/api/v1/marketing/workspaces/${workspaceId}/council`, {
    method: "POST",
    body: JSON.stringify({ question }),
  });
}

export function runMarketingSkill(
  workspaceId: string,
  payload: {
    skill_slug: string;
    user_goal: string;
    extra_context?: string;
  }
): Promise<MarketingWorkspace> {
  return apiJson<MarketingWorkspace>(`/api/v1/marketing/workspaces/${workspaceId}/run-skill`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateMarketingTaskStatus(
  workspaceId: string,
  taskId: string,
  status: TaskStatus
): Promise<MarketingWorkspace> {
  return apiJson<MarketingWorkspace>(
    `/api/v1/marketing/workspaces/${workspaceId}/tasks/${taskId}`,
    {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }
  );
}

export function getMarketingPlaybookExportUrl(
  workspaceId: string,
  format: "pdf" | "xlsx" | "md" = "md"
): string {
  const key = getStoredAccessKey();
  const base = `/api/v1/marketing/workspaces/${workspaceId}/export?format=${format}`;
  return key ? `${base}&access_key=${encodeURIComponent(key)}` : base;
}

export function runMarketingInternetIntel(
  workspaceId: string,
  payload: { competitor_urls?: string[]; research_focus?: string }
): Promise<MarketingWorkspace> {
  return apiJson<MarketingWorkspace>(
    `/api/v1/marketing/workspaces/${workspaceId}/internet-intel`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export function applyInternetIntelToContext(
  workspaceId: string
): Promise<MarketingWorkspace> {
  return apiJson<MarketingWorkspace>(
    `/api/v1/marketing/workspaces/${workspaceId}/apply-intel`,
    { method: "POST" }
  );
}
