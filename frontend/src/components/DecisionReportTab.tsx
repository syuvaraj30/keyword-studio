import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileText,
  Layers,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";
import {
  computeInlineDecisionReport,
  fetchDecisionReport,
  getDecisionReportExportUrl,
} from "../api";
import type { DecisionReportData, KeywordSearchOutput } from "../types";

interface DecisionReportTabProps {
  run: KeywordSearchOutput;
  onUnauthorized: () => void;
}

export function DecisionReportTab({ run, onUnauthorized }: DecisionReportTabProps) {
  const [report, setReport] = useState<DecisionReportData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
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
            setError(err instanceof Error ? err.message : "Failed to load decision report");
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

  if (loading) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
        Building Organic vs Paid Decision Report...
      </div>
    );
  }

  if (error || !report) {
    return (
      <div className="rounded-2xl border border-rose-200 bg-rose-50 p-5 text-xs text-rose-800">
        {error || "Decision report unavailable for this run."}
      </div>
    );
  }

  const organicShare =
    report.total_keywords > 0
      ? Math.round((report.organic_keyword_count / report.total_keywords) * 100)
      : 0;
  const paidShare =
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
              Organic SEO vs Paid Search (PPC) Decision Report
            </h2>
            {report.metrics_verified ? (
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700 ring-1 ring-emerald-600/20">
                <ShieldCheck className="h-3.5 w-3.5" />
                Verified ({report.metrics_provider})
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2.5 py-0.5 text-[11px] font-semibold text-amber-800 ring-1 ring-amber-600/20">
                <AlertTriangle className="h-3.5 w-3.5" />
                AI Priority Ranking (No paid CPC provider)
              </span>
            )}
          </div>
          <p className="mt-2 text-sm leading-relaxed text-slate-700">
            {report.executive_summary}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <a
            href={getDecisionReportExportUrl(run.metadata.run_id, "csv")}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" />
            Download CSV
          </a>
          <a
            href={getDecisionReportExportUrl(run.metadata.run_id, "html")}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white shadow-xs hover:bg-indigo-700"
          >
            <FileText className="h-3.5 w-3.5" />
            Open Printable Report
          </a>
        </div>
      </div>

      {/* Organic vs Paid Split Overview */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50/50 p-4">
          <div className="text-xs font-semibold text-emerald-900">Organic SEO Coverage</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="text-2xl font-bold text-emerald-950">
              {report.organic_keyword_count}
            </span>
            <span className="text-xs text-emerald-800">
              ({organicShare}% incl. Dual)
            </span>
          </div>
          <p className="mt-1 text-[11px] text-emerald-800">
            Service pages + blog authority targets
          </p>
        </div>

        <div className="rounded-2xl border border-indigo-200 bg-indigo-50/50 p-4">
          <div className="text-xs font-semibold text-indigo-900">Paid Ads Candidates</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="text-2xl font-bold text-indigo-950">
              {report.paid_keyword_count}
            </span>
            <span className="text-xs text-indigo-800">
              ({paidShare}% incl. Dual)
            </span>
          </div>
          <p className="mt-1 text-[11px] text-indigo-800">
            High-intent immediate lead terms
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4">
          <div className="text-xs font-semibold text-slate-600">Dual Capture (SEO + Ads)</div>
          <div className="mt-1 text-2xl font-bold text-slate-900">
            {report.dual_channel_count}
          </div>
          <p className="mt-1 text-[11px] text-slate-500">
            Run Paid now while SEO ranks
          </p>
        </div>

        <div className="rounded-2xl border border-sky-200 bg-sky-50/50 p-4">
          <div className="text-xs font-semibold text-sky-900">Blog / Informational</div>
          <div className="mt-1 text-2xl font-bold text-sky-950">
            {report.blog_keyword_count}
          </div>
          <p className="mt-1 text-[11px] text-sky-800">
            Organic content only (skip ad spend)
          </p>
        </div>
      </div>

      {/* Bucket Breakdown Table */}
      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
        <div className="border-b border-slate-200 bg-slate-50 px-5 py-3.5">
          <h3 className="text-sm font-bold text-slate-900">Channel Allocation Strategy</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3">Channel Bucket</th>
                <th className="px-4 py-3">Keywords</th>
                <th className="px-4 py-3">Avg Priority</th>
                <th className="px-4 py-3">Verified Vol / CPC</th>
                <th className="px-4 py-3">Timeline</th>
                <th className="px-4 py-3">Top Keywords</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {report.buckets.map((b) => (
                <tr key={b.bucket_name} className="align-top">
                  <td className="px-4 py-3">
                    <div className="font-semibold text-slate-900">{b.bucket_name}</div>
                    <div className="mt-0.5 text-[11px] text-slate-500">{b.focus}</div>
                  </td>
                  <td className="px-4 py-3 font-semibold tabular-nums text-slate-800">
                    {b.keyword_count}
                  </td>
                  <td className="px-4 py-3 tabular-nums font-medium text-slate-700">
                    {b.avg_priority_score}/100
                  </td>
                  <td className="px-4 py-3 tabular-nums text-slate-700">
                    {b.verified_monthly_volume !== null
                      ? `${b.verified_monthly_volume.toLocaleString()} / ${
                          b.avg_verified_cpc !== null ? `$${b.avg_verified_cpc.toFixed(2)}` : "—"
                        }`
                      : "Unverified"}
                  </td>
                  <td className="px-4 py-3 text-slate-700">{b.recommended_timeline}</td>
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

      {/* Cluster-by-Cluster Verdict Matrix */}
      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
        <div className="flex items-center gap-2 border-b border-slate-200 bg-slate-50 px-5 py-3.5">
          <Layers className="h-4 w-4 text-indigo-600" />
          <h3 className="text-sm font-bold text-slate-900">
            Cluster-by-Cluster Organic vs Paid Verdict
          </h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3">Topic Cluster</th>
                <th className="px-4 py-3">Decision Verdict</th>
                <th className="px-4 py-3">Landing Page</th>
                <th className="px-4 py-3">Recommended Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {report.cluster_recommendations.map((c) => (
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
                      {c.verdict}
                    </span>
                  </td>
                  <td className="px-4 py-3 font-medium text-slate-700">
                    {c.landing_page_type}
                  </td>
                  <td className="px-4 py-3 text-slate-600">{c.recommended_action}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Action Checklist */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <h3 className="mb-3 text-sm font-bold text-slate-900">Decision Rules Checklist</h3>
        <ul className="space-y-2 text-xs text-slate-700">
          {report.decision_rules.map((rule, i) => (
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
