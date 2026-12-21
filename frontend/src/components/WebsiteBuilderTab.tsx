import { useEffect, useMemo, useState, type FormEvent } from "react";
import {
  AlertTriangle,
  Calendar,
  Code2,
  CreditCard,
  Download,
  ExternalLink,
  Globe,
  Image as ImageIcon,
  MessageCircle,
  MessageSquare,
  Monitor,
  Phone,
  ShieldCheck,
  ShoppingBag,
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
  WebsiteBusinessModel,
  WebsiteSummaryItem,
} from "../types";

interface WebsiteBuilderTabProps {
  run: KeywordSearchOutput;
  onUnauthorized: () => void;
}

const GATEWAY_CHOICES = [
  "Razorpay",
  "Stripe",
  "UPI",
  "Cards & NetBanking",
  "Cash on Delivery",
];

export function WebsiteBuilderTab({ run, onUnauthorized }: WebsiteBuilderTabProps) {
  const eligibleKeywords = useMemo(
    () =>
      run.keywords.filter(
        (k) =>
          k.is_selected &&
          (k.recommended_channel === "SEO_SERVICE_PAGE" ||
            k.recommended_channel === "BOTH" ||
            k.recommended_channel === "SEO_BLOG")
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

  const [businessModel, setBusinessModel] = useState<WebsiteBusinessModel>("INFORMATIONAL");
  const [servicesText, setServicesText] = useState(defaultServices);
  const [clientPhone, setClientPhone] = useState("+91-98400-00000");
  const [targetAudience, setTargetAudience] = useState(
    run.localization.city_region
      ? `Homeowners and commercial buyers in ${run.localization.city_region}`
      : ""
  );
  const [businessDescription, setBusinessDescription] = useState(
    run.strategy_summary.rationale ||
      (run.business_name
        ? `${run.business_name} serves clients in ${run.localization.city_region} with specialized services.`
        : "")
  );

  // Ecommerce Settings
  const [currencyCode, setCurrencyCode] = useState(
    run.localization.country_code === "IN" ? "INR" : "USD"
  );
  const [selectedGateways, setSelectedGateways] = useState<string[]>([
    "Razorpay",
    "UPI",
    "Cards & NetBanking",
    "Cash on Delivery",
  ]);
  const [returnWindowDays, setReturnWindowDays] = useState(7);
  const [shippingSummary, setShippingSummary] = useState(
    "Standard shipping across our service region; orders dispatch within 2-3 business days."
  );

  // Conversion Widgets
  const [whatsappEnabled, setWhatsappEnabled] = useState(true);
  const [whatsappNumber, setWhatsappNumber] = useState("");
  const [calendlyEnabled, setCalendlyEnabled] = useState(false);
  const [calendlyUrl, setCalendlyUrl] = useState("");
  const [liveChatEnabled, setLiveChatEnabled] = useState(true);
  const [liveChatGreeting, setLiveChatGreeting] = useState(
    run.business_name
      ? `Hi! Welcome to ${run.business_name}. How can we assist you in ${run.localization.city_region}?`
      : "Hi! Welcome. How can we assist you today?"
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
        const items = await listWebsites(run.metadata.run_id || undefined);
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

  const toggleGateway = (gw: string) => {
    setSelectedGateways((prev) =>
      prev.includes(gw) ? prev.filter((x) => x !== gw) : [...prev, gw]
    );
  };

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
        run_id: run.metadata.run_id || undefined,
        business_name: run.business_name || undefined,
        business_description: businessDescription.trim(),
        services,
        location_city_region: run.localization.city_region,
        target_audience: targetAudience.trim(),
        client_phone: clientPhone.trim(),
        language_code: run.localization.language_code,
        business_model: businessModel,
        ecommerce_config: {
          currency_code: currencyCode.trim() || "INR",
          payment_gateways:
            selectedGateways.length > 0 ? selectedGateways : ["Razorpay", "Cash on Delivery"],
          shipping_summary: shippingSummary.trim(),
          return_window_days: Number(returnWindowDays) || 7,
        },
        widgets: {
          whatsapp_enabled: whatsappEnabled,
          whatsapp_number: whatsappNumber.trim() || clientPhone.trim(),
          calendly_enabled: calendlyEnabled,
          calendly_url: calendlyUrl.trim() || undefined,
          calendly_label: "Schedule a Consultation",
          live_chat_enabled: liveChatEnabled,
          live_chat_provider: "BUILTIN",
          live_chat_greeting: liveChatGreeting.trim() || undefined,
        },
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
        className="space-y-5 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs"
      >
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-base font-bold text-slate-900">
              <Globe className="h-4 w-4 text-indigo-600" />
              Stage 2: Multi-Page Website Builder (`CUSTOM_BUILDER`)
            </h2>
            <p className="mt-1 text-xs text-slate-600">
              Builds a business-model tailored multi-page website using{" "}
              <strong className="font-semibold text-slate-800">
                {eligibleKeywords.length} selected keywords
              </strong>{" "}
              with trade-matched <code>taste-skill</code> visual design,{" "}
              <code>marketingskills</code> CRO &amp; copywriting, and{" "}
              <code>pagewell</code> SEO/GEO &amp; <code>llms.txt</code> standards.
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

        {/* Business Model Selector */}
        <div>
          <label className="mb-2 block text-xs font-semibold text-slate-700">
            Customer Business Model
          </label>
          <div className="grid gap-3 sm:grid-cols-2">
            <button
              type="button"
              onClick={() => setBusinessModel("INFORMATIONAL")}
              className={`flex items-start gap-3 rounded-xl border p-3.5 text-left transition ${
                businessModel === "INFORMATIONAL"
                  ? "border-indigo-600 bg-indigo-50/70 ring-1 ring-indigo-600"
                  : "border-slate-200 bg-white hover:bg-slate-50"
              }`}
            >
              <Globe className="mt-0.5 h-4 w-4 shrink-0 text-indigo-600" />
              <div>
                <div className="text-xs font-bold text-slate-900">Informational Website</div>
                <div className="mt-0.5 text-[11px] text-slate-600">
                  Home, Services Hub &amp; Service Pages, About Us, SEO Blog, Contact Us &amp; Privacy Policy
                </div>
              </div>
            </button>

            <button
              type="button"
              onClick={() => setBusinessModel("ECOMMERCE")}
              className={`flex items-start gap-3 rounded-xl border p-3.5 text-left transition ${
                businessModel === "ECOMMERCE"
                  ? "border-emerald-600 bg-emerald-50/70 ring-1 ring-emerald-600"
                  : "border-slate-200 bg-white hover:bg-slate-50"
              }`}
            >
              <ShoppingBag className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
              <div>
                <div className="text-xs font-bold text-slate-900">Ecommerce Storefront</div>
                <div className="mt-0.5 text-[11px] text-slate-600">
                  Home, Shop &amp; Cart, Product Categories, Payment Gateways, Shipping, Return &amp; Terms Policies
                </div>
              </div>
            </button>
          </div>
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
              {businessModel === "ECOMMERCE"
                ? "Product Categories (1 dedicated catalog page each)"
                : "Core Services (1 dedicated SERVICE page each)"}
            </label>
            <input
              type="text"
              required
              value={servicesText}
              onChange={(e) => setServicesText(e.target.value)}
              placeholder="Item 1, Item 2, Item 3"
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

        {/* Ecommerce Payment Gateway & Policy Settings */}
        {businessModel === "ECOMMERCE" && (
          <div className="space-y-3 rounded-xl border border-emerald-200 bg-emerald-50/40 p-4">
            <div className="flex items-center gap-2 text-xs font-bold text-emerald-950">
              <CreditCard className="h-4 w-4 text-emerald-700" />
              Payment Gateways &amp; Store Policies
            </div>
            <div className="flex flex-wrap gap-2">
              {GATEWAY_CHOICES.map((gw) => {
                const active = selectedGateways.includes(gw);
                return (
                  <button
                    key={gw}
                    type="button"
                    onClick={() => toggleGateway(gw)}
                    className={`rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
                      active
                        ? "border-emerald-600 bg-emerald-700 text-white"
                        : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                    }`}
                  >
                    {gw}
                  </button>
                );
              })}
            </div>
            <div className="grid gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-[11px] font-semibold text-slate-700">
                  Currency
                </label>
                <select
                  value={currencyCode}
                  onChange={(e) => setCurrencyCode(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                >
                  <option value="INR">INR (Rs.)</option>
                  <option value="USD">USD ($)</option>
                  <option value="EUR">EUR</option>
                  <option value="GBP">GBP (£)</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-[11px] font-semibold text-slate-700">
                  Return Window (Days)
                </label>
                <input
                  type="number"
                  min={0}
                  max={90}
                  value={returnWindowDays}
                  onChange={(e) => setReturnWindowDays(Number(e.target.value))}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] font-semibold text-slate-700">
                  Shipping Summary
                </label>
                <input
                  type="text"
                  value={shippingSummary}
                  onChange={(e) => setShippingSummary(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                />
              </div>
            </div>
          </div>
        )}

        {/* Widgets Bar: WhatsApp, Calendly, Live Chat */}
        <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50/70 p-4">
          <div className="text-xs font-bold text-slate-800">
            Conversion Widgets (WhatsApp, Calendly, Live Chat)
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            {/* WhatsApp */}
            <div className="rounded-lg border border-slate-200 bg-white p-3">
              <label className="flex items-center gap-2 text-xs font-semibold text-slate-800">
                <input
                  type="checkbox"
                  checked={whatsappEnabled}
                  onChange={(e) => setWhatsappEnabled(e.target.checked)}
                  className="h-3.5 w-3.5 rounded text-emerald-600"
                />
                <MessageCircle className="h-3.5 w-3.5 text-emerald-600" />
                WhatsApp Chat
              </label>
              {whatsappEnabled && (
                <input
                  type="text"
                  value={whatsappNumber}
                  onChange={(e) => setWhatsappNumber(e.target.value)}
                  placeholder={`Number (defaults to ${clientPhone})`}
                  className="mt-2 w-full rounded border border-slate-300 px-2 py-1 text-[11px]"
                />
              )}
            </div>

            {/* Calendly */}
            <div className="rounded-lg border border-slate-200 bg-white p-3">
              <label className="flex items-center gap-2 text-xs font-semibold text-slate-800">
                <input
                  type="checkbox"
                  checked={calendlyEnabled}
                  onChange={(e) => setCalendlyEnabled(e.target.checked)}
                  className="h-3.5 w-3.5 rounded text-indigo-600"
                />
                <Calendar className="h-3.5 w-3.5 text-indigo-600" />
                Calendly Booking
              </label>
              {calendlyEnabled && (
                <input
                  type="url"
                  value={calendlyUrl}
                  onChange={(e) => setCalendlyUrl(e.target.value)}
                  placeholder="https://calendly.com/your-link"
                  className="mt-2 w-full rounded border border-slate-300 px-2 py-1 text-[11px]"
                />
              )}
            </div>

            {/* Live Chat */}
            <div className="rounded-lg border border-slate-200 bg-white p-3">
              <label className="flex items-center gap-2 text-xs font-semibold text-slate-800">
                <input
                  type="checkbox"
                  checked={liveChatEnabled}
                  onChange={(e) => setLiveChatEnabled(e.target.checked)}
                  className="h-3.5 w-3.5 rounded text-sky-600"
                />
                <MessageSquare className="h-3.5 w-3.5 text-sky-600" />
                Live Chat Desk
              </label>
              {liveChatEnabled && (
                <input
                  type="text"
                  value={liveChatGreeting}
                  onChange={(e) => setLiveChatGreeting(e.target.value)}
                  placeholder="Welcome greeting..."
                  className="mt-2 w-full rounded border border-slate-300 px-2 py-1 text-[11px]"
                />
              )}
            </div>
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
                {activeWebsite.status} • {activeWebsite.business_model || "INFORMATIONAL"} •{" "}
                {activeWebsite.cms_type}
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
                href={`${activeWebsite.base_url}llms.txt`}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 rounded-lg border border-emerald-300 bg-white px-2.5 py-1.5 text-xs font-medium text-emerald-800 hover:bg-emerald-50"
              >
                llms.txt <ExternalLink className="h-3 w-3" />
              </a>
              <a
                href={getWebsiteZipUrl(activeWebsite.website_id)}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                <Download className="h-3.5 w-3.5" /> Download ZIP
              </a>
            </div>
          </div>

          {/* Sample Visuals Resolved */}
          {activeWebsite.media_assets && activeWebsite.media_assets.length > 0 && (
            <div className="rounded-xl border border-slate-200 bg-white px-4 py-3">
              <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                <ImageIcon className="h-3.5 w-3.5 text-indigo-600" />
                Matched Website Images ({activeWebsite.media_assets.length})
              </div>
              <div className="flex gap-2.5 overflow-x-auto pb-1">
                {activeWebsite.media_assets.map((m) => (
                  <div
                    key={m.slot}
                    className="w-32 shrink-0 overflow-hidden rounded-lg border border-slate-200 bg-slate-50"
                  >
                    <img
                      src={m.url}
                      alt={m.alt}
                      className="h-20 w-full object-cover"
                    />
                    <div className="truncate px-2 py-1 text-[10px] font-medium text-slate-600">
                      {m.label}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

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
                    p.page_type === "SERVICE" || p.page_type === "PRODUCT_CATEGORY"
                      ? p.service_name || p.slug
                      : p.page_type.replace(/_/g, " ");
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
                      sandbox="allow-scripts allow-same-origin"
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
