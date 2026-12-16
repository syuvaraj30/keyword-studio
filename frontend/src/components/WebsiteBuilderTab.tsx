import { useEffect, useMemo, useState, type FormEvent } from "react";
import {
  AlertTriangle,
  Code2,
  Download,
  ExternalLink,
  Globe,
  Monitor,
  Phone,
  ShieldCheck,
  Smartphone,
  Sparkles,
} from "lucide-react";
import {
  fetchWebsiteDetail,
  generateWebsite,
  getWebsiteZipUrl,
  listWebsites,
} from "../api";
import type {
  KeywordSearchOutput,
  ValidatedWebsitePage,
  WebsiteBuildOutput,
  WebsiteSummaryItem,
} from "../types";

interface WebsiteBuilderTabProps {
  run: KeywordSearchOutput;
  onUnauthorized: () => void;
}

export function WebsiteBuilderTab({ run, onUnauthorized }: WebsiteBuilderTabProps) {
  const eligibleKeywords = useMemo(
    () =>
      run.keywords.filter(
        (k) =>
          k.is_selected &&
          (k.recommended_channel === "SEO_SERVICE_PAGE" || k.recommended_channel === "BOTH")
      ),
    [run.keywords]
  );

  const defaultServices = useMemo(() => {
    const ignored = /brand|reputation|guide|cost|pricing|informational|faq|question/i;
    const svcClusters = run.clusters
      .filter(
        (c) =>
          (c.recommended_channel === "SEO_SERVICE_PAGE" || c.recommended_channel === "BOTH") &&
          !ignored.test(c.cluster_name)
      )
      .map((c) => c.cluster_name);
    const fallbackClusters = run.clusters
      .filter((c) => !ignored.test(c.cluster_name))
      .map((c) => c.cluster_name);
    const list =
      svcClusters.length > 0
        ? svcClusters
        : fallbackClusters.length > 0
        ? fallbackClusters
        : run.clusters.map((c) => c.cluster_name);
    return Array.from(new Set(list)).slice(0, 5).join(", ");
  }, [run.clusters]);

  const [servicesText, setServicesText] = useState(defaultServices);
  const [clientPhone, setClientPhone] = useState("+91-98400-00000");
  const [targetAudience, setTargetAudience] = useState(
    `Homeowners and commercial buyers in ${run.localization.city_region}`
  );
  const [businessDescription, setBusinessDescription] = useState(
    run.strategy_summary.rationale ||
      `${run.business_name} serves clients in ${run.localization.city_region} with specialized services.`
  );

  const [savedWebsites, setSavedWebsites] = useState<WebsiteSummaryItem[]>([]);
  const [activeWebsite, setActiveWebsite] = useState<WebsiteBuildOutput | null>(null);
  const [activePageId, setActivePageId] = useState<string | null>(null);
  const [previewMode, setPreviewMode] = useState<"desktop" | "mobile" | "html">("desktop");
  const [isBuilding, setIsBuilding] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    setServicesText(defaultServices);
  }, [defaultServices]);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const items = await listWebsites(run.metadata.run_id);
        if (cancelled) return;
        setSavedWebsites(items);
        if (items.length > 0) {
          const full = await fetchWebsiteDetail(items[0].website_id);
          if (!cancelled) {
            setActiveWebsite(full);
            setActivePageId(full.pages[0]?.page_id || null);
          }
        } else {
          setActiveWebsite(null);
          setActivePageId(null);
        }
      } catch (err) {
        if (err instanceof Error && err.name === "UnauthorizedError") {
          onUnauthorized();
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [run.metadata.run_id, onUnauthorized]);

  const activePage: ValidatedWebsitePage | null = useMemo(() => {
    if (!activeWebsite || activeWebsite.pages.length === 0) return null;
    return (
      activeWebsite.pages.find((p) => p.page_id === activePageId) || activeWebsite.pages[0]
    );
  }, [activeWebsite, activePageId]);

  const handleGenerate = async (e: FormEvent) => {
    e.preventDefault();
    setIsBuilding(true);
    setErrorMessage(null);

    const services = servicesText
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);

    try {
      const result = await generateWebsite({
        run_id: run.metadata.run_id,
        business_name: run.business_name,
        business_description: businessDescription.trim(),
        services,
        location_city_region: run.localization.city_region,
        target_audience: targetAudience.trim(),
        client_phone: clientPhone.trim(),
        language_code: run.localization.language_code,
        keywords: eligibleKeywords.map((k) => ({
          keyword_id: k.keyword_id,
          keyword_text: k.keyword_text,
          keyword_cluster: k.cluster_name,
          search_intent: k.search_intent,
          recommended_channel: k.recommended_channel,
          is_selected: k.is_selected,
        })),
      });
      setActiveWebsite(result);
      setActivePageId(result.pages[0]?.page_id || null);
      const refreshed = await listWebsites(run.metadata.run_id);
      setSavedWebsites(refreshed);
    } catch (err) {
      if (err instanceof Error && err.name === "UnauthorizedError") {
        onUnauthorized();
        return;
      }
      setErrorMessage(err instanceof Error ? err.message : "Failed to build website");
    } finally {
      setIsBuilding(false);
    }
  };

  const handleSelectWebsite = async (websiteId: string) => {
    try {
      const full = await fetchWebsiteDetail(websiteId);
      setActiveWebsite(full);
      setActivePageId(full.pages[0]?.page_id || null);
    } catch (err) {
      if (err instanceof Error && err.name === "UnauthorizedError") {
        onUnauthorized();
      }
    }
  };

  return (
    <div className="space-y-6">
      {/* Stage 2 Intake Form */}
      <form
        onSubmit={handleGenerate}
        className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs"
      >
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-base font-bold text-slate-900">
              <Globe className="h-4 w-4 text-indigo-600" />
              Stage 2: Multi-Page Website Builder (`CUSTOM_BUILDER`)
            </h2>
            <p className="mt-1 text-xs text-slate-600">
              Uses{" "}
              <strong className="font-semibold text-slate-800">
                {eligibleKeywords.length} selected keywords
              </strong>{" "}
              (`SEO_SERVICE_PAGE` / `BOTH`) from Stage 1 to generate &amp; publish HOME, dedicated
              SERVICE pages, ABOUT, CONTACT, and PRIVACY_POLICY pages.
            </p>
          </div>
          {savedWebsites.length > 0 && (
            <select
              value={activeWebsite?.website_id || ""}
              onChange={(e) => void handleSelectWebsite(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
            >
              {savedWebsites.map((w) => (
                <option key={w.website_id} value={w.website_id}>
                  {w.business_name} ({w.page_count} pages)
                </option>
              ))}
            </select>
          )}
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 flex items-center gap-1.5 text-xs font-semibold text-slate-700">
              <Phone className="h-3.5 w-3.5 text-slate-400" />
              Client Phone <span className="text-rose-500">*</span>
            </label>
            <input
              type="text"
              required
              value={clientPhone}
              onChange={(e) => setClientPhone(e.target.value)}
              placeholder="+91-98400-00000"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">
              Core Services (1 dedicated SERVICE page each)
            </label>
            <input
              type="text"
              required
              value={servicesText}
              onChange={(e) => setServicesText(e.target.value)}
              placeholder="Service 1, Service 2, Service 3"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">
              Target Audience
            </label>
            <input
              type="text"
              value={targetAudience}
              onChange={(e) => setTargetAudience(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">
              Business Description Grounding
            </label>
            <input
              type="text"
              required
              value={businessDescription}
              onChange={(e) => setBusinessDescription(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>
        </div>

        {errorMessage && (
          <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
            {errorMessage}
          </div>
        )}

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={isBuilding}
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-xs font-semibold text-white shadow-xs transition hover:bg-indigo-700 disabled:opacity-60"
          >
            <Sparkles className="h-4 w-4" />
            {isBuilding
              ? "Generating Multi-Page Website..."
              : activeWebsite
              ? "Regenerate Website"
              : "Generate Multi-Page Website"}
          </button>
        </div>
      </form>

      {/* Generated Website Inspector & Live Preview */}
      {activeWebsite && (
        <div className="space-y-4">
          {/* Published Info Bar */}
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50/70 px-4 py-3 text-xs text-emerald-950">
            <div className="flex flex-wrap items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-emerald-600" />
              <span className="font-semibold">
                {activeWebsite.status} • {activeWebsite.cms_type}
              </span>
              <span className="text-emerald-800">
                • {activeWebsite.pages.length} validated pages • Model: {activeWebsite.llm_model}
              </span>
              {activeWebsite.design_theme && (
                <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-300 bg-white px-2.5 py-0.5 text-[11px] font-medium text-emerald-900">
                  <span
                    className="inline-block h-2.5 w-2.5 rounded-full border border-slate-300"
                    style={{ backgroundColor: activeWebsite.design_theme.accent }}
                  />
                  {activeWebsite.design_theme.palette_name} • {activeWebsite.design_theme.display_font}
                </span>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <a
                href={activeWebsite.home_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 rounded-lg bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-800"
              >
                Open Live Site <ExternalLink className="h-3.5 w-3.5" />
              </a>
              <a
                href={activeWebsite.privacy_policy_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 rounded-lg border border-emerald-300 bg-white px-2.5 py-1.5 text-xs font-medium text-emerald-800 hover:bg-emerald-50"
              >
                Privacy Policy <ExternalLink className="h-3 w-3" />
              </a>
              <a
                href={getWebsiteZipUrl(activeWebsite.website_id)}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                <Download className="h-3.5 w-3.5" /> Download ZIP
              </a>
            </div>
          </div>

          {activeWebsite.validation_warnings.length > 0 && (
            <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-900">
              <div className="mb-1 flex items-center gap-1.5 font-semibold">
                <AlertTriangle className="h-3.5 w-3.5" /> Validation Notes
              </div>
              {activeWebsite.validation_warnings.map((w, i) => (
                <p key={i}>{w}</p>
              ))}
            </div>
          )}

          {/* Page Tabs + Preview Controls */}
          <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-4 py-3">
              <div className="flex flex-wrap gap-1.5">
                {activeWebsite.pages.map((p) => {
                  const isCurrent = activePage?.page_id === p.page_id;
                  const label =
                    p.page_type === "SERVICE" ? p.service_name || p.slug : p.page_type;
                  return (
                    <button
                      key={p.page_id}
                      type="button"
                      onClick={() => setActivePageId(p.page_id)}
                      className={`rounded-lg px-2.5 py-1.5 text-xs font-semibold transition ${
                        isCurrent
                          ? "bg-indigo-600 text-white"
                          : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-100"
                      }`}
                    >
                      {label}
                    </button>
                  );
                })}
              </div>

              <div className="flex items-center gap-1 rounded-lg border border-slate-200 bg-white p-0.5">
                <button
                  type="button"
                  onClick={() => setPreviewMode("desktop")}
                  className={`inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium ${
                    previewMode === "desktop" ? "bg-slate-900 text-white" : "text-slate-600"
                  }`}
                >
                  <Monitor className="h-3.5 w-3.5" /> Desktop
                </button>
                <button
                  type="button"
                  onClick={() => setPreviewMode("mobile")}
                  className={`inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium ${
                    previewMode === "mobile" ? "bg-slate-900 text-white" : "text-slate-600"
                  }`}
                >
                  <Smartphone className="h-3.5 w-3.5" /> Mobile
                </button>
                <button
                  type="button"
                  onClick={() => setPreviewMode("html")}
                  className={`inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium ${
                    previewMode === "html" ? "bg-slate-900 text-white" : "text-slate-600"
                  }`}
                >
                  <Code2 className="h-3.5 w-3.5" /> HTML
                </button>
              </div>
            </div>

            {/* Page SEO Metadata Strip */}
            {activePage && (
              <div className="grid gap-3 border-b border-slate-200 bg-slate-50/40 px-4 py-3 text-xs sm:grid-cols-3">
                <div>
                  <span className="font-semibold text-slate-500">SEO Title:</span>{" "}
                  <span className="text-slate-900">{activePage.title}</span>
                </div>
                <div>
                  <span className="font-semibold text-slate-500">Primary Keyword:</span>{" "}
                  <span className="rounded bg-indigo-50 px-1.5 py-0.5 font-medium text-indigo-700">
                    {activePage.primary_keyword}
                  </span>
                </div>
                <div>
                  <span className="font-semibold text-slate-500">URL Path:</span>{" "}
                  <a
                    href={activePage.url_path}
                    target="_blank"
                    rel="noreferrer"
                    className="font-mono text-indigo-600 hover:underline"
                  >
                    {activePage.url_path}
                  </a>
                </div>
                <div className="sm:col-span-3">
                  <span className="font-semibold text-slate-500">Meta Description:</span>{" "}
                  <span className="text-slate-700">{activePage.meta_description}</span>
                </div>
              </div>
            )}

            {/* Preview Frame / Source */}
            {activePage && (
              <div className="bg-slate-100 p-4">
                {previewMode === "html" ? (
                  <pre className="max-h-[540px] overflow-auto rounded-xl bg-slate-950 p-4 text-xs text-slate-100">
                    {activePage.full_html}
                  </pre>
                ) : (
                  <div
                    className={`mx-auto overflow-hidden rounded-xl border border-slate-300 bg-white shadow-sm transition-all ${
                      previewMode === "mobile" ? "max-w-[390px]" : "w-full"
                    }`}
                  >
                    <iframe
                      title={activePage.title}
                      srcDoc={activePage.full_html}
                      className="h-[540px] w-full border-0"
                      sandbox="allow-same-origin"
                    />
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
