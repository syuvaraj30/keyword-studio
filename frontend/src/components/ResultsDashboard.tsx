import { useMemo, useState } from "react";
import {
  ArrowUpDown,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  FileText,
  Filter,
  Layers,
  Search,
  Sparkles,
} from "lucide-react";
import type {
  KeywordOutputItem,
  KeywordSearchOutput,
  RecommendedChannel,
  SearchIntent,
} from "../types";
import { getExportUrl } from "../api";
import { KeywordDrawer } from "./KeywordDrawer";
import { SerpInsightsTab } from "./SerpInsightsTab";
import { WebsiteBuilderTab } from "./WebsiteBuilderTab";
import { DecisionReportTab } from "./DecisionReportTab";
import { SeoAuditTab } from "./SeoAuditTab";
import { BacklinkEngineShell } from "./stage3/BacklinkEngineShell";

export type DashboardTab = "keywords" | "serp" | "report" | "audit" | "website" | "backlinks";

interface ResultsDashboardProps {
  run: KeywordSearchOutput;
  serpConfigured: boolean;
  activeSerpProvider: string;
  activeTab?: DashboardTab;
  onTabChange?: (tab: DashboardTab) => void;
  onUpdateKeyword: (
    keywordId: string,
    patch: {
      is_selected?: boolean;
      search_intent?: SearchIntent;
      recommended_channel?: RecommendedChannel;
    }
  ) => Promise<void>;
  onLookupSerp: (
    query: string,
    countryOverride?: string,
    digDeeper?: boolean
  ) => Promise<void>;
  onUnauthorized: () => void;
  onNewResearch: () => void;
}

type SortField = "priority_score" | "keyword_text" | "search_intent";

const INTENT_STYLES: Record<SearchIntent, string> = {
  transactional: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  commercial: "bg-indigo-50 text-indigo-700 ring-indigo-600/20",
  informational: "bg-sky-50 text-sky-700 ring-sky-600/20",
  navigational: "bg-purple-50 text-purple-700 ring-purple-600/20",
};

const CHANNEL_LABELS: Record<RecommendedChannel, string> = {
  SEO_BLOG: "SEO Blog / Guide",
  SEO_SERVICE_PAGE: "Service / Landing Page",
  GOOGLE_ADS: "High-Intent Landing",
  BOTH: "Core Pillar + Conversion",
};

