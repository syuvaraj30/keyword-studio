import { useEffect, useMemo, useState, type FormEvent } from "react";
import {
  ArrowRight,
  BookOpen,
  Check,
  CheckCircle2,
  Compass,
  Copy,
  Download,
  ExternalLink,
  FileSpreadsheet,
  FileText,
  Globe,
  Layers,
  Loader2,
  Megaphone,
  Play,
  RefreshCw,
  Rocket,
  Search,
  Sparkles,
  Target,
  Users,
  Wand2,
} from "lucide-react";
import {
  applyInternetIntelToContext,
  createMarketingWorkspace,
  generateMarketingPlan,
  getMarketingPlaybookExportUrl,
  runMarketingCouncil,
  runMarketingInternetIntel,
  runMarketingSkill,
  updateMarketingContext,
  updateMarketingTaskStatus,
} from "../../marketingApi";
import type {
  MarketingBusinessModel,
  MarketingDeliverable,
  MarketingSkillInfo,
  MarketingWorkspace,
  ProductMarketingContext,
  TaskStatus,
} from "../../marketingTypes";
import type { AdCampaignSummary } from "../../adsTypes";
import type { RunSummaryItem } from "../../types";

interface MarketingWorkspaceViewProps {
  skills: MarketingSkillInfo[];
  activeWorkspace: MarketingWorkspace | null;
  showNewForm: boolean;
  savedRuns: RunSummaryItem[];
  adCampaigns: AdCampaignSummary[];
  onWorkspaceLoaded: (ws: MarketingWorkspace) => void;
  onWorkspaceCreated: (ws: MarketingWorkspace) => void;
  onRequestNew: () => void;
  onLaunchAds?: (ctx: ProductMarketingContext) => void;
  onJumpToKeywords?: () => void;
  onBusyChange?: (busy: boolean) => void;
  onUnauthorized: () => void;
}

const BUSINESS_MODELS: MarketingBusinessModel[] = [
  "SaaS",
  "E-commerce",
  "Local Service",
  "B2B Agency / Services",
  "Info Product / Course",
  "Mobile App",
  "Marketplace",
];

const QUICK_LAUNCH_SLUGS = [
  "copywriting",
  "cro",
  "offers",
  "emails",
  "cold-email",
  "social",
  "launch",
  "conversion-tracking",
];

type WorkspaceTab = "strategy" | "intel" | "skills" | "council" | "context" | "deliverables";

