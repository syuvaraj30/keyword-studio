import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import {
  Activity,
  AlertTriangle,
  Bot,
  Check,
  CheckCircle2,
  ClipboardCheck,
  Copy,
  Download,
  ExternalLink,
  FileCode2,
  FileSpreadsheet,
  FileText,
  Globe,
  Loader2,
  ShieldCheck,
  Sparkles,
  Trash2,
  Wrench,
} from "lucide-react";
import {
  deleteSeoAudit,
  getSeoAuditDetail,
  getSeoAuditExportUrl,
  listSeoAudits,
  pollSeoAuditJob,
  startSeoAuditJob,
} from "../seoAuditApi";
import type {
  AuditFinding,
  AuditSeverity,
  SeoAuditJobStatus,
  SeoAuditResult,
  SeoAuditSummaryItem,
} from "../seoAuditTypes";
import type { KeywordSearchOutput } from "../types";

interface SeoAuditTabProps {
  run?: KeywordSearchOutput | null;
  onUnauthorized: () => void;
}

const SEVERITY_STYLES: Record<AuditSeverity, string> = {
  Critical: "bg-rose-50 text-rose-700 ring-rose-600/20",
  High: "bg-amber-50 text-amber-800 ring-amber-600/20",
  Medium: "bg-indigo-50 text-indigo-700 ring-indigo-600/20",
  Low: "bg-slate-100 text-slate-700 ring-slate-500/20",
  Info: "bg-sky-50 text-sky-700 ring-sky-600/20",
};

const GRADE_STYLES: Record<string, string> = {
  Excellent: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  Good: "bg-indigo-50 text-indigo-700 ring-indigo-600/20",
  "Needs Work": "bg-amber-50 text-amber-800 ring-amber-600/20",
  Critical: "bg-rose-50 text-rose-700 ring-rose-600/20",
};

const PHASES = [
  "Quick Wins (Days 1-7)",
  "High-Impact Fixes (Weeks 2-3)",
  "Content & Authority (Month 2)",
  "Monitoring & Iteration",
] as const;

