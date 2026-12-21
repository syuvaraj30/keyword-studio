import { useCallback, useEffect, useState } from "react";
import { Loader2, Sparkles } from "lucide-react";
import {
  analyzeBusinessProfile,
  createSatviDemoWorkspace,
  getStage3Workspace,
  listStage3Campaigns,
} from "../../stage3Api";
import type {
  BacklinkCampaignProfile,
  CampaignWorkspaceState,
} from "../../stage3Types";
import type { KeywordSearchOutput } from "../../types";
import { BacklinkOverviewPanel } from "./BacklinkOverviewPanel";
import {
  AnchorStrategyPanel,
  BusinessAnalysisPanel,
  CompetitorIntelPanel,
} from "./BusinessAndCompetitorPanels";
import { ContentStudioPanel } from "./ContentStudioPanel";
import { DiscoveryAndQualityPanel } from "./DiscoveryAndQualityPanels";
import {
  OutreachManagerPanel,
  VerificationAndMonitoringPanel,
} from "./OutreachVerifyMonitorPanels";

interface BacklinkEngineShellProps {
  run: KeywordSearchOutput;
  onUnauthorized: () => void;
}

const MODULES = [
  { id: "overview", label: "Overview" },
  { id: "business", label: "1. Business Analysis" },
  { id: "discovery", label: "2. Opportunity Discovery" },
  { id: "assessment", label: "3. Quality Assessment" },
  { id: "competitors", label: "4. Competitor Intel" },
  { id: "anchors", label: "5. Anchor Strategy" },
  { id: "content", label: "6. Content Studio" },
  { id: "outreach", label: "7. Outreach & Publishing" },
  { id: "verification", label: "8. Verification" },
  { id: "monitoring", label: "9. Monitoring & Reports" },
] as const;

function createEmptyStage3Workspace(): CampaignWorkspaceState {
  const now = new Date().toISOString();
  return {
    campaign: {
      campaign_id: "",
      agency_id: "",
      client_id: "",
      run_id: null,
      website_id: null,
      is_demo: false,
      business_name: "",
      website_url: "",
      business_category: "",
      business_description: "",
      products_services: [],
      target_country: "US",
      target_keywords: [],
      target_landing_pages: [],
      competitors: [],
      seo_positioning_summary: "",
      ideal_publisher_types: [],
      value_angles_for_outreach: [],
      data_origin: "AI",
      created_at: now,
      updated_at: now,
    },
    summary: {
      campaign_id: "",
      is_demo: false,
      total_prospects: 0,
      qualified_prospects: 0,
      ai_content_kits_generated: 0,
      outreach_campaigns_active: 0,
      published_backlinks: 0,
      verified_backlinks: 0,
      lost_backlinks: 0,
      changed_backlinks: 0,
      pending_verification: 0,
      avg_opportunity_score: 0,
      quality_chart: [],
      status_chart: [],
      category_chart: [],
      recent_activities: [],
    },
    prospects: [],
    competitors: [],
    anchors: [],
    content_assets: [],
    outreach_records: [],
    backlinks: [],
    verification_logs: [],
    monitoring_history: [],
  };
}