export function MarketingWorkspaceView({
  skills,
  activeWorkspace,
  showNewForm,
  savedRuns,
  adCampaigns,
  onWorkspaceLoaded,
  onWorkspaceCreated,
  onRequestNew,
  onLaunchAds,
  onJumpToKeywords,
  onBusyChange,
  onUnauthorized,
}: MarketingWorkspaceViewProps) {
  const [tab, setTab] = useState<WorkspaceTab>("strategy");
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  // Create Workspace intake state
  const [businessName, setBusinessName] = useState("");
  const [websiteUrl, setWebsiteUrl] = useState("");
  const [industry, setIndustry] = useState("SaaS");
  const [businessModel, setBusinessModel] = useState<MarketingBusinessModel>("SaaS");
  const [targetMarket, setTargetMarket] = useState("United States");
  const [productSummary, setProductSummary] = useState("");
  const [targetAudience, setTargetAudience] = useState("Founders, operators & decision makers");
  const [offerAndPricing, setOfferAndPricing] = useState("");
  const [monthlyBudget, setMonthlyBudget] = useState(2500);
  const [currency, setCurrency] = useState("USD");
  const [teamSize, setTeamSize] = useState("Founder + 1 marketer");
  const [primaryGoal, setPrimaryGoal] = useState("Build repeatable pipeline & revenue from scratch");
  const [linkedRunId, setLinkedRunId] = useState("");
  const [linkedCampaignId, setLinkedCampaignId] = useState("");
  const [competitorUrlsText, setCompetitorUrlsText] = useState("");
  const [analyzeInternetOnCreate, setAnalyzeInternetOnCreate] = useState(true);

  // Live Internet Intel tab controls
  const [intelCompUrlsText, setIntelCompUrlsText] = useState("");
  const [intelFocus, setIntelFocus] = useState(
    "Analyze competitor positioning, pricing offers, live buyer queries, and AI search (GEO) gaps"
  );

  // Strategy tab controls
  const [stageFilter, setStageFilter] = useState<string>("All");
  const [planFocusNotes, setPlanFocusNotes] = useState("");

  // 53-Skill Studio controls
  const [skillSearch, setSkillSearch] = useState("");
  const [skillStageFilter, setSkillStageFilter] = useState<string>("All");
  const [selectedSkillSlug, setSelectedSkillSlug] = useState<string>("copywriting");
  const [skillGoal, setSkillGoal] = useState("");
  const [skillExtraContext, setSkillExtraContext] = useState("");
  const [selectedDeliverableId, setSelectedDeliverableId] = useState<string>("");

  // Council state
  const [councilQuestion, setCouncilQuestion] = useState(
    "What positioning, channel sequence, and offer structure should we prioritize for our next 90 days?"
  );

  // Context editor draft state
  const [draftCtx, setDraftCtx] = useState<ProductMarketingContext | null>(
    activeWorkspace?.context ?? null
  );

  useEffect(() => {
    setDraftCtx(activeWorkspace?.context ?? null);
    setIntelCompUrlsText((activeWorkspace?.context.competitor_urls ?? []).join(", "));
    if (activeWorkspace?.deliverables[0]) {
      setSelectedDeliverableId(activeWorkspace.deliverables[0].deliverable_id);
    } else {
      setSelectedDeliverableId("");
    }
  }, [activeWorkspace?.workspace_id, activeWorkspace?.deliverables.length]);

  useEffect(() => {
    onBusyChange?.(busyAction !== null);
  }, [busyAction, onBusyChange]);

  const skillStages = useMemo(
    () => ["All", ...Array.from(new Set(skills.map((s) => s.stage)))],
    [skills]
  );

  const filteredSkills = useMemo(() => {
    const q = skillSearch.trim().toLowerCase();
    return skills.filter((s) => {
      const matchesStage = skillStageFilter === "All" || s.stage === skillStageFilter;
      const matchesSearch =
        !q ||
        s.slug.toLowerCase().includes(q) ||
        s.title.toLowerCase().includes(q) ||
        s.description.toLowerCase().includes(q);
      return matchesStage && matchesSearch;
    });
  }, [skills, skillSearch, skillStageFilter]);

  const selectedSkill = useMemo(
    () => skills.find((s) => s.slug === selectedSkillSlug) || skills[0] || null,
    [skills, selectedSkillSlug]
  );

  const latestMatchingDeliverable: MarketingDeliverable | null = useMemo(() => {
    if (!activeWorkspace) return null;
    if (selectedDeliverableId) {
      const byId = activeWorkspace.deliverables.find(
        (d) => d.deliverable_id === selectedDeliverableId
      );
      if (byId) return byId;
    }
    return (
      activeWorkspace.deliverables.find((d) => d.skill_slug === selectedSkillSlug) ||
      activeWorkspace.deliverables[0] ||
      null
    );
  }, [activeWorkspace, selectedDeliverableId, selectedSkillSlug]);

  const handleCopyText = async (id: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(id);
      window.setTimeout(() => setCopiedId((prev) => (prev === id ? null : prev)), 1800);
    } catch {
      // Ignore clipboard failures
    }
  };

  const handleFillExample = () => {
    setBusinessName("Austin Smile Studio");
    setWebsiteUrl("https://austinsmilestudio.com");
    setIndustry("Cosmetic Dentistry & Healthcare");
    setBusinessModel("Local Service");
    setTargetMarket("Austin, Texas");
    setProductSummary(
      "Same-day porcelain veneers, Invisalign clear aligners, and digital smile design with 0% transparent financing."
    );
    setTargetAudience("Adults 25–58 in Austin seeking cosmetic smile upgrades with clear upfront pricing");
    setOfferAndPricing("Complimentary 3D Smile Scan ($250 value) + 0% APR monthly plans");
    setMonthlyBudget(3500);
    setTeamSize("Clinic owner + front desk coordinator");
    setPrimaryGoal("Book 40+ qualified cosmetic consultations per month from scratch");
  };

  const handleCreateWorkspace = async (e: FormEvent) => {
    e.preventDefault();
    setBusyAction("create");
    setErrorMsg(null);
    try {
      const parsedCompetitors = competitorUrlsText
        .split(/[\n,]+/)
        .map((s) => s.trim())
        .filter(Boolean)
        .slice(0, 4);

      const ws = await createMarketingWorkspace({
        business_name: businessName.trim(),
        website_url: websiteUrl.trim(),
        industry: industry.trim(),
        business_model: businessModel,
        target_market: targetMarket.trim(),
        product_summary: productSummary.trim(),
        target_audience: targetAudience.trim(),
        offer_and_pricing: offerAndPricing.trim(),
        monthly_budget: Number(monthlyBudget) || 2000,
        currency: currency.trim().toUpperCase() || "USD",
        team_size: teamSize.trim() || "Solo / Lean team",
        primary_goal: primaryGoal.trim(),
        linked_run_id: linkedRunId || undefined,
        linked_campaign_id: linkedCampaignId || undefined,
        competitor_urls: parsedCompetitors,
        analyze_internet: analyzeInternetOnCreate,
        auto_generate_plan: true,
      });
      onWorkspaceCreated(ws);
      setTab("strategy");
    } catch (err) {
      if (err instanceof Error && err.name === "UnauthorizedError") {
        onUnauthorized();
      } else {
        setErrorMsg(err instanceof Error ? err.message : "Could not create marketing workspace");
      }
    } finally {
      setBusyAction(null);
    }
  };

  const handleRegeneratePlan = async () => {
    if (!activeWorkspace) return;
    setBusyAction("plan");
    setErrorMsg(null);
    try {
      const updated = await generateMarketingPlan(activeWorkspace.workspace_id, planFocusNotes);
      onWorkspaceLoaded(updated);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed generating AARRR plan");
    } finally {
      setBusyAction(null);
    }
  };

  const handleRunCouncil = async (e?: FormEvent) => {
    if (e) e.preventDefault();
    if (!activeWorkspace || !councilQuestion.trim()) return;
    setBusyAction("council");
    setErrorMsg(null);
    try {
      const updated = await runMarketingCouncil(activeWorkspace.workspace_id, councilQuestion.trim());
      onWorkspaceLoaded(updated);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed convening AI Marketing Council");
    } finally {
      setBusyAction(null);
    }
  };

  const handleExecuteSkill = async (slugToRun?: string, customGoal?: string) => {
    if (!activeWorkspace) return;
    const targetSlug = slugToRun || selectedSkillSlug;
    setBusyAction("run-skill");
    setErrorMsg(null);
    try {
      const updated = await runMarketingSkill(activeWorkspace.workspace_id, {
        skill_slug: targetSlug,
        user_goal: (customGoal ?? skillGoal).trim(),
        extra_context: skillExtraContext.trim(),
      });
      onWorkspaceLoaded(updated);
      if (updated.deliverables[0]) {
        setSelectedDeliverableId(updated.deliverables[0].deliverable_id);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed running marketing skill");
    } finally {
      setBusyAction(null);
    }
  };

  const handleToggleTaskStatus = async (taskId: string, nextStatus: TaskStatus) => {
    if (!activeWorkspace) return;
    try {
      const updated = await updateMarketingTaskStatus(
        activeWorkspace.workspace_id,
        taskId,
        nextStatus
      );
      onWorkspaceLoaded(updated);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed updating task status");
    }
  };

  const handleSaveContext = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeWorkspace || !draftCtx) return;
    setBusyAction("save-context");
    setErrorMsg(null);
    try {
      const updated = await updateMarketingContext(activeWorkspace.workspace_id, draftCtx);
      onWorkspaceLoaded(updated);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed updating brand context");
    } finally {
      setBusyAction(null);
    }
  };

  const handleRunLiveInternetIntel = async (e?: FormEvent) => {
    if (e) e.preventDefault();
    if (!activeWorkspace) return;
    setBusyAction("intel");
    setErrorMsg(null);
    try {
      const urls = intelCompUrlsText
        .split(/[\n,]+/)
        .map((s) => s.trim())
        .filter(Boolean)
        .slice(0, 4);
      const updated = await runMarketingInternetIntel(activeWorkspace.workspace_id, {
        competitor_urls: urls,
        research_focus: intelFocus.trim(),
      });
      onWorkspaceLoaded(updated);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed analyzing live internet market data");
    } finally {
      setBusyAction(null);
    }
  };

  const handleApplyIntel = async () => {
    if (!activeWorkspace) return;
    setBusyAction("apply-intel");
    setErrorMsg(null);
    try {
      const updated = await applyInternetIntelToContext(activeWorkspace.workspace_id);
      onWorkspaceLoaded(updated);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed applying internet insights to brand context");
    } finally {
      setBusyAction(null);
    }
  };

  // Render Creation Intake View
  if (showNewForm || !activeWorkspace) {
    return (
      <div className="mx-auto max-w-4xl space-y-6">
        <div className="rounded-2xl border border-slate-200 bg-gradient-to-r from-slate-900 via-indigo-950 to-slate-900 p-6 text-white shadow-sm">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <div className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-2.5 py-0.5 text-[11px] font-semibold text-indigo-200">
                <Sparkles className="h-3 w-3" />
                Powered by {skills.length || 53} Marketing Frameworks
              </div>
              <h1 className="mt-2 text-2xl font-bold tracking-tight">
                Scratch-to-End AI Digital Marketing OS
              </h1>
              <p className="mt-1 max-w-2xl text-xs text-slate-300">
                Start from scratch or import your existing Keyword Research &amp; Ads campaigns to build positioning, an AARRR 90-day &amp; 12-month growth roadmap, AI Marketing Council debates, and execution playbooks across every marketing channel.
              </p>
            </div>
            <button
              type="button"
              onClick={handleFillExample}
              className="rounded-xl bg-white/10 px-3.5 py-2 text-xs font-semibold text-white ring-1 ring-white/20 hover:bg-white/20"
            >
              Fill Example Business
            </button>
          </div>
        </div>

        {errorMsg && (
          <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
            {errorMsg}
          </div>
        )}

        <form
          onSubmit={handleCreateWorkspace}
          className="space-y-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-xs"
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Business / Product Name *</label>
              <input
                type="text"
                required
                value={businessName}
                onChange={(e) => setBusinessName(e.target.value)}
                placeholder="e.g., Austin Smile Studio"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Website URL (Optional)</label>
              <input
                type="text"
                value={websiteUrl}
                onChange={(e) => setWebsiteUrl(e.target.value)}
                placeholder="https://example.com"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Business Model</label>
              <select
                value={businessModel}
                onChange={(e) => setBusinessModel(e.target.value as MarketingBusinessModel)}
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs font-medium"
              >
                {BUSINESS_MODELS.map((m) => (
                  <option key={m} value={m}>{m}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Industry</label>
              <input
                type="text"
                value={industry}
                onChange={(e) => setIndustry(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Target Market / Region</label>
              <input
                type="text"
                value={targetMarket}
                onChange={(e) => setTargetMarket(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">What You Sell &amp; Core Value *</label>
            <textarea
              required
              rows={3}
              value={productSummary}
              onChange={(e) => setProductSummary(e.target.value)}
              placeholder="Describe the product/service, key outcomes, and who gets the most value..."
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Ideal Customer Profile (ICP)</label>
              <input
                type="text"
                value={targetAudience}
                onChange={(e) => setTargetAudience(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Current Offer &amp; Pricing</label>
              <input
                type="text"
                value={offerAndPricing}
                onChange={(e) => setOfferAndPricing(e.target.value)}
                placeholder="e.g., $49/mo Pro plan with 14-day free trial"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-4">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Monthly Budget</label>
              <input
                type="number"
                min={0}
                value={monthlyBudget}
                onChange={(e) => setMonthlyBudget(Number(e.target.value))}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Currency</label>
              <input
                type="text"
                maxLength={4}
                value={currency}
                onChange={(e) => setCurrency(e.target.value.toUpperCase())}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs uppercase"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Team Size</label>
              <input
                type="text"
                value={teamSize}
                onChange={(e) => setTeamSize(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">90-Day Goal</label>
              <input
                type="text"
                value={primaryGoal}
                onChange={(e) => setPrimaryGoal(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Competitor URLs to Analyze Live (Optional, comma-separated)
              </label>
              <input
                type="text"
                value={competitorUrlsText}
                onChange={(e) => setCompetitorUrlsText(e.target.value)}
                placeholder="https://competitor1.com, https://competitor2.com"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
            </div>
            <div className="flex items-end pb-1">
              <label className="inline-flex cursor-pointer items-center gap-2 rounded-xl border border-indigo-200 bg-indigo-50/70 px-3.5 py-2 text-xs font-semibold text-indigo-950">
                <input
                  type="checkbox"
                  checked={analyzeInternetOnCreate}
                  onChange={(e) => setAnalyzeInternetOnCreate(e.target.checked)}
                  className="rounded border-slate-300 text-indigo-600"
                />
                <Globe className="h-3.5 w-3.5 text-indigo-600" />
                Analyze Live Internet, Competitors &amp; Search Demand
              </label>
            </div>
          </div>

          {/* Optional Cross-Module Grounding */}
          {(savedRuns.length > 0 || adCampaigns.length > 0) && (
            <div className="grid gap-4 rounded-xl border border-indigo-100 bg-indigo-50/50 p-4 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-[11px] font-semibold text-indigo-950">
                  Import Context from Keyword Research Run (Optional)
                </label>
                <select
                  value={linkedRunId}
                  onChange={(e) => setLinkedRunId(e.target.value)}
                  className="w-full rounded-lg border border-indigo-200 bg-white px-2.5 py-1.5 text-xs"
                >
                  <option value="">None (Start fresh)</option>
                  {savedRuns.map((r) => (
                    <option key={r.run_id} value={r.run_id}>
                      {r.business_name} ({r.keyword_count} keywords)
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-[11px] font-semibold text-indigo-950">
                  Import Context from Ad Campaign (Optional)
                </label>
                <select
                  value={linkedCampaignId}
                  onChange={(e) => setLinkedCampaignId(e.target.value)}
                  className="w-full rounded-lg border border-indigo-200 bg-white px-2.5 py-1.5 text-xs"
                >
                  <option value="">None (Start fresh)</option>
                  {adCampaigns.map((c) => (
                    <option key={c.campaign_id} value={c.campaign_id}>
                      {c.business_name} ({c.platforms.toUpperCase()} • {c.objective})
                    </option>
                  ))}
                </select>
              </div>
            </div>
          )}

          <div className="flex justify-end pt-2">
            <button
              type="submit"
              disabled={busyAction === "create"}
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-xs font-semibold text-white shadow-xs hover:bg-indigo-700 disabled:opacity-60"
            >
              {busyAction === "create" ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Sparkles className="h-4 w-4" />
              )}
              {busyAction === "create"
                ? "Building Positioning & AARRR Roadmap..."
                : "Build End-to-End Marketing OS"}
            </button>
          </div>
        </form>
      </div>
    );
  }

  const tasksDone = activeWorkspace.funnel_tasks.filter((t) => t.status === "done").length;
  const tasksTotal = activeWorkspace.funnel_tasks.length;
  const pctDone = tasksTotal > 0 ? Math.round((tasksDone / tasksTotal) * 100) : 0;

  const visibleTasks =
    stageFilter === "All"
      ? activeWorkspace.funnel_tasks
      : activeWorkspace.funnel_tasks.filter((t) => t.funnel_stage === stageFilter);

  return (
    <div className="space-y-6">
      {/* Top Executive Readiness Bar */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-xl font-bold text-slate-900">
                {activeWorkspace.context.business_name}
              </h1>
              <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-semibold text-indigo-700">
                {activeWorkspace.context.business_model}
              </span>
              <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">
                {activeWorkspace.context.currency} {activeWorkspace.context.monthly_budget.toLocaleString()}/mo
              </span>
              <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-700">
                {skills.length || 53} Skills Ready
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-600">
              {activeWorkspace.context.positioning_statement}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {onLaunchAds && (
              <button
                type="button"
                onClick={() => onLaunchAds(activeWorkspace.context)}
                className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
              >
                <Rocket className="h-3.5 w-3.5" />
                Launch Paid Ads
              </button>
            )}
            <button
              type="button"
              onClick={onRequestNew}
              className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              + New Plan
            </button>
            <a
              href={getMarketingPlaybookExportUrl(activeWorkspace.workspace_id, "pdf")}
              className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white shadow-xs hover:bg-indigo-700"
            >
              <FileText className="h-3.5 w-3.5" />
              PDF Report
            </a>
            <a
              href={getMarketingPlaybookExportUrl(activeWorkspace.workspace_id, "xlsx")}
              className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white shadow-xs hover:bg-emerald-700"
            >
              <FileSpreadsheet className="h-3.5 w-3.5" />
              Excel (.xlsx)
            </a>
            <a
              href={getMarketingPlaybookExportUrl(activeWorkspace.workspace_id, "md")}
              className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-slate-800"
            >
              <Download className="h-3.5 w-3.5" />
              Playbook (.md)
            </a>
          </div>
        </div>

        {/* Sub-navigation Tabs */}
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
          <div className="flex flex-wrap gap-1.5">
            {(
              [
                { id: "strategy", label: "Strategy & Overview", icon: Compass },
                { id: "intel", label: `Live Internet Intel (${activeWorkspace.internet_intel?.competitors.length ?? 0})`, icon: Globe },
                { id: "skills", label: `All ${skills.length || 53} Skills Studio`, icon: Wand2 },
                { id: "council", label: `AI Council (${activeWorkspace.council_sessions.length})`, icon: Users },
                { id: "context", label: "Brand Positioning", icon: Target },
                { id: "deliverables", label: `Playbooks (${activeWorkspace.deliverables.length})`, icon: BookOpen },
              ] as const
            ).map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setTab(item.id)}
                  className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold transition ${
                    tab === item.id
                      ? "bg-indigo-600 text-white shadow-xs"
                      : "border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {item.label}
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-2 text-xs">
            <span className="font-semibold text-slate-600">
              Execution: {tasksDone}/{tasksTotal} ({pctDone}%)
            </span>
            <div className="h-2 w-28 overflow-hidden rounded-full bg-slate-100">
              <div className="h-full rounded-full bg-emerald-600 transition-all" style={{ width: `${pctDone}%` }} />
            </div>
          </div>
        </div>
      </div>

      {errorMsg && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
          {errorMsg}
        </div>
      )}

      {/* TAB 1: STRATEGY & BUSINESS OVERVIEW */}
      {tab === "strategy" && (
        <div className="space-y-6">
          {/* Unified Cross-Module Business Suite Pulse */}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <button
              type="button"
              onClick={() => setTab("intel")}
              className="rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-xs transition hover:border-indigo-300"
            >
              <div className="flex items-center justify-between text-[11px] font-bold uppercase tracking-wider text-indigo-700">
                <span>Live Internet Intel</span>
                <Globe className="h-3.5 w-3.5" />
              </div>
              <div className="mt-1 text-lg font-bold text-slate-900">
                {activeWorkspace.internet_intel
                  ? `${activeWorkspace.internet_intel.competitors.length} Competitors • ${activeWorkspace.internet_intel.live_demand_signals.length} Signals`
                  : "Not Scanned Yet"}
              </div>
              <div className="mt-0.5 text-[11px] text-slate-500">Click to scan live competitors &amp; market</div>
            </button>

            <button
              type="button"
              onClick={() => onJumpToKeywords?.()}
              className="rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-xs transition hover:border-indigo-300"
            >
              <div className="flex items-center justify-between text-[11px] font-bold uppercase tracking-wider text-emerald-700">
                <span>SEO &amp; Web Research</span>
                <Search className="h-3.5 w-3.5" />
              </div>
              <div className="mt-1 text-lg font-bold text-slate-900">
                {savedRuns.length} Saved Run(s)
              </div>
              <div className="mt-0.5 text-[11px] text-slate-500">Keywords, SEO Audit, Website Builder &amp; Backlinks</div>
            </button>

            <button
              type="button"
              onClick={() => onLaunchAds?.(activeWorkspace.context)}
              className="rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-xs transition hover:border-indigo-300"
            >
              <div className="flex items-center justify-between text-[11px] font-bold uppercase tracking-wider text-blue-700">
                <span>Paid Ads Engine</span>
                <Megaphone className="h-3.5 w-3.5" />
              </div>
              <div className="mt-1 text-lg font-bold text-slate-900">
                {adCampaigns.length} Campaign(s)
              </div>
              <div className="mt-0.5 text-[11px] text-slate-500">Click to launch Meta &amp; Google Ads from Brand</div>
            </button>

            <button
              type="button"
              onClick={() => setTab("skills")}
              className="rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-xs transition hover:border-indigo-300"
            >
              <div className="flex items-center justify-between text-[11px] font-bold uppercase tracking-wider text-slate-600">
                <span>Marketing Playbooks</span>
                <Wand2 className="h-3.5 w-3.5" />
              </div>
              <div className="mt-1 text-lg font-bold text-slate-900">
                {activeWorkspace.deliverables.length} Generated
              </div>
              <div className="mt-0.5 text-[11px] text-slate-500">{skills.length || 53} specialist skills available</div>
            </button>
          </div>

          {activeWorkspace.plan && (
            <>
              <div className="grid gap-4 lg:grid-cols-12">
                <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs lg:col-span-7">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h2 className="text-sm font-bold text-slate-900">12-Month &amp; 90-Day Growth Strategy</h2>
                    <button
                      type="button"
                      disabled={busyAction === "plan"}
                      onClick={() => void handleRegeneratePlan()}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50"
                    >
                      {busyAction === "plan" ? <Loader2 className="h-3 w-3 animate-spin" /> : <RefreshCw className="h-3 w-3" />}
                      Refresh Plan
                    </button>
                  </div>
                  <p className="mt-2 text-xs text-slate-700">{activeWorkspace.plan.executive_summary}</p>
                  <div className="mt-3 rounded-xl bg-slate-50 p-3 text-xs text-slate-700">
                    <strong>Market Quality Gate:</strong> {activeWorkspace.plan.market_quality_gate}
                  </div>
                  <div className="mt-3 flex gap-2">
                    <input
                      type="text"
                      value={planFocusNotes}
                      onChange={(e) => setPlanFocusNotes(e.target.value)}
                      placeholder="Optional pivot / focus note before refreshing plan..."
                      className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                    />
                  </div>
                </div>

                <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs lg:col-span-5">
                  <h2 className="mb-3 text-sm font-bold text-slate-900">Monthly Budget Allocation</h2>
                  <ul className="space-y-2 text-xs text-slate-700">
                    {activeWorkspace.plan.budget_allocation.map((item, idx) => (
                      <li key={idx} className="rounded-lg bg-indigo-50/60 px-3 py-2 font-medium text-indigo-950">
                        {item}
                      </li>
                    ))}
                  </ul>
                </div>
              </div>

              {/* AARRR Funnel Cards */}
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
                {(["Acquisition", "Activation", "Retention", "Referral", "Revenue"] as const).map(
                  (stage) => (
                    <div key={stage} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs text-xs">
                      <div className="text-[11px] font-bold uppercase tracking-wider text-indigo-700">
                        {stage}
                      </div>
                      <p className="mt-1.5 text-slate-700">
                        {activeWorkspace.plan?.aarrr_focus[stage] || "Prioritized channel focus."}
                      </p>
                    </div>
                  )
                )}
              </div>

              {/* 90-Day Sprints + High Leverage Ideas */}
              <div className="grid gap-4 lg:grid-cols-2">
                <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs text-xs">
                  <h3 className="mb-3 text-sm font-bold text-slate-900">90-Day Execution Sprints</h3>
                  <ul className="space-y-2 text-slate-700">
                    {activeWorkspace.plan.ninety_day_sprints.map((s, idx) => (
                      <li key={idx} className="rounded-xl border border-slate-100 bg-slate-50 p-3">
                        {s}
                      </li>
                    ))}
                  </ul>
                </div>
                <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs text-xs">
                  <h3 className="mb-3 text-sm font-bold text-slate-900">High-Leverage Growth Ideas &amp; Loops</h3>
                  <ul className="space-y-2 text-slate-700">
                    {[...activeWorkspace.plan.growth_ideas, ...activeWorkspace.plan.measurement_and_loops].map(
                      (idea, idx) => (
                        <li key={idx} className="flex items-start gap-2 rounded-xl border border-slate-100 bg-slate-50 p-3">
                          <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600" />
                          <span>{idea}</span>
                        </li>
                      )
                    )}
                  </ul>
                </div>
              </div>
            </>
          )}

          {/* Interactive AARRR Action Backlog */}
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
                  <Layers className="h-4 w-4 text-indigo-600" />
                  Interactive AARRR Growth Backlog ({visibleTasks.length})
                </h3>
                <p className="text-xs text-slate-500">
                  Track status or click &quot;Run Skill&quot; on any task to generate its copy, sequences, or audit directly.
                </p>
              </div>
              <div className="flex flex-wrap gap-1 text-[11px] font-semibold">
                {["All", "Acquisition", "Activation", "Retention", "Referral", "Revenue"].map((st) => (
                  <button
                    key={st}
                    type="button"
                    onClick={() => setStageFilter(st)}
                    className={`rounded-lg px-2.5 py-1 ${
                      stageFilter === st
                        ? "bg-slate-900 text-white"
                        : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                    }`}
                  >
                    {st}
                  </button>
                ))}
              </div>
            </div>

            <div className="space-y-2.5">
              {visibleTasks.map((t) => (
                <div
                  key={t.task_id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50/60 p-3.5 text-xs"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="rounded bg-indigo-100 px-2 py-0.5 text-[10px] font-bold uppercase text-indigo-800">
                        {t.funnel_stage}
                      </span>
                      <span className="rounded bg-slate-200/80 px-2 py-0.5 text-[10px] font-semibold text-slate-700">
                        {t.channel} • {t.impact} Impact
                      </span>
                      <span className="font-mono text-[10px] text-slate-500">{t.skill_slug}</span>
                    </div>
                    <div className={`mt-1 font-bold ${t.status === "done" ? "line-through text-slate-400" : "text-slate-900"}`}>
                      {t.title}
                    </div>
                    {t.detail && <div className="mt-0.5 text-[11px] text-slate-600">{t.detail}</div>}
                  </div>

                  <div className="flex items-center gap-2">
                    <select
                      value={t.status}
                      onChange={(e) => void handleToggleTaskStatus(t.task_id, e.target.value as TaskStatus)}
                      className={`rounded-lg border px-2 py-1 text-[11px] font-semibold ${
                        t.status === "done"
                          ? "border-emerald-300 bg-emerald-50 text-emerald-800"
                          : t.status === "in_progress"
                          ? "border-amber-300 bg-amber-50 text-amber-800"
                          : "border-slate-300 bg-white text-slate-700"
                      }`}
                    >
                      <option value="todo">To Do</option>
                      <option value="in_progress">In Progress</option>
                      <option value="done">Done</option>
                    </select>

                    <button
                      type="button"
                      onClick={() => {
                        setSelectedSkillSlug(t.skill_slug);
                        setSkillGoal(`${t.title} — ${t.detail}`);
                        setTab("skills");
                      }}
                      className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-indigo-700"
                    >
                      Run Skill <ArrowRight className="h-3 w-3" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* TAB 1B: LIVE INTERNET & COMPETITOR INTELLIGENCE */}
      {tab === "intel" && (
        <div className="space-y-5">
          <form onSubmit={handleRunLiveInternetIntel} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="flex items-center gap-2 text-sm font-bold text-slate-900">
                  <Globe className="h-4 w-4 text-indigo-600" />
                  Live Internet, Competitor &amp; AI Visibility Analyzer
                </h2>
                <p className="text-xs text-slate-500">
                  Crawls your site &amp; competitor landing pages live, pulls real-time Google Autocomplete buyer demand, and runs live Google Search grounding.
                </p>
              </div>
              {activeWorkspace.internet_intel && (
                <button
                  type="button"
                  disabled={busyAction === "apply-intel"}
                  onClick={() => void handleApplyIntel()}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-300 bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-800 hover:bg-emerald-100"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  {busyAction === "apply-intel" ? "Applying..." : "Apply Insights to Brand Context"}
                </button>
              )}
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Competitor URLs (up to 4, comma-separated)
                </label>
                <input
                  type="text"
                  value={intelCompUrlsText}
                  onChange={(e) => setIntelCompUrlsText(e.target.value)}
                  placeholder="https://competitor1.com, https://competitor2.com"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Market Research Focus
                </label>
                <input
                  type="text"
                  value={intelFocus}
                  onChange={(e) => setIntelFocus(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                />
              </div>
            </div>

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={busyAction === "intel"}
                className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
              >
                {busyAction === "intel" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
                {busyAction === "intel" ? "Scanning Live Web..." : "Analyze Live Internet Now"}
              </button>
            </div>
          </form>

          {activeWorkspace.internet_intel && (
            <div className="space-y-5">
              <div className="rounded-2xl border border-indigo-200 bg-indigo-50/50 p-4 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-bold text-indigo-950">Live Web Synthesis</span>
                  <span className="rounded-full bg-white px-2.5 py-0.5 text-[10px] font-semibold text-indigo-700 ring-1 ring-indigo-200">
                    Mode: {activeWorkspace.internet_intel.data_mode}
                  </span>
                </div>
                <p className="mt-1.5 text-slate-800">{activeWorkspace.internet_intel.summary}</p>
              </div>

              {/* Competitors Matrix */}
              <div className="grid gap-4 md:grid-cols-2">
                {activeWorkspace.internet_intel.competitors.map((comp, idx) => (
                  <div key={idx} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs text-xs space-y-2">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="font-bold text-slate-900">{comp.name}</div>
                        {comp.url && (
                          <a
                            href={comp.url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 text-[11px] text-indigo-600 hover:underline"
                          >
                            {comp.url} <ExternalLink className="h-3 w-3" />
                          </a>
                        )}
                      </div>
                      <span
                        className={`rounded px-2 py-0.5 text-[10px] font-semibold ${
                          comp.verified_from_crawl
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-slate-100 text-slate-600"
                        }`}
                      >
                        {comp.verified_from_crawl ? "Live Crawled" : "Web Grounded"}
                      </span>
                    </div>
                    <p className="text-slate-700">
                      <strong>Positioning:</strong> {comp.observed_positioning}
                    </p>
                    <p className="text-slate-700">
                      <strong>Pricing / Offer Cues:</strong> {comp.pricing_or_offer_cues}
                    </p>
                    {comp.key_gaps_we_can_win.length > 0 && (
                      <div className="rounded-lg bg-slate-50 p-2.5">
                        <div className="font-semibold text-slate-800">How You Win:</div>
                        <ul className="mt-1 space-y-0.5 text-[11px] text-slate-700">
                          {comp.key_gaps_we_can_win.map((g, gi) => (
                            <li key={gi}>• {g}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                    <div className="flex gap-2 pt-1">
                      <button
                        type="button"
                        onClick={() => {
                          setSelectedSkillSlug("competitors");
                          setSkillGoal(`Write a fair comparison page: ${activeWorkspace.context.business_name} vs ${comp.name}`);
                          setTab("skills");
                        }}
                        className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50"
                      >
                        Write Comparison Page
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setSelectedSkillSlug("sales-enablement");
                          setSkillGoal(`Create sales battle card to beat ${comp.name}`);
                          setTab("skills");
                        }}
                        className="rounded-lg bg-slate-900 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-slate-800"
                      >
                        Build Battle Card
                      </button>
                    </div>
                  </div>
                ))}
              </div>

              {/* Demand Signals + GEO + Opportunities */}
              <div className="grid gap-4 lg:grid-cols-3 text-xs">
                <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
                  <h3 className="font-bold text-slate-900">Live Buyer Search Signals</h3>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {activeWorkspace.internet_intel.live_demand_signals.map((sig, i) => (
                      <span key={i} className="rounded-lg bg-slate-100 px-2 py-1 text-[11px] text-slate-800">
                        {sig}
                      </span>
                    ))}
                  </div>
                </div>

                <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
                  <h3 className="font-bold text-slate-900">AI Search (GEO) Visibility</h3>
                  <p className="mt-2 text-slate-700">{activeWorkspace.internet_intel.ai_search_geo_snapshot}</p>
                </div>

                <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
                  <h3 className="font-bold text-slate-900">Winning Market Opportunities</h3>
                  <ul className="mt-2 space-y-1 text-slate-700">
                    {activeWorkspace.internet_intel.winning_opportunities.map((op, i) => (
                      <li key={i}>• {op}</li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 2: ALL 53 SKILLS STUDIO */}
      {tab === "skills" && (
        <div className="space-y-4">
          {/* Quick Launchpacks */}
          <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
            <div className="mb-2 text-[11px] font-bold uppercase tracking-wider text-slate-500">
              High-Impact Playbook Shortcuts
            </div>
            <div className="flex flex-wrap gap-2">
              {QUICK_LAUNCH_SLUGS.map((slug) => {
                const info = skills.find((s) => s.slug === slug);
                if (!info) return null;
                return (
                  <button
                    key={slug}
                    type="button"
                    onClick={() => {
                      setSelectedSkillSlug(slug);
                      setSkillGoal("");
                    }}
                    className={`rounded-xl px-3 py-1.5 text-xs font-semibold transition ${
                      selectedSkillSlug === slug
                        ? "bg-indigo-600 text-white"
                        : "border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
                    }`}
                  >
                    {info.title}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="grid gap-5 lg:grid-cols-12">
            {/* Left Skill Catalog Explorer */}
            <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs lg:col-span-5">
              <div className="space-y-3">
                <div className="relative">
                  <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-400" />
                  <input
                    type="text"
                    value={skillSearch}
                    onChange={(e) => setSkillSearch(e.target.value)}
                    placeholder={`Search all ${skills.length} marketing skills...`}
                    className="w-full rounded-lg border border-slate-300 py-2 pl-8 pr-3 text-xs"
                  />
                </div>
                <select
                  value={skillStageFilter}
                  onChange={(e) => setSkillStageFilter(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs font-semibold"
                >
                  {skillStages.map((st) => (
                    <option key={st} value={st}>{st}</option>
                  ))}
                </select>
              </div>

              <div className="mt-3 max-h-[540px] space-y-1.5 overflow-y-auto pr-1">
                {filteredSkills.map((sk) => {
                  const active = selectedSkillSlug === sk.slug;
                  return (
                    <button
                      key={sk.slug}
                      type="button"
                      onClick={() => {
                        setSelectedSkillSlug(sk.slug);
                        setSelectedDeliverableId("");
                      }}
                      className={`w-full rounded-xl border p-3 text-left text-xs transition ${
                        active
                          ? "border-indigo-600 bg-indigo-50/70 ring-1 ring-indigo-600"
                          : "border-slate-200 bg-white hover:bg-slate-50"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-bold text-slate-900">{sk.title}</span>
                        <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-600">
                          {sk.stage.split(",")[0]}
                        </span>
                      </div>
                      <p className="mt-1 line-clamp-2 text-[11px] text-slate-600">{sk.description}</p>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Right Selected Skill Execution + Output */}
            <div className="space-y-4 lg:col-span-7">
              {selectedSkill && (
                <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-[10px] font-bold uppercase text-indigo-700">
                        {selectedSkill.stage}
                      </span>
                      <h2 className="mt-1.5 text-lg font-bold text-slate-900">{selectedSkill.title}</h2>
                      <p className="mt-1 text-xs text-slate-600">{selectedSkill.description}</p>
                    </div>
                  </div>

                  {selectedSkill.sections.length > 0 && (
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {selectedSkill.sections.slice(0, 6).map((sec) => (
                        <span
                          key={sec}
                          className="rounded-md bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-700"
                        >
                          {sec}
                        </span>
                      ))}
                    </div>
                  )}

                  <div className="mt-4 space-y-3">
                    <div>
                      <label className="mb-1 block text-xs font-semibold text-slate-700">
                        Your Goal for {selectedSkill.title}
                      </label>
                      <input
                        type="text"
                        value={skillGoal}
                        onChange={(e) => setSkillGoal(e.target.value)}
                        placeholder={`e.g., Write complete ${selectedSkill.title.toLowerCase()} assets tailored to ${activeWorkspace.context.business_name}`}
                        className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-semibold text-slate-700">
                        Extra Context / URL / Constraints (Optional)
                      </label>
                      <textarea
                        rows={2}
                        value={skillExtraContext}
                        onChange={(e) => setSkillExtraContext(e.target.value)}
                        placeholder="Paste current page copy, pricing notes, objections, or specific requirements..."
                        className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                      />
                    </div>
                    <div className="flex justify-end">
                      <button
                        type="button"
                        disabled={busyAction === "run-skill"}
                        onClick={() => void handleExecuteSkill()}
                        className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
                      >
                        {busyAction === "run-skill" ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <Play className="h-3.5 w-3.5" />
                        )}
                        {busyAction === "run-skill"
                          ? `Running ${selectedSkill.title}...`
                          : `Run ${selectedSkill.title} with AI`}
                      </button>
                    </div>
                  </div>
                </div>
              )}

              {latestMatchingDeliverable && (
                <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                    <div>
                      <div className="text-xs font-bold text-slate-900">
                        {latestMatchingDeliverable.skill_title} Output
                      </div>
                      <div className="text-[11px] text-slate-500">
                        {latestMatchingDeliverable.prompt_input}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() =>
                        void handleCopyText(
                          latestMatchingDeliverable.deliverable_id,
                          latestMatchingDeliverable.content_markdown
                        )
                      }
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                    >
                      {copiedId === latestMatchingDeliverable.deliverable_id ? (
                        <Check className="h-3.5 w-3.5 text-emerald-600" />
                      ) : (
                        <Copy className="h-3.5 w-3.5" />
                      )}
                      {copiedId === latestMatchingDeliverable.deliverable_id ? "Copied" : "Copy Markdown"}
                    </button>
                  </div>

                  {latestMatchingDeliverable.key_actions.length > 0 && (
                    <div className="mb-3 rounded-xl bg-emerald-50/70 p-3 text-xs text-emerald-950">
                      <div className="font-bold">Next Actions:</div>
                      <ul className="mt-1 space-y-0.5 text-[11px]">
                        {latestMatchingDeliverable.key_actions.map((act, i) => (
                          <li key={i}>• {act}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  <pre className="max-h-[420px] overflow-auto whitespace-pre-wrap rounded-xl bg-slate-950 p-4 text-xs leading-relaxed text-slate-100">
                    {latestMatchingDeliverable.content_markdown}
                  </pre>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* TAB 3: AI MARKETING COUNCIL */}
      {tab === "council" && (
        <div className="space-y-5">
          <form onSubmit={handleRunCouncil} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Convene Simulated AI Marketing Council</h2>
              <p className="text-xs text-slate-500">
                Get multi-perspective strategic critiques from April Dunford, David Ogilvy, Seth Godin, Byron Sharp, and Sean Ellis grounded in your business context.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <input
                type="text"
                required
                value={councilQuestion}
                onChange={(e) => setCouncilQuestion(e.target.value)}
                className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
              <button
                type="submit"
                disabled={busyAction === "council"}
                className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
              >
                {busyAction === "council" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Users className="h-3.5 w-3.5" />}
                Ask Council
              </button>
            </div>
          </form>

          {activeWorkspace.council_sessions.map((sess) => (
            <div key={sess.session_id} className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <div className="border-b border-slate-100 pb-3">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-indigo-700">
                  Simulated Council Session
                </div>
                <h3 className="mt-0.5 text-sm font-bold text-slate-900">{sess.question}</h3>
              </div>

              <div className="grid gap-3 md:grid-cols-2">
                {sess.takes.map((tk, i) => (
                  <div key={i} className="rounded-xl border border-slate-200 bg-slate-50/60 p-3.5 text-xs">
                    <div className="flex items-center justify-between font-bold text-slate-900">
                      <span>{tk.advisor_name}</span>
                      <span className="rounded bg-white px-2 py-0.5 text-[10px] font-semibold text-indigo-700 ring-1 ring-slate-200">
                        {tk.lens}
                      </span>
                    </div>
                    <p className="mt-1.5 text-slate-700">{tk.recommendation}</p>
                    <p className="mt-1.5 text-[11px] text-amber-800">
                      <strong>Watch-out:</strong> {tk.key_risk}
                    </p>
                  </div>
                ))}
              </div>

              {sess.disagreements.length > 0 && (
                <div className="rounded-xl border border-amber-200 bg-amber-50/60 p-3.5 text-xs text-amber-950">
                  <div className="font-bold">Where the Council Disagrees</div>
                  <ul className="mt-1 space-y-1 text-[11px]">
                    {sess.disagreements.map((d, i) => <li key={i}>• {d}</li>)}
                  </ul>
                </div>
              )}

              <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-3.5 text-xs text-emerald-950">
                <div className="font-bold">Chair&apos;s Synthesis</div>
                <p className="mt-1">{sess.chair_synthesis}</p>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* TAB 4: BRAND POSITIONING & CONTEXT EDITOR */}
      {tab === "context" && draftCtx && (
        <form onSubmit={handleSaveContext} className="space-y-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-xs text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Product Marketing &amp; Positioning Context</h2>
              <p className="text-[11px] text-slate-500">
                Shared context passed automatically into all 53 skills, AARRR plans, and Council sessions.
              </p>
            </div>
            <button
              type="submit"
              disabled={busyAction === "save-context"}
              className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
            >
              {busyAction === "save-context" ? "Saving..." : "Save Context"}
            </button>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block font-semibold text-slate-700">Positioning Statement</label>
              <textarea
                rows={3}
                value={draftCtx.positioning_statement}
                onChange={(e) => setDraftCtx({ ...draftCtx, positioning_statement: e.target.value })}
                className="w-full rounded-lg border border-slate-300 p-2.5"
              />
            </div>
            <div>
              <label className="mb-1 block font-semibold text-slate-700">Ideal Customer Profile (ICP)</label>
              <textarea
                rows={3}
                value={draftCtx.ideal_customer_profile}
                onChange={(e) => setDraftCtx({ ...draftCtx, ideal_customer_profile: e.target.value })}
                className="w-full rounded-lg border border-slate-300 p-2.5"
              />
            </div>
            <div>
              <label className="mb-1 block font-semibold text-slate-700">Offer &amp; Pricing</label>
              <input
                type="text"
                value={draftCtx.offer_and_pricing}
                onChange={(e) => setDraftCtx({ ...draftCtx, offer_and_pricing: e.target.value })}
                className="w-full rounded-lg border border-slate-300 px-3 py-2"
              />
            </div>
            <div>
              <label className="mb-1 block font-semibold text-slate-700">Brand Voice</label>
              <input
                type="text"
                value={draftCtx.brand_voice}
                onChange={(e) => setDraftCtx({ ...draftCtx, brand_voice: e.target.value })}
                className="w-full rounded-lg border border-slate-300 px-3 py-2"
              />
            </div>
            <div className="sm:col-span-2">
              <label className="mb-1 block font-semibold text-slate-700">Product Overview</label>
              <textarea
                rows={3}
                value={draftCtx.product_overview}
                onChange={(e) => setDraftCtx({ ...draftCtx, product_overview: e.target.value })}
                className="w-full rounded-lg border border-slate-300 p-2.5"
              />
            </div>
          </div>
        </form>
      )}

      {/* TAB 5: PLAYBOOK LIBRARY */}
      {tab === "deliverables" && (
        <div className="space-y-4">
          {activeWorkspace.deliverables.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-slate-300 bg-white py-12 text-center text-xs text-slate-500">
              No playbooks generated yet. Open &quot;All {skills.length || 53} Skills Studio&quot; and run any skill to save assets here.
            </div>
          ) : (
            activeWorkspace.deliverables.map((d) => (
              <div key={d.deliverable_id} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs text-xs">
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <FileText className="h-4 w-4 text-indigo-600" />
                    <span className="font-bold text-slate-900">{d.skill_title}</span>
                    <span className="rounded bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-600">
                      {d.stage}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => void handleCopyText(d.deliverable_id, d.content_markdown)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-2.5 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    {copiedId === d.deliverable_id ? <Check className="h-3 w-3 text-emerald-600" /> : <Copy className="h-3 w-3" />}
                    Copy
                  </button>
                </div>
                <pre className="max-h-72 overflow-auto whitespace-pre-wrap rounded-xl bg-slate-950 p-4 text-xs text-slate-100">
                  {d.content_markdown}
                </pre>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
}
