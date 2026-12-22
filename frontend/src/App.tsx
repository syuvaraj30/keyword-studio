import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  ClipboardCheck,
  FileText,
  Globe,
  HelpCircle,
  History,
  Link2,
  Megaphone,
  Menu,
  Plus,
  Search,
  Sparkles,
  Tags,
  Trash2,
  TrendingUp,
  X,
} from "lucide-react";
import {
  UnauthorizedError,
  deleteSavedRun,
  fetchAuthStatus,
  fetchProvidersStatus,
  fetchRunDetail,
  fetchSavedRuns,
  fetchStandaloneSerp,
  lookupSerpForRun,
  pollResearchJob,
  startResearchJob,
  updateRunKeyword,
  verifyAccessKey,
} from "./api";
import type {
  BusinessFormPayload,
  KeywordSearchOutput,
  ProvidersStatus,
  RecommendedChannel,
  ResearchJobStatus,
  RunSummaryItem,
  SearchIntent,
  SerpInsightsSummary,
} from "./types";
import { ResearchForm } from "./components/ResearchForm";
import { ResultsDashboard, type DashboardTab } from "./components/ResultsDashboard";
import { AdsWorkspace } from "./components/ads/AdsWorkspace";
import {
  deleteAdCampaign,
  fetchAdAccountsStatus,
  getAdCampaignDetail,
  listAdCampaigns,
} from "./adsApi";
import type {
  AdAccountsStatusResponse,
  AdCampaignSummary,
  AdCampaignWorkspace,
} from "./adsTypes";
import { MarketingWorkspaceView } from "./components/marketing/MarketingWorkspaceView";
import {
  deleteMarketingWorkspace,
  fetchMarketingSkills,
  getMarketingWorkspace,
  listMarketingWorkspaces,
} from "./marketingApi";
import type {
  MarketingSkillInfo,
  MarketingWorkspace,
  MarketingWorkspaceSummary,
} from "./marketingTypes";

function createEmptyRun(serpInsights?: SerpInsightsSummary): KeywordSearchOutput {
  return {
    client_id: null,
    business_name: "",
    localization: {
      seed_keywords: [],
      ai_expanded_keywords: [],
      country_code: "US",
      city_region: "",
      language_code: "en-US",
    },
    strategy_summary: {
      seo_pillars: [],
      ppc_targets: [],
      rationale: null,
      quick_wins: [],
    },
    clusters: [],
    keywords: [],
    metadata: {
      run_id: "",
      created_at: "",
      total_raw_ideas: 0,
      deduplicated_count: 0,
      sent_to_llm_count: 0,
      validated_count: 0,
      rejected_hallucinations: [],
      llm_provider: "gemini",
      llm_model: "gemini",
      metrics_provider: "none",
      metrics_verified: false,
      verified_keyword_count: 0,
      unverified_keyword_count: 0,
      cached_hits: 0,
      provider_warnings: [],
    },
    serp_insights: serpInsights,
  };
}