export function BacklinkEngineShell({ run, onUnauthorized }: BacklinkEngineShellProps) {
  const [campaigns, setCampaigns] = useState<BacklinkCampaignProfile[]>([]);
  const [workspace, setWorkspace] = useState<CampaignWorkspaceState | null>(null);
  const [activeMod, setActiveMod] = useState<string>("overview");
  const [preselectedProspectIds, setPreselectedProspectIds] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyAction, setBusyAction] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadWorkspace = useCallback(
    async (campaignId: string) => {
      try {
        const ws = await getStage3Workspace(campaignId);
        setWorkspace(ws);
      } catch (err) {
        if (err instanceof Error && err.name === "UnauthorizedError") {
          onUnauthorized();
          return;
        }
        setErrorMsg(err instanceof Error ? err.message : "Failed to load workspace");
      }
    },
    [onUnauthorized]
  );

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      setLoading(true);
      try {
        const list = run.metadata.run_id ? await listStage3Campaigns(run.metadata.run_id) : [];
        const allList = list.length > 0 ? list : await listStage3Campaigns();
        if (cancelled) return;
        setCampaigns(allList);
        if (allList.length > 0) {
          const ws = await getStage3Workspace(allList[0].campaign_id);
          if (!cancelled) setWorkspace(ws);
        } else if (run.metadata.run_id && run.business_name) {
          // Automatically analyze & create the workspace profile using both run_id and inline run data
          const ws = await analyzeBusinessProfile({
            run_id: run.metadata.run_id,
            business_name: run.business_name,
            business_description:
              run.strategy_summary.rationale ||
              `${run.business_name} in ${run.localization.city_region}`,
            products_services: run.clusters.map((c) => c.cluster_name).slice(0, 6),
            target_country: run.localization.country_code,
            target_keywords: run.keywords.filter((k) => k.is_selected).slice(0, 12).map((k) => k.keyword_text),
          });
          if (!cancelled) {
            setWorkspace(ws);
            setCampaigns([ws.campaign]);
          }
        } else {
          if (!cancelled) setWorkspace(createEmptyStage3Workspace());
        }
      } catch (err) {
        if (err instanceof Error && err.name === "UnauthorizedError") {
          onUnauthorized();
          return;
        }
        if (!cancelled) {
          setErrorMsg(err instanceof Error ? err.message : "Could not initialize Stage 3");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [run.metadata.run_id, run.business_name, run.localization.country_code, onUnauthorized]);

  const handleInitFromRun = async () => {
    setBusyAction(true);
    setErrorMsg(null);
    try {
      const ws = await analyzeBusinessProfile({
        run_id: run.metadata.run_id,
        business_name: run.business_name,
        business_description:
          run.strategy_summary.rationale ||
          `${run.business_name} in ${run.localization.city_region}`,
        products_services: run.clusters.map((c) => c.cluster_name).slice(0, 6),
        target_country: run.localization.country_code,
        target_keywords: run.keywords.filter((k) => k.is_selected).slice(0, 12).map((k) => k.keyword_text),
      });
      setWorkspace(ws);
      setCampaigns((prev) => [ws.campaign, ...prev.filter((c) => c.campaign_id !== ws.campaign.campaign_id)]);
      setActiveMod("business");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to initialize campaign");
    } finally {
      setBusyAction(false);
    }
  };

  const handleLoadSatviDemo = async () => {
    setBusyAction(true);
    setErrorMsg(null);
    try {
      const ws = await createSatviDemoWorkspace(run.metadata.run_id);
      setWorkspace(ws);
      setCampaigns((prev) => [ws.campaign, ...prev]);
      setActiveMod("overview");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load demo");
    } finally {
      setBusyAction(false);
    }
  };

  if (loading && !workspace) {
    return (
      <div className="flex items-center justify-center gap-2 rounded-2xl border border-slate-200 bg-white p-12 text-sm text-slate-500">
        <Loader2 className="h-4 w-4 animate-spin text-indigo-600" />
        Initializing AI Backlink Intelligence &amp; Acquisition Engine...
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {/* Top Engine Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-bold tracking-tight text-slate-900">
              AI Backlink Intelligence &amp; Acquisition Engine
            </h2>
            <span className="rounded-full bg-amber-50 px-2.5 py-0.5 text-[11px] font-bold text-amber-800 ring-1 ring-amber-600/20">
              DEMO / AI-ESTIMATED ENGINE
            </span>
          </div>
          <p className="mt-0.5 text-xs text-slate-500">
            Powered by Gemini AI + Real Backend Link Verification &amp; Monitoring (no paid SEO APIs required).
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {campaigns.length > 0 && (
            <select
              value={workspace?.campaign.campaign_id || ""}
              onChange={(e) => void loadWorkspace(e.target.value)}
              className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700"
            >
              {campaigns.map((c) => (
                <option key={c.campaign_id} value={c.campaign_id}>
                  {c.business_name} {c.is_demo ? "(DEMO)" : ""}
                </option>
              ))}
            </select>
          )}
          <button
            type="button"
            disabled={busyAction || !run.metadata.run_id}
            onClick={() => void handleInitFromRun()}
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            + Analyze Current Client
          </button>
          <button
            type="button"
            disabled={busyAction}
            onClick={() => void handleLoadSatviDemo()}
            className="inline-flex items-center gap-1.5 rounded-xl bg-amber-500 px-3.5 py-2 text-xs font-bold text-slate-950 hover:bg-amber-400 disabled:opacity-50"
          >
            <Sparkles className="h-3.5 w-3.5" />
            Load Satvi Enterprises Demo
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="flex items-center justify-between rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-800">
          <span>{errorMsg}</span>
          <button type="button" onClick={() => setErrorMsg(null)} className="font-semibold underline">
            Dismiss
          </button>
        </div>
      )}

      {/* 9-Module Navigation Pills */}
      <div className="flex flex-wrap gap-1.5 rounded-2xl border border-slate-200 bg-white p-2 shadow-xs">
        {MODULES.map((mod) => (
          <button
            key={mod.id}
            type="button"
            onClick={() => setActiveMod(mod.id)}
            className={`rounded-xl px-3 py-1.5 text-xs font-semibold transition ${
              activeMod === mod.id
                ? "bg-slate-900 text-white"
                : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
            }`}
          >
            {mod.label}
          </button>
        ))}
      </div>

      {/* Active Module View */}
      {workspace && (
        <>
          {activeMod === "overview" && (
            <BacklinkOverviewPanel
              workspace={workspace}
              onNavigateModule={(mod) => setActiveMod(mod)}
            />
          )}
          {activeMod === "business" && (
            <BusinessAnalysisPanel
              workspace={workspace}
              onRefresh={() => loadWorkspace(workspace.campaign.campaign_id)}
              onError={setErrorMsg}
            />
          )}
          {(activeMod === "discovery" || activeMod === "assessment") && (
            <DiscoveryAndQualityPanel
              mode={activeMod}
              workspace={workspace}
              onRefresh={() => loadWorkspace(workspace.campaign.campaign_id)}
              onError={setErrorMsg}
              onSendToContent={(ids) => {
                setPreselectedProspectIds(ids);
                setActiveMod("content");
              }}
            />
          )}
          {activeMod === "competitors" && (
            <CompetitorIntelPanel
              workspace={workspace}
              onRefresh={() => loadWorkspace(workspace.campaign.campaign_id)}
              onError={setErrorMsg}
            />
          )}
          {activeMod === "anchors" && (
            <AnchorStrategyPanel
              workspace={workspace}
              onRefresh={() => loadWorkspace(workspace.campaign.campaign_id)}
              onError={setErrorMsg}
            />
          )}
          {activeMod === "content" && (
            <ContentStudioPanel
              workspace={workspace}
              preselectedProspectIds={preselectedProspectIds}
              onRefresh={() => loadWorkspace(workspace.campaign.campaign_id)}
              onError={setErrorMsg}
            />
          )}
          {activeMod === "outreach" && (
            <OutreachManagerPanel
              workspace={workspace}
              onRefresh={() => loadWorkspace(workspace.campaign.campaign_id)}
              onError={setErrorMsg}
            />
          )}
          {(activeMod === "verification" || activeMod === "monitoring") && (
            <VerificationAndMonitoringPanel
              mode={activeMod}
              workspace={workspace}
              onRefresh={() => loadWorkspace(workspace.campaign.campaign_id)}
              onError={setErrorMsg}
            />
          )}
        </>
      )}
    </div>
  );
}
