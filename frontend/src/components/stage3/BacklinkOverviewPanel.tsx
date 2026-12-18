import {
  Activity,
  AlertTriangle,
  Award,
  CheckCircle2,
  Download,
  FileText,
  Globe,
  Link2,
  Send,
  ShieldCheck,
  Sparkles,
  XCircle,
} from "lucide-react";
import { getStage3ExportUrl } from "../../stage3Api";
import type { CampaignWorkspaceState } from "../../stage3Types";

interface BacklinkOverviewPanelProps {
  workspace: CampaignWorkspaceState;
  onNavigateModule: (mod: string) => void;
}

export function BacklinkOverviewPanel({
  workspace,
  onNavigateModule,
}: BacklinkOverviewPanelProps) {
  const { campaign, summary } = workspace;

  const progressSteps = [
    { label: "1. Business Profile", done: Boolean(campaign.seo_positioning_summary), mod: "business" },
    { label: "2. Prospects Found", done: summary.total_prospects > 0, mod: "discovery" },
    { label: "3. Quality Scored", done: workspace.prospects.some((p) => p.assessment !== null), mod: "assessment" },
    { label: "4. Anchors Planned", done: workspace.anchors.length > 0, mod: "anchors" },
    { label: "5. Content Kits Built", done: summary.ai_content_kits_generated > 0, mod: "content" },
    { label: "6. Backlinks Verified", done: summary.verified_backlinks > 0, mod: "verification" },
  ];
  const completedSteps = progressSteps.filter((s) => s.done).length;

  const kpis = [
    { label: "Total Prospects", value: summary.total_prospects, icon: Globe, tone: "text-slate-900", mod: "discovery" },
    { label: "Qualified Prospects", value: summary.qualified_prospects, icon: CheckCircle2, tone: "text-indigo-700", mod: "assessment" },
    { label: "AI Content Kits", value: summary.ai_content_kits_generated, icon: FileText, tone: "text-sky-700", mod: "content" },
    { label: "Outreach Campaigns", value: summary.outreach_campaigns_active, icon: Send, tone: "text-purple-700", mod: "outreach" },
    { label: "Published Backlinks", value: summary.published_backlinks, icon: Link2, tone: "text-amber-700", mod: "outreach" },
    { label: "Verified Backlinks", value: summary.verified_backlinks, icon: ShieldCheck, tone: "text-emerald-700", mod: "verification" },
    { label: "Lost Backlinks", value: summary.lost_backlinks, icon: XCircle, tone: "text-rose-700", mod: "monitoring" },
    { label: "Avg Score (DEMO / AI)", value: `${summary.avg_opportunity_score}/100`, icon: Award, tone: "text-indigo-700", mod: "assessment" },
  ];

  const maxQuality = Math.max(1, ...summary.quality_chart.map((c) => c.count));
  const maxCategory = Math.max(1, ...summary.category_chart.map((c) => c.count));
  const maxStatus = Math.max(1, ...summary.status_chart.map((c) => c.count));

  return (
    <div className="space-y-6">
      {/* Data Provenance & Demo Banner */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50/80 px-4 py-3 text-xs text-amber-950">
        <div className="flex items-start gap-2">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
          <div>
            <strong>{campaign.is_demo ? "DEMO CLIENT MODE ACTIVE" : "DEMO / AI-ESTIMATED SCORING"}:</strong>{" "}
            Quality scores, opportunity scores, and AI-suggested prospects are illustrative estimates
            using Gemini AI (no paid Ahrefs/Semrush/DataForSEO calls). Verified backlinks reflect real HTTP &amp; HTML checks.
          </div>
        </div>
        <div className="flex shrink-0 gap-2">
          <a
            href={getStage3ExportUrl(campaign.campaign_id, "report_csv")}
            className="inline-flex items-center gap-1 rounded-lg border border-amber-300 bg-white px-2.5 py-1.5 font-semibold text-amber-950 hover:bg-amber-50"
          >
            <Download className="h-3.5 w-3.5" /> CSV Report
          </a>
          <a
            href={getStage3ExportUrl(campaign.campaign_id, "report_html")}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-2.5 py-1.5 font-semibold text-white hover:bg-slate-800"
          >
            <Sparkles className="h-3.5 w-3.5" /> Printable Report
          </a>
        </div>
      </div>

      {/* Campaign Progress */}
      <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
        <div className="mb-2.5 flex items-center justify-between text-xs">
          <span className="font-bold text-slate-900">
            Campaign Acquisition Progress ({completedSteps}/{progressSteps.length} stages active)
          </span>
          <span className="font-semibold text-indigo-700">
            {Math.round((completedSteps / progressSteps.length) * 100)}%
          </span>
        </div>
        <div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-6">
          {progressSteps.map((step) => (
            <button
              key={step.label}
              type="button"
              onClick={() => onNavigateModule(step.mod)}
              className={`rounded-xl border px-3 py-2 text-left text-[11px] font-semibold transition ${
                step.done
                  ? "border-emerald-200 bg-emerald-50 text-emerald-900 hover:bg-emerald-100"
                  : "border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100"
              }`}
            >
              {step.label}
            </button>
          ))}
        </div>
      </div>

      {/* 8 KPI Cards */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {kpis.map((kpi) => {
          const Icon = kpi.icon;
          return (
            <button
              key={kpi.label}
              type="button"
              onClick={() => onNavigateModule(kpi.mod)}
              className="rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-xs transition hover:border-indigo-300"
            >
              <div className="flex items-center justify-between text-xs font-medium text-slate-500">
                <span>{kpi.label}</span>
                <Icon className="h-4 w-4 text-slate-400" />
              </div>
              <div className={`mt-1.5 text-2xl font-bold tabular-nums ${kpi.tone}`}>
                {kpi.value}
              </div>
            </button>
          );
        })}
      </div>

      {/* Charts Grid */}
      <div className="grid gap-5 lg:grid-cols-3">
        {/* Prospect Quality Chart */}
        <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
          <h3 className="mb-3 text-xs font-bold uppercase tracking-wider text-slate-500">
            Prospect Quality Tiers (DEMO / AI)
          </h3>
          <div className="space-y-2.5 text-xs">
            {summary.quality_chart.map((bar) => (
              <div key={bar.label}>
                <div className="mb-1 flex justify-between font-medium text-slate-700">
                  <span>{bar.label}</span>
                  <span>{bar.count}</span>
                </div>
                <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                  <div
                    className="h-full rounded-full bg-indigo-600"
                    style={{ width: `${Math.round((bar.count / maxQuality) * 100)}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </section>

        {/* Opportunity Category Chart */}
        <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
          <h3 className="mb-3 text-xs font-bold uppercase tracking-wider text-slate-500">
            Opportunity Categories
          </h3>
          <div className="space-y-2.5 text-xs">
            {summary.category_chart.slice(0, 6).map((bar) => (
              <div key={bar.label}>
                <div className="mb-1 flex justify-between font-medium text-slate-700">
                  <span className="truncate pr-2">{bar.label}</span>
                  <span>{bar.count}</span>
                </div>
                <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                  <div
                    className="h-full rounded-full bg-emerald-600"
                    style={{ width: `${Math.round((bar.count / maxCategory) * 100)}%` }}
                  />
                </div>
              </div>
            ))}
            {summary.category_chart.length === 0 && (
              <p className="text-slate-400">Run Opportunity Discovery to populate categories.</p>
            )}
          </div>
        </section>

        {/* Backlink Status Chart */}
        <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
          <h3 className="mb-3 text-xs font-bold uppercase tracking-wider text-slate-500">
            Backlink Verification Status
          </h3>
          <div className="space-y-2.5 text-xs">
            {summary.status_chart.map((bar) => (
              <div key={bar.label}>
                <div className="mb-1 flex justify-between font-medium text-slate-700">
                  <span>{bar.label}</span>
                  <span>{bar.count}</span>
                </div>
                <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                  <div
                    className="h-full rounded-full bg-sky-600"
                    style={{ width: `${Math.round((bar.count / maxStatus) * 100)}%` }}
                  />
                </div>
              </div>
            ))}
            {summary.status_chart.length === 0 && (
              <p className="text-slate-400">Submit a published URL in Verification to track status.</p>
            )}
          </div>
        </section>
      </div>

      {/* Recent Activity */}
      <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
        <div className="mb-2.5 flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-500">
          <Activity className="h-4 w-4 text-indigo-600" />
          Recent Campaign Activity
        </div>
        {summary.recent_activities.length > 0 ? (
          <ul className="space-y-1.5 text-xs text-slate-700">
            {summary.recent_activities.map((act, i) => (
              <li key={i} className="rounded-lg bg-slate-50 px-3 py-1.5 font-mono text-[11px]">
                {act}
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-xs text-slate-500">
            Activities will log automatically as you assess prospects, generate content, publish, and verify backlinks.
          </p>
        )}
      </section>
    </div>
  );
}
