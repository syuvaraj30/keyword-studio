import { useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  Bell,
  CheckCircle2,
  Clock,
  Layers,
  Loader2,
  PauseCircle,
  Play,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";
import type {
  AdCampaignSummary,
  AdCampaignWorkspace,
  AdsHealthControlFinding,
  AdsMonitoringAlert,
  AdsMonitoringHistoryPoint,
  AdsPortfolioOverview,
} from "../../adsTypes";
import { AdLeadSimulator } from "./AdLeadSimulator";

function formatShortTime(iso: string | null | undefined): string {
  if (!iso) return "Never";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function HealthRing({
  label,
  score,
  subtitle,
  accent,
}: {
  label: string;
  score: number | null;
  subtitle: string;
  accent: string;
}) {
  const clamped = score === null ? 0 : Math.max(0, Math.min(100, score));
  const r = 28;
  const circ = 2 * Math.PI * r;
  const dash = score === null ? 0 : (clamped / 100) * circ;

  return (
    <div className="flex items-center gap-4 rounded-xl border border-slate-200 bg-slate-50/60 p-3.5">
      <div className="relative h-16 w-16 shrink-0">
        <svg viewBox="0 0 72 72" className="h-full w-full -rotate-90">
          <circle
            cx="36"
            cy="36"
            r={r}
            fill="none"
            stroke="#e2e8f0"
            strokeWidth="7"
          />
          {score !== null && (
            <circle
              cx="36"
              cy="36"
              r={r}
              fill="none"
              stroke={accent}
              strokeWidth="7"
              strokeLinecap="round"
              strokeDasharray={`${dash} ${circ}`}
            />
          )}
        </svg>
        <div className="absolute inset-0 flex items-center justify-center text-xs font-bold text-slate-900">
          {score !== null ? `${score}` : "N/A"}
        </div>
      </div>
      <div className="min-w-0">
        <div className="text-xs font-bold text-slate-900">{label}</div>
        <div className="mt-0.5 text-[11px] text-slate-500">{subtitle}</div>
      </div>
    </div>
  );
}

type ComparisonMetric = "spend" | "clicks" | "conversions" | "health";

export function AdsPortfolioOverviewView({
  overview,
  isSweeping,
  onRunSweep,
  onSelectCampaign,
  onCreateNew,
}: {
  overview: AdsPortfolioOverview | null;
  isSweeping: boolean;
  onRunSweep: () => Promise<void>;
  onSelectCampaign: (campaignId: string) => void;
  onCreateNew: () => void;
}) {
  const [searchQuery, setSearchQuery] = useState("");
  const [stageFilter, setStageFilter] = useState<string>("all");
  const [alertFilter, setAlertFilter] = useState<"all" | "Critical" | "Warning" | "Info">("all");
  const [chartMetric, setChartMetric] = useState<ComparisonMetric>("spend");

  const filteredCampaigns = useMemo(() => {
    const items: AdCampaignSummary[] = overview?.campaigns ?? [];
    return items.filter((c) => {
      const matchesSearch =
        !searchQuery.trim() ||
        c.business_name.toLowerCase().includes(searchQuery.trim().toLowerCase()) ||
        c.objective.toLowerCase().includes(searchQuery.trim().toLowerCase());
      const matchesStage = stageFilter === "all" || c.stage === stageFilter;
      return matchesSearch && matchesStage;
    });
  }, [overview, searchQuery, stageFilter]);

  const filteredAlerts = useMemo(() => {
    const alerts: AdsMonitoringAlert[] = overview?.alerts ?? [];
    if (alertFilter === "all") return alerts;
    return alerts.filter((a) => a.severity === alertFilter);
  }, [overview, alertFilter]);

  const chartValues = useMemo(() => {
    if (!overview) {
      return { meta: 0, google: 0, label: "", metaUnit: "", googleUnit: "" };
    }
    if (chartMetric === "spend") {
      return {
        meta: overview.meta_spend_7d,
        google: overview.google_spend_7d,
        label: "Observed Spend in INR (Side-by-Side Platforms)",
        metaUnit: `₹${Math.round(overview.meta_spend_7d).toLocaleString("en-IN")}`,
        googleUnit: `₹${Math.round(overview.google_spend_7d).toLocaleString("en-IN")}`,
      };
    }
    if (chartMetric === "clicks") {
      return {
        meta: overview.meta_clicks_7d,
        google: overview.google_clicks_7d,
        label: "Observed Clicks",
        metaUnit: overview.meta_clicks_7d.toLocaleString(),
        googleUnit: overview.google_clicks_7d.toLocaleString(),
      };
    }
    if (chartMetric === "conversions") {
      return {
        meta: overview.meta_conversions_7d,
        google: overview.google_conversions_7d,
        label: "Platform-Attributed Conversions (Kept Separate by Attribution Window)",
        metaUnit: `${overview.meta_conversions_7d} (7d click / 1d view)`,
        googleUnit: `${overview.google_conversions_7d} (30d window)`,
      };
    }
    return {
      meta: overview.avg_meta_health ?? 0,
      google: overview.avg_google_health ?? 0,
      label: "Average Health Score (0–100)",
      metaUnit: overview.avg_meta_health !== null ? `${overview.avg_meta_health}/100` : "No score",
      googleUnit: overview.avg_google_health !== null ? `${overview.avg_google_health}/100` : "No score",
    };
  }, [overview, chartMetric]);

  const maxBar = Math.max(chartValues.meta, chartValues.google, 1);

  return (
    <div className="space-y-6">
      {/* Top Interactive Banner + Regular Monitor Sweep */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-gradient-to-r from-slate-900 via-slate-900 to-indigo-950 p-5 text-white shadow-sm">
        <div>
          <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-wider text-indigo-300">
            <Activity className="h-3.5 w-3.5" />
            Ads Command Center &amp; Continuous Monitoring
          </div>
          <h2 className="mt-1 text-xl font-bold tracking-tight">
            Everything Happening Across Meta Ads &amp; Google Ads
          </h2>
          <p className="mt-1 text-xs text-slate-300">
            Background scheduler checks due campaigns every {overview?.scheduler_interval_seconds ?? 60}s for delivery stalls, creative fatigue, CTR drops, and tracking anomalies.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            disabled={isSweeping}
            onClick={() => void onRunSweep()}
            className="inline-flex items-center gap-1.5 rounded-xl bg-white/10 px-3.5 py-2 text-xs font-semibold text-white ring-1 ring-white/20 backdrop-blur-xs transition hover:bg-white/20 disabled:opacity-60"
          >
            {isSweeping ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
            Monitor All Now
          </button>
          <button
            type="button"
            onClick={onCreateNew}
            className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-500 px-3.5 py-2 text-xs font-semibold text-white shadow-xs transition hover:bg-indigo-400"
          >
            <Play className="h-3.5 w-3.5" />
            Launch New Campaign
          </button>
        </div>
      </div>

      {/* KPI Pulse Grid */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Campaigns</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="text-2xl font-bold text-slate-900">{overview?.total_campaigns ?? 0}</span>
            <span className="text-xs font-medium text-emerald-700">
              {overview?.published_campaigns ?? 0} published
            </span>
          </div>
          <div className="mt-1 text-[11px] text-slate-500">
            {overview?.total_creatives ?? 0} image/video creatives ready
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Auto-Monitors</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="text-2xl font-bold text-indigo-700">{overview?.active_monitors ?? 0}</span>
            <span className="inline-flex items-center gap-1 text-xs font-medium text-emerald-700">
              <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-500" />
              Active
            </span>
          </div>
          <div className="mt-1 text-[11px] text-slate-500">
            {(overview?.alerts.length ?? 0)} active alert(s) detected
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
          <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-blue-700">
            <span>Meta Ads</span>
            <span className="rounded bg-blue-50 px-1.5 py-0.5 text-[10px]">7d/1d window</span>
          </div>
          <div className="mt-1 text-2xl font-bold text-slate-900">
            ₹{Math.round(overview?.meta_spend_7d ?? 0).toLocaleString("en-IN")}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">
            {(overview?.meta_clicks_7d ?? 0).toLocaleString()} clicks • {overview?.meta_conversions_7d ?? 0} conv
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
          <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-emerald-700">
            <span>Google Ads</span>
            <span className="rounded bg-emerald-50 px-1.5 py-0.5 text-[10px]">30d window</span>
          </div>
          <div className="mt-1 text-2xl font-bold text-slate-900">
            ₹{Math.round(overview?.google_spend_7d ?? 0).toLocaleString("en-IN")}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">
            {(overview?.google_clicks_7d ?? 0).toLocaleString()} clicks • {overview?.google_conversions_7d ?? 0} conv
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Avg Health</div>
          <div className="mt-1.5 flex items-center gap-3 text-xs">
            <div>
              <div className="text-[10px] font-semibold text-blue-700">META</div>
              <div className="text-lg font-bold text-slate-900">
                {overview?.avg_meta_health !== null && overview?.avg_meta_health !== undefined
                  ? `${overview.avg_meta_health}/100`
                  : "—"}
              </div>
            </div>
            <div className="h-7 w-px bg-slate-200" />
            <div>
              <div className="text-[10px] font-semibold text-emerald-700">GOOGLE</div>
              <div className="text-lg font-bold text-slate-900">
                {overview?.avg_google_health !== null && overview?.avg_google_health !== undefined
                  ? `${overview.avg_google_health}/100`
                  : "—"}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Interactive Spend-to-Lead Estimation Simulator */}
      <AdLeadSimulator />

      {/* Interactive Chart + Live Alerts Split */}
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Side-by-Side Interactive SVG Platform Chart */}
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs lg:col-span-6">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-bold text-slate-900">Platform Telemetry Comparison</h3>
              <p className="text-[11px] text-slate-500">{chartValues.label}</p>
            </div>
            <div className="flex rounded-xl bg-slate-100 p-1 text-[11px] font-semibold">
              {(
                [
                  { id: "spend", label: "Spend" },
                  { id: "clicks", label: "Clicks" },
                  { id: "conversions", label: "Conv" },
                  { id: "health", label: "Health" },
                ] as const
              ).map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setChartMetric(tab.id)}
                  className={`rounded-lg px-2.5 py-1 transition ${
                    chartMetric === tab.id ? "bg-white text-slate-900 shadow-xs" : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-4">
            {/* Meta Bar */}
            <div>
              <div className="mb-1.5 flex items-center justify-between text-xs">
                <span className="font-semibold text-blue-800">Meta Ads</span>
                <span className="font-bold text-slate-900">{chartValues.metaUnit}</span>
              </div>
              <div className="h-7 w-full overflow-hidden rounded-xl bg-slate-100">
                <div
                  className="flex h-full items-center rounded-xl bg-gradient-to-r from-blue-600 to-indigo-600 px-3 text-[11px] font-semibold text-white transition-all duration-300"
                  style={{ width: `${Math.max(4, Math.round((chartValues.meta / maxBar) * 100))}%` }}
                />
              </div>
            </div>

            {/* Google Bar */}
            <div>
              <div className="mb-1.5 flex items-center justify-between text-xs">
                <span className="font-semibold text-emerald-800">Google Ads</span>
                <span className="font-bold text-slate-900">{chartValues.googleUnit}</span>
              </div>
              <div className="h-7 w-full overflow-hidden rounded-xl bg-slate-100">
                <div
                  className="flex h-full items-center rounded-xl bg-gradient-to-r from-emerald-600 to-teal-500 px-3 text-[11px] font-semibold text-white transition-all duration-300"
                  style={{ width: `${Math.max(4, Math.round((chartValues.google / maxBar) * 100))}%` }}
                />
              </div>
            </div>
          </div>

          <div className="mt-4 rounded-xl border border-slate-100 bg-slate-50 px-3.5 py-2.5 text-[11px] text-slate-600">
            Attribution Rule: Meta (7-day click / 1-day view) and Google Ads (30-day window) are always charted side-by-side rather than summed into one blended total.
          </div>
        </div>

        {/* Live Regular Monitoring Alerts Feed */}
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs lg:col-span-6">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
              <Bell className="h-4 w-4 text-amber-600" />
              Live Monitoring Alerts ({filteredAlerts.length})
            </h3>
            <div className="flex gap-1 text-[11px] font-semibold">
              {(["all", "Critical", "Warning", "Info"] as const).map((sev) => (
                <button
                  key={sev}
                  type="button"
                  onClick={() => setAlertFilter(sev)}
                  className={`rounded-lg px-2 py-1 ${
                    alertFilter === sev ? "bg-slate-900 text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                  }`}
                >
                  {sev === "all" ? "All" : sev}
                </button>
              ))}
            </div>
          </div>

          {filteredAlerts.length === 0 ? (
            <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-200 py-8 text-center">
              <ShieldCheck className="h-7 w-7 text-emerald-600" />
              <div className="mt-2 text-xs font-semibold text-slate-800">No Active Alerts</div>
              <p className="mt-0.5 text-[11px] text-slate-500">
                Regular monitor checks have not flagged delivery, fatigue, or tracking breaks.
              </p>
            </div>
          ) : (
            <div className="max-h-56 space-y-2 overflow-y-auto pr-1">
              {filteredAlerts.map((al) => (
                <button
                  key={al.alert_id}
                  type="button"
                  onClick={() => onSelectCampaign(al.campaign_id)}
                  className="flex w-full items-start justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50/70 p-3 text-left transition hover:border-indigo-300 hover:bg-indigo-50/40"
                >
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span
                        className={`rounded px-1.5 py-0.5 text-[10px] font-bold uppercase ${
                          al.severity === "Critical"
                            ? "bg-rose-100 text-rose-800"
                            : al.severity === "Warning"
                            ? "bg-amber-100 text-amber-800"
                            : "bg-sky-100 text-sky-800"
                        }`}
                      >
                        {al.severity}
                      </span>
                      <span className="rounded bg-slate-200/70 px-1.5 py-0.5 text-[10px] font-semibold text-slate-700">
                        {al.category} • {al.platform}
                      </span>
                      <span className="text-[11px] font-semibold text-indigo-700">{al.business_name}</span>
                    </div>
                    <div className="mt-1 text-xs font-bold text-slate-900">{al.title}</div>
                    <div className="mt-0.5 text-[11px] text-slate-600">{al.detail}</div>
                  </div>
                  <ArrowUpRight className="mt-1 h-4 w-4 shrink-0 text-slate-400" />
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Interactive Campaigns Matrix + Recent Timeline */}
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs lg:col-span-8">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
              <Layers className="h-4 w-4 text-indigo-600" />
              All Campaigns &amp; Monitor Status
            </h3>
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative">
                <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Filter business..."
                  className="rounded-lg border border-slate-300 bg-white py-1.5 pl-8 pr-3 text-xs"
                />
              </div>
              <select
                value={stageFilter}
                onChange={(e) => setStageFilter(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium"
              >
                <option value="all">All Stages</option>
                <option value="analyzed">Analyzed</option>
                <option value="media_ready">Creatives Ready</option>
                <option value="published">Published</option>
                <option value="results_analyzed">Results Synced</option>
              </select>
            </div>
          </div>

          {filteredCampaigns.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-200 py-8 text-center text-xs text-slate-500">
              No campaigns match this filter yet. Launch your first automated ad campaign above.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-[11px] uppercase text-slate-500">
                    <th className="pb-2 font-semibold">Campaign</th>
                    <th className="pb-2 font-semibold">Stage</th>
                    <th className="pb-2 font-semibold">Budget</th>
                    <th className="pb-2 font-semibold">Health (M / G)</th>
                    <th className="pb-2 font-semibold">Monitor</th>
                    <th className="pb-2 text-right font-semibold">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredCampaigns.map((c) => (
                    <tr key={c.campaign_id} className="hover:bg-slate-50/70">
                      <td className="py-2.5 pr-3">
                        <div className="font-bold text-slate-900">{c.business_name}</div>
                        <div className="text-[11px] text-slate-500">
                          {c.platforms.toUpperCase()} • {c.objective} • {c.assets_count} creatives
                        </div>
                      </td>
                      <td className="py-2.5 pr-3">
                        <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-700">
                          {c.stage}
                        </span>
                      </td>
                      <td className="py-2.5 pr-3 font-medium text-slate-800">
                        {c.currency} {c.daily_budget}/d
                      </td>
                      <td className="py-2.5 pr-3">
                        <span className="font-semibold text-blue-700">
                          {c.meta_health_score !== null && c.meta_health_score !== undefined ? c.meta_health_score : "—"}
                        </span>
                        <span className="mx-1 text-slate-300">/</span>
                        <span className="font-semibold text-emerald-700">
                          {c.google_health_score !== null && c.google_health_score !== undefined ? c.google_health_score : "—"}
                        </span>
                      </td>
                      <td className="py-2.5 pr-3">
                        <div className="flex items-center gap-1.5">
                          <span
                            className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                              c.monitoring_enabled !== false
                                ? "bg-emerald-50 text-emerald-700"
                                : "bg-slate-100 text-slate-600"
                            }`}
                          >
                            {c.monitoring_enabled !== false
                              ? `Every ${c.monitoring_interval_minutes ?? 60}m`
                              : "Paused"}
                          </span>
                          {(c.alerts_count ?? 0) > 0 && (
                            <span className="rounded bg-rose-100 px-1.5 py-0.5 text-[10px] font-bold text-rose-700">
                              {c.alerts_count} alert(s)
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="py-2.5 text-right">
                        <button
                          type="button"
                          onClick={() => onSelectCampaign(c.campaign_id)}
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-[11px] font-semibold text-slate-800 hover:bg-slate-100"
                        >
                          Open
                          <ArrowUpRight className="h-3 w-3" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Recent Activity Timeline */}
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs lg:col-span-4">
          <h3 className="mb-3 flex items-center gap-2 text-sm font-bold text-slate-900">
            <Clock className="h-4 w-4 text-indigo-600" />
            Recent Monitoring Activity
          </h3>
          {!overview || overview.recent_timeline.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-200 py-8 text-center text-xs text-slate-500">
              No monitoring checks recorded yet.
            </div>
          ) : (
            <div className="space-y-2.5 text-xs">
              {overview.recent_timeline.map((item, idx) => (
                <button
                  key={`${item.campaign_id}-${idx}`}
                  type="button"
                  onClick={() => onSelectCampaign(item.campaign_id)}
                  className="flex w-full items-start gap-2.5 rounded-xl border border-slate-100 bg-slate-50 p-2.5 text-left transition hover:border-indigo-200 hover:bg-indigo-50/30"
                >
                  <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600" />
                  <div className="min-w-0 flex-1">
                    <div className="truncate font-semibold text-slate-900">{item.business_name}</div>
                    <div className="text-[11px] text-slate-600">
                      {item.event} • <span className="font-medium">{item.status}</span>
                    </div>
                    <div className="mt-0.5 text-[10px] text-slate-400">
                      {formatShortTime(item.timestamp)}
                    </div>
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

type TrendMetric = "health" | "ctr" | "spend" | "clicks" | "conversions";

export function CampaignMonitoringPanel({
  campaign,
  isUpdatingMonitor,
  onUpdateMonitoring,
}: {
  campaign: AdCampaignWorkspace;
  isUpdatingMonitor: boolean;
  onUpdateMonitoring: (payload: { enabled: boolean; interval_minutes: number; run_now?: boolean }) => Promise<void>;
}) {
  const monitoring = campaign.monitoring ?? {
    enabled: true,
    interval_minutes: 60,
    last_checked_at: null,
    next_check_at: null,
    last_status: "Scheduled",
    checks_completed: 0,
  };
  const history: AdsMonitoringHistoryPoint[] = campaign.monitoring_history ?? [];
  const alerts: AdsMonitoringAlert[] = campaign.monitoring_alerts ?? [];

  const [trendMetric, setTrendMetric] = useState<TrendMetric>("health");
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const [controlPlatformFilter, setControlPlatformFilter] = useState<"all" | "meta" | "google" | "cross_platform">("all");
  const [controlStatusFilter, setControlStatusFilter] = useState<"all" | "fail" | "pass" | "unknown">("all");

  const controls: AdsHealthControlFinding[] = useMemo(() => {
    const raw = campaign.results_analysis?.controls ?? [];
    return raw.filter((c) => {
      const platOk = controlPlatformFilter === "all" || c.platform === controlPlatformFilter;
      const statOk = controlStatusFilter === "all" || c.status === controlStatusFilter;
      return platOk && statOk;
    });
  }, [campaign.results_analysis, controlPlatformFilter, controlStatusFilter]);

  const series = useMemo(() => {
    return history.map((pt) => {
      if (trendMetric === "health") {
        return {
          meta: pt.meta_health_score ?? 0,
          google: pt.google_health_score ?? 0,
          label: formatShortTime(pt.timestamp),
          trigger: pt.trigger,
        };
      }
      if (trendMetric === "ctr") {
        return {
          meta: pt.meta_ctr_pct,
          google: pt.google_ctr_pct,
          label: formatShortTime(pt.timestamp),
          trigger: pt.trigger,
        };
      }
      if (trendMetric === "spend") {
        return {
          meta: pt.meta_spend,
          google: pt.google_spend,
          label: formatShortTime(pt.timestamp),
          trigger: pt.trigger,
        };
      }
      if (trendMetric === "clicks") {
        return {
          meta: pt.meta_clicks,
          google: pt.google_clicks,
          label: formatShortTime(pt.timestamp),
          trigger: pt.trigger,
        };
      }
      return {
        meta: pt.meta_conversions,
        google: pt.google_conversions,
        label: formatShortTime(pt.timestamp),
        trigger: pt.trigger,
      };
    });
  }, [history, trendMetric]);

  const svgPoints = useMemo(() => {
    if (series.length === 0) return { metaPath: "", googlePath: "", coords: [] as Array<{ x: number; ym: number; yg: number }> };
    const w = 520;
    const h = 140;
    const padX = 18;
    const padY = 16;
    const maxVal = Math.max(
      ...series.map((s) => Math.max(s.meta, s.google)),
      trendMetric === "health" ? 100 : 1
    );
    const coords = series.map((s, idx) => {
      const x =
        series.length === 1
          ? w / 2
          : padX + (idx / (series.length - 1)) * (w - padX * 2);
      const ym = h - padY - (s.meta / maxVal) * (h - padY * 2);
      const yg = h - padY - (s.google / maxVal) * (h - padY * 2);
      return { x, ym, yg };
    });
    const metaPath = coords.map((c, i) => `${i === 0 ? "M" : "L"}${c.x.toFixed(1)},${c.ym.toFixed(1)}`).join(" ");
    const googlePath = coords.map((c, i) => `${i === 0 ? "M" : "L"}${c.x.toFixed(1)},${c.yg.toFixed(1)}`).join(" ");
    return { metaPath, googlePath, coords };
  }, [series, trendMetric]);

  return (
    <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
      {/* Regular Monitoring Control Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
        <div>
          <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
            <TrendingUp className="h-4 w-4 text-indigo-600" />
            Automated Ads Monitor &amp; Interactive Health Diagnostics
          </h3>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
            <span
              className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-semibold ${
                monitoring.enabled ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-600"
              }`}
            >
              {monitoring.enabled ? "Auto-Monitor ON" : "Auto-Monitor PAUSED"}
            </span>
            <span>Status: <strong>{monitoring.last_status}</strong></span>
            <span>• Checks run: <strong>{monitoring.checks_completed}</strong></span>
            <span>• Last check: <strong>{formatShortTime(monitoring.last_checked_at)}</strong></span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={monitoring.interval_minutes}
            disabled={isUpdatingMonitor}
            onChange={(e) =>
              void onUpdateMonitoring({
                enabled: monitoring.enabled,
                interval_minutes: Number(e.target.value),
                run_now: false,
              })
            }
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700"
          >
            <option value={15}>Every 15 min</option>
            <option value={60}>Every 1 hour</option>
            <option value={360}>Every 6 hours</option>
            <option value={1440}>Every 24 hours</option>
          </select>

          <button
            type="button"
            disabled={isUpdatingMonitor}
            onClick={() =>
              void onUpdateMonitoring({
                enabled: !monitoring.enabled,
                interval_minutes: monitoring.interval_minutes,
                run_now: false,
              })
            }
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            {monitoring.enabled ? <PauseCircle className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
            {monitoring.enabled ? "Pause Monitor" : "Resume Monitor"}
          </button>

          <button
            type="button"
            disabled={isUpdatingMonitor}
            onClick={() =>
              void onUpdateMonitoring({
                enabled: monitoring.enabled,
                interval_minutes: monitoring.interval_minutes,
                run_now: true,
              })
            }
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-60"
          >
            {isUpdatingMonitor ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
            Check Now
          </button>
        </div>
      </div>

      {/* Campaign Alerts Strip */}
      {alerts.length > 0 && (
        <div className="grid gap-2 sm:grid-cols-2">
          {alerts.map((al) => (
            <div
              key={al.alert_id}
              className={`flex items-start gap-2.5 rounded-xl border p-3 text-xs ${
                al.severity === "Critical"
                  ? "border-rose-200 bg-rose-50/70 text-rose-900"
                  : al.severity === "Warning"
                  ? "border-amber-200 bg-amber-50/70 text-amber-900"
                  : "border-sky-200 bg-sky-50/70 text-sky-900"
              }`}
            >
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              <div>
                <div className="font-bold">
                  [{al.category}] {al.title}
                </div>
                <div className="mt-0.5 text-[11px] opacity-90">{al.detail}</div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Health Score Rings + Interactive Time-Series Chart */}
      <div className="grid gap-4 lg:grid-cols-12">
        <div className="space-y-3 lg:col-span-4">
          {campaign.request.platforms !== "google" && (
            <HealthRing
              label="Meta Ads Health"
              score={campaign.results_analysis?.meta_health_score ?? null}
              subtitle={`Coverage: ${campaign.results_analysis?.meta_coverage_pct ?? 0}% (${campaign.results_analysis?.meta_coverage_status ?? "insufficient_evidence"})`}
              accent="#2563eb"
            />
          )}
          {campaign.request.platforms !== "meta" && (
            <HealthRing
              label="Google Ads Health"
              score={campaign.results_analysis?.google_health_score ?? null}
              subtitle={`Coverage: ${campaign.results_analysis?.google_coverage_pct ?? 0}% (${campaign.results_analysis?.google_coverage_status ?? "insufficient_evidence"})`}
              accent="#059669"
            />
          )}
        </div>

        <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-4 lg:col-span-8">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="text-xs font-bold text-slate-900">Monitoring History Trend</div>
              <div className="text-[11px] text-slate-500">
                {series.length > 0
                  ? `${series.length} recorded check(s) — hover points to inspect telemetry`
                  : "Run a monitor check or sync results to start plotting trends."}
              </div>
            </div>
            <div className="flex flex-wrap gap-1 rounded-lg bg-white p-1 text-[11px] font-semibold ring-1 ring-slate-200">
              {(
                [
                  { id: "health", label: "Health" },
                  { id: "ctr", label: "CTR%" },
                  { id: "spend", label: "Spend" },
                  { id: "clicks", label: "Clicks" },
                  { id: "conversions", label: "Conv" },
                ] as const
              ).map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setTrendMetric(m.id)}
                  className={`rounded px-2 py-0.5 ${
                    trendMetric === m.id ? "bg-indigo-600 text-white" : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>
          </div>

          {series.length > 0 ? (
            <div>
              <svg viewBox="0 0 520 140" className="h-36 w-full overflow-visible">
                <line x1="18" y1="124" x2="502" y2="124" stroke="#e2e8f0" strokeDasharray="3 3" />
                <line x1="18" y1="70" x2="502" y2="70" stroke="#e2e8f0" strokeDasharray="3 3" />
                <line x1="18" y1="16" x2="502" y2="16" stroke="#e2e8f0" strokeDasharray="3 3" />
                {campaign.request.platforms !== "google" && svgPoints.metaPath && (
                  <path d={svgPoints.metaPath} fill="none" stroke="#2563eb" strokeWidth="2.5" strokeLinecap="round" />
                )}
                {campaign.request.platforms !== "meta" && svgPoints.googlePath && (
                  <path d={svgPoints.googlePath} fill="none" stroke="#059669" strokeWidth="2.5" strokeLinecap="round" />
                )}
                {svgPoints.coords.map((pt, idx) => (
                  <g key={idx}>
                    {campaign.request.platforms !== "google" && (
                      <circle
                        cx={pt.x}
                        cy={pt.ym}
                        r={hoverIdx === idx ? 5.5 : 3.5}
                        fill="#2563eb"
                        stroke="#ffffff"
                        strokeWidth="1.5"
                      />
                    )}
                    {campaign.request.platforms !== "meta" && (
                      <circle
                        cx={pt.x}
                        cy={pt.yg}
                        r={hoverIdx === idx ? 5.5 : 3.5}
                        fill="#059669"
                        stroke="#ffffff"
                        strokeWidth="1.5"
                      />
                    )}
                    <rect
                      x={pt.x - 14}
                      y={0}
                      width={28}
                      height={140}
                      fill="transparent"
                      onMouseEnter={() => setHoverIdx(idx)}
                      onMouseLeave={() => setHoverIdx(null)}
                    />
                  </g>
                ))}
              </svg>
              <div className="mt-1 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-600">
                <div className="flex items-center gap-3">
                  {campaign.request.platforms !== "google" && (
                    <span className="inline-flex items-center gap-1 font-semibold text-blue-700">
                      <span className="h-2 w-2 rounded-full bg-blue-600" /> Meta
                    </span>
                  )}
                  {campaign.request.platforms !== "meta" && (
                    <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                      <span className="h-2 w-2 rounded-full bg-emerald-600" /> Google
                    </span>
                  )}
                </div>
                {hoverIdx !== null && series[hoverIdx] && (
                  <div className="rounded bg-slate-900 px-2 py-0.5 text-[11px] text-white">
                    {series[hoverIdx].label} ({series[hoverIdx].trigger}): Meta {series[hoverIdx].meta} • Google{" "}
                    {series[hoverIdx].google}
                  </div>
                )}
              </div>
            </div>
          ) : (
            <div className="flex h-36 items-center justify-center rounded-lg border border-dashed border-slate-200 text-xs text-slate-400">
              No monitoring snapshots yet
            </div>
          )}
        </div>
      </div>

      {/* Interactive Controls Auditor Table */}
      {(campaign.results_analysis?.controls?.length ?? 0) > 0 && (
        <div className="rounded-xl border border-slate-200 p-4">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h4 className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-slate-600">
              <ShieldAlert className="h-3.5 w-3.5 text-indigo-600" />
              Platform Audit Controls ({controls.length})
            </h4>
            <div className="flex flex-wrap gap-2 text-[11px]">
              <select
                value={controlPlatformFilter}
                onChange={(e) => setControlPlatformFilter(e.target.value as "all" | "meta" | "google" | "cross_platform")}
                className="rounded-lg border border-slate-300 bg-white px-2 py-1 font-semibold"
              >
                <option value="all">All Platforms</option>
                <option value="meta">Meta Only</option>
                <option value="google">Google Only</option>
                <option value="cross_platform">Cross-Platform</option>
              </select>
              <select
                value={controlStatusFilter}
                onChange={(e) => setControlStatusFilter(e.target.value as "all" | "fail" | "pass" | "unknown")}
                className="rounded-lg border border-slate-300 bg-white px-2 py-1 font-semibold"
              >
                <option value="all">All Statuses</option>
                <option value="fail">Failed / Needs Fix</option>
                <option value="pass">Passing</option>
                <option value="unknown">Insufficient Evidence</option>
              </select>
            </div>
          </div>

          <div className="grid gap-2 md:grid-cols-2">
            {controls.map((ctrl) => (
              <div key={ctrl.control_id} className="rounded-lg border border-slate-200 bg-slate-50/70 p-3 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-bold text-slate-900">{ctrl.title}</span>
                  <span
                    className={`rounded px-1.5 py-0.5 text-[10px] font-bold uppercase ${
                      ctrl.status === "pass"
                        ? "bg-emerald-100 text-emerald-800"
                        : ctrl.status === "fail"
                        ? "bg-rose-100 text-rose-800"
                        : "bg-slate-200 text-slate-700"
                    }`}
                  >
                    {ctrl.status} • {ctrl.severity}
                  </span>
                </div>
                <p className="mt-1 text-[11px] text-slate-600">{ctrl.observation}</p>
                <p className="mt-1 text-[11px] font-medium text-indigo-800">Fix: {ctrl.recommendation}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
