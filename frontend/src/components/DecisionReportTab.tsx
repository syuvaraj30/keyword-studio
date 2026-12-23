import { useEffect, useMemo, useState } from "react";
import {
  CheckCircle2,
  Download,
  FileSpreadsheet,
  FileText,
  Layers,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import {
  computeInlineDecisionReport,
  fetchDecisionReport,
  getDecisionReportExportUrl,
} from "../api";
import type {
  DecisionReportData,
  KeywordSearchOutput,
  RecommendedChannel,
} from "../types";

interface DecisionReportTabProps {
  run: KeywordSearchOutput;
  onUnauthorized: () => void;
}

interface AiBucketPresentation {
  name: string;
  focus: string;
  timeline: string;
}

const BUCKET_MAP: Record<string, AiBucketPresentation> = {
  "Organic Service Pages (SEO)": {
    name: "Core Service Pages (SEO)",
    focus: "High-intent commercial service or category pages that build compounding organic visibility.",
    timeline: "Medium to long term (3-6 months to rank and compound)",
  },
  "Dual Capture (SEO + Paid Ads)": {
    name: "Core Pillar + Conversion Targets",
    focus: "Top-priority revenue keywords ideal for primary service hubs and conversion-focused pages.",
    timeline: "Priority launch (Phase 1 core pages)",
  },
  "Paid Search Only (Google Ads)": {
    name: "High-Intent Conversion Pages",
    focus: "Bottom-funnel or urgent buyer queries best captured with dedicated conversion landing pages.",
    timeline: "Immediate page launch (Phase 1 quick wins)",
  },
  "Organic Content & Blog (SEO)": {
    name: "Informational Blog & Guides",
    focus: "Buyer questions, pricing guides, and comparisons that build topical authority and trust.",
    timeline: "Ongoing content cadence (2-5 months)",
  },
};

const CHANNEL_CLUSTER_COPY: Record<
  RecommendedChannel,
  { verdict: string; action: string }
> = {
  GOOGLE_ADS: {
    verdict: "High-Intent Conversion Page",
    action: "Build a dedicated conversion-focused landing page targeting urgent buyer intent.",
  },
  BOTH: {
    verdict: "Core Pillar + Conversion",
    action: "Create an authoritative service pillar page paired with strong conversion CTAs.",
  },
  SEO_BLOG: {
    verdict: "Blog / Guide Funnel",
    action: "Answer buyer cost, timeline, and comparison questions organically to build authority.",
  },
  SEO_SERVICE_PAGE: {
    verdict: "Core Service Page",
    action: "Target with a structured local or category service page and internal links.",
  },
};

function escapeCsvCell(val: string | number): string {
  const s = String(val);
  if (/[",\n\r]/.test(s)) {
    return `"${s.replace(/"/g, '""')}"`;
  }
  return s;
}

function escapeHtml(val: string | number): string {
  return String(val)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export function DecisionReportTab({ run, onUnauthorized }: DecisionReportTabProps) {
  const [report, setReport] = useState<DecisionReportData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    if (!run.metadata.run_id || run.keywords.length === 0) {
      setReport({
        run_id: run.metadata.run_id || "",
        business_name: run.business_name || "Workspace",
        city_region: run.localization.city_region || "—",
        country_code: run.localization.country_code || "US",
        metrics_verified: false,
        metrics_provider: "none",
        total_keywords: 0,
        organic_keyword_count: 0,
        paid_keyword_count: 0,
        dual_channel_count: 0,
        blog_keyword_count: 0,
        executive_summary: "",
        buckets: [
          { bucket_name: "Organic Service Pages (SEO)", focus: "", recommended_timeline: "", keyword_count: 0, avg_priority_score: 0, verified_monthly_volume: null, avg_verified_cpc: null, top_keywords: [] },
          { bucket_name: "Dual Capture (SEO + Paid Ads)", focus: "", recommended_timeline: "", keyword_count: 0, avg_priority_score: 0, verified_monthly_volume: null, avg_verified_cpc: null, top_keywords: [] },
          { bucket_name: "Paid Search Only (Google Ads)", focus: "", recommended_timeline: "", keyword_count: 0, avg_priority_score: 0, verified_monthly_volume: null, avg_verified_cpc: null, top_keywords: [] },
          { bucket_name: "Organic Content & Blog (SEO)", focus: "", recommended_timeline: "", keyword_count: 0, avg_priority_score: 0, verified_monthly_volume: null, avg_verified_cpc: null, top_keywords: [] },
        ],
        cluster_recommendations: [],
        decision_rules: [],
      });
      setLoading(false);
      setError(null);
      return;
    }

    setLoading(true);
    setError(null);
    void (async () => {
      try {
        const data = await fetchDecisionReport(run.metadata.run_id);
        if (!cancelled) {
          setReport(data);
        }
      } catch (err) {
        if (err instanceof Error && err.name === "UnauthorizedError") {
          onUnauthorized();
          return;
        }
        try {
          const fallback = await computeInlineDecisionReport(run);
          if (!cancelled) {
            setReport(fallback);
          }
          return;
        } catch {
          if (!cancelled) {
            setError(err instanceof Error ? err.message : "Failed to load strategy report");
          }
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [run.metadata.run_id, run.keywords, onUnauthorized]);

  const tailored = useMemo(() => {
    if (!report) return null;

    const buckets = report.buckets.map((b) => {
      const mapped = BUCKET_MAP[b.bucket_name];
      return {
        ...b,
        displayName: mapped?.name ?? b.bucket_name,
        displayFocus: mapped?.focus ?? b.focus,
        displayTimeline: mapped?.timeline ?? b.recommended_timeline,
      };
    });

    const clusterRecs = report.cluster_recommendations.map((c) => {
      const copy = CHANNEL_CLUSTER_COPY[c.recommended_channel];
      return {
        ...c,
        displayVerdict: copy?.verdict ?? c.verdict,
        displayAction: copy?.action ?? c.recommended_action,
      };
    });

    const serviceAndOrganicOnly = Math.max(0, report.organic_keyword_count - report.dual_channel_count);
    const highIntentTotal = report.paid_keyword_count;

    const summary =
      report.total_keywords === 0
        ? "No keywords analyzed yet. Start a New Keyword Research run or select a saved run to generate your tailored AI strategy report."
        : highIntentTotal > 0
        ? `Prioritize a full-funnel AI content and SEO strategy for ${report.business_name} in ${report.city_region}: launch dedicated conversion and service pages for the ${highIntentTotal} highest-intent keywords first, while building ${serviceAndOrganicOnly} service and blog authority topics to capture compounding organic search demand.`
        : `Focus on compounding organic SEO for ${report.business_name} in ${report.city_region}: build dedicated service pages for ${report.organic_keyword_count} core keywords alongside supporting informational guides.`;

    const rules = [
      `Core Service & Pillar Coverage (${report.organic_keyword_count}/${report.total_keywords} keywords): Build dedicated Service/Shop and Pillar pages first to capture compounding organic traffic.`,
      `High-Intent Conversion Targets (${report.paid_keyword_count}/${report.total_keywords} keywords): Prioritize bottom-funnel commercial and transactional queries with focused conversion landing pages and clear CTAs.`,
      `Core Pillar + Conversion Topics (${report.dual_channel_count} keywords): Anchor your primary site navigation and internal links around these highest-priority terms.`,
      `Informational & People-Also-Ask Topics (${report.blog_keyword_count} keywords): Turn buyer questions into FAQ blocks, comparison guides, and supporting blog articles.`,
    ];

    return {
      buckets,
      clusterRecs,
      summary,
      rules,
    };
  }, [report]);

  const handleDownloadCsv = () => {
    if (!report || !tailored) return;
    const safeName =
      run.business_name.toLowerCase().replace(/[^a-z0-9_-]+/g, "_").slice(0, 40) || "strategy";
    const rows: Array<Array<string | number>> = [
      ["Section", "Name", "Keywords", "Avg AI Priority", "Focus / Verdict", "Recommended Phase / Action", "Top Keywords"],
      ...tailored.buckets.map((b) => [
        "Strategy Bucket",
        b.displayName,
        b.keyword_count,
        `${b.avg_priority_score}/100`,
        b.displayFocus,
        b.displayTimeline,
        b.top_keywords.join(" | "),
      ]),
      ...tailored.clusterRecs.map((c) => [
        "Cluster Strategy",
        c.cluster_name,
        c.keyword_count,
        `${c.avg_priority_score}/100`,
        `${c.displayVerdict} (${c.landing_page_type})`,
        c.displayAction,
        c.top_keywords.join(" | "),
      ]),
    ];
    const csv = "\ufeff" + rows.map((r) => r.map(escapeCsvCell).join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${safeName}_ai_strategy_report.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  const handleOpenPrintable = () => {
    if (!report || !tailored) return;
    const html = `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>${escapeHtml(report.business_name)} — AI Keyword Strategy Report</title>
  <style>
    body { font-family: system-ui, -apple-system, sans-serif; color: #0f172a; max-width: 960px; margin: 32px auto; padding: 0 20px; line-height: 1.5; }
    h1 { font-size: 22px; margin-bottom: 6px; }
    h2 { font-size: 16px; margin-top: 28px; border-bottom: 1px solid #e2e8f0; padding-bottom: 6px; }
    .meta { color: #475569; font-size: 13px; margin-bottom: 16px; }
    .summary { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 10px; padding: 14px; font-size: 14px; }
    table { width: 100%; border-collapse: collapse; margin-top: 12px; font-size: 13px; }
    th, td { border: 1px solid #e2e8f0; padding: 8px 10px; text-align: left; vertical-align: top; }
    th { background: #f8fafc; font-size: 11px; text-transform: uppercase; letter-spacing: 0.04em; color: #475569; }
    ul { padding-left: 18px; font-size: 13px; }
    li { margin-bottom: 6px; }
  </style>
</head>
<body>
  <h1>${escapeHtml(report.business_name)} — AI Keyword &amp; Content Strategy Report</h1>
  <div class="meta">${escapeHtml(report.city_region)} (${escapeHtml(report.country_code)}) • ${report.total_keywords} AI-Analyzed Keywords • Model: ${escapeHtml(run.metadata.llm_model)}</div>
  <div class="summary">${escapeHtml(tailored.summary)}</div>
  <h2>Strategy Allocation</h2>
  <table>
    <thead><tr><th>Strategy Bucket</th><th>Keywords</th><th>Avg AI Priority</th><th>Recommended Phase</th><th>Top Keywords</th></tr></thead>
    <tbody>
      ${tailored.buckets
        .map(
          (b) =>
            `<tr><td><strong>${escapeHtml(b.displayName)}</strong><br/><small>${escapeHtml(b.displayFocus)}</small></td><td>${b.keyword_count}</td><td>${b.avg_priority_score}/100</td><td>${escapeHtml(b.displayTimeline)}</td><td>${escapeHtml(b.top_keywords.join(", "))}</td></tr>`
        )
        .join("")}
    </tbody>
  </table>
  <h2>Cluster-by-Cluster AI Strategy</h2>
  <table>
    <thead><tr><th>Topic Cluster</th><th>Recommended Focus</th><th>Landing Page</th><th>Recommended Action</th></tr></thead>
    <tbody>
      ${tailored.clusterRecs
        .map(
          (c) =>
            `<tr><td><strong>${escapeHtml(c.cluster_name)}</strong><br/><small>${c.keyword_count} kw • Priority ${c.avg_priority_score}/100</small></td><td>${escapeHtml(c.displayVerdict)}</td><td>${escapeHtml(c.landing_page_type)}</td><td>${escapeHtml(c.displayAction)}</td></tr>`
        )
        .join("")}
    </tbody>
  </table>
  <h2>AI Strategy Playbook</h2>
  <ul>${tailored.rules.map((r) => `<li>${escapeHtml(r)}</li>`).join("")}</ul>
</body>
</html>`;
    const blob = new Blob([html], { type: "text/html;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    window.open(url, "_blank", "noopener,noreferrer");
  };

  if (loading) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
        Building AI Keyword Strategy Report...
      </div>
    );
  }

  if (error || !report || !tailored) {
    return (
      <div className="rounded-2xl border border-rose-200 bg-rose-50 p-5 text-xs text-rose-800">
        {error || "Strategy report unavailable for this run."}
      </div>
    );
  }

  const organicShare =
    report.total_keywords > 0
      ? Math.round((report.organic_keyword_count / report.total_keywords) * 100)
      : 0;
  const conversionShare =
    report.total_keywords > 0
      ? Math.round((report.paid_keyword_count / report.total_keywords) * 100)
      : 0;

  return (
    <div className="space-y-6">
      {/* Report Header & Exports */}
      <div className="flex flex-wrap items-start justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="max-w-2xl">
          <div className="flex flex-wrap items-center gap-2">
            <TrendingUp className="h-4 w-4 text-indigo-600" />
            <h2 className="text-base font-bold text-slate-900">
              AI Keyword &amp; Content Strategy Report
            </h2>
            <span className="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-2.5 py-0.5 text-[11px] font-semibold text-indigo-700 ring-1 ring-indigo-600/20">
              <Sparkles className="h-3.5 w-3.5" />
              AI Priority &amp; Intent Analysis
            </span>
          </div>
          <p className="mt-2 text-sm leading-relaxed text-slate-700">
            {tailored.summary}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {run.metadata.run_id && (
            <>
              <a
                href={getDecisionReportExportUrl(run.metadata.run_id, "pdf")}
                className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white shadow-xs hover:bg-indigo-700"
              >
                <FileText className="h-3.5 w-3.5" />
                Download PDF Report
              </a>
              <a
                href={getDecisionReportExportUrl(run.metadata.run_id, "xlsx")}
                className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white shadow-xs hover:bg-emerald-700"
              >
                <FileSpreadsheet className="h-3.5 w-3.5" />
                Excel (.xlsx)
              </a>
            </>
          )}
          <button
            type="button"
            onClick={handleDownloadCsv}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" />
            Download CSV
          </button>
          <button
            type="button"
            onClick={handleOpenPrintable}
            className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white shadow-xs hover:bg-indigo-700"
          >
            <FileText className="h-3.5 w-3.5" />
            Open Printable Report
          </button>
        </div>
      </div>

      {/* Strategy Split Overview */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50/50 p-4">
          <div className="text-xs font-semibold text-emerald-900">Core Service &amp; Organic</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="text-2xl font-bold text-emerald-950">
              {report.organic_keyword_count}
            </span>
            <span className="text-xs text-emerald-800">
              ({organicShare}% incl. Pillars)
            </span>
          </div>
          <p className="mt-1 text-[11px] text-emerald-800">
            Service pages &amp; blog authority targets
          </p>
        </div>

        <div className="rounded-2xl border border-indigo-200 bg-indigo-50/50 p-4">
          <div className="text-xs font-semibold text-indigo-900">High-Intent Conversion</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="text-2xl font-bold text-indigo-950">
              {report.paid_keyword_count}
            </span>
            <span className="text-xs text-indigo-800">
              ({conversionShare}% incl. Pillars)
            </span>
          </div>
          <p className="mt-1 text-[11px] text-indigo-800">
            Bottom-funnel buyer &amp; action terms
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4">
          <div className="text-xs font-semibold text-slate-600">Core Pillar Targets</div>
          <div className="mt-1 text-2xl font-bold text-slate-900">
            {report.dual_channel_count}
          </div>
          <p className="mt-1 text-[11px] text-slate-500">
            High-value anchor topics across pages
          </p>
        </div>

        <div className="rounded-2xl border border-sky-200 bg-sky-50/50 p-4">
          <div className="text-xs font-semibold text-sky-900">Blog &amp; Informational</div>
          <div className="mt-1 text-2xl font-bold text-sky-950">
            {report.blog_keyword_count}
          </div>
          <p className="mt-1 text-[11px] text-sky-800">
            Top-of-funnel guides &amp; FAQs
          </p>
        </div>
      </div>

      {/* Bucket Breakdown Table */}
      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
        <div className="border-b border-slate-200 bg-slate-50 px-5 py-3.5">
          <h3 className="text-sm font-bold text-slate-900">Content &amp; Page Allocation Strategy</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3">Strategy Bucket</th>
                <th className="px-4 py-3">Keywords</th>
                <th className="px-4 py-3">Avg AI Priority</th>
                <th className="px-4 py-3">Recommended Phase</th>
                <th className="px-4 py-3">Top Keywords</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {tailored.buckets.map((b) => (
                <tr key={b.bucket_name} className="align-top">
                  <td className="px-4 py-3">
                    <div className="font-semibold text-slate-900">{b.displayName}</div>
                    <div className="mt-0.5 text-[11px] text-slate-500">{b.displayFocus}</div>
                  </td>
                  <td className="px-4 py-3 font-semibold tabular-nums text-slate-800">
                    {b.keyword_count}
                  </td>
                  <td className="px-4 py-3 tabular-nums font-medium text-slate-700">
                    {b.avg_priority_score}/100
                  </td>
                  <td className="px-4 py-3 text-slate-700">{b.displayTimeline}</td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap gap-1">
                      {b.top_keywords.slice(0, 4).map((kw) => (
                        <span
                          key={kw}
                          className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] text-slate-700"
                        >
                          {kw}
                        </span>
                      ))}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Cluster-by-Cluster Strategy Matrix */}
      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
        <div className="flex items-center gap-2 border-b border-slate-200 bg-slate-50 px-5 py-3.5">
          <Layers className="h-4 w-4 text-indigo-600" />
          <h3 className="text-sm font-bold text-slate-900">
            Cluster-by-Cluster AI Strategy Matrix
          </h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3">Topic Cluster</th>
                <th className="px-4 py-3">Recommended Focus</th>
                <th className="px-4 py-3">Landing Page</th>
                <th className="px-4 py-3">Recommended Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {tailored.clusterRecs.map((c) => (
                <tr key={c.cluster_name} className="align-top">
                  <td className="px-4 py-3">
                    <div className="font-semibold text-slate-900">{c.cluster_name}</div>
                    <div className="mt-0.5 text-[11px] text-slate-500">
                      {c.keyword_count} keywords • Priority {c.avg_priority_score}/100
                    </div>
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-flex rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                        c.recommended_channel === "GOOGLE_ADS"
                          ? "bg-amber-50 text-amber-800 ring-1 ring-amber-600/20"
                          : c.recommended_channel === "BOTH"
                          ? "bg-indigo-50 text-indigo-700 ring-1 ring-indigo-600/20"
                          : "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-600/20"
                      }`}
                    >
                      {c.displayVerdict}
                    </span>
                  </td>
                  <td className="px-4 py-3 font-medium text-slate-700">
                    {c.landing_page_type}
                  </td>
                  <td className="px-4 py-3 text-slate-600">{c.displayAction}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Action Checklist */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <h3 className="mb-3 text-sm font-bold text-slate-900">AI Strategy Playbook</h3>
        <ul className="space-y-2 text-xs text-slate-700">
          {tailored.rules.map((rule, i) => (
            <li key={i} className="flex items-start gap-2">
              <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600" />
              <span>{rule}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