export function ResultsDashboard({
  run,
  serpConfigured,
  activeSerpProvider,
  activeTab: controlledTab,
  onTabChange,
  onUpdateKeyword,
  onLookupSerp,
  onUnauthorized,
  onNewResearch,
}: ResultsDashboardProps) {
  const [internalTab, setInternalTab] = useState<DashboardTab>("keywords");
  const activeTab = controlledTab ?? internalTab;
  const setActiveTab = (tab: DashboardTab) => {
    if (onTabChange) {
      onTabChange(tab);
    } else {
      setInternalTab(tab);
    }
  };
  const [selectedCluster, setSelectedCluster] = useState<string>("ALL");
  const [searchQuery, setSearchQuery] = useState("");
  const [intentFilter, setIntentFilter] = useState<string>("ALL");
  const [channelFilter, setChannelFilter] = useState<string>("ALL");
  const [selectedOnly, setSelectedOnly] = useState(false);
  const [sortBy, setSortBy] = useState<SortField>("priority_score");
  const [sortDesc, setSortDesc] = useState(true);
  const [activeKeyword, setActiveKeyword] = useState<KeywordOutputItem | null>(null);
  const [showStrategy, setShowStrategy] = useState(true);

  const filteredKeywords = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const list = run.keywords.filter((kw) => {
      if (selectedCluster !== "ALL" && kw.cluster_name !== selectedCluster) return false;
      if (intentFilter !== "ALL" && kw.search_intent !== intentFilter) return false;
      if (channelFilter !== "ALL" && kw.recommended_channel !== channelFilter) return false;
      if (selectedOnly && !kw.is_selected) return false;
      if (q && !kw.keyword_text.toLowerCase().includes(q)) return false;
      return true;
    });

    list.sort((a, b) => {
      if (sortBy === "keyword_text" || sortBy === "search_intent") {
        const cmp = a[sortBy].localeCompare(b[sortBy]);
        return sortDesc ? -cmp : cmp;
      }
      const av = a[sortBy] ?? -1;
      const bv = b[sortBy] ?? -1;
      return sortDesc ? Number(bv) - Number(av) : Number(av) - Number(bv);
    });
    return list;
  }, [
    run.keywords,
    selectedCluster,
    intentFilter,
    channelFilter,
    selectedOnly,
    searchQuery,
    sortBy,
    sortDesc,
  ]);

  const stats = useMemo(() => {
    const selectedCount = run.keywords.filter((k) => k.is_selected).length;
    const highIntentCount = run.keywords.filter(
      (k) => k.search_intent === "transactional" || k.search_intent === "commercial"
    ).length;
    const avgPriority =
      run.keywords.length > 0
        ? Math.round(
            run.keywords.reduce((acc, k) => acc + k.priority_score, 0) / run.keywords.length
          )
        : 0;

    return { selectedCount, highIntentCount, avgPriority };
  }, [run.keywords]);

  const visibleWarnings = useMemo(
    () =>
      run.metadata.provider_warnings.filter(
        (w) => !/metrics provider|dataforseo|keywords everywhere|search volume|cpc/i.test(w)
      ),
    [run.metadata.provider_warnings]
  );

  const toggleSort = (field: SortField) => {
    if (sortBy === field) {
      setSortDesc(!sortDesc);
    } else {
      setSortBy(field);
      setSortDesc(true);
    }
  };

  const isEmptyRun = !run.metadata.run_id;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">
              {run.business_name || "Keyword Studio Workspace"}
            </h1>
            <span className="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-semibold text-indigo-700 ring-1 ring-inset ring-indigo-600/20">
              <Sparkles className="h-3.5 w-3.5" />
              AI Keyword Strategy
            </span>
          </div>
          <p className="mt-1 text-sm text-slate-500">
            {isEmptyRun
              ? "Empty workspace — select a saved run or start New Keyword Research to populate data"
              : `${run.localization.city_region} (${run.localization.country_code}) • ${run.localization.language_code} • Model: `}
            {!isEmptyRun && (
              <span className="font-medium text-slate-700">{run.metadata.llm_model}</span>
            )}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {!isEmptyRun && (
            <>
              <a
                href={getExportUrl(run.metadata.run_id, "pdf")}
                className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white shadow-xs hover:bg-indigo-700"
              >
                <FileText className="h-3.5 w-3.5" />
                PDF Report
              </a>
              <a
                href={getExportUrl(run.metadata.run_id, "xlsx")}
                className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-2 text-xs font-semibold text-white shadow-xs hover:bg-emerald-700"
              >
                <FileSpreadsheet className="h-3.5 w-3.5" />
                Excel (.xlsx)
              </a>
              <a
                href={getExportUrl(run.metadata.run_id, "csv")}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50"
              >
                <Download className="h-3.5 w-3.5" />
                CSV
              </a>
              <a
                href={getExportUrl(run.metadata.run_id, "json")}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50"
              >
                <Download className="h-3.5 w-3.5" />
                JSON
              </a>
            </>
          )}
          <button
            type="button"
            onClick={onNewResearch}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white shadow-xs hover:bg-indigo-700"
          >
            <Sparkles className="h-3.5 w-3.5" />
            New Research
          </button>
        </div>
      </div>

      {/* Warnings / Provenance Notice */}
      {visibleWarnings.length > 0 && (
        <div className="rounded-xl border border-amber-200 bg-amber-50/80 px-4 py-3 text-xs text-amber-900">
          {visibleWarnings.map((w, i) => (
            <p key={i}>{w}</p>
          ))}
        </div>
      )}

      {/* Workspace Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-3">
        <button
          type="button"
          onClick={() => setActiveTab("keywords")}
          className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold transition ${
            activeTab === "keywords"
              ? "bg-slate-900 text-white shadow-xs"
              : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
          }`}
        >
          <span>Keywords &amp; Clusters</span>
          <span
            className={`rounded-full px-1.5 py-0.5 text-[11px] ${
              activeTab === "keywords" ? "bg-slate-700 text-white" : "bg-slate-100 text-slate-600"
            }`}
          >
            {run.keywords.length}
          </span>
        </button>

        <button
          type="button"
          onClick={() => setActiveTab("serp")}
          className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold transition ${
            activeTab === "serp"
              ? "bg-indigo-600 text-white shadow-xs"
              : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
          }`}
        >
          <span>People Also Ask &amp; Search For</span>
          <span
            className={`rounded-full px-1.5 py-0.5 text-[11px] ${
              activeTab === "serp" ? "bg-indigo-500 text-white" : "bg-slate-100 text-slate-600"
            }`}
          >
            {(run.serp_insights?.people_also_ask.length || 0) +
              (run.serp_insights?.people_also_search_for.length || 0)}
          </span>
        </button>

        <button
          type="button"
          onClick={() => setActiveTab("report")}
          className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold transition ${
            activeTab === "report"
              ? "bg-amber-600 text-white shadow-xs"
              : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
          }`}
        >
          <span>AI Strategy Report</span>
        </button>

        <button
          type="button"
          onClick={() => setActiveTab("audit")}
          className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold transition ${
            activeTab === "audit"
              ? "bg-indigo-700 text-white shadow-xs"
              : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
          }`}
        >
          <span>SEO Audit</span>
        </button>

        <button
          type="button"
          onClick={() => setActiveTab("website")}
          className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold transition ${
            activeTab === "website"
              ? "bg-emerald-700 text-white shadow-xs"
              : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
          }`}
        >
          <span>Website Builder</span>
        </button>

        <button
          type="button"
          onClick={() => setActiveTab("backlinks")}
          className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold transition ${
            activeTab === "backlinks"
              ? "bg-slate-900 text-white shadow-xs"
              : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
          }`}
        >
          <span>AI Backlink Intelligence &amp; Acquisition Engine</span>
        </button>
      </div>

      <div className={activeTab === "audit" ? "block" : "hidden"}>
        <SeoAuditTab run={run} onUnauthorized={onUnauthorized} />
      </div>

      {activeTab === "backlinks" ? (
        <BacklinkEngineShell run={run} onUnauthorized={onUnauthorized} />
      ) : activeTab === "website" ? (
        <WebsiteBuilderTab run={run} onUnauthorized={onUnauthorized} />
      ) : activeTab === "audit" ? null : activeTab === "report" ? (
        <DecisionReportTab run={run} onUnauthorized={onUnauthorized} />
      ) : activeTab === "serp" ? (
        <SerpInsightsTab
          run={run}
          serpConfigured={serpConfigured}
          activeSerpProvider={activeSerpProvider}
          onLookupQuery={onLookupSerp}
        />
      ) : (
        <>

      {/* KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
          <div className="text-xs font-medium text-slate-500">Validated Keywords</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="text-2xl font-bold tabular-nums text-slate-900">
              {run.keywords.length}
            </span>
            <span className="text-xs text-slate-500">
              ({stats.selectedCount} selected)
            </span>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
          <div className="text-xs font-medium text-slate-500">High-Intent Keywords</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="text-2xl font-bold tabular-nums text-slate-900">
              {stats.highIntentCount}
            </span>
            <span className="text-xs text-slate-500">
              transactional &amp; commercial
            </span>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
          <div className="text-xs font-medium text-slate-500">Avg. AI Priority</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="text-2xl font-bold tabular-nums text-slate-900">
              {stats.avgPriority}/100
            </span>
            <span className="text-xs text-slate-500">
              AI relevance score
            </span>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
          <div className="text-xs font-medium text-slate-500">Topic Clusters</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="text-2xl font-bold tabular-nums text-slate-900">
              {run.clusters.length}
            </span>
            <span className="text-xs text-slate-500">
              {run.strategy_summary.quick_wins.length} quick wins
            </span>
          </div>
        </div>
      </div>

      {/* Strategy Overview */}
      <div className="rounded-2xl border border-slate-200 bg-white shadow-xs">
        <button
          type="button"
          onClick={() => setShowStrategy(!showStrategy)}
          className="flex w-full items-center justify-between px-5 py-3.5 text-left"
        >
          <span className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <Layers className="h-4 w-4 text-indigo-600" />
            AI Strategy & Quick Wins
          </span>
          <span className="text-xs font-medium text-indigo-600">
            {showStrategy ? "Hide" : "Show"}
          </span>
        </button>

        {showStrategy && (
          <div className="border-t border-slate-100 px-5 py-4 text-sm">
            {run.strategy_summary.rationale && (
              <p className="mb-4 text-slate-700">{run.strategy_summary.rationale}</p>
            )}
            <div className="grid gap-4 md:grid-cols-3">
              <div>
                <h4 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  SEO Pillars
                </h4>
                <ul className="space-y-1 text-xs text-slate-700">
                  {run.strategy_summary.seo_pillars.map((item, idx) => (
                    <li key={idx} className="flex items-start gap-1.5">
                      <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-indigo-500" />
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <h4 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  High-Intent Conversion Targets
                </h4>
                <ul className="space-y-1 text-xs text-slate-700">
                  {run.strategy_summary.ppc_targets.map((item, idx) => (
                    <li key={idx} className="flex items-start gap-1.5">
                      <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-500" />
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <h4 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Quick Wins
                </h4>
                <ul className="space-y-1 text-xs text-slate-700">
                  {run.strategy_summary.quick_wins.map((item, idx) => (
                    <li key={idx} className="flex items-start gap-1.5">
                      <Sparkles className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-500" />
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Cluster Pills */}
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => setSelectedCluster("ALL")}
          className={`rounded-xl px-3 py-1.5 text-xs font-medium transition ${
            selectedCluster === "ALL"
              ? "bg-slate-900 text-white"
              : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
          }`}
        >
          All Clusters ({run.keywords.length})
        </button>
        {run.clusters.map((cluster) => (
          <button
            key={cluster.cluster_name}
            type="button"
            onClick={() => setSelectedCluster(cluster.cluster_name)}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-medium transition ${
              selectedCluster === cluster.cluster_name
                ? "bg-indigo-600 text-white"
                : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
            }`}
          >
            <span>{cluster.cluster_name}</span>
            <span
              className={`rounded px-1.5 py-0.5 text-[10px] ${
                selectedCluster === cluster.cluster_name
                  ? "bg-indigo-500 text-white"
                  : "bg-slate-100 text-slate-600"
              }`}
            >
              {cluster.keywords.length}
            </span>
          </button>
        ))}
      </div>

      {/* Filters & Table */}
      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
        <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 bg-slate-50/60 px-4 py-3">
          <div className="relative min-w-[200px] flex-1">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Filter keywords..."
              className="w-full rounded-lg border border-slate-300 bg-white py-1.5 pl-9 pr-3 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div className="flex items-center gap-1.5 text-xs text-slate-500">
            <Filter className="h-3.5 w-3.5" />
          </div>

          <select
            value={intentFilter}
            onChange={(e) => setIntentFilter(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
          >
            <option value="ALL">All Intents</option>
            <option value="transactional">Transactional</option>
            <option value="commercial">Commercial</option>
            <option value="informational">Informational</option>
            <option value="navigational">Navigational</option>
          </select>

          <select
            value={channelFilter}
            onChange={(e) => setChannelFilter(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
          >
            <option value="ALL">All Focus Areas</option>
            <option value="SEO_SERVICE_PAGE">Service / Landing Page</option>
            <option value="SEO_BLOG">SEO Blog / Guide</option>
            <option value="GOOGLE_ADS">High-Intent Landing</option>
            <option value="BOTH">Core Pillar + Conversion</option>
          </select>

          <label className="inline-flex cursor-pointer items-center gap-1.5 text-xs font-medium text-slate-700">
            <input
              type="checkbox"
              checked={selectedOnly}
              onChange={(e) => setSelectedOnly(e.target.checked)}
              className="rounded border-slate-300 text-indigo-600"
            />
            Selected only
          </label>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50/40 text-xs font-semibold uppercase tracking-wider text-slate-500">
                <th className="w-10 px-4 py-3">Sel</th>
                <th className="px-4 py-3">
                  <button
                    type="button"
                    onClick={() => toggleSort("keyword_text")}
                    className="inline-flex items-center gap-1 hover:text-slate-800"
                  >
                    Keyword <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-4 py-3">
                  <button
                    type="button"
                    onClick={() => toggleSort("search_intent")}
                    className="inline-flex items-center gap-1 hover:text-slate-800"
                  >
                    Intent <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-4 py-3">
                  <button
                    type="button"
                    onClick={() => toggleSort("priority_score")}
                    className="inline-flex items-center gap-1 hover:text-slate-800"
                  >
                    AI Priority <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-4 py-3">Recommended Focus</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filteredKeywords.map((kw) => (
                <tr
                  key={kw.keyword_id}
                  onClick={() => setActiveKeyword(kw)}
                  className="cursor-pointer transition hover:bg-slate-50/90"
                >
                  <td
                    className="px-4 py-3"
                    onClick={(e) => e.stopPropagation()}
                  >
                    <input
                      type="checkbox"
                      checked={kw.is_selected}
                      onChange={(e) =>
                        onUpdateKeyword(kw.keyword_id, {
                          is_selected: e.target.checked,
                        })
                      }
                      className="h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                    />
                  </td>
                  <td className="px-4 py-3">
                    <div className="font-medium text-slate-900">{kw.keyword_text}</div>
                    <div className="text-xs text-slate-500">{kw.cluster_name}</div>
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-flex rounded-full px-2 py-0.5 text-xs font-medium capitalize ring-1 ring-inset ${
                        INTENT_STYLES[kw.search_intent]
                      }`}
                    >
                      {kw.search_intent}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2">
                      <div className="h-1.5 w-14 overflow-hidden rounded-full bg-slate-200">
                        <div
                          className="h-full rounded-full bg-indigo-600"
                          style={{ width: `${kw.priority_score}%` }}
                        />
                      </div>
                      <span className="tabular-nums text-xs font-semibold text-slate-700">
                        {kw.priority_score}
                      </span>
                    </div>
                  </td>
                  <td className="px-4 py-3 text-xs font-medium text-slate-700">
                    {CHANNEL_LABELS[kw.recommended_channel]}
                  </td>
                </tr>
              ))}
              {filteredKeywords.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-10 text-center text-sm text-slate-500">
                    No keywords match the current filters.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {activeKeyword && (
        <KeywordDrawer
          keyword={activeKeyword}
          onClose={() => setActiveKeyword(null)}
          onUpdate={async (patch) => {
            await onUpdateKeyword(activeKeyword.keyword_id, patch);
            setActiveKeyword((prev) => (prev ? { ...prev, ...patch } : null));
          }}
        />
      )}
        </>
      )}
    </div>
  );
}
