import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Calculator,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  Film,
  Image as ImageIcon,
  KeyRound,
  Layers,
  LayoutDashboard,
  Loader2,
  PauseCircle,
  Play,
  RefreshCw,
  Rocket,
  Sparkles,
  Upload,
  Wand2,
  X,
} from "lucide-react";
import {
  configureCampaignMonitoring,
  fetchAdsPortfolioOverview,
  generateAdCampaignMedia,
  getAdCampaignDetail,
  getAdsCampaignExcelExportUrl,
  getAdsMediaUrl,
  pauseAdCampaignPlatform,
  pollAdsJob,
  publishAdCampaign,
  runAllAdsMonitoring,
  startAdsAutomation,
  syncAnalyzeAdResults,
  uploadAdCampaignMedia,
} from "../../adsApi";
import type {
  AdAccountsStatusResponse,
  AdCampaignWorkspace,
  AdMediaPreference,
  AdObjective,
  AdPlatform,
  AdsJobStatus,
  AdsPortfolioOverview,
  PublishStatusMode,
} from "../../adsTypes";
import { AdAccountsPanel } from "./AdAccountsPanel";
import {
  AdsPortfolioOverviewView,
  CampaignMonitoringPanel,
} from "./AdsInteractiveDashboard";
import { AdLeadSimulator } from "./AdLeadSimulator";

interface AdsPrefillBrief {
  business_name: string;
  website_url: string;
  offer_summary: string;
  industry: string;
  target_region: string;
  target_audience: string;
  daily_budget: number;
  currency: string;
  key: number;
}

interface AdsWorkspaceProps {
  accountsStatus: AdAccountsStatusResponse | null;
  activeCampaign: AdCampaignWorkspace | null;
  showNewForm: boolean;
  prefillBrief?: AdsPrefillBrief | null;
  onRefreshAccounts: () => Promise<void>;
  onCampaignLoaded: (campaign: AdCampaignWorkspace) => void;
  onCampaignCreated: (campaign: AdCampaignWorkspace) => void;
  onSelectCampaign?: (campaignId: string) => void;
  onRequestNewCampaign?: () => void;
  onDismissNewForm?: () => void;
  onBusyChange?: (busy: boolean) => void;
  onUnauthorized: () => void;
}

const INDUSTRIES = [
  "SaaS",
  "E-commerce",
  "Local Service",
  "B2B Enterprise",
  "Agency",
  "Healthcare",
  "Finance",
  "Real Estate",
  "Info Products",
  "Mobile App",
  "Generic",
];

