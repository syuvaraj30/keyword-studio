import { useMemo, useState, type FormEvent } from "react";
import {
  Award,
  CheckSquare,
  Download,
  ExternalLink,
  Filter,
  Loader2,
  Search,
  Sparkles,
} from "lucide-react";
import {
  assessProspects,
  bulkUpdateProspects,
  discoverProspects,
  getStage3ExportUrl,
  pollStage3Job,
  startStage3BatchJob,
} from "../../stage3Api";
import {
  OPPORTUNITY_CATEGORIES,
  type BacklinkProspect,
  type CampaignWorkspaceState,
} from "../../stage3Types";

interface DiscoveryPanelProps {
  mode: "discovery" | "assessment";
  workspace: CampaignWorkspaceState;
  onRefresh: () => Promise<void>;
  onError: (msg: string) => void;
  onSendToContent: (prospectIds: string[]) => void;
}

export function DiscoveryAndQualityPanel({
  mode,
  workspace,
  onRefresh,
  onError,
  onSendToContent,
}: DiscoveryPanelProps) {
  const [selectedCats, setSelectedCats] = useState<string[]>([
    "Business directories",
    "Local directories",
    "Guest posting websites",
    "Industry blogs",
  ]);
  const [customSeeds, setCustomSeeds] = useState("");
  const [useLiveSearch, setUseLiveSearch] = useState(true);
  const [discovering, setDiscovering] = useState(false);

  const [catFilter, setCatFilter] = useState("ALL");
  const [searchQ, setSearchQ] = useState("");
  const [page, setPage] = useState(1);
  const pageSize = 8;

  const [assessingId, setAssessingId] = useState<string | null>(null);
  const [batchProgress, setBatchProgress] = useState<string | null>(null);

  const filtered = useMemo(() => {
    const q = searchQ.trim().toLowerCase();
    return workspace.prospects.filter((p) => {
      if (catFilter !== "ALL" && p.opportunity_category !== catFilter) return false;
      if (q) {
        const hay = `${p.website_name} ${p.website_url} ${p.description} ${p.opportunity_category}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [workspace.prospects, catFilter, searchQ]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const pagedItems = filtered.slice((page - 1) * pageSize, page * pageSize);
  const selectedIds = useMemo(
    () => workspace.prospects.filter((p) => p.selected).map((p) => p.prospect_id),
    [workspace.prospects]
  );

  const handleDiscover = async (e: FormEvent) => {
    e.preventDefault();
    setDiscovering(true);
    try {
      await discoverProspects(workspace.campaign.campaign_id, {
        categories: selectedCats,
        custom_seed_urls: customSeeds.split(/[\n,]+/).map((s) => s.trim()).filter(Boolean),
        max_prospects: 12,
        use_live_search: useLiveSearch,
      });
      setCustomSeeds("");
      await onRefresh();
    } catch (err) {
      onError(err instanceof Error ? err.message : "Discovery failed");
    } finally {
      setDiscovering(false);
    }
  };

  const handleAssessSelected = async (ids: string[]) => {
    if (!ids.length) return;
    setAssessingId(ids.length === 1 ? ids[0] : "bulk");
    try {
      await assessProspects(workspace.campaign.campaign_id, ids);
      await onRefresh();
    } catch (err) {
      onError(err instanceof Error ? err.message : "Quality assessment failed");
    } finally {
      setAssessingId(null);
    }
  };

  const handleAssessAllJob = async () => {
    try {
      setBatchProgress("Starting batch assessment...");
      const job = await startStage3BatchJob(workspace.campaign.campaign_id, "assess_all");
      const timer = window.setInterval(async () => {
        try {
          const st = await pollStage3Job(job.job_id);
          setBatchProgress(`${st.message} (${st.progress}%)`);
          if (st.status === "completed" || st.status === "failed") {
            window.clearInterval(timer);
            setBatchProgress(null);
            await onRefresh();
          }
        } catch {
          window.clearInterval(timer);
          setBatchProgress(null);
        }
      }, 900);
    } catch (err) {
      setBatchProgress(null);
      onError(err instanceof Error ? err.message : "Failed to start batch assessment");
    }
  };

  const toggleSelect = async (p: BacklinkProspect) => {
    await bulkUpdateProspects(workspace.campaign.campaign_id, {
      prospect_ids: [p.prospect_id],
      selected: !p.selected,
    });
    await onRefresh();
  };

  const qualifySelected = async () => {
    if (!selectedIds.length) return;
    await bulkUpdateProspects(workspace.campaign.campaign_id, {
      prospect_ids: selectedIds,
      status: "Qualified",
    });
    await onRefresh();
  };

  return (
    <div className="space-y-5">
      {mode === "discovery" && (
        <form onSubmit={handleDiscover} className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-bold text-slate-900">
                2. AI Backlink Opportunity Discovery
              </h3>
              <p className="text-xs text-slate-500">
                Uses live Serper search when configured (`LIVE_SEARCH`) and clearly labeled Gemini suggestions (`AI_SUGGESTED`)—never mislabeled as verified.
              </p>
            </div>
            <label className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-700">
              <input
                type="checkbox"
                checked={useLiveSearch}
                onChange={(e) => setUseLiveSearch(e.target.checked)}
                className="h-3.5 w-3.5 rounded text-indigo-600"
              />
              Use Live Web Search if available
            </label>
          </div>

          <div className="flex flex-wrap gap-1.5">
            {OPPORTUNITY_CATEGORIES.map((cat) => {
              const active = selectedCats.includes(cat);
              return (
                <button
                  key={cat}
                  type="button"
                  onClick={() =>
                    setSelectedCats((prev) =>
                      prev.includes(cat) ? prev.filter((x) => x !== cat) : [...prev, cat]
                    )
                  }
                  className={`rounded-lg border px-2.5 py-1 text-[11px] font-medium transition ${
                    active
                      ? "border-indigo-600 bg-indigo-600 text-white"
                      : "border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  {cat}
                </button>
              );
            })}
          </div>

          <div className="flex flex-col gap-2 sm:flex-row">
            <input
              type="text"
              value={customSeeds}
              onChange={(e) => setCustomSeeds(e.target.value)}
              placeholder="Optional target URLs you want to include (comma-separated)..."
              className="flex-1 rounded-xl border border-slate-300 px-3 py-2 text-xs focus:border-indigo-500 focus:outline-none"
            />
            <button
              type="submit"
              disabled={discovering}
              className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
            >
              {discovering ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
              Discover Opportunities
            </button>
          </div>
        </form>
      )}

      {/* Filter & Bulk Action Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
            <input
              value={searchQ}
              onChange={(e) => {
                setSearchQ(e.target.value);
                setPage(1);
              }}
              placeholder="Search prospects..."
              className="rounded-lg border border-slate-300 py-1.5 pl-8 pr-2.5 text-xs"
            />
          </div>
          <div className="flex items-center gap-1">
            <Filter className="h-3.5 w-3.5 text-slate-400" />
            <select
              value={catFilter}
              onChange={(e) => {
                setCatFilter(e.target.value);
                setPage(1);
              }}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
            >
              <option value="ALL">All Categories ({workspace.prospects.length})</option>
              {OPPORTUNITY_CATEGORIES.map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <button
            type="button"
            disabled={!selectedIds.length || assessingId !== null}
            onClick={() => void handleAssessSelected(selectedIds)}
            className="inline-flex items-center gap-1 rounded-lg border border-indigo-300 bg-indigo-50 px-3 py-1.5 font-semibold text-indigo-800 hover:bg-indigo-100 disabled:opacity-50"
          >
            <Award className="h-3.5 w-3.5" /> Assess Selected ({selectedIds.length})
          </button>
          <button
            type="button"
            disabled={workspace.prospects.length === 0 || Boolean(batchProgress)}
            onClick={() => void handleAssessAllJob()}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            {batchProgress || "Assess All (Batch Job)"}
          </button>
          <button
            type="button"
            disabled={!selectedIds.length}
            onClick={() => void qualifySelected()}
            className="inline-flex items-center gap-1 rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-1.5 font-semibold text-emerald-800 hover:bg-emerald-100 disabled:opacity-50"
          >
            <CheckSquare className="h-3.5 w-3.5" /> Qualify Selected
          </button>
          <button
            type="button"
            disabled={!selectedIds.length}
            onClick={() => onSendToContent(selectedIds)}
            className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-3 py-1.5 font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
          >
            Generate Content Kits ({selectedIds.length})
          </button>
          <a
            href={getStage3ExportUrl(workspace.campaign.campaign_id, "prospects")}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 font-semibold text-slate-700 hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" /> CSV
          </a>
        </div>
      </div>

      {/* Prospect Cards with 100-Pt Rubric Assessment */}
      <div className="space-y-3">
        {pagedItems.map((p) => {
          const a = p.assessment;
          const badgeTone =
            a?.classification === "High priority"
              ? "bg-emerald-50 text-emerald-800 ring-emerald-600/20"
              : a?.classification === "Potential"
              ? "bg-indigo-50 text-indigo-800 ring-indigo-600/20"
              : "bg-amber-50 text-amber-800 ring-amber-600/20";

          return (
            <div key={p.prospect_id} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs text-xs">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="flex items-start gap-3">
                  <input
                    type="checkbox"
                    checked={p.selected}
                    onChange={() => void toggleSelect(p)}
                    className="mt-1 h-4 w-4 rounded text-indigo-600"
                  />
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h4 className="text-sm font-bold text-slate-900">{p.website_name}</h4>
                      <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                        {p.opportunity_category}
                      </span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                          p.discovered_verified
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-amber-50 text-amber-800"
                        }`}
                      >
                        {p.discovered_verified ? "VERIFIED DISCOVERY" : p.discovery_source === "DEMO_SAMPLE" ? "DEMO / AI-SUGGESTED" : "AI-SUGGESTED"}
                      </span>
                      <span className="rounded bg-indigo-50 px-2 py-0.5 text-[10px] font-semibold text-indigo-700">
                        {p.status}
                      </span>
                    </div>
                    <a
                      href={p.website_url}
                      target="_blank"
                      rel="noreferrer"
                      className="mt-0.5 inline-flex items-center gap-1 font-mono text-[11px] text-indigo-600 hover:underline"
                    >
                      {p.website_url} <ExternalLink className="h-3 w-3" />
                    </a>
                    <p className="mt-1.5 text-slate-600">{p.description}</p>
                    <p className="mt-1 text-[11px] text-slate-500">
                      <strong>Reason:</strong> {p.reason_for_recommendation} • Method: <strong>{p.publishing_method}</strong>
                    </p>
                  </div>
                </div>

                <div className="flex shrink-0 items-center gap-2">
                  {a ? (
                    <span className={`inline-flex items-center gap-1 rounded-full px-3 py-1 font-bold ring-1 ring-inset ${badgeTone}`}>
                      {a.total_score}/100 ({a.classification}) • {a.estimate_label}
                    </span>
                  ) : (
                    <button
                      type="button"
                      disabled={assessingId === p.prospect_id}
                      onClick={() => void handleAssessSelected([p.prospect_id])}
                      className="rounded-lg border border-indigo-300 bg-indigo-50 px-2.5 py-1 font-semibold text-indigo-700 hover:bg-indigo-100"
                    >
                      {assessingId === p.prospect_id ? "Scoring..." : "Run Quality Score"}
                    </button>
                  )}
                </div>
              </div>

              {a && (
                <div className="mt-3 rounded-xl border border-slate-200 bg-slate-50/70 p-3">
                  <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-[11px]">
                    <span className="font-bold text-slate-700">
                      100-Point Website Assessment Breakdown ({a.estimate_label})
                    </span>
                    <span className="text-slate-600">
                      Est. DA (DEMO): <strong>{a.estimated_domain_authority}</strong> • Traffic: <strong>{a.estimated_monthly_traffic}</strong>
                    </span>
                  </div>
                  <div className="grid gap-2 sm:grid-cols-4 lg:grid-cols-7 text-[11px]">
                    <div>Relevance: <strong>{a.rubric.industry_relevance}/25</strong></div>
                    <div>Visibility: <strong>{a.rubric.organic_visibility}/20</strong></div>
                    <div>Authority: <strong>{a.rubric.estimated_authority}/15</strong></div>
                    <div>Content: <strong>{a.rubric.content_quality}/15</strong></div>
                    <div>Editorial: <strong>{a.rubric.editorial_quality}/10</strong></div>
                    <div>Spam Safety: <strong>{a.rubric.spam_risk}/10</strong></div>
                    <div>Indexability: <strong>{a.rubric.indexability_indicators}/5</strong></div>
                  </div>
                  <p className="mt-2 text-[11px] text-slate-600">
                    <strong>Reasoning:</strong> {a.reasoning} ({a.supporting_evidence})
                  </p>
                </div>
              )}
            </div>
          );
        })}

        {pagedItems.length === 0 && (
          <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-xs text-slate-500">
            No prospects match the current filter. Click &ldquo;Discover Opportunities&rdquo; above.
          </div>
        )}
      </div>

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="flex items-center justify-between text-xs text-slate-600">
          <span>
            Page {page} of {totalPages} ({filtered.length} prospects)
          </span>
          <div className="flex gap-1.5">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1 disabled:opacity-50"
            >
              Prev
            </button>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => p + 1)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1 disabled:opacity-50"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
