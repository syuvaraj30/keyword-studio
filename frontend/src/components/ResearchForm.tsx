import { useState, type FormEvent } from "react";
import { Sparkles, Globe, MapPin, Briefcase, Users, SlidersHorizontal } from "lucide-react";
import type { BusinessFormPayload, ProvidersStatus, ResearchJobStatus } from "../types";

interface ResearchFormProps {
  providersStatus: ProvidersStatus | null;
  activeJob: ResearchJobStatus | null;
  isSubmitting: boolean;
  errorMessage: string | null;
  onSubmit: (payload: BusinessFormPayload, topN: number) => void;
}

const EXAMPLE_PRESET = {
  business_name: "Austin Smile Studio",
  industry: "Cosmetic & Restorative Dentistry",
  business_description:
    "Modern dental clinic in Austin, Texas specializing in porcelain veneers, dental implants, Invisalign clear aligners, and same-day emergency dental care for busy professionals and families.",
  location_country_code: "US",
  location_city_region: "Austin, Texas",
  language_code: "en-US",
  servicesText: "Dental Implants, Invisalign, Porcelain Veneers, Teeth Whitening",
  target_audience: "Adults aged 25-60 in Austin metro seeking cosmetic or restorative dental care",
  existing_website_url: "",
};

export function ResearchForm({
  providersStatus,
  activeJob,
  isSubmitting,
  errorMessage,
  onSubmit,
}: ResearchFormProps) {
  const [businessName, setBusinessName] = useState("");
  const [industry, setIndustry] = useState("General Business");
  const [description, setDescription] = useState("");
  const [countryCode, setCountryCode] = useState("US");
  const [cityRegion, setCityRegion] = useState("United States");
  const [languageCode, setLanguageCode] = useState("en-US");
  const [servicesText, setServicesText] = useState("");
  const [targetAudience, setTargetAudience] = useState("Prospective customers searching online");
  const [websiteUrl, setWebsiteUrl] = useState("");
  const [topN, setTopN] = useState(80);
  const [providerOverride, setProviderOverride] = useState<string>("auto");

  const handleLoadExample = () => {
    setBusinessName(EXAMPLE_PRESET.business_name);
    setIndustry(EXAMPLE_PRESET.industry);
    setDescription(EXAMPLE_PRESET.business_description);
    setCountryCode(EXAMPLE_PRESET.location_country_code);
    setCityRegion(EXAMPLE_PRESET.location_city_region);
    setLanguageCode(EXAMPLE_PRESET.language_code);
    setServicesText(EXAMPLE_PRESET.servicesText);
    setTargetAudience(EXAMPLE_PRESET.target_audience);
    setWebsiteUrl(EXAMPLE_PRESET.existing_website_url);
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const services = servicesText
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);

    onSubmit(
      {
        business_name: businessName.trim(),
        business_description: description.trim(),
        industry: industry.trim() || "General Business",
        location_country_code: countryCode.trim().toUpperCase() || "US",
        location_city_region: cityRegion.trim() || "United States",
        services,
        target_audience: targetAudience.trim() || "Prospective customers searching online",
        language_code: languageCode.trim() || "en-US",
        existing_website_url: websiteUrl.trim() ? websiteUrl.trim() : null,
        metrics_provider_override: providerOverride === "auto" ? null : providerOverride,
      },
      topN
    );
  };

  const verifiedAvailable = providersStatus?.metrics.verified_metrics_available ?? false;

  return (
    <div className="mx-auto max-w-4xl">
      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Automated Keyword Research
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Describe your business below. Gemini automatically generates, expands, classifies intent,
            and clusters keywords—paired with verified search metrics when a provider is configured.
          </p>
        </div>
        <button
          type="button"
          onClick={handleLoadExample}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 shadow-xs transition hover:bg-slate-50"
        >
          Fill Example Business
        </button>
      </div>

      {!verifiedAvailable && (
        <div className="mb-6 rounded-xl border border-amber-200 bg-amber-50/90 px-4 py-3 text-sm text-amber-900">
          <strong className="font-semibold">AI Discovery Mode Active:</strong> No external metrics
          provider (DataForSEO or Keywords Everywhere) is configured in{" "}
          <code className="rounded bg-amber-100 px-1 py-0.5 text-xs">.env</code>. Keywords,
          intent, clusters, and priority scores will be generated automatically, while search
          volume, CPC, and competition will remain empty (never fabricated).
        </div>
      )}

      {errorMessage && (
        <div className="mb-6 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          <strong className="font-semibold">Research Failed:</strong> {errorMessage}
        </div>
      )}

      {activeJob && (activeJob.status === "queued" || activeJob.status === "running") && (
        <div className="mb-6 rounded-xl border border-indigo-200 bg-indigo-50/70 p-4">
          <div className="mb-2 flex items-center justify-between text-sm font-medium text-indigo-950">
            <span className="flex items-center gap-2">
              <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-indigo-600" />
              {activeJob.message || "Running pipeline..."}
            </span>
            <span className="tabular-nums text-indigo-700">{activeJob.progress}%</span>
          </div>
          <div className="h-2 w-full overflow-hidden rounded-full bg-indigo-100">
            <div
              className="h-full rounded-full bg-indigo-600 transition-all duration-300"
              style={{ width: `${activeJob.progress}%` }}
            />
          </div>
          <div className="mt-2 flex flex-wrap gap-2 text-xs text-indigo-700">
            {["seeding", "expansion", "metrics", "clustering", "validation"].map((st) => (
              <span
                key={st}
                className={`rounded-full px-2 py-0.5 capitalize ${
                  activeJob.stage === st
                    ? "bg-indigo-600 font-semibold text-white"
                    : "bg-indigo-100 text-indigo-700"
                }`}
              >
                {st}
              </span>
            ))}
          </div>
        </div>
      )}

      <form
        onSubmit={handleSubmit}
        className="space-y-6 rounded-2xl border border-slate-200 bg-white p-4 shadow-xs sm:p-6"
      >
        <div className="grid gap-5 sm:grid-cols-2">
          <div>
            <label className="mb-1.5 flex items-center gap-1.5 text-sm font-medium text-slate-700">
              <Briefcase className="h-4 w-4 text-slate-400" />
              Business Name <span className="text-rose-500">*</span>
            </label>
            <input
              type="text"
              required
              value={businessName}
              onChange={(e) => setBusinessName(e.target.value)}
              placeholder="e.g., Austin Smile Studio"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-sm font-medium text-slate-700">
              Industry / Niche
            </label>
            <input
              type="text"
              value={industry}
              onChange={(e) => setIndustry(e.target.value)}
              placeholder="e.g., B2B SaaS, Local Plumbing, Cosmetic Dentistry"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>
        </div>

        <div>
          <label className="mb-1.5 block text-sm font-medium text-slate-700">
            Business Description <span className="text-rose-500">*</span>
          </label>
          <textarea
            required
            rows={4}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Describe what your business offers, who you serve, your unique value proposition, and problems you solve..."
            className="w-full rounded-lg border border-slate-300 px-3 py-2.5 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
          />
        </div>

        <div className="grid gap-5 sm:grid-cols-3">
          <div>
            <label className="mb-1.5 flex items-center gap-1.5 text-sm font-medium text-slate-700">
              <MapPin className="h-4 w-4 text-slate-400" />
              Country (ISO-2)
            </label>
            <input
              type="text"
              maxLength={2}
              value={countryCode}
              onChange={(e) => setCountryCode(e.target.value.toUpperCase())}
              placeholder="US"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm uppercase text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-sm font-medium text-slate-700">
              City / Target Region
            </label>
            <input
              type="text"
              value={cityRegion}
              onChange={(e) => setCityRegion(e.target.value)}
              placeholder="e.g., Austin, Texas or United States"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-sm font-medium text-slate-700">
              Language (BCP-47)
            </label>
            <input
              type="text"
              value={languageCode}
              onChange={(e) => setLanguageCode(e.target.value)}
              placeholder="en-US"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>
        </div>

        <div className="grid gap-5 sm:grid-cols-2">
          <div>
            <label className="mb-1.5 block text-sm font-medium text-slate-700">
              Key Services / Products <span className="text-xs font-normal text-slate-400">(optional, comma-separated)</span>
            </label>
            <input
              type="text"
              value={servicesText}
              onChange={(e) => setServicesText(e.target.value)}
              placeholder="Leave blank to auto-extract from description"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>

          <div>
            <label className="mb-1.5 flex items-center gap-1.5 text-sm font-medium text-slate-700">
              <Globe className="h-4 w-4 text-slate-400" />
              Website URL <span className="text-xs font-normal text-slate-400">(optional, HTTPS)</span>
            </label>
            <input
              type="url"
              value={websiteUrl}
              onChange={(e) => setWebsiteUrl(e.target.value)}
              placeholder="https://example.com"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>
        </div>

        <div>
          <label className="mb-1.5 flex items-center gap-1.5 text-sm font-medium text-slate-700">
            <Users className="h-4 w-4 text-slate-400" />
            Target Audience <span className="text-xs font-normal text-slate-400">(optional)</span>
          </label>
          <input
            type="text"
            value={targetAudience}
            onChange={(e) => setTargetAudience(e.target.value)}
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
          />
        </div>

        <div className="grid gap-5 border-t border-slate-100 pt-5 sm:grid-cols-2">
          <div>
            <label className="mb-1.5 flex items-center justify-between text-sm font-medium text-slate-700">
              <span className="flex items-center gap-1.5">
                <SlidersHorizontal className="h-4 w-4 text-slate-400" />
                Max Keywords to Analyze
              </span>
              <span className="tabular-nums font-semibold text-indigo-600">{topN}</span>
            </label>
            <input
              type="range"
              min={20}
              max={200}
              step={10}
              value={topN}
              onChange={(e) => setTopN(Number(e.target.value))}
              className="w-full accent-indigo-600"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-sm font-medium text-slate-700">
              Metrics Data Source
            </label>
            <select
              value={providerOverride}
              onChange={(e) => setProviderOverride(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            >
              <option value="auto">
                Auto ({providersStatus?.metrics.active_provider || "none"})
              </option>
              {providersStatus?.metrics.available_providers.dataforseo && (
                <option value="dataforseo">DataForSEO (Verified)</option>
              )}
              {providersStatus?.metrics.available_providers.keywords_everywhere && (
                <option value="keywords_everywhere">Keywords Everywhere (Verified)</option>
              )}
              <option value="none">Gemini Discovery Only (Unverified Metrics)</option>
            </select>
          </div>
        </div>

        <div className="flex flex-col gap-3 pt-2 sm:flex-row sm:items-center sm:justify-between">
          <div className="text-xs">
            {activeJob && (activeJob.status === "queued" || activeJob.status === "running") && (
              <span className="inline-flex items-center gap-2 font-medium text-indigo-700">
                <span className="h-2 w-2 animate-pulse rounded-full bg-indigo-600" />
                {activeJob.message || "Running..."} ({activeJob.progress}%)
              </span>
            )}
            {errorMessage && (
              <span className="font-medium text-rose-700">
                Error: {errorMessage}
              </span>
            )}
          </div>
          <button
            type="submit"
            disabled={isSubmitting}
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-6 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <Sparkles className="h-4 w-4" />
            {isSubmitting ? "Running Research..." : "Generate Keywords & Strategy"}
          </button>
        </div>
      </form>
    </div>
  );
}