export function AdsWorkspace({
  accountsStatus,
  activeCampaign,
  showNewForm,
  prefillBrief,
  onRefreshAccounts,
  onCampaignLoaded,
  onCampaignCreated,
  onSelectCampaign,
  onRequestNewCampaign,
  onDismissNewForm,
  onBusyChange,
  onUnauthorized,
}: AdsWorkspaceProps) {
  const [accountsModalOpen, setAccountsModalOpen] = useState(false);
  const [adsView, setAdsView] = useState<"overview" | "simulator" | "campaign" | "new">(
    showNewForm ? "new" : activeCampaign ? "campaign" : "overview"
  );
  const [portfolioOverview, setPortfolioOverview] = useState<AdsPortfolioOverview | null>(null);
  const [isSweeping, setIsSweeping] = useState(false);
  const [isUpdatingMonitor, setIsUpdatingMonitor] = useState(false);

  // Automation form state
  const [businessName, setBusinessName] = useState("");
  const [websiteUrl, setWebsiteUrl] = useState("");
  const [offerSummary, setOfferSummary] = useState("");
  const [industry, setIndustry] = useState("Local Service");
  const [objective, setObjective] = useState<AdObjective>("LEADS");
  const [platforms, setPlatforms] = useState<AdPlatform>("both");
  const [mediaPref, setMediaPref] = useState<AdMediaPreference>("both");
  const [dailyBudget, setDailyBudget] = useState(2000);
  const [currency, setCurrency] = useState("INR");
  const [targetCountry, setTargetCountry] = useState("IN");
  const [targetRegion, setTargetRegion] = useState("India");
  const [targetAudience, setTargetAudience] = useState("Decision makers & active buyers");
  const [autoGenerateMedia, setAutoGenerateMedia] = useState(true);
  const [autoPublish, setAutoPublish] = useState(false);
  const [publishStatus, setPublishStatus] = useState<PublishStatusMode>("PAUSED");
  const [stagedMediaFiles, setStagedMediaFiles] = useState<File[]>([]);
  const stagedFilesRef = useRef<File[]>([]);

  useEffect(() => {
    stagedFilesRef.current = stagedMediaFiles;
  }, [stagedMediaFiles]);

  useEffect(() => {
    if (!prefillBrief) return;
    setBusinessName(prefillBrief.business_name || "");
    setWebsiteUrl(prefillBrief.website_url || "");
    setOfferSummary(prefillBrief.offer_summary || "");
    if (INDUSTRIES.includes(prefillBrief.industry)) {
      setIndustry(prefillBrief.industry);
    }
    if (prefillBrief.target_region) setTargetRegion(prefillBrief.target_region);
    if (prefillBrief.target_audience) setTargetAudience(prefillBrief.target_audience);
    if (prefillBrief.daily_budget > 0) setDailyBudget(prefillBrief.daily_budget);
    if (prefillBrief.currency) setCurrency(prefillBrief.currency);
    setAdsView("new");
  }, [prefillBrief?.key]);

  const [activeJob, setActiveJob] = useState<AdsJobStatus | null>(null);
  const [isAutomating, setIsAutomating] = useState(false);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Media & publish controls inside dashboard
  const [selectedConceptId, setSelectedConceptId] = useState<string>("");
  const [selectedAssetId, setSelectedAssetId] = useState<string>("");
  const [mediaAspect, setMediaAspect] = useState<"1:1" | "9:16" | "16:9" | "4:5">("1:1");
  const [launchMode, setLaunchMode] = useState<PublishStatusMode>("PAUSED");

  // Optional manual metrics import
  const [showManualImport, setShowManualImport] = useState(false);
  const [manPlat, setManPlat] = useState<"meta" | "google">("meta");
  const [manImpr, setManImpr] = useState(12000);
  const [manClicks, setManClicks] = useState(280);
  const [manSpend, setManSpend] = useState(15000);
  const [manConvs, setManConvs] = useState(14);
  const [manVal, setManVal] = useState(120000);

  const refreshOverview = useCallback(async () => {
    try {
      const ov = await fetchAdsPortfolioOverview();
      setPortfolioOverview(ov);
    } catch {
      // Ignore transient background refresh errors
    }
  }, []);

  useEffect(() => {
    void refreshOverview();
  }, [refreshOverview, activeCampaign?.campaign_id, activeCampaign?.updated_at]);

  const prevCampaignIdRef = useRef<string | undefined>(activeCampaign?.campaign_id);
  const prevShowNewFormRef = useRef<boolean>(showNewForm);

  useEffect(() => {
    if (showNewForm && !prevShowNewFormRef.current) {
      setAdsView("new");
    } else if (!showNewForm && prevShowNewFormRef.current && adsView === "new") {
      setAdsView(activeCampaign ? "campaign" : "overview");
    }
    prevShowNewFormRef.current = showNewForm;
  }, [showNewForm, adsView, activeCampaign]);

  useEffect(() => {
    if (activeCampaign?.campaign_id && activeCampaign.campaign_id !== prevCampaignIdRef.current) {
      setAdsView("campaign");
    } else if (!activeCampaign?.campaign_id && prevCampaignIdRef.current && adsView === "campaign") {
      setAdsView(showNewForm ? "new" : "overview");
    }
    prevCampaignIdRef.current = activeCampaign?.campaign_id;
  }, [activeCampaign?.campaign_id, adsView, showNewForm]);

  // Live 60s background refresh so automated monitoring updates appear interactively
  useEffect(() => {
    const timer = window.setInterval(() => {
      void refreshOverview();
      if (activeCampaign?.monitoring?.enabled && !isAutomating && busyAction === null) {
        void getAdCampaignDetail(activeCampaign.campaign_id)
          .then((fresh) => {
            onCampaignLoaded(fresh);
          })
          .catch(() => {});
      }
    }, 60000);
    return () => window.clearInterval(timer);
  }, [refreshOverview, activeCampaign?.campaign_id, activeCampaign?.monitoring?.enabled, isAutomating, busyAction, onCampaignLoaded]);

  useEffect(() => {
    onBusyChange?.(isAutomating || busyAction !== null || isSweeping || isUpdatingMonitor);
  }, [isAutomating, busyAction, isSweeping, isUpdatingMonitor, onBusyChange]);

  const handleRunSweep = async () => {
    setIsSweeping(true);
    setErrorMsg(null);
    try {
      const ov = await runAllAdsMonitoring();
      setPortfolioOverview(ov);
      if (activeCampaign) {
        const fresh = await getAdCampaignDetail(activeCampaign.campaign_id);
        onCampaignLoaded(fresh);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed running monitor sweep");
    } finally {
      setIsSweeping(false);
    }
  };

  const handleUpdateMonitoring = async (payload: {
    enabled: boolean;
    interval_minutes: number;
    run_now?: boolean;
  }) => {
    if (!activeCampaign) return;
    setIsUpdatingMonitor(true);
    setErrorMsg(null);
    try {
      const updated = await configureCampaignMonitoring(activeCampaign.campaign_id, payload);
      onCampaignLoaded(updated);
      void refreshOverview();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed updating monitor settings");
    } finally {
      setIsUpdatingMonitor(false);
    }
  };

  useEffect(() => {
    if (activeCampaign) {
      setSelectedConceptId(activeCampaign.concepts[0]?.concept_id || "");
      setSelectedAssetId(activeCampaign.assets[0]?.asset_id || "");
    }
  }, [activeCampaign?.campaign_id]);

  useEffect(() => {
    if (!activeJob || activeJob.status === "completed" || activeJob.status === "failed") {
      return;
    }
    const timer = window.setInterval(async () => {
      try {
        const updated = await pollAdsJob(activeJob.job_id);
        setActiveJob(updated);
        if (updated.status === "completed" && updated.result) {
          let finalCampaign = updated.result;
          const queuedUploads = stagedFilesRef.current;
          if (queuedUploads.length > 0) {
            for (const f of queuedUploads) {
              try {
                finalCampaign = await uploadAdCampaignMedia(finalCampaign.campaign_id, f);
              } catch (upErr) {
                setErrorMsg(
                  upErr instanceof Error
                    ? `Campaign created, but upload failed for ${f.name}: ${upErr.message}`
                    : `Upload failed for ${f.name}`
                );
              }
            }
            setStagedMediaFiles([]);
          }
          onCampaignCreated(finalCampaign);
          setIsAutomating(false);
        } else if (updated.status === "failed") {
          setErrorMsg(updated.error || updated.message || "Ads automation failed");
          setIsAutomating(false);
        }
      } catch (err) {
        if (err instanceof Error && err.name === "UnauthorizedError") {
          onUnauthorized();
        } else {
          setErrorMsg(err instanceof Error ? err.message : "Failed polling ads job");
        }
        setIsAutomating(false);
      }
    }, 900);
    return () => window.clearInterval(timer);
  }, [activeJob, onCampaignCreated, onUnauthorized]);

  const handleLoadExample = () => {
    setBusinessName("Aarav Dental Studio");
    setWebsiteUrl("https://aaravdentalstudio.in");
    setOfferSummary("Same-day cosmetic dentistry, porcelain veneers & aligner consultations with transparent pricing and easy EMI.");
    setIndustry("Local Service");
    setObjective("LEADS");
    setPlatforms("both");
    setMediaPref("both");
    setDailyBudget(2500);
    setCurrency("INR");
    setTargetCountry("IN");
    setTargetRegion("Bengaluru, Karnataka");
    setTargetAudience("Adults 25-55 in Bengaluru seeking cosmetic dental care or aligners");
  };

  const handleStartAutomation = async (e: FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setIsAutomating(true);
    try {
      const job = await startAdsAutomation({
        business_name: businessName.trim(),
        website_url: websiteUrl.trim(),
        offer_summary: offerSummary.trim(),
        industry,
        objective,
        platforms,
        media_preference: mediaPref,
        daily_budget: Number(dailyBudget) || 2000,
        currency: "INR",
        target_country: "IN",
        target_region: targetRegion.trim() || "India",
        target_audience: targetAudience.trim(),
        auto_generate_media: autoGenerateMedia,
        auto_publish: autoPublish,
        publish_status: publishStatus,
      });
      setActiveJob(job);
    } catch (err) {
      if (err instanceof Error && err.name === "UnauthorizedError") {
        onUnauthorized();
      } else {
        setErrorMsg(err instanceof Error ? err.message : "Could not start Ads automation");
      }
      setIsAutomating(false);
    }
  };

  const handleGenerateMedia = async (mediaType: AdMediaPreference) => {
    if (!activeCampaign) return;
    setBusyAction(`gen-${mediaType}`);
    setErrorMsg(null);
    try {
      const updated = await generateAdCampaignMedia(activeCampaign.campaign_id, {
        concept_id: selectedConceptId || undefined,
        media_type: mediaType,
        aspect_ratio: mediaAspect,
      });
      onCampaignLoaded(updated);
      if (updated.assets[0]) setSelectedAssetId(updated.assets[0].asset_id);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed generating ad creative");
    } finally {
      setBusyAction(null);
    }
  };

  const handleUploadCampaignMedia = async (files: FileList | null) => {
    if (!activeCampaign || !files || files.length === 0) return;
    setBusyAction("upload-media");
    setErrorMsg(null);
    try {
      let latest = activeCampaign;
      for (const file of Array.from(files)) {
        latest = await uploadAdCampaignMedia(activeCampaign.campaign_id, file, {
          conceptId: selectedConceptId || undefined,
          aspectRatio: mediaAspect,
        });
      }
      onCampaignLoaded(latest);
      if (latest.assets[0]) setSelectedAssetId(latest.assets[0].asset_id);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed uploading media file");
    } finally {
      setBusyAction(null);
    }
  };

  const handlePublish = async (targetPlatforms: AdPlatform) => {
    if (!activeCampaign) return;
    setBusyAction("publish");
    setErrorMsg(null);
    try {
      const updated = await publishAdCampaign(activeCampaign.campaign_id, {
        platforms: targetPlatforms,
        launch_status: launchMode,
        concept_id: selectedConceptId || undefined,
        asset_id: selectedAssetId || undefined,
      });
      onCampaignLoaded(updated);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed publishing campaign");
    } finally {
      setBusyAction(null);
    }
  };

  const handlePauseRemote = async (platform: "meta" | "google") => {
    if (!activeCampaign) return;
    setBusyAction(`pause-${platform}`);
    setErrorMsg(null);
    try {
      const updated = await pauseAdCampaignPlatform(activeCampaign.campaign_id, platform);
      onCampaignLoaded(updated);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : `Failed pausing ${platform} campaign`);
    } finally {
      setBusyAction(null);
    }
  };

  const handleSyncResults = async (e?: FormEvent) => {
    if (e) e.preventDefault();
    if (!activeCampaign) return;
    setBusyAction("sync");
    setErrorMsg(null);
    try {
      const updated = await syncAnalyzeAdResults(
        activeCampaign.campaign_id,
        e
          ? {
              platform: manPlat,
              impressions: Number(manImpr),
              clicks: Number(manClicks),
              spend: Number(manSpend),
              conversions: Number(manConvs),
              conversion_value: Number(manVal),
            }
          : undefined
      );
      onCampaignLoaded(updated);
      setShowManualImport(false);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed analyzing ad results");
    } finally {
      setBusyAction(null);
    }
  };

  const metaConnected = accountsStatus?.meta.connected ?? false;
  const googleConnected = accountsStatus?.google.connected ?? false;

  return (
    <div className="space-y-6">
      {/* Top Interactive View Switcher + Connected Ad Accounts Strip */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
        <div className="flex flex-wrap items-center gap-2 rounded-xl bg-slate-100 p-1">
          <button
            type="button"
            onClick={() => {
              setAdsView("overview");
              onDismissNewForm?.();
              void refreshOverview();
            }}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
              adsView === "overview"
                ? "bg-white text-slate-900 shadow-xs"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            <LayoutDashboard className="h-3.5 w-3.5 text-indigo-600" />
            Command Center
            {(portfolioOverview?.alerts.length ?? 0) > 0 && (
              <span className="rounded-full bg-rose-100 px-1.5 py-0.5 text-[10px] font-bold text-rose-700">
                {portfolioOverview?.alerts.length}
              </span>
            )}
          </button>

          <button
            type="button"
            onClick={() => {
              setAdsView("simulator");
              onDismissNewForm?.();
            }}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
              adsView === "simulator"
                ? "bg-white text-slate-900 shadow-xs"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            <Calculator className="h-3.5 w-3.5 text-indigo-600" />
            Lead Simulator
          </button>

          {activeCampaign && (
            <button
              type="button"
              onClick={() => {
                setAdsView("campaign");
                onDismissNewForm?.();
              }}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                adsView === "campaign"
                  ? "bg-white text-slate-900 shadow-xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <BarChart3 className="h-3.5 w-3.5 text-emerald-600" />
              <span className="max-w-[160px] truncate">{activeCampaign.request.business_name}</span>
            </button>
          )}

          <button
            type="button"
            onClick={() => {
              setAdsView("new");
              onRequestNewCampaign?.();
            }}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
              adsView === "new"
                ? "bg-white text-slate-900 shadow-xs"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            <Wand2 className="h-3.5 w-3.5 text-indigo-600" />
            New Campaign
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ring-1 ring-inset ${
              metaConnected
                ? "bg-emerald-50 text-emerald-800 ring-emerald-600/20"
                : "bg-slate-100 text-slate-600 ring-slate-300"
            }`}
          >
            {metaConnected ? <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" /> : <AlertTriangle className="h-3.5 w-3.5 text-amber-500" />}
            Meta Ads: {metaConnected ? accountsStatus?.meta.account_name || accountsStatus?.meta.account_identifier : "Not connected"}
          </span>
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ring-1 ring-inset ${
              googleConnected
                ? "bg-emerald-50 text-emerald-800 ring-emerald-600/20"
                : "bg-slate-100 text-slate-600 ring-slate-300"
            }`}
          >
            {googleConnected ? <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" /> : <AlertTriangle className="h-3.5 w-3.5 text-amber-500" />}
            Google Ads: {googleConnected ? accountsStatus?.google.account_name || accountsStatus?.google.account_identifier : "Not connected"}
          </span>

          <button
            type="button"
            onClick={() => setAccountsModalOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-slate-800"
          >
            <KeyRound className="h-3.5 w-3.5" />
            Connect Meta &amp; Google Ads
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
          <strong>Ads Error:</strong> {errorMsg}
        </div>
      )}

      {activeJob && (activeJob.status === "queued" || activeJob.status === "running") && (
        <div className="rounded-xl border border-indigo-200 bg-indigo-50/80 p-4 shadow-xs">
          <div className="mb-2 flex items-center justify-between text-xs font-semibold text-indigo-950">
            <span className="flex items-center gap-2">
              <Loader2 className="h-3.5 w-3.5 animate-spin text-indigo-600" />
              Generating Campaign: {activeJob.message}
            </span>
            <span>{activeJob.progress}%</span>
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-indigo-100">
            <div className="h-full rounded-full bg-indigo-600 transition-all" style={{ width: `${activeJob.progress}%` }} />
          </div>
        </div>
      )}

      {/* Command Center Overview across everything in Ads module */}
      {adsView === "overview" && (
        <AdsPortfolioOverviewView
          overview={portfolioOverview}
          isSweeping={isSweeping}
          onRunSweep={handleRunSweep}
          onSelectCampaign={(id) => {
            setAdsView("campaign");
            onSelectCampaign?.(id);
          }}
          onCreateNew={() => {
            setAdsView("new");
            onRequestNewCampaign?.();
          }}
        />
      )}

      {/* Dedicated Ad Spend & Lead Estimation Simulator Tab */}
      {adsView === "simulator" && (
        <AdLeadSimulator campaign={activeCampaign} />
      )}

      {/* New Automation Campaign Form */}
      {adsView === "new" && (
        <div className="mx-auto max-w-4xl rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
          <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
            <div>
              <h1 className="text-xl font-bold tracking-tight text-slate-900">
                Automated Ad Campaign Builder
              </h1>
              <p className="mt-1 text-xs text-slate-600">
                Complete Brand DNA &amp; landing audit, generate image/video creatives, auto-publish to Meta Ads &amp; Google Ads, and track results in one unified dashboard.
              </p>
            </div>
            <button
              type="button"
              onClick={handleLoadExample}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Fill Example Campaign
            </button>
          </div>

          <form onSubmit={handleStartAutomation} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">Business / Brand Name *</label>
                <input
                  type="text"
                  required
                  value={businessName}
                  onChange={(e) => setBusinessName(e.target.value)}
                  placeholder="e.g., Aarav Dental Studio"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">Landing Page URL (for Brand DNA &amp; Audit)</label>
                <input
                  type="text"
                  value={websiteUrl}
                  onChange={(e) => setWebsiteUrl(e.target.value)}
                  placeholder="https://example.com"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Offer &amp; Product/Service Summary *</label>
              <textarea
                required
                rows={3}
                value={offerSummary}
                onChange={(e) => setOfferSummary(e.target.value)}
                placeholder="Describe your offer, key proof points, pricing/promo (if any), and main CTA..."
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>

            <div className="grid gap-4 sm:grid-cols-4">
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">Industry</label>
                <select
                  value={industry}
                  onChange={(e) => setIndustry(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs font-medium"
                >
                  {INDUSTRIES.map((ind) => (
                    <option key={ind} value={ind}>{ind}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">Objective</label>
                <select
                  value={objective}
                  onChange={(e) => setObjective(e.target.value as AdObjective)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs font-medium"
                >
                  <option value="LEADS">Leads</option>
                  <option value="SALES">Sales / Conversions</option>
                  <option value="TRAFFIC">Traffic</option>
                  <option value="AWARENESS">Awareness</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">Ad Platforms</label>
                <select
                  value={platforms}
                  onChange={(e) => setPlatforms(e.target.value as AdPlatform)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs font-medium"
                >
                  <option value="both">Meta Ads + Google Ads</option>
                  <option value="meta">Meta Ads Only</option>
                  <option value="google">Google Ads Only</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">Creative Output</label>
                <select
                  value={mediaPref}
                  onChange={(e) => setMediaPref(e.target.value as AdMediaPreference)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs font-medium"
                >
                  <option value="both">Image + Video</option>
                  <option value="image">Image Only</option>
                  <option value="video">Video Only</option>
                </select>
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">Daily Budget (INR ₹)</label>
                <input
                  type="number"
                  min={100}
                  value={dailyBudget}
                  onChange={(e) => setDailyBudget(Number(e.target.value))}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">Currency &amp; Market</label>
                <div className="flex h-[34px] items-center rounded-lg border border-slate-200 bg-slate-50 px-3 text-xs font-semibold text-slate-700">
                  INR (₹) • India
                </div>
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">Target City / State in India</label>
                <input
                  type="text"
                  value={targetRegion}
                  onChange={(e) => setTargetRegion(e.target.value)}
                  placeholder="e.g., Bengaluru, Mumbai, Delhi NCR, Pan-India"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                />
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Target Audience</label>
              <input
                type="text"
                value={targetAudience}
                onChange={(e) => setTargetAudience(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
            </div>

            <AdLeadSimulator
              compact
              externalValues={{
                industry,
                objective,
                platforms,
                dailyBudget: Number(dailyBudget) || 2000,
                currency: "INR",
                targetCountry: "IN",
              }}
              onApplyBudget={(recommendedDaily) => setDailyBudget(recommendedDaily)}
            />

            {/* Optional Custom Image / Video Upload */}
            <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50/70 p-4 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="font-semibold text-slate-800">
                    Upload Your Own Images &amp; Videos (Optional)
                  </div>
                  <div className="text-[11px] text-slate-500">
                    Supports PNG, JPG, WEBP images and MP4, MOV, WEBM videos — attached to the campaign for preview &amp; publishing.
                  </div>
                </div>
                <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100">
                  <Upload className="h-3.5 w-3.5 text-indigo-600" />
                  Select Files
                  <input
                    type="file"
                    multiple
                    accept="image/png,image/jpeg,image/webp,video/mp4,video/quicktime,video/webm"
                    onChange={(e) => {
                      const picked = e.target.files ? Array.from(e.target.files) : [];
                      if (picked.length > 0) {
                        setStagedMediaFiles((prev) => [...prev, ...picked]);
                      }
                      e.target.value = "";
                    }}
                    className="sr-only"
                  />
                </label>
              </div>

              {stagedMediaFiles.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-2">
                  {stagedMediaFiles.map((file, idx) => (
                    <span
                      key={`${file.name}-${idx}`}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-800"
                    >
                      {file.type.startsWith("video/") ? (
                        <Film className="h-3 w-3 text-indigo-600" />
                      ) : (
                        <ImageIcon className="h-3 w-3 text-emerald-600" />
                      )}
                      <span className="max-w-[180px] truncate">{file.name}</span>
                      <span className="text-[10px] text-slate-400">
                        {(file.size / (1024 * 1024)).toFixed(1)} MB
                      </span>
                      <button
                        type="button"
                        onClick={() =>
                          setStagedMediaFiles((prev) => prev.filter((_, i) => i !== idx))
                        }
                        className="ml-0.5 text-slate-400 hover:text-rose-600"
                        title="Remove file"
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </span>
                  ))}
                </div>
              )}
            </div>

            <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-xs">
              <div className="flex flex-wrap items-center gap-4">
                <label className="inline-flex cursor-pointer items-center gap-1.5 font-medium text-slate-700">
                  <input
                    type="checkbox"
                    checked={autoGenerateMedia}
                    onChange={(e) => setAutoGenerateMedia(e.target.checked)}
                    className="rounded border-slate-300 text-indigo-600"
                  />
                  Auto-generate Image/Video creatives
                </label>
                <label className="inline-flex cursor-pointer items-center gap-1.5 font-medium text-slate-700">
                  <input
                    type="checkbox"
                    checked={autoPublish}
                    onChange={(e) => setAutoPublish(e.target.checked)}
                    className="rounded border-slate-300 text-indigo-600"
                  />
                  Auto-publish to connected accounts
                </label>
                {autoPublish && (
                  <select
                    value={publishStatus}
                    onChange={(e) => setPublishStatus(e.target.value as PublishStatusMode)}
                    className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs font-semibold"
                  >
                    <option value="PAUSED">Launch PAUSED (Safe Review)</option>
                    <option value="ACTIVE">Launch ACTIVE (Live Spend)</option>
                  </select>
                )}
              </div>

              <button
                type="submit"
                disabled={isAutomating}
                className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-xs font-semibold text-white shadow-xs hover:bg-indigo-700 disabled:opacity-60"
              >
                {isAutomating ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
                {isAutomating ? "Running Automation..." : "Run Complete Ads Flow"}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Unified One-Dashboard Campaign View */}
      {adsView === "campaign" && activeCampaign && (
        <div className="space-y-6">
          {/* Campaign Header + 4-Step Flow Status */}
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-xl font-bold text-slate-900">
                    {activeCampaign.request.business_name}
                  </h2>
                  <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-semibold text-indigo-700">
                    {activeCampaign.request.objective}
                  </span>
                  <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">
                    {activeCampaign.request.currency} {activeCampaign.request.daily_budget}/day
                  </span>
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  {activeCampaign.request.industry} • {activeCampaign.request.target_region} ({activeCampaign.request.target_country}) • Platforms:{" "}
                  <strong className="uppercase text-slate-700">{activeCampaign.request.platforms}</strong>
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <a
                  href={getAdsCampaignExcelExportUrl(activeCampaign.campaign_id)}
                  className="inline-flex items-center gap-1.5 rounded-full bg-emerald-600 px-3 py-1 text-[11px] font-semibold text-white shadow-xs hover:bg-emerald-700"
                >
                  <FileSpreadsheet className="h-3.5 w-3.5" />
                  Excel Report (.xlsx)
                </a>
                {[
                  { label: "1. Analysis", done: true },
                  { label: "2. Creatives", done: activeCampaign.assets.length > 0 },
                  { label: "3. Published", done: activeCampaign.publish_receipts.some((r) => r.status === "published") },
                  { label: "4. Results", done: Boolean(activeCampaign.results_analysis) },
                ].map((step) => (
                  <span
                    key={step.label}
                    className={`rounded-full px-3 py-1 text-[11px] font-semibold ${
                      step.done ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-600/20" : "bg-slate-100 text-slate-500"
                    }`}
                  >
                    {step.label}
                  </span>
                ))}
              </div>
            </div>
          </div>

          {/* Interactive Auto-Monitoring, Trend Chart & Controls Inspector */}
          <CampaignMonitoringPanel
            campaign={activeCampaign}
            isUpdatingMonitor={isUpdatingMonitor}
            onUpdateMonitoring={handleUpdateMonitoring}
          />

          {/* 1. Complete Analysis: Brand DNA, Unit Economics & Ad Concepts */}
          <div className="grid gap-5 lg:grid-cols-3">
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs text-xs">
              <div className="mb-3 flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-indigo-600" />
                <h3 className="text-sm font-bold text-slate-900">Brand DNA &amp; Landing Check</h3>
              </div>
              <p className="text-slate-700">{activeCampaign.brand_dna.value_proposition}</p>
              <div className="mt-3 rounded-xl bg-slate-50 p-3">
                <div className="font-semibold text-slate-800">
                  Landing Readiness: {activeCampaign.brand_dna.landing_page_readiness}
                </div>
                {activeCampaign.brand_dna.landing_page_issues.length > 0 && (
                  <ul className="mt-1.5 space-y-1 text-amber-800">
                    {activeCampaign.brand_dna.landing_page_issues.map((iss, i) => (
                      <li key={i}>• {iss}</li>
                    ))}
                  </ul>
                )}
              </div>
            </section>

            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs text-xs">
              <div className="mb-3 flex items-center gap-2">
                <Layers className="h-4 w-4 text-emerald-600" />
                <h3 className="text-sm font-bold text-slate-900">Budget Split &amp; Bidding</h3>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div className="rounded-xl bg-indigo-50/70 p-3">
                  <div className="text-[11px] text-indigo-800">Meta Daily</div>
                  <div className="text-base font-bold text-indigo-950">
                    {activeCampaign.unit_economics.currency} {activeCampaign.unit_economics.meta_daily_split}
                  </div>
                </div>
                <div className="rounded-xl bg-emerald-50/70 p-3">
                  <div className="text-[11px] text-emerald-800">Google Daily</div>
                  <div className="text-base font-bold text-emerald-950">
                    {activeCampaign.unit_economics.currency} {activeCampaign.unit_economics.google_daily_split}
                  </div>
                </div>
              </div>
              <p className="mt-3 text-slate-600">{activeCampaign.unit_economics.learning_phase_note}</p>
              {activeCampaign.unit_economics.lead_simulation && (
                <div className="mt-3 rounded-xl border border-indigo-100 bg-indigo-50/50 p-3">
                  <div className="text-[11px] font-bold text-indigo-950">
                    Est. Monthly Leads:{" "}
                    {Math.round(activeCampaign.unit_economics.lead_simulation.estimated_leads_monthly.conservative)}
                    {" – "}
                    {Math.round(activeCampaign.unit_economics.lead_simulation.estimated_leads_monthly.optimistic)}
                    {" "}
                    (mid {Math.round(activeCampaign.unit_economics.lead_simulation.estimated_leads_monthly.expected)})
                  </div>
                  <div className="mt-0.5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-indigo-800">
                    <span>
                      Est. CPL: {activeCampaign.unit_economics.currency}{" "}
                      {activeCampaign.unit_economics.lead_simulation.estimated_cpl.expected}
                    </span>
                    <button
                      type="button"
                      onClick={() => setAdsView("simulator")}
                      className="font-semibold text-indigo-700 underline hover:text-indigo-950"
                    >
                      Open Lead Simulator →
                    </button>
                  </div>
                </div>
              )}
            </section>

            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs text-xs">
              <div className="mb-3 flex items-center gap-2">
                <Rocket className="h-4 w-4 text-indigo-600" />
                <h3 className="text-sm font-bold text-slate-900">Auto-Publish Control</h3>
              </div>
              <div className="space-y-2.5">
                <div className="flex gap-2">
                  <select
                    value={selectedConceptId}
                    onChange={(e) => setSelectedConceptId(e.target.value)}
                    className="flex-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                  >
                    {activeCampaign.concepts.map((c) => (
                      <option key={c.concept_id} value={c.concept_id}>{c.title}</option>
                    ))}
                  </select>
                  <select
                    value={launchMode}
                    onChange={(e) => setLaunchMode(e.target.value as PublishStatusMode)}
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold"
                  >
                    <option value="PAUSED">PAUSED</option>
                    <option value="ACTIVE">ACTIVE</option>
                  </select>
                </div>
                {activeCampaign.assets.length > 0 && (
                  <select
                    value={selectedAssetId}
                    onChange={(e) => setSelectedAssetId(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                  >
                    {activeCampaign.assets.map((a) => (
                      <option key={a.asset_id} value={a.asset_id}>
                        {a.provider === "user_upload" ? "Uploaded" : "AI"} • {a.media_type.toUpperCase()} ({a.aspect_ratio}) — {a.status_note}
                      </option>
                    ))}
                  </select>
                )}
                <button
                  type="button"
                  disabled={busyAction === "publish"}
                  onClick={() => void handlePublish(activeCampaign.request.platforms)}
                  className="flex w-full items-center justify-center gap-1.5 rounded-xl bg-indigo-600 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
                >
                  {busyAction === "publish" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Rocket className="h-3.5 w-3.5" />}
                  Publish Now to Connected Accounts
                </button>
              </div>
              {activeCampaign.publish_receipts.length > 0 && (
                <div className="mt-3 space-y-1.5">
                  {activeCampaign.publish_receipts.slice(0, 2).map((r, i) => (
                    <div
                      key={`${r.platform}-${i}`}
                      className={`rounded-lg px-2.5 py-2 text-[11px] ${
                        r.status === "published"
                          ? "bg-emerald-50 text-emerald-900"
                          : "bg-amber-50 text-amber-900"
                      }`}
                    >
                      <div className="flex items-center justify-between font-bold uppercase">
                        <span>{r.platform} • {r.status}</span>
                        {r.status === "published" && r.remote_campaign_id && r.launch_mode === "ACTIVE" && (
                          <button
                            type="button"
                            onClick={() => void handlePauseRemote(r.platform)}
                            className="inline-flex items-center gap-1 text-rose-700 hover:underline"
                          >
                            <PauseCircle className="h-3 w-3" /> Pause
                          </button>
                        )}
                      </div>
                      <div className="mt-0.5">{r.message}</div>
                      {r.remote_campaign_id && <div className="font-mono text-[10px]">ID: {r.remote_campaign_id}</div>}
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>

          {/* 2. Generated & Uploaded Image & Video Studio */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
                  <Wand2 className="h-4 w-4 text-indigo-600" />
                  Ad Creatives Studio (AI-Generated &amp; Uploaded Media)
                </h3>
                <p className="text-xs text-slate-500">
                  Upload your own images or videos, generate new AI creatives, and click any asset to attach it when publishing.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <select
                  value={mediaAspect}
                  onChange={(e) => setMediaAspect(e.target.value as typeof mediaAspect)}
                  className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold"
                >
                  <option value="1:1">1:1 Feed</option>
                  <option value="9:16">9:16 Reels / Stories</option>
                  <option value="16:9">16:9 Landscape</option>
                  <option value="4:5">4:5 Portrait</option>
                </select>
                <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-indigo-300 bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-800 hover:bg-indigo-100">
                  {busyAction === "upload-media" ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Upload className="h-3.5 w-3.5" />
                  )}
                  Upload Image / Video
                  <input
                    type="file"
                    multiple
                    disabled={busyAction !== null}
                    accept="image/png,image/jpeg,image/webp,video/mp4,video/quicktime,video/webm"
                    onChange={(e) => {
                      void handleUploadCampaignMedia(e.target.files);
                      e.target.value = "";
                    }}
                    className="sr-only"
                  />
                </label>
                <button
                  type="button"
                  disabled={busyAction !== null}
                  onClick={() => void handleGenerateMedia("image")}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  {busyAction === "gen-image" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <ImageIcon className="h-3.5 w-3.5" />}
                  Generate Image
                </button>
                <button
                  type="button"
                  disabled={busyAction !== null}
                  onClick={() => void handleGenerateMedia("video")}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-800"
                >
                  {busyAction === "gen-video" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Film className="h-3.5 w-3.5" />}
                  Generate Video
                </button>
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {activeCampaign.assets.map((asset) => {
                const isSel = selectedAssetId === asset.asset_id;
                const isVideoFile = asset.media_type === "video" && !asset.is_fallback_preview;
                return (
                  <div
                    key={asset.asset_id}
                    onClick={() => setSelectedAssetId(asset.asset_id)}
                    className={`cursor-pointer overflow-hidden rounded-2xl border transition ${
                      isSel ? "border-indigo-600 ring-2 ring-indigo-500/20" : "border-slate-200 hover:border-indigo-300"
                    }`}
                  >
                    <div className="aspect-video bg-slate-950 flex items-center justify-center overflow-hidden">
                      {isVideoFile ? (
                        <video src={getAdsMediaUrl(asset.public_url)} controls className="h-full w-full object-contain" />
                      ) : (
                        <img src={getAdsMediaUrl(asset.public_url)} alt={asset.file_name} className="h-full w-full object-contain" />
                      )}
                    </div>
                    <div className="p-3 text-xs">
                      <div className="flex items-center justify-between font-semibold text-slate-900">
                        <span className="inline-flex items-center gap-1.5 uppercase">
                          {asset.media_type} • {asset.aspect_ratio}
                          <span
                            className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${
                              asset.provider === "user_upload"
                                ? "bg-emerald-50 text-emerald-700"
                                : "bg-indigo-50 text-indigo-700"
                            }`}
                          >
                            {asset.provider === "user_upload" ? "Uploaded" : "AI"}
                          </span>
                        </span>
                        <a
                          href={getAdsMediaUrl(asset.public_url)}
                          download={asset.file_name}
                          onClick={(e) => e.stopPropagation()}
                          className="inline-flex items-center gap-1 text-indigo-600 hover:underline"
                        >
                          <Download className="h-3.5 w-3.5" /> Save
                        </a>
                      </div>
                      <p className="mt-1 truncate text-[11px] text-slate-500">
                        {asset.status_note}
                      </p>
                    </div>
                  </div>
                );
              })}
              {activeCampaign.assets.length === 0 && (
                <div className="col-span-full rounded-xl border border-dashed border-slate-200 p-8 text-center text-xs text-slate-500">
                  No creatives generated yet. Click <strong>Generate Image</strong> or <strong>Generate Video</strong> above.
                </div>
              )}
            </div>
          </section>

          {/* 3. Ad Copy & Video Concepts */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <h3 className="mb-3 text-sm font-bold text-slate-900">Ad Concepts &amp; Platform Copy</h3>
            <div className="grid gap-4 lg:grid-cols-3">
              {activeCampaign.concepts.map((c) => (
                <div key={c.concept_id} className="rounded-xl border border-slate-200 bg-slate-50/50 p-4 text-xs">
                  <div className="font-bold text-slate-900">{c.title}</div>
                  <div className="text-[11px] font-medium text-indigo-700">{c.angle}</div>
                  <p className="mt-2 text-slate-700"><strong>Hook:</strong> {c.hook}</p>
                  <div className="mt-2 rounded-lg bg-white p-2.5 ring-1 ring-slate-200">
                    <div className="text-[10px] font-bold uppercase text-slate-400">Meta Ad Copy</div>
                    <div className="mt-1 font-semibold text-slate-900">{c.meta_headline}</div>
                    <div className="mt-0.5 text-slate-700">{c.meta_primary_text}</div>
                  </div>
                  <div className="mt-2 rounded-lg bg-white p-2.5 ring-1 ring-slate-200">
                    <div className="text-[10px] font-bold uppercase text-slate-400">Google RSA Headlines</div>
                    <div className="mt-1 flex flex-wrap gap-1">
                      {c.google_headlines.map((h, idx) => (
                        <span key={idx} className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] text-slate-800">{h}</span>
                      ))}
                    </div>
                  </div>
                  {c.video_storyboard.length > 0 && (
                    <div className="mt-2 text-[11px] text-slate-600">
                      <strong>Video Beats:</strong>
                      <ul className="mt-0.5 space-y-0.5">
                        {c.video_storyboard.map((b, idx) => <li key={idx}>• {b}</li>)}
                      </ul>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </section>

          {/* 4. Live Results Analysis & Reversible Optimizations */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
                  <BarChart3 className="h-4 w-4 text-indigo-600" />
                  Results Analysis &amp; Optimization
                </h3>
                <p className="text-xs text-slate-500">
                  Syncs live insights from Meta &amp; Google Ads side-by-side (without mixing attribution windows) and scores controls.
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => setShowManualImport((v) => !v)}
                  className="rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  {showManualImport ? "Hide Snapshot Input" : "Import Snapshot Metrics"}
                </button>
                <button
                  type="button"
                  disabled={busyAction === "sync"}
                  onClick={() => void handleSyncResults()}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700"
                >
                  {busyAction === "sync" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
                  Sync &amp; Analyze Results
                </button>
              </div>
            </div>

            {showManualImport && (
              <form onSubmit={(e) => void handleSyncResults(e)} className="mb-4 grid gap-3 rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs sm:grid-cols-7">
                <select value={manPlat} onChange={(e) => setManPlat(e.target.value as "meta" | "google")} className="rounded-lg border border-slate-300 bg-white px-2 py-1.5">
                  <option value="meta">Meta Ads</option>
                  <option value="google">Google Ads</option>
                </select>
                <input type="number" value={manImpr} onChange={(e) => setManImpr(Number(e.target.value))} placeholder="Impressions" className="rounded-lg border border-slate-300 bg-white px-2 py-1.5" />
                <input type="number" value={manClicks} onChange={(e) => setManClicks(Number(e.target.value))} placeholder="Clicks" className="rounded-lg border border-slate-300 bg-white px-2 py-1.5" />
                <input type="number" value={manSpend} onChange={(e) => setManSpend(Number(e.target.value))} placeholder="Spend" className="rounded-lg border border-slate-300 bg-white px-2 py-1.5" />
                <input type="number" value={manConvs} onChange={(e) => setManConvs(Number(e.target.value))} placeholder="Conversions" className="rounded-lg border border-slate-300 bg-white px-2 py-1.5" />
                <input type="number" value={manVal} onChange={(e) => setManVal(Number(e.target.value))} placeholder="Conv. Value" className="rounded-lg border border-slate-300 bg-white px-2 py-1.5" />
                <button type="submit" className="rounded-lg bg-slate-900 px-3 py-1.5 font-semibold text-white">Analyze</button>
              </form>
            )}

            {activeCampaign.results_analysis && (
              <div className="space-y-4 text-xs">
                <p className="rounded-xl bg-slate-50 p-3.5 text-sm text-slate-700">
                  {activeCampaign.results_analysis.executive_summary}
                </p>

                {/* Platform Health Scores */}
                <div className="grid gap-3 sm:grid-cols-2">
                  {activeCampaign.request.platforms !== "google" && (
                    <div className="rounded-xl border border-slate-200 p-3.5">
                      <div className="flex items-center justify-between font-bold text-slate-900">
                        <span>Meta Ads Health</span>
                        <span>
                          {activeCampaign.results_analysis.meta_health_score !== null
                            ? `${activeCampaign.results_analysis.meta_health_score}/100`
                            : "Insufficient data"}
                        </span>
                      </div>
                      <div className="mt-1 text-[11px] text-slate-500">
                        Evidence coverage: {activeCampaign.results_analysis.meta_coverage_pct}% ({activeCampaign.results_analysis.meta_coverage_status})
                      </div>
                    </div>
                  )}
                  {activeCampaign.request.platforms !== "meta" && (
                    <div className="rounded-xl border border-slate-200 p-3.5">
                      <div className="flex items-center justify-between font-bold text-slate-900">
                        <span>Google Ads Health</span>
                        <span>
                          {activeCampaign.results_analysis.google_health_score !== null
                            ? `${activeCampaign.results_analysis.google_health_score}/100`
                            : "Insufficient data"}
                        </span>
                      </div>
                      <div className="mt-1 text-[11px] text-slate-500">
                        Evidence coverage: {activeCampaign.results_analysis.google_coverage_pct}% ({activeCampaign.results_analysis.google_coverage_status})
                      </div>
                    </div>
                  )}
                </div>

                {/* Side-by-side platform snapshots */}
                {activeCampaign.results_analysis.snapshots.length > 0 && (
                  <div className="grid gap-3 md:grid-cols-2">
                    {activeCampaign.results_analysis.snapshots.map((snap) => (
                      <div key={snap.platform} className="rounded-xl border border-slate-200 p-4">
                        <div className="mb-2 flex items-center justify-between">
                          <span className="font-bold uppercase text-slate-900">{snap.platform} Performance</span>
                          <span className="rounded bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-600">
                            {snap.attribution_window}
                          </span>
                        </div>
                        <div className="grid grid-cols-3 gap-2">
                          <div>Spend: <strong>{activeCampaign.request.currency} {snap.spend}</strong></div>
                          <div>Impr: <strong>{snap.impressions.toLocaleString()}</strong></div>
                          <div>Clicks: <strong>{snap.clicks.toLocaleString()}</strong></div>
                          <div>CTR: <strong>{snap.ctr_pct}%</strong></div>
                          <div>Convs: <strong>{snap.conversions}</strong></div>
                          <div>ROAS: <strong>{snap.roas !== null ? `${snap.roas}x` : "—"}</strong></div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                {/* Reversible Optimization Recommendations */}
                <div className="space-y-2.5">
                  <h4 className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-slate-500">
                    <Activity className="h-3.5 w-3.5 text-indigo-600" />
                    Reversible Optimization Actions
                  </h4>
                  {activeCampaign.results_analysis.optimizations.map((opt, idx) => (
                    <div key={idx} className="rounded-xl border border-slate-200 p-3.5">
                      <div className="flex items-center justify-between font-bold text-slate-900">
                        <span>{opt.title}</span>
                        <span className="rounded bg-indigo-50 px-2 py-0.5 text-[10px] text-indigo-700">
                          {opt.priority} • {opt.platform}
                        </span>
                      </div>
                      <p className="mt-1 text-slate-700">{opt.action}</p>
                      <div className="mt-2 grid gap-1 text-[11px] text-slate-500 sm:grid-cols-2">
                        <div><strong>Lag Gate:</strong> {opt.conversion_lag_gate}</div>
                        <div><strong>Sample Gate:</strong> {opt.sample_size_gate}</div>
                        <div><strong>Counter-Hypothesis:</strong> {opt.counter_hypothesis}</div>
                        <div><strong>Rollback:</strong> {opt.rollback_step}</div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </section>
        </div>
      )}

      {accountsModalOpen && (
        <AdAccountsPanel
          status={accountsStatus}
          onRefresh={onRefreshAccounts}
          onClose={() => setAccountsModalOpen(false)}
        />
      )}
    </div>
  );
}