export function App() {
  const [authChecked, setAuthChecked] = useState(false);
  const [authLocked, setAuthLocked] = useState(false);
  const [accessKeyInput, setAccessKeyInput] = useState("");
  const [authError, setAuthError] = useState<string | null>(null);

  const [providersStatus, setProvidersStatus] = useState<ProvidersStatus | null>(null);
  const [savedRuns, setSavedRuns] = useState<RunSummaryItem[]>([]);
  const [activeRun, setActiveRun] = useState<KeywordSearchOutput | null>(null);
  const [activeJob, setActiveJob] = useState<ResearchJobStatus | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [workspaceView, setWorkspaceView] = useState<"research_form" | "dashboard">("research_form");
  const [activeTab, setActiveTab] = useState<DashboardTab>("keywords");
  const [standaloneSerp, setStandaloneSerp] = useState<SerpInsightsSummary | undefined>(undefined);

  // Separated Modules Switcher: 1. Keyword Research | 2. Marketing OS | 3. Ads
  const [activeModule, setActiveModule] = useState<"keyword_research" | "marketing" | "ads">("keyword_research");
  const [adAccountsStatus, setAdAccountsStatus] = useState<AdAccountsStatusResponse | null>(null);
  const [adCampaigns, setAdCampaigns] = useState<AdCampaignSummary[]>([]);
  const [activeAdCampaign, setActiveAdCampaign] = useState<AdCampaignWorkspace | null>(null);
  const [adsShowNewForm, setAdsShowNewForm] = useState(false);
  const [isAdsBusy, setIsAdsBusy] = useState(false);

  const [marketingSkills, setMarketingSkills] = useState<MarketingSkillInfo[]>([]);
  const [marketingWorkspaces, setMarketingWorkspaces] = useState<MarketingWorkspaceSummary[]>([]);
  const [activeMarketingWorkspace, setActiveMarketingWorkspace] = useState<MarketingWorkspace | null>(null);
  const [marketingShowNewForm, setMarketingShowNewForm] = useState(true);
  const [isMarketingBusy, setIsMarketingBusy] = useState(false);
  const [adsPrefillBrief, setAdsPrefillBrief] = useState<{
    business_name: string;
    website_url: string;
    offer_summary: string;
    industry: string;
    target_region: string;
    target_audience: string;
    daily_budget: number;
    currency: string;
    key: number;
  } | null>(null);

  const loadMarketingData = useCallback(async () => {
    try {
      const [skills, workspaces] = await Promise.all([
        fetchMarketingSkills(),
        listMarketingWorkspaces(),
      ]);
      setMarketingSkills(skills);
      setMarketingWorkspaces(workspaces);
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        setAuthLocked(true);
      } else {
        console.error("Failed loading Marketing OS data:", err);
      }
    }
  }, []);

  const loadAdsData = useCallback(async () => {
    try {
      const [acct, camps] = await Promise.all([
        fetchAdAccountsStatus(),
        listAdCampaigns(),
      ]);
      setAdAccountsStatus(acct);
      setAdCampaigns(camps);
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        setAuthLocked(true);
      } else {
        console.error("Failed loading Ads module data:", err);
      }
    }
  }, []);

  const loadSidebarData = useCallback(async () => {
    try {
      const [status, runs] = await Promise.all([
        fetchProvidersStatus(),
        fetchSavedRuns(),
      ]);
      setProvidersStatus(status);
      setSavedRuns(runs);
      void loadAdsData();
      void loadMarketingData();
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        setAuthLocked(true);
      } else {
        console.error("Failed loading initial studio state:", err);
      }
    }
  }, [loadAdsData, loadMarketingData]);

  useEffect(() => {
    void (async () => {
      try {
        const auth = await fetchAuthStatus();
        if (auth.auth_required && !auth.authenticated) {
          setAuthLocked(true);
        } else {
          setAuthLocked(false);
          await loadSidebarData();
        }
      } catch (err) {
        console.error("Auth check failed:", err);
      } finally {
        setAuthChecked(true);
      }
    })();
  }, [loadSidebarData]);

  // Poll running job until completion or failure
  useEffect(() => {
    if (!activeJob || activeJob.status === "completed" || activeJob.status === "failed") {
      return;
    }
    const timer = window.setInterval(async () => {
      try {
        const updated = await pollResearchJob(activeJob.job_id);
        setActiveJob(updated);
        if (updated.status === "completed" && updated.result) {
          setActiveRun(updated.result);
          setActiveTab("keywords");
          setWorkspaceView("dashboard");
          setIsSubmitting(false);
          void loadSidebarData();
        } else if (updated.status === "failed") {
          setErrorMessage(updated.error || updated.message || "Job failed");
          setIsSubmitting(false);
        }
      } catch (err) {
        if (err instanceof UnauthorizedError) {
          setAuthLocked(true);
        } else {
          setErrorMessage(err instanceof Error ? err.message : "Polling error");
        }
        setIsSubmitting(false);
      }
    }, 900);

    return () => window.clearInterval(timer);
  }, [activeJob, loadSidebarData]);

  const handleUnlock = async (e: FormEvent) => {
    e.preventDefault();
    setAuthError(null);
    const ok = await verifyAccessKey(accessKeyInput.trim());
    if (!ok) {
      setAuthError("Invalid access key. Please check APP_ACCESS_KEY.");
      return;
    }
    setAuthLocked(false);
    setAccessKeyInput("");
    await loadSidebarData();
  };

  const handleSubmitResearch = async (payload: BusinessFormPayload, topN: number) => {
    setIsSubmitting(true);
    setErrorMessage(null);
    try {
      const job = await startResearchJob(payload, topN);
      setActiveJob(job);
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        setAuthLocked(true);
      } else {
        setErrorMessage(err instanceof Error ? err.message : "Failed to start job");
      }
      setIsSubmitting(false);
    }
  };

  const handleSelectSavedRun = async (runId: string, targetTab?: DashboardTab) => {
    setErrorMessage(null);
    setSidebarOpen(false);
    setWorkspaceView("dashboard");
    if (targetTab) {
      setActiveTab(targetTab);
    }
    try {
      const detail = await fetchRunDetail(runId);
      setActiveRun(detail);
      setActiveJob(null);
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        setAuthLocked(true);
      } else {
        setErrorMessage(err instanceof Error ? err.message : "Failed to load run");
      }
    }
  };

  const handleSelectSidebarTab = (tab: DashboardTab) => {
    setSidebarOpen(false);
    setErrorMessage(null);
    setActiveTab(tab);
    setWorkspaceView("dashboard");
  };

  const handleDeleteRun = async (runId: string) => {
    try {
      await deleteSavedRun(runId);
      if (activeRun?.metadata.run_id === runId) {
        setActiveRun(null);
      }
      await loadSidebarData();
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        setAuthLocked(true);
      } else {
        console.error(err);
      }
    }
  };

  const handleSelectAdCampaign = async (campaignId: string) => {
    setSidebarOpen(false);
    try {
      const detail = await getAdCampaignDetail(campaignId);
      setActiveAdCampaign(detail);
      setAdsShowNewForm(false);
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        setAuthLocked(true);
      } else {
        console.error(err);
      }
    }
  };

  const handleDeleteAdCampaign = async (campaignId: string) => {
    try {
      await deleteAdCampaign(campaignId);
      if (activeAdCampaign?.campaign_id === campaignId) {
        setActiveAdCampaign(null);
        setAdsShowNewForm(true);
      }
      await loadAdsData();
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        setAuthLocked(true);
      } else {
        console.error(err);
      }
    }
  };

  const handleSelectMarketingWorkspace = async (workspaceId: string) => {
    setSidebarOpen(false);
    try {
      const detail = await getMarketingWorkspace(workspaceId);
      setActiveMarketingWorkspace(detail);
      setMarketingShowNewForm(false);
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        setAuthLocked(true);
      } else {
        console.error(err);
      }
    }
  };

  const handleDeleteMarketingWorkspace = async (workspaceId: string) => {
    try {
      await deleteMarketingWorkspace(workspaceId);
      if (activeMarketingWorkspace?.workspace_id === workspaceId) {
        setActiveMarketingWorkspace(null);
        setMarketingShowNewForm(true);
      }
      await loadMarketingData();
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        setAuthLocked(true);
      } else {
        console.error(err);
      }
    }
  };

  const handleUpdateKeyword = async (
    keywordId: string,
    patch: {
      is_selected?: boolean;
      search_intent?: SearchIntent;
      recommended_channel?: RecommendedChannel;
    }
  ) => {
    if (!activeRun) return;
    try {
      const updated = await updateRunKeyword(activeRun.metadata.run_id, keywordId, patch);
      setActiveRun(updated);
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        setAuthLocked(true);
      }
    }
  };

  const handleLookupSerp = async (
    query: string,
    countryOverride?: string,
    digDeeper = false
  ) => {
    if (!activeRun) {
      const standalone = await fetchStandaloneSerp(
        query,
        countryOverride || "US",
        "en-US",
        digDeeper
      );
      setStandaloneSerp((existing) => {
        const seenQ = new Set((existing?.people_also_ask || []).map((p) => p.question.toLowerCase()));
        const seenR = new Set((existing?.people_also_search_for || []).map((r) => r.query.toLowerCase()));
        return {
          provider: standalone.provider,
          verified: Boolean(existing?.verified || standalone.verified),
          queried_seeds: Array.from(new Set([...(existing?.queried_seeds || []), ...standalone.queried_seeds])),
          people_also_ask: [
            ...(existing?.people_also_ask || []),
            ...standalone.people_also_ask.filter((p) => !seenQ.has(p.question.toLowerCase())),
          ],
          people_also_search_for: [
            ...(existing?.people_also_search_for || []),
            ...standalone.people_also_search_for.filter((r) => !seenR.has(r.query.toLowerCase())),
          ],
          autocomplete_suggestions: Array.from(
            new Set([...(existing?.autocomplete_suggestions || []), ...(standalone.autocomplete_suggestions || [])])
          ),
          warnings: standalone.warnings,
        };
      });
      return;
    }
    const country = countryOverride || activeRun.localization.country_code;
    try {
      const updated = await lookupSerpForRun(
        activeRun.metadata.run_id,
        query,
        country,
        activeRun.localization.language_code,
        digDeeper
      );
      setActiveRun(updated);
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        setAuthLocked(true);
        return;
      }
      // If run was cleared from ephemeral storage on restart, fall back to standalone SERP endpoint
      const msg = err instanceof Error ? err.message : "";
      if (msg.toLowerCase().includes("not found")) {
        const standalone = await fetchStandaloneSerp(
          query,
          country,
          activeRun.localization.language_code,
          digDeeper
        );
        setActiveRun((prev) => {
          if (!prev) return prev;
          const existing = prev.serp_insights;
          const seenQ = new Set((existing?.people_also_ask || []).map((p) => p.question.toLowerCase()));
          const seenR = new Set((existing?.people_also_search_for || []).map((r) => r.query.toLowerCase()));
          const mergedPaa = [
            ...(existing?.people_also_ask || []),
            ...standalone.people_also_ask.filter((p) => !seenQ.has(p.question.toLowerCase())),
          ];
          const mergedPasf = [
            ...(existing?.people_also_search_for || []),
            ...standalone.people_also_search_for.filter((r) => !seenR.has(r.query.toLowerCase())),
          ];
          const mergedSeeds = Array.from(
            new Set([...(existing?.queried_seeds || []), ...standalone.queried_seeds])
          );
          const mergedAc = Array.from(
            new Set([
              ...(existing?.autocomplete_suggestions || []),
              ...(standalone.autocomplete_suggestions || []),
            ])
          );
          return {
            ...prev,
            serp_insights: {
              provider: standalone.provider,
              verified: Boolean(existing?.verified || standalone.verified),
              queried_seeds: mergedSeeds,
              people_also_ask: mergedPaa,
              people_also_search_for: mergedPasf,
              autocomplete_suggestions: mergedAc,
              warnings: standalone.warnings,
            },
          };
        });
        return;
      }
      throw err;
    }
  };

  if (!authChecked) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-500">
        Loading Keyword Studio...
      </div>
    );
  }

  if (authLocked) {
    return (
      <div className="studio-sidebar-surface flex min-h-screen items-center justify-center p-6">
        <form
          onSubmit={handleUnlock}
          className="w-full max-w-sm rounded-2xl border border-white/10 bg-slate-900/90 p-6 text-slate-100 shadow-2xl backdrop-blur-xl"
        >
          <div className="mb-4 flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-lg shadow-indigo-600/30 ring-1 ring-white/20">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <h1 className="text-base font-bold tracking-tight">AI Powered Digital Marketing</h1>
              <p className="text-xs text-slate-400">Protected workspace</p>
            </div>
          </div>

          {authError && (
            <div className="mb-3 rounded-lg border border-rose-800 bg-rose-950/70 px-3 py-2 text-xs text-rose-200">
              {authError}
            </div>
          )}

          <label className="mb-1.5 block text-xs font-medium text-slate-300">
            Dashboard Access Key
          </label>
          <input
            type="password"
            required
            value={accessKeyInput}
            onChange={(e) => setAccessKeyInput(e.target.value)}
            placeholder="Enter APP_ACCESS_KEY"
            className="mb-4 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-white focus:border-indigo-500 focus:outline-none"
          />
          <button
            type="submit"
            className="w-full rounded-xl bg-indigo-600 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-500"
          >
            Unlock Dashboard
          </button>
        </form>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen flex-col bg-slate-50 lg:flex-row">
      {/* Mobile Top Bar */}
      <header className="sticky top-0 z-30 flex items-center justify-between border-b border-white/10 bg-[#070b14]/95 px-4 py-3 text-slate-100 backdrop-blur-md lg:hidden">
        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={() => setSidebarOpen(true)}
            aria-label="Open menu"
            className="rounded-lg p-1.5 text-slate-300 hover:bg-slate-800 hover:text-white"
          >
            <Menu className="h-5 w-5" />
          </button>
          <div className="flex items-center gap-2">
            <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-indigo-600 text-white">
              <Sparkles className="h-3.5 w-3.5" />
            </div>
            <span className="truncate text-sm font-bold tracking-tight">AI Powered Digital Marketing</span>
          </div>
        </div>
        <button
          type="button"
          onClick={() => {
            if (activeModule === "ads") {
              setAdsShowNewForm(true);
              setActiveAdCampaign(null);
            } else if (activeModule === "marketing") {
              setMarketingShowNewForm(true);
            } else {
              setActiveRun(null);
              setWorkspaceView("research_form");
              setErrorMessage(null);
            }
            setSidebarOpen(false);
          }}
          className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-2.5 py-1.5 text-xs font-semibold text-white hover:bg-indigo-500"
        >
          <Plus className="h-3.5 w-3.5" />
          New
        </button>
      </header>

      {/* Mobile Backdrop */}
      {sidebarOpen && (
        <div
          onClick={() => setSidebarOpen(false)}
          className="fixed inset-0 z-40 bg-slate-950/60 backdrop-blur-[1px] lg:hidden"
        />
      )}

      {/* Sidebar (Slide-over on mobile, fixed on lg+) */}
      <aside
        className={`studio-sidebar-surface fixed inset-y-0 left-0 z-50 flex w-72 shrink-0 flex-col border-r border-white/10 text-slate-100 transition-transform duration-200 lg:static lg:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex items-center justify-between border-b border-white/10 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-md shadow-indigo-600/30 ring-1 ring-white/20">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-tight">AI Powered Digital Marketing</div>
              <div className="text-[11px] text-slate-400">All-in-One Marketing Suite</div>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close menu"
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white lg:hidden"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Three Separate Modules Switcher: 1. Keyword Research | 2. Marketing OS | 3. Ads */}
        <div className="border-b border-slate-800 px-3 py-3">
          <div className="mb-1.5 px-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
            Modules
          </div>
          <div className="grid grid-cols-3 gap-1 rounded-xl bg-slate-900 p-1">
            <button
              type="button"
              onClick={() => {
                setActiveModule("keyword_research");
                setSidebarOpen(false);
              }}
              className={`flex items-center justify-center gap-1 rounded-lg px-1.5 py-2 text-[11px] font-semibold transition ${
                activeModule === "keyword_research"
                  ? "bg-indigo-600 text-white shadow-xs"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              <Search className="h-3 w-3 shrink-0" />
              <span>Keywords</span>
              {isSubmitting && (
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" title="Research running" />
              )}
            </button>
            <button
              type="button"
              onClick={() => {
                setActiveModule("marketing");
                setSidebarOpen(false);
              }}
              className={`flex items-center justify-center gap-1 rounded-lg px-1.5 py-2 text-[11px] font-semibold transition ${
                activeModule === "marketing"
                  ? "bg-indigo-600 text-white shadow-xs"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              <TrendingUp className="h-3 w-3 shrink-0" />
              <span>Growth</span>
              {isMarketingBusy && (
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" title="Marketing OS active" />
              )}
            </button>
            <button
              type="button"
              onClick={() => {
                setActiveModule("ads");
                setSidebarOpen(false);
              }}
              className={`flex items-center justify-center gap-1 rounded-lg px-1.5 py-2 text-[11px] font-semibold transition ${
                activeModule === "ads"
                  ? "bg-indigo-600 text-white shadow-xs"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              <Megaphone className="h-3 w-3 shrink-0" />
              <span>Ads</span>
              {isAdsBusy && (
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" title="Ads generation running" />
              )}
            </button>
          </div>
        </div>

        {activeModule === "keyword_research" ? (
          <>
            <div className="p-4">
              <button
                type="button"
                onClick={() => {
                  setActiveRun(null);
                  setWorkspaceView("research_form");
                  setErrorMessage(null);
                  setSidebarOpen(false);
                }}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-indigo-500"
              >
                <Plus className="h-4 w-4" />
                New Keyword Research
              </button>
            </div>

            {/* Workspace Navigation Tabs */}
            <div className="mx-4 mb-4 space-y-1">
              <div className="mb-1.5 px-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Workspace Tabs
              </div>
              {[
                { id: "keywords" as const, label: "Keywords & Clusters", icon: Tags },
                { id: "serp" as const, label: "People Also Ask & Search", icon: HelpCircle },
                { id: "report" as const, label: "AI Strategy Report", icon: FileText },
                { id: "audit" as const, label: "SEO Audit", icon: ClipboardCheck },
                { id: "website" as const, label: "Website Builder", icon: Globe },
                { id: "backlinks" as const, label: "AI Backlink Engine", icon: Link2 },
              ].map((item) => {
                const Icon = item.icon;
                const isActive = workspaceView === "dashboard" && activeTab === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => handleSelectSidebarTab(item.id)}
                    className={`flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left text-xs font-medium transition ${
                      isActive
                        ? "bg-indigo-600/20 text-white ring-1 ring-inset ring-indigo-500/40"
                        : "text-slate-300 hover:bg-slate-900 hover:text-white"
                    }`}
                  >
                    <Icon className={`h-4 w-4 shrink-0 ${isActive ? "text-indigo-400" : "text-slate-400"}`} />
                    <span className="truncate">{item.label}</span>
                  </button>
                );
              })}
            </div>

            {/* Saved Runs History */}
            <div className="flex flex-1 flex-col overflow-hidden px-4 pb-4">
              <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
                <History className="h-3.5 w-3.5" />
                Saved Research Runs
              </div>
              <div className="flex-1 space-y-1.5 overflow-y-auto pr-1">
                {savedRuns.length === 0 && (
                  <div className="rounded-lg border border-dashed border-slate-800 px-3 py-4 text-center text-xs text-slate-500">
                    No saved runs yet. Run your first business analysis.
                  </div>
                )}
                {savedRuns.map((item) => {
                  const isSelected = activeRun?.metadata.run_id === item.run_id;
                  return (
                    <div
                      key={item.run_id}
                      className={`group flex items-center justify-between rounded-xl px-3 py-2 text-xs transition ${
                        isSelected
                          ? "bg-slate-800 text-white"
                          : "text-slate-300 hover:bg-slate-900 hover:text-white"
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => void handleSelectSavedRun(item.run_id)}
                        className="min-w-0 flex-1 text-left"
                      >
                        <div className="truncate font-medium">{item.business_name}</div>
                        <div className="mt-0.5 truncate text-[11px] text-slate-400">
                          {item.keyword_count} kw • {item.country_code} • AI Strategy
                        </div>
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleDeleteRun(item.run_id)}
                        title="Delete run"
                        className="ml-2 rounded p-1 text-slate-500 opacity-0 transition hover:bg-slate-700 hover:text-rose-400 group-hover:opacity-100"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  );
                })}
              </div>
            </div>
          </>
        ) : activeModule === "marketing" ? (
          <>
            <div className="p-4">
              <button
                type="button"
                onClick={() => {
                  setMarketingShowNewForm(true);
                  setSidebarOpen(false);
                }}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-indigo-500"
              >
                <Plus className="h-4 w-4" />
                New Marketing OS
              </button>
            </div>

            <div className="flex flex-1 flex-col overflow-hidden px-4 pb-4">
              <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
                <History className="h-3.5 w-3.5" />
                Marketing Plans
              </div>
              <div className="flex-1 space-y-1.5 overflow-y-auto pr-1">
                {marketingWorkspaces.length === 0 && (
                  <div className="rounded-lg border border-dashed border-slate-800 px-3 py-4 text-center text-xs text-slate-500">
                    No marketing workspaces yet. Build your first scratch-to-end plan.
                  </div>
                )}
                {marketingWorkspaces.map((ws) => {
                  const isSel = !marketingShowNewForm && activeMarketingWorkspace?.workspace_id === ws.workspace_id;
                  return (
                    <div
                      key={ws.workspace_id}
                      className={`group flex items-center justify-between rounded-xl px-3 py-2 text-xs transition ${
                        isSel
                          ? "bg-slate-800 text-white"
                          : "text-slate-300 hover:bg-slate-900 hover:text-white"
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => void handleSelectMarketingWorkspace(ws.workspace_id)}
                        className="min-w-0 flex-1 text-left"
                      >
                        <div className="truncate font-medium">{ws.business_name}</div>
                        <div className="mt-0.5 truncate text-[11px] text-slate-400">
                          {ws.business_model} • {ws.tasks_done}/{ws.tasks_total} done • {ws.deliverables_count} assets
                        </div>
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleDeleteMarketingWorkspace(ws.workspace_id)}
                        title="Delete workspace"
                        className="ml-2 rounded p-1 text-slate-500 opacity-0 transition hover:bg-slate-700 hover:text-rose-400 group-hover:opacity-100"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  );
                })}
              </div>
            </div>
          </>
        ) : (
          <>
            <div className="p-4">
              <button
                type="button"
                onClick={() => {
                  setActiveAdCampaign(null);
                  setAdsShowNewForm(true);
                  setSidebarOpen(false);
                }}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-indigo-500"
              >
                <Plus className="h-4 w-4" />
                New Ad Campaign
              </button>
            </div>

            <div className="flex flex-1 flex-col overflow-hidden px-4 pb-4">
              <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
                <History className="h-3.5 w-3.5" />
                Ad Campaigns
              </div>
              <div className="flex-1 space-y-1.5 overflow-y-auto pr-1">
                {adCampaigns.length === 0 && (
                  <div className="rounded-lg border border-dashed border-slate-800 px-3 py-4 text-center text-xs text-slate-500">
                    No ad campaigns yet. Launch your first automated campaign.
                  </div>
                )}
                {adCampaigns.map((camp) => {
                  const isSel = !adsShowNewForm && activeAdCampaign?.campaign_id === camp.campaign_id;
                  return (
                    <div
                      key={camp.campaign_id}
                      className={`group flex items-center justify-between rounded-xl px-3 py-2 text-xs transition ${
                        isSel
                          ? "bg-slate-800 text-white"
                          : "text-slate-300 hover:bg-slate-900 hover:text-white"
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => void handleSelectAdCampaign(camp.campaign_id)}
                        className="min-w-0 flex-1 text-left"
                      >
                        <div className="truncate font-medium">{camp.business_name}</div>
                        <div className="mt-0.5 truncate text-[11px] text-slate-400">
                          {camp.platforms.toUpperCase()} • {camp.currency} {camp.daily_budget}/d • {camp.stage}
                        </div>
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleDeleteAdCampaign(camp.campaign_id)}
                        title="Delete campaign"
                        className="ml-2 rounded p-1 text-slate-500 opacity-0 transition hover:bg-slate-700 hover:text-rose-400 group-hover:opacity-100"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  );
                })}
              </div>
            </div>
          </>
        )}
      </aside>

      {/* Main Content — keep all modules mounted so running jobs never vanish on switch */}
      <main className="studio-shell-bg min-w-0 flex-1 overflow-y-auto p-4 sm:p-6 lg:p-8">
        <div className={activeModule === "marketing" ? "block" : "hidden"}>
          <MarketingWorkspaceView
            skills={marketingSkills}
            activeWorkspace={activeMarketingWorkspace}
            showNewForm={marketingShowNewForm}
            savedRuns={savedRuns}
            adCampaigns={adCampaigns}
            onBusyChange={setIsMarketingBusy}
            onRequestNew={() => setMarketingShowNewForm(true)}
            onJumpToKeywords={() => setActiveModule("keyword_research")}
            onLaunchAds={(ctx) => {
              setAdsPrefillBrief({
                business_name: ctx.business_name,
                website_url: ctx.website_url,
                offer_summary: `${ctx.product_overview} Offer: ${ctx.offer_and_pricing}`.slice(0, 1200),
                industry: ctx.business_model === "B2B Agency / Services" ? "Agency" : ctx.business_model === "Info Product / Course" ? "Info Products" : ctx.business_model,
                target_region: ctx.target_market || "United States",
                target_audience: ctx.ideal_customer_profile || "Decision makers & active buyers",
                daily_budget: Math.max(10, Math.round((ctx.monthly_budget || 1500) / 30)),
                currency: ctx.currency || "USD",
                key: Date.now(),
              });
              setAdsShowNewForm(true);
              setActiveModule("ads");
            }}
            onWorkspaceLoaded={(ws) => {
              setActiveMarketingWorkspace(ws);
              void loadMarketingData();
            }}
            onWorkspaceCreated={(ws) => {
              setActiveMarketingWorkspace(ws);
              setMarketingShowNewForm(false);
              void loadMarketingData();
            }}
            onUnauthorized={() => setAuthLocked(true)}
          />
        </div>

        <div className={activeModule === "ads" ? "block" : "hidden"}>
          <AdsWorkspace
            accountsStatus={adAccountsStatus}
            activeCampaign={activeAdCampaign}
            showNewForm={adsShowNewForm}
            prefillBrief={adsPrefillBrief}
            onRefreshAccounts={loadAdsData}
            onBusyChange={setIsAdsBusy}
            onSelectCampaign={(id) => void handleSelectAdCampaign(id)}
            onRequestNewCampaign={() => setAdsShowNewForm(true)}
            onDismissNewForm={() => setAdsShowNewForm(false)}
            onCampaignLoaded={(camp) => {
              setActiveAdCampaign(camp);
              void loadAdsData();
            }}
            onCampaignCreated={(camp) => {
              setActiveAdCampaign(camp);
              setAdsShowNewForm(false);
              void loadAdsData();
            }}
            onUnauthorized={() => setAuthLocked(true)}
          />
        </div>

        <div className={activeModule === "keyword_research" ? "block" : "hidden"}>
          {workspaceView === "dashboard" ? (
            <ResultsDashboard
              run={activeRun ?? createEmptyRun(standaloneSerp)}
              serpConfigured={providersStatus?.serp?.verified_serp_available ?? false}
              activeSerpProvider={providersStatus?.serp?.active_provider ?? "none"}
              activeTab={activeTab}
              onTabChange={setActiveTab}
              onUpdateKeyword={handleUpdateKeyword}
              onLookupSerp={handleLookupSerp}
              onUnauthorized={() => setAuthLocked(true)}
              onNewResearch={() => {
                setActiveRun(null);
                setWorkspaceView("research_form");
                setErrorMessage(null);
              }}
            />
          ) : (
            <ResearchForm
              providersStatus={providersStatus}
              activeJob={activeJob}
              isSubmitting={isSubmitting}
              errorMessage={errorMessage}
              onSubmit={handleSubmitResearch}
            />
          )}
        </div>
      </main>
    </div>
  );
}

export default App;