export function SeoAuditTab({ run, onUnauthorized }: SeoAuditTabProps) {
  const [urlInput, setUrlInput] = useState("");
  const [maxPages, setMaxPages] = useState(10);
  const [includeAi, setIncludeAi] = useState(true);

  const [savedAudits, setSavedAudits] = useState<SeoAuditSummaryItem[]>([]);
  const [activeAudit, setActiveAudit] = useState<SeoAuditResult | null>(null);
  const [activeJob, setActiveJob] = useState<SeoAuditJobStatus | null>(null);
  const [isRunning, setIsRunning] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [subView, setSubView] = useState<"findings" | "action" | "pages" | "tech_ai" | "fixes">("findings");
  const [severityFilter, setSeverityFilter] = useState<string>("ALL");
  const [categoryFilter, setCategoryFilter] = useState<string>("ALL");
  const [completedActions, setCompletedActions] = useState<Record<string, boolean>>({});
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const loadAudits = useCallback(async () => {
    try {
      const items = await listSeoAudits(run?.metadata.run_id);
      setSavedAudits(items);
      if (items.length > 0 && !activeAudit) {
        const detail = await getSeoAuditDetail(items[0].audit_id);
        setActiveAudit(detail);
      }
    } catch (err) {
      if (err instanceof Error && err.name === "UnauthorizedError") {
        onUnauthorized();
      }
    }
  }, [run?.metadata.run_id, activeAudit, onUnauthorized]);

  useEffect(() => {
    void loadAudits();
  }, [loadAudits]);

  useEffect(() => {
    if (!activeJob || activeJob.status === "completed" || activeJob.status === "failed") {
      return;
    }
    const timer = window.setInterval(async () => {
      try {
        const updated = await pollSeoAuditJob(activeJob.job_id);
        setActiveJob(updated);
        if (updated.status === "completed" && updated.result) {
          setActiveAudit(updated.result);
          setIsRunning(false);
          setSubView("findings");
          setSeverityFilter("ALL");
          setCategoryFilter("ALL");
          void loadAudits();
        } else if (updated.status === "failed") {
          setErrorMsg(updated.error || updated.message || "SEO audit failed");
          setIsRunning(false);
        }
      } catch (err) {
        if (err instanceof Error && err.name === "UnauthorizedError") {
          onUnauthorized();
        } else {
          setErrorMsg(err instanceof Error ? err.message : "Failed polling audit status");
        }
        setIsRunning(false);
      }
    }, 900);
    return () => window.clearInterval(timer);
  }, [activeJob, loadAudits, onUnauthorized]);

  const handleStartAudit = async (e: FormEvent) => {
    e.preventDefault();
    const trimmed = urlInput.trim();
    if (!trimmed) return;
    setErrorMsg(null);
    setIsRunning(true);
    try {
      const targetKeywords = run
        ? run.keywords.filter((k) => k.is_selected).slice(0, 25).map((k) => k.keyword_text)
        : [];
      const job = await startSeoAuditJob({
        url: trimmed,
        max_pages: maxPages,
        run_id: run?.metadata.run_id || null,
        business_name: run?.business_name || null,
        target_keywords: targetKeywords,
        include_ai_synthesis: includeAi,
      });
      setActiveJob(job);
    } catch (err) {
      if (err instanceof Error && err.name === "UnauthorizedError") {
        onUnauthorized();
      } else {
        setErrorMsg(err instanceof Error ? err.message : "Could not start SEO audit");
      }
      setIsRunning(false);
    }
  };

  const handleSelectAudit = async (auditId: string) => {
    setErrorMsg(null);
    try {
      const detail = await getSeoAuditDetail(auditId);
      setActiveAudit(detail);
      setSeverityFilter("ALL");
      setCategoryFilter("ALL");
    } catch (err) {
      if (err instanceof Error && err.name === "UnauthorizedError") {
        onUnauthorized();
      } else {
        setErrorMsg(err instanceof Error ? err.message : "Failed to load audit");
      }
    }
  };

  const handleDeleteAudit = async (auditId: string) => {
    try {
      await deleteSeoAudit(auditId);
      if (activeAudit?.audit_id === auditId) {
        setActiveAudit(null);
      }
      await loadAudits();
    } catch (err) {
      if (err instanceof Error && err.name === "UnauthorizedError") {
        onUnauthorized();
      }
    }
  };

  const handleCopy = async (key: string, text: string) => {
    await navigator.clipboard.writeText(text);
    setCopiedKey(key);
    window.setTimeout(() => setCopiedKey(null), 1800);
  };

  const allFindings: AuditFinding[] = useMemo(() => {
    if (!activeAudit) return [];
    const rank: Record<AuditSeverity, number> = { Critical: 0, High: 1, Medium: 2, Low: 3, Info: 4 };
    return activeAudit.categories
      .flatMap((c) => c.findings)
      .sort((a, b) => rank[a.severity] - rank[b.severity]);
  }, [activeAudit]);

  const filteredFindings = useMemo(() => {
    return allFindings.filter((f) => {
      if (severityFilter !== "ALL" && f.severity !== severityFilter) return false;
      if (categoryFilter !== "ALL" && f.category !== categoryFilter) return false;
      return true;
    });
  }, [allFindings, severityFilter, categoryFilter]);

  const severityCounts = useMemo(() => {
    const counts: Record<AuditSeverity, number> = { Critical: 0, High: 0, Medium: 0, Low: 0, Info: 0 };
    for (const f of allFindings) {
      counts[f.severity] += 1;
    }
    return counts;
  }, [allFindings]);

  return (
    <div className="space-y-6">
      {/* Audit Launcher */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <ClipboardCheck className="h-5 w-5 text-indigo-600" />
              <h2 className="text-lg font-bold tracking-tight text-slate-900">
                Full Website SEO Audit
              </h2>
              <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-[11px] font-semibold text-indigo-700 ring-1 ring-indigo-600/20">
                7-Category + AI E-E-A-T
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-600">
              Crawls live pages, validates TLS &amp; security headers, runs 40+ deterministic on-page &amp; schema checks, audits AI search readiness (<code className="rounded bg-slate-100 px-1">/llms.txt</code> &amp; crawlers), and builds a Ready-to-Paste Fix Kit.
            </p>
          </div>
          {savedAudits.length > 0 && (
            <div className="flex items-center gap-2">
              <select
                value={activeAudit?.audit_id || ""}
                onChange={(e) => e.target.value && void handleSelectAudit(e.target.value)}
                className="rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700"
              >
                {savedAudits.map((a) => (
                  <option key={a.audit_id} value={a.audit_id}>
                    {a.domain} — {a.health_score}/100 ({a.pages_crawled} pages)
                  </option>
                ))}
              </select>
              {activeAudit && (
                <button
                  type="button"
                  title="Delete selected audit"
                  onClick={() => void handleDeleteAudit(activeAudit.audit_id)}
                  className="rounded-xl border border-slate-200 p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              )}
            </div>
          )}
        </div>

        <form onSubmit={handleStartAudit} className="flex flex-col gap-3 lg:flex-row lg:items-center">
          <div className="relative flex-1">
            <Globe className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              required
              value={urlInput}
              onChange={(e) => setUrlInput(e.target.value)}
              placeholder="Enter website URL to audit (e.g., https://example.com)"
              className="w-full rounded-xl border border-slate-300 py-2 pl-9 pr-3 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>

          <select
            value={maxPages}
            onChange={(e) => setMaxPages(Number(e.target.value))}
            aria-label="Max crawl pages"
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700"
          >
            <option value={5}>Quick Audit (5 pages)</option>
            <option value={10}>Standard Audit (10 pages)</option>
            <option value={20}>Deep Audit (20 pages)</option>
          </select>

          <label className="inline-flex cursor-pointer items-center gap-1.5 text-xs font-medium text-slate-700">
            <input
              type="checkbox"
              checked={includeAi}
              onChange={(e) => setIncludeAi(e.target.checked)}
              className="rounded border-slate-300 text-indigo-600"
            />
            AI E-E-A-T &amp; Action Plan
          </label>

          <button
            type="submit"
            disabled={isRunning || !urlInput.trim()}
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-5 py-2 text-xs font-semibold text-white shadow-xs transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isRunning ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
            {isRunning ? "Auditing Site..." : "Run SEO Audit"}
          </button>
        </form>

        {activeJob && (activeJob.status === "queued" || activeJob.status === "running") && (
          <div className="mt-4 rounded-xl border border-indigo-200 bg-indigo-50/70 p-3.5">
            <div className="mb-2 flex items-center justify-between text-xs font-medium text-indigo-950">
              <span className="flex items-center gap-2">
                <span className="h-2 w-2 animate-pulse rounded-full bg-indigo-600" />
                {activeJob.message}
              </span>
              <span className="tabular-nums text-indigo-700">{activeJob.progress}%</span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-indigo-100">
              <div
                className="h-full rounded-full bg-indigo-600 transition-all duration-300"
                style={{ width: `${activeJob.progress}%` }}
              />
            </div>
            <div className="mt-2 flex flex-wrap gap-1.5 text-[11px]">
              {[
                { id: "transport", label: "Transport & TLS" },
                { id: "discovery", label: "Robots & Sitemaps" },
                { id: "crawling", label: "Site Crawl" },
                { id: "checks", label: "On-Page & Schema" },
                { id: "ai_synthesis", label: "AI Synthesis" },
              ].map((st) => (
                <span
                  key={st.id}
                  className={`rounded-full px-2 py-0.5 ${
                    activeJob.stage === st.id
                      ? "bg-indigo-600 font-semibold text-white"
                      : "bg-indigo-100 text-indigo-700"
                  }`}
                >
                  {st.label}
                </span>
              ))}
            </div>
          </div>
        )}

        {errorMsg && (
          <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-800">
            <strong>Audit Error:</strong> {errorMsg}
          </div>
        )}
      </div>

      {/* Audit Results */}
      {activeAudit && (
        <>
          {/* Executive Score Hero */}
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="flex items-start gap-4">
                <div className="flex h-20 w-20 shrink-0 flex-col items-center justify-center rounded-2xl border-2 border-indigo-200 bg-indigo-50/70">
                  <span className="text-2xl font-extrabold tabular-nums text-indigo-950">
                    {activeAudit.health_score}
                  </span>
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-indigo-700">
                    / 100
                  </span>
                </div>
                <div className="max-w-2xl">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-lg font-bold text-slate-900">{activeAudit.domain}</h3>
                    <span
                      className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset ${
                        GRADE_STYLES[activeAudit.health_grade] || GRADE_STYLES["Needs Work"]
                      }`}
                    >
                      {activeAudit.health_grade}
                    </span>
                    <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                      {activeAudit.business_type}
                    </span>
                    <span className="text-xs text-slate-500">
                      {activeAudit.pages_crawled} page(s) crawled •{" "}
                      {activeAudit.ai_readiness.sitemap_urls_count} sitemap URL(s)
                    </span>
                  </div>
                  <p className="mt-2 text-sm leading-relaxed text-slate-700">
                    {activeAudit.executive_verdict}
                  </p>
                  <div className="mt-2.5 inline-flex items-center gap-1.5 rounded-lg bg-amber-50 px-3 py-1.5 text-xs text-amber-900">
                    <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-600" />
                    <span>
                      <strong>Biggest Lever:</strong> {activeAudit.biggest_lever}
                    </span>
                  </div>
                </div>
              </div>

              <div className="flex shrink-0 flex-wrap gap-2">
                <a
                  href={getSeoAuditExportUrl(activeAudit.audit_id, "pdf")}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white shadow-xs hover:bg-indigo-700"
                >
                  <FileText className="h-3.5 w-3.5" />
                  Download PDF Report
                </a>
                <a
                  href={getSeoAuditExportUrl(activeAudit.audit_id, "xlsx")}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white shadow-xs hover:bg-emerald-700"
                >
                  <FileSpreadsheet className="h-3.5 w-3.5" />
                  Excel (.xlsx)
                </a>
                <a
                  href={getSeoAuditExportUrl(activeAudit.audit_id, "html")}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  <FileText className="h-3.5 w-3.5" />
                  Web View (.html)
                </a>
                <a
                  href={getSeoAuditExportUrl(activeAudit.audit_id, "md")}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  <Download className="h-3.5 w-3.5" />
                  .md
                </a>
                <a
                  href={getSeoAuditExportUrl(activeAudit.audit_id, "json")}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  <Download className="h-3.5 w-3.5" />
                  JSON
                </a>
              </div>
            </div>

            {activeAudit.limitations.length > 0 && (
              <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-[11px] text-slate-600">
                {activeAudit.limitations.map((lim, i) => (
                  <p key={i}>• {lim}</p>
                ))}
              </div>
            )}
          </div>

          {/* 7-Category Weighted Scorecards */}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7">
            {activeAudit.categories.map((cat) => {
              const barColor =
                cat.score >= 85
                  ? "bg-emerald-500"
                  : cat.score >= 70
                  ? "bg-indigo-600"
                  : cat.score >= 50
                  ? "bg-amber-500"
                  : "bg-rose-500";
              const isActive = categoryFilter === cat.name && subView === "findings";
              return (
                <button
                  key={cat.key}
                  type="button"
                  onClick={() => {
                    setSubView("findings");
                    setCategoryFilter((prev) => (prev === cat.name ? "ALL" : cat.name));
                  }}
                  className={`rounded-2xl border p-3.5 text-left shadow-xs transition ${
                    isActive
                      ? "border-indigo-500 bg-indigo-50/40 ring-1 ring-indigo-500"
                      : "border-slate-200 bg-white hover:border-indigo-300"
                  }`}
                >
                  <div className="flex items-center justify-between text-[11px] font-semibold text-slate-500">
                    <span className="truncate">{cat.name}</span>
                    <span>{cat.weight}%</span>
                  </div>
                  <div className="mt-1.5 flex items-baseline justify-between">
                    <span className="text-xl font-bold tabular-nums text-slate-900">
                      {cat.score}
                    </span>
                    <span className="text-[11px] text-slate-500">
                      {cat.findings.length} issue{cat.findings.length === 1 ? "" : "s"}
                    </span>
                  </div>
                  <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                    <div className={`h-full rounded-full ${barColor}`} style={{ width: `${cat.score}%` }} />
                  </div>
                </button>
              );
            })}
          </div>

          {/* Audit Sub-Tabs */}
          <div className="flex flex-wrap gap-2">
            {[
              { id: "findings", label: `Findings (${allFindings.length})`, icon: AlertTriangle },
              { id: "action", label: `Action Plan (${activeAudit.action_plan.length})`, icon: Activity },
              { id: "pages", label: `Crawled Pages (${activeAudit.pages.length})`, icon: Globe },
              { id: "tech_ai", label: "Technical, E-E-A-T & AI", icon: Bot },
              { id: "fixes", label: `Ready-to-Paste Fix Kit (${activeAudit.fix_kit.length})`, icon: Wrench },
            ].map((tab) => {
              const Icon = tab.icon;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setSubView(tab.id as typeof subView)}
                  className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold transition ${
                    subView === tab.id
                      ? "bg-slate-900 text-white"
                      : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {tab.label}
                </button>
              );
            })}
          </div>

          {/* 1. Findings View */}
          {subView === "findings" && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-3.5 shadow-xs">
                <div className="flex flex-wrap gap-1.5">
                  <button
                    type="button"
                    onClick={() => setSeverityFilter("ALL")}
                    className={`rounded-lg px-2.5 py-1 text-xs font-semibold ${
                      severityFilter === "ALL"
                        ? "bg-slate-900 text-white"
                        : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                    }`}
                  >
                    All ({allFindings.length})
                  </button>
                  {(["Critical", "High", "Medium", "Low", "Info"] as AuditSeverity[]).map((sev) => (
                    <button
                      key={sev}
                      type="button"
                      onClick={() => setSeverityFilter(sev)}
                      className={`rounded-lg px-2.5 py-1 text-xs font-semibold ${
                        severityFilter === sev
                          ? "bg-indigo-600 text-white"
                          : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                      }`}
                    >
                      {sev} ({severityCounts[sev]})
                    </button>
                  ))}
                </div>

                <select
                  value={categoryFilter}
                  onChange={(e) => setCategoryFilter(e.target.value)}
                  className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700"
                >
                  <option value="ALL">All Categories</option>
                  {activeAudit.categories.map((c) => (
                    <option key={c.key} value={c.name}>
                      {c.name} ({c.findings.length})
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-3">
                {filteredFindings.map((f, idx) => (
                  <div
                    key={`${f.id}-${idx}`}
                    className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs text-xs"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span
                          className={`inline-flex rounded-full px-2.5 py-0.5 text-[11px] font-bold ring-1 ring-inset ${
                            SEVERITY_STYLES[f.severity]
                          }`}
                        >
                          {f.severity}
                        </span>
                        <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                          {f.category}
                        </span>
                        <h4 className="text-sm font-bold text-slate-900">{f.title}</h4>
                      </div>
                      <div className="flex items-center gap-1.5 text-[11px] text-slate-500">
                        <span className="rounded bg-slate-50 px-2 py-0.5 ring-1 ring-slate-200">
                          {f.surface}
                        </span>
                        <span className="rounded bg-slate-50 px-2 py-0.5 ring-1 ring-slate-200">
                          Effort: {f.effort}
                        </span>
                      </div>
                    </div>
                    <p className="mt-2 text-slate-600">{f.description}</p>
                    <p className="mt-1.5 text-slate-800">
                      <strong className="text-indigo-700">Fix:</strong> {f.recommendation}
                    </p>
                    {f.evidence && (
                      <p className="mt-1 font-mono text-[11px] text-slate-500">
                        Evidence: {f.evidence}
                      </p>
                    )}
                    {f.affected_urls.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {f.affected_urls.map((u) => (
                          <a
                            key={u}
                            href={u}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 rounded bg-slate-50 px-2 py-0.5 font-mono text-[10px] text-indigo-600 ring-1 ring-slate-200 hover:underline"
                          >
                            {u} <ExternalLink className="h-2.5 w-2.5" />
                          </a>
                        ))}
                      </div>
                    )}
                    {f.verify_check && (
                      <p className="mt-2 text-[11px] text-emerald-700">
                        <strong>Verify:</strong> {f.verify_check}
                      </p>
                    )}
                  </div>
                ))}
                {filteredFindings.length === 0 && (
                  <div className="rounded-2xl border border-emerald-200 bg-emerald-50/50 p-6 text-center text-xs font-medium text-emerald-800">
                    No issues match this filter.
                  </div>
                )}
              </div>
            </div>
          )}

          {/* 2. Action Plan View */}
          {subView === "action" && (
            <div className="space-y-4">
              {PHASES.map((phase) => {
                const items = activeAudit.action_plan.filter((a) => a.phase === phase);
                if (items.length === 0) return null;
                return (
                  <div
                    key={phase}
                    className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs"
                  >
                    <h4 className="mb-3 text-sm font-bold text-slate-900">{phase}</h4>
                    <div className="space-y-2.5">
                      {items.map((item, idx) => {
                        const key = `${phase}-${idx}-${item.title}`;
                        const done = Boolean(completedActions[key]);
                        return (
                          <label
                            key={key}
                            className={`flex cursor-pointer items-start gap-3 rounded-xl border p-3 text-xs transition ${
                              done
                                ? "border-emerald-200 bg-emerald-50/40 opacity-75"
                                : "border-slate-200 bg-slate-50/50 hover:border-indigo-200"
                            }`}
                          >
                            <input
                              type="checkbox"
                              checked={done}
                              onChange={(e) =>
                                setCompletedActions((prev) => ({ ...prev, [key]: e.target.checked }))
                              }
                              className="mt-0.5 h-4 w-4 rounded border-slate-300 text-indigo-600"
                            />
                            <div className="min-w-0 flex-1">
                              <div className="flex flex-wrap items-center gap-2">
                                <span
                                  className={`rounded-full px-2 py-0.5 text-[10px] font-bold ring-1 ring-inset ${
                                    SEVERITY_STYLES[item.priority]
                                  }`}
                                >
                                  {item.priority}
                                </span>
                                <span className={`font-bold text-slate-900 ${done ? "line-through" : ""}`}>
                                  {item.title}
                                </span>
                                <span className="text-[11px] text-slate-500">
                                  {item.surface} • Effort: {item.effort} • Impact: {item.impact}
                                </span>
                              </div>
                              <p className="mt-1 text-slate-700">{item.action}</p>
                              <p className="mt-1 text-[11px] text-emerald-700">
                                <strong>Verify:</strong> {item.verify_check}
                              </p>
                            </div>
                          </label>
                        );
                      })}
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {/* 3. Crawled Pages Table */}
          {subView === "pages" && (
            <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Page URL</th>
                      <th className="px-3 py-3">HTTP</th>
                      <th className="px-3 py-3">Title (30–60)</th>
                      <th className="px-3 py-3">Meta Desc</th>
                      <th className="px-3 py-3">H1</th>
                      <th className="px-3 py-3">Words</th>
                      <th className="px-3 py-3">Schema</th>
                      <th className="px-3 py-3">Miss Alt</th>
                      <th className="px-3 py-3">TTFB</th>
                      <th className="px-4 py-3">Page Issues</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {activeAudit.pages.map((p) => (
                      <tr key={p.url} className="align-top hover:bg-slate-50/70">
                        <td className="max-w-[220px] px-4 py-3">
                          <a
                            href={p.url}
                            target="_blank"
                            rel="noreferrer"
                            className="break-all font-mono text-[11px] font-medium text-indigo-600 hover:underline"
                          >
                            {p.url}
                          </a>
                        </td>
                        <td className="px-3 py-3 font-semibold tabular-nums">
                          <span className={p.status_code && p.status_code < 300 ? "text-emerald-700" : "text-rose-600"}>
                            {p.status_code ?? "—"}
                          </span>
                        </td>
                        <td className="max-w-[200px] px-3 py-3">
                          <div className="truncate font-medium text-slate-800">{p.title || "—"}</div>
                          <div
                            className={`text-[10px] tabular-nums ${
                              p.title_length >= 30 && p.title_length <= 60
                                ? "text-emerald-700"
                                : "text-amber-700"
                            }`}
                          >
                            {p.title_length} chars
                          </div>
                        </td>
                        <td className="px-3 py-3 tabular-nums">
                          <span
                            className={
                              p.meta_description_length >= 120 && p.meta_description_length <= 160
                                ? "text-emerald-700"
                                : "text-amber-700"
                            }
                          >
                            {p.meta_description_length} chars
                          </span>
                        </td>
                        <td className="px-3 py-3 tabular-nums">{p.h1_count}</td>
                        <td className="px-3 py-3 tabular-nums">{p.word_count}</td>
                        <td className="px-3 py-3">
                          {p.schema_types.length > 0 ? p.schema_types.join(", ") : "None"}
                        </td>
                        <td className="px-3 py-3 tabular-nums">
                          <span className={p.images_missing_alt > 0 ? "font-semibold text-amber-700" : "text-slate-600"}>
                            {p.images_missing_alt}/{p.images_total}
                          </span>
                        </td>
                        <td className="px-3 py-3 tabular-nums text-slate-600">
                          {p.response_time_ms !== null ? `${p.response_time_ms} ms` : "—"}
                        </td>
                        <td className="px-4 py-3">
                          {p.top_issues.length > 0 ? (
                            <div className="flex flex-wrap gap-1">
                              {p.top_issues.map((iss) => (
                                <span
                                  key={iss}
                                  className="rounded bg-amber-50 px-1.5 py-0.5 text-[10px] font-medium text-amber-800"
                                >
                                  {iss}
                                </span>
                              ))}
                            </div>
                          ) : (
                            <span className="text-emerald-700">Clean</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* 4. Technical, E-E-A-T & AI Readiness */}
          {subView === "tech_ai" && (
            <div className="grid gap-5 lg:grid-cols-2">
              {/* E-E-A-T Card */}
              <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs text-xs">
                <div className="mb-3 flex items-center justify-between">
                  <h4 className="text-sm font-bold text-slate-900">E-E-A-T Assessment</h4>
                  <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 font-bold text-indigo-700">
                    Overall {activeAudit.eeat.overall_eeat}/100
                  </span>
                </div>
                <div className="space-y-2.5">
                  {[
                    { label: "Experience (20%)", val: activeAudit.eeat.experience },
                    { label: "Expertise (25%)", val: activeAudit.eeat.expertise },
                    { label: "Authoritativeness (25%)", val: activeAudit.eeat.authoritativeness },
                    { label: "Trustworthiness (30%)", val: activeAudit.eeat.trustworthiness },
                  ].map((row) => (
                    <div key={row.label}>
                      <div className="mb-1 flex justify-between font-medium text-slate-700">
                        <span>{row.label}</span>
                        <span>{row.val}/100</span>
                      </div>
                      <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                        <div className="h-full rounded-full bg-indigo-600" style={{ width: `${row.val}%` }} />
                      </div>
                    </div>
                  ))}
                </div>
                <div className="mt-4 grid gap-3 sm:grid-cols-2">
                  <div>
                    <div className="mb-1 font-semibold text-emerald-800">Signals Found</div>
                    <ul className="space-y-1 text-slate-700">
                      {activeAudit.eeat.signals_found.map((s, i) => (
                        <li key={i} className="flex items-start gap-1.5">
                          <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600" />
                          <span>{s}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                  <div>
                    <div className="mb-1 font-semibold text-amber-800">Gaps</div>
                    <ul className="space-y-1 text-slate-700">
                      {activeAudit.eeat.gaps.map((g, i) => (
                        <li key={i} className="flex items-start gap-1.5">
                          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
                          <span>{g}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              </section>

              {/* Transport & Security Headers */}
              <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs text-xs">
                <div className="mb-3 flex items-center gap-2">
                  <ShieldCheck className="h-4 w-4 text-emerald-600" />
                  <h4 className="text-sm font-bold text-slate-900">Transport, TLS &amp; Security Headers</h4>
                </div>
                <div className="grid grid-cols-2 gap-2.5">
                  {[
                    { label: "HTTPS Enforced", ok: activeAudit.transport.https_enforced },
                    { label: "Valid TLS Cert", ok: activeAudit.transport.tls_valid },
                    { label: "HTTP → HTTPS Redirect", ok: activeAudit.transport.http_redirects_to_https },
                    { label: "www / apex Canonical", ok: activeAudit.transport.www_canonical_consistent },
                    { label: "HSTS Header", ok: activeAudit.transport.hsts_present },
                    { label: "CSP Header", ok: activeAudit.transport.csp_present },
                    { label: "X-Content-Type-Options", ok: activeAudit.transport.x_content_type_options_ok },
                    { label: "Frame Protection", ok: activeAudit.transport.frame_protection_ok },
                  ].map((item) => (
                    <div
                      key={item.label}
                      className="flex items-center justify-between rounded-xl border border-slate-200 px-3 py-2"
                    >
                      <span className="text-slate-700">{item.label}</span>
                      <span
                        className={`font-semibold ${
                          item.ok === true
                            ? "text-emerald-700"
                            : item.ok === false
                            ? "text-rose-600"
                            : "text-slate-400"
                        }`}
                      >
                        {item.ok === true ? "Pass" : item.ok === false ? "Missing" : "N/A"}
                      </span>
                    </div>
                  ))}
                </div>
                {activeAudit.transport.tls_protocol && (
                  <p className="mt-3 text-[11px] text-slate-500">
                    Protocol: <strong>{activeAudit.transport.tls_protocol}</strong>
                    {activeAudit.transport.tls_days_until_expiry !== null &&
                      ` • Expires in ${activeAudit.transport.tls_days_until_expiry} days`}
                  </p>
                )}
              </section>

              {/* AI Search Readiness & Crawler Matrix */}
              <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs text-xs">
                <div className="mb-3 flex items-center gap-2">
                  <Bot className="h-4 w-4 text-indigo-600" />
                  <h4 className="text-sm font-bold text-slate-900">AI Search &amp; Agent Readiness</h4>
                </div>
                <div className="mb-3 flex flex-wrap gap-2">
                  <span className={`rounded-lg px-2.5 py-1 font-medium ${activeAudit.ai_readiness.robots_txt_present ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-700"}`}>
                    robots.txt: {activeAudit.ai_readiness.robots_txt_present ? "Present" : "Missing"}
                  </span>
                  <span className={`rounded-lg px-2.5 py-1 font-medium ${activeAudit.ai_readiness.sitemap_present ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-800"}`}>
                    Sitemap: {activeAudit.ai_readiness.sitemap_present ? `${activeAudit.ai_readiness.sitemap_urls_count} URLs` : "Missing"}
                  </span>
                  <span className={`rounded-lg px-2.5 py-1 font-medium ${activeAudit.ai_readiness.llms_txt_present ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-800"}`}>
                    /llms.txt: {activeAudit.ai_readiness.llms_txt_present ? "Present" : "Missing"}
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  {Object.entries(activeAudit.ai_readiness.ai_crawlers).map(([bot, status]) => (
                    <div key={bot} className="flex items-center justify-between rounded-lg bg-slate-50 px-2.5 py-1.5">
                      <span className="font-mono text-[11px] text-slate-800">{bot}</span>
                      <span
                        className={`text-[11px] font-semibold ${
                          status.includes("Blocked") ? "text-rose-600" : "text-emerald-700"
                        }`}
                      >
                        {status}
                      </span>
                    </div>
                  ))}
                </div>
                {activeAudit.ai_readiness.citability_notes.length > 0 && (
                  <ul className="mt-3 space-y-1 text-slate-600">
                    {activeAudit.ai_readiness.citability_notes.map((n, i) => (
                      <li key={i}>• {n}</li>
                    ))}
                  </ul>
                )}
              </section>

              {/* Keyword Alignment (when run is active) */}
              <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs text-xs">
                <h4 className="mb-3 text-sm font-bold text-slate-900">Target Keyword Alignment</h4>
                {activeAudit.keyword_alignment.matched_keywords.length === 0 &&
                activeAudit.keyword_alignment.missing_keywords.length === 0 ? (
                  <p className="text-slate-500">
                    Run this audit from an active Keyword Research session with selected keywords to see which target keywords appear on your crawled pages vs missing opportunities.
                  </p>
                ) : (
                  <div className="space-y-3">
                    {activeAudit.keyword_alignment.recommendations.map((rec, i) => (
                      <p key={i} className="text-slate-700">{rec}</p>
                    ))}
                    <div>
                      <div className="mb-1 font-semibold text-emerald-800">
                        Covered ({activeAudit.keyword_alignment.matched_keywords.length})
                      </div>
                      <div className="flex flex-wrap gap-1">
                        {activeAudit.keyword_alignment.matched_keywords.slice(0, 12).map((kw) => (
                          <span key={kw} className="rounded bg-emerald-50 px-2 py-0.5 text-[11px] text-emerald-800">
                            {kw}
                          </span>
                        ))}
                      </div>
                    </div>
                    <div>
                      <div className="mb-1 font-semibold text-amber-800">
                        Missing From Crawled Pages ({activeAudit.keyword_alignment.missing_keywords.length})
                      </div>
                      <div className="flex flex-wrap gap-1">
                        {activeAudit.keyword_alignment.missing_keywords.slice(0, 12).map((kw) => (
                          <span key={kw} className="rounded bg-amber-50 px-2 py-0.5 text-[11px] text-amber-900">
                            {kw}
                          </span>
                        ))}
                      </div>
                    </div>
                  </div>
                )}
              </section>
            </div>
          )}

          {/* 5. Ready-to-Paste Fix Kit */}
          {subView === "fixes" && (
            <div className="space-y-4">
              {activeAudit.fix_kit.map((kit) => (
                <div
                  key={kit.filename}
                  className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-4 py-3">
                    <div className="flex items-center gap-2">
                      <FileCode2 className="h-4 w-4 text-indigo-600" />
                      <div>
                        <div className="text-xs font-bold text-slate-900">{kit.title}</div>
                        <div className="text-[11px] text-slate-500">
                          {kit.filename} • Target: {kit.target}
                        </div>
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => void handleCopy(kit.filename, kit.content)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                    >
                      {copiedKey === kit.filename ? (
                        <>
                          <Check className="h-3.5 w-3.5 text-emerald-600" /> Copied
                        </>
                      ) : (
                        <>
                          <Copy className="h-3.5 w-3.5" /> Copy
                        </>
                      )}
                    </button>
                  </div>
                  <pre className="max-h-72 overflow-auto bg-slate-950 p-4 font-mono text-[11px] leading-relaxed text-slate-100">
                    {kit.content}
                  </pre>
                </div>
              ))}
              {activeAudit.fix_kit.length === 0 && (
                <div className="rounded-2xl border border-emerald-200 bg-emerald-50/50 p-6 text-center text-xs font-medium text-emerald-800">
                  No urgent fix-kit files required — core schema, robots.txt, llms.txt, and metadata checks passed cleanly.
                </div>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
