import { useMemo, useRef, useState, type FormEvent } from "react";
import {
  AlertTriangle,
  Check,
  Copy,
  Download,
  ExternalLink,
  HelpCircle,
  Loader2,
  Search,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import type { KeywordSearchOutput } from "../types";

interface SerpInsightsTabProps {
  run: KeywordSearchOutput;
  serpConfigured: boolean;
  activeSerpProvider: string;
  onLookupQuery: (
    query: string,
    countryOverride?: string,
    digDeeper?: boolean
  ) => Promise<void>;
}

function escapeCsvCell(val: string): string {
  if (/[",\n\r]/.test(val)) {
    return `"${val.replace(/"/g, '""')}"`;
  }
  return val;
}

export function SerpInsightsTab({
  run,
  serpConfigured,
  activeSerpProvider,
  onLookupQuery,
}: SerpInsightsTabProps) {
  const insights = run.serp_insights;
  const paaList = insights?.people_also_ask || [];
  const pasfList = insights?.people_also_search_for || [];
  const autocompleteList = insights?.autocomplete_suggestions || [];
  const queriedSet = useMemo(
    () => new Set((insights?.queried_seeds || []).map((s) => s.toLowerCase())),
    [insights?.queried_seeds]
  );

  const [queryInput, setQueryInput] = useState(
    run.localization.seed_keywords[0] || run.keywords[0]?.keyword_text || ""
  );
  const [serpCountry, setSerpCountry] = useState(run.localization.country_code || "US");
  const [filterText, setFilterText] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [activeDigQuery, setActiveDigQuery] = useState<string | null>(null);
  const [lookupError, setLookupError] = useState<string | null>(null);
  const [lookupFeedback, setLookupFeedback] = useState<{
    query: string;
    totalAfterPaa: number;
    totalAfterPasf: number;
    totalAfterAc: number;
    isDig: boolean;
  } | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const statusBannerRef = useRef<HTMLDivElement | null>(null);

  const quickChips = useMemo(() => {
    const brand = run.business_name.trim().toLowerCase();
    const informative = run.keywords
      .filter(
        (k) =>
          !k.keyword_text.toLowerCase().includes(brand) &&
          (k.search_intent === "informational" || k.search_intent === "commercial")
      )
      .slice(0, 4)
      .map((k) => k.keyword_text);
    const nonBrandSeeds = run.localization.seed_keywords.filter(
      (s) => !s.toLowerCase().includes(brand)
    );
    const raw = [
      ...informative,
      ...nonBrandSeeds.slice(0, 3),
      ...run.keywords.slice(0, 4).map((k) => k.keyword_text),
    ];
    return Array.from(new Set(raw)).slice(0, 6);
  }, [run.business_name, run.localization.seed_keywords, run.keywords]);

  const filteredPaa = useMemo(() => {
    const q = filterText.trim().toLowerCase();
    if (!q) return paaList;
    return paaList.filter(
      (item) =>
        item.question.toLowerCase().includes(q) ||
        (item.snippet || "").toLowerCase().includes(q) ||
        item.source_query.toLowerCase().includes(q)
    );
  }, [paaList, filterText]);

  const filteredPasf = useMemo(() => {
    const q = filterText.trim().toLowerCase();
    if (!q) return pasfList;
    return pasfList.filter(
      (item) =>
        item.query.toLowerCase().includes(q) ||
        item.source_query.toLowerCase().includes(q)
    );
  }, [pasfList, filterText]);

  const runLookup = async (targetQuery: string, digDeeper = false) => {
    const trimmed = targetQuery.trim();
    if (!trimmed) return;
    setIsLoading(true);
    setActiveDigQuery(digDeeper ? trimmed : null);
    setLookupError(null);
    const prevPaa = paaList.length;
    const prevPasf = pasfList.length;
    const prevAc = autocompleteList.length;

    try {
      await onLookupQuery(trimmed, serpCountry, digDeeper);
      setLookupFeedback({
        query: trimmed,
        totalAfterPaa: prevPaa,
        totalAfterPasf: prevPasf,
        totalAfterAc: prevAc,
        isDig: digDeeper,
      });
      if (digDeeper) {
        statusBannerRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
    } catch (err) {
      setLookupError(err instanceof Error ? err.message : "Failed to pull SERP data");
    } finally {
      setIsLoading(false);
      setActiveDigQuery(null);
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void runLookup(queryInput, false);
  };

  const copyList = async (label: string, lines: string[]) => {
    if (!lines.length) return;
    await navigator.clipboard.writeText(lines.join("\n"));
    setCopiedKey(label);
    window.setTimeout(() => setCopiedKey(null), 1800);
  };

  const downloadSerpFile = (format: "csv" | "json") => {
    const safeName = run.business_name.toLowerCase().replace(/[^a-z0-9_-]+/g, "_").slice(0, 40) || "serp";
    let content = "";
    let mime = "text/csv;charset=utf-8";
    let ext = "csv";

    if (format === "json") {
      content = JSON.stringify(
        insights || {
          provider: activeSerpProvider,
          verified: false,
          queried_seeds: [],
          people_also_ask: paaList,
          people_also_search_for: pasfList,
          autocomplete_suggestions: autocompleteList,
        },
        null,
        2
      );
      mime = "application/json;charset=utf-8";
      ext = "json";
    } else {
      const rows = [
        [
          "type",
          "query_or_question",
          "answer_snippet",
          "source_title",
          "source_url",
          "seed_query",
          "country_code",
          "provider",
        ],
        ...paaList.map((p) => [
          "PEOPLE_ALSO_ASK",
          p.question,
          p.snippet || "",
          p.title || "",
          p.link || "",
          p.source_query || "",
          serpCountry,
          insights?.provider || activeSerpProvider,
        ]),
        ...pasfList.map((r) => [
          "PEOPLE_ALSO_SEARCH_FOR",
          r.query,
          "",
          "",
          "",
          r.source_query || "",
          serpCountry,
          insights?.provider || activeSerpProvider,
        ]),
        ...autocompleteList.map((s) => [
          "GOOGLE_AUTOCOMPLETE",
          s,
          "",
          "",
          "",
          "",
          serpCountry,
          "google_autocomplete",
        ]),
      ];
      content = "\ufeff" + rows.map((r) => r.map(escapeCsvCell).join(",")).join("\n");
    }

    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${safeName}_paa_pasf.${ext}`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  const deltaPaa = lookupFeedback ? Math.max(0, paaList.length - lookupFeedback.totalAfterPaa) : 0;
  const deltaPasf = lookupFeedback ? Math.max(0, pasfList.length - lookupFeedback.totalAfterPasf) : 0;
  const deltaAc = lookupFeedback ? Math.max(0, autocompleteList.length - lookupFeedback.totalAfterAc) : 0;
  const totalCaptured = paaList.length + pasfList.length + autocompleteList.length;

  return (
    <div className="space-y-5">
      {/* Status Banner + Downloads */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex-1">
          {insights?.verified ? (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50/70 px-4 py-3 text-xs text-emerald-900">
              <div className="flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-600" />
                <span>
                  Live Google SERP data via{" "}
                  <strong className="font-semibold">{insights.provider}</strong> ({serpCountry})
                </span>
              </div>
              {insights.queried_seeds.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {insights.queried_seeds.map((seed) => (
                    <span
                      key={seed}
                      className="rounded-full bg-white px-2 py-0.5 text-[11px] font-medium text-emerald-800 ring-1 ring-emerald-200"
                    >
                      {seed}
                    </span>
                  ))}
                </div>
              )}
            </div>
          ) : (
            <div className="rounded-xl border border-amber-200 bg-amber-50/90 px-4 py-3 text-xs leading-relaxed text-amber-950">
              <div className="flex items-start gap-2">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                <div>
                  <p className="font-semibold">
                    {serpConfigured
                      ? `Ready to pull live Google SERP insights via ${activeSerpProvider}`
                      : "Live Google SERP Provider Not Configured"}
                  </p>
                  <p className="mt-1 text-amber-900">
                    {serpConfigured
                      ? "Enter a query below or click any seed chip to pull real Google 'People also ask' and 'People also search for' results."
                      : "To pull real 'People also ask' and 'People also search for' results from Google, add SERPER_API_KEY, SERPAPI_API_KEY, or DATAFORSEO_LOGIN/PASSWORD to your environment variables."}
                  </p>
                </div>
              </div>
            </div>
          )}
        </div>

        <div className="flex shrink-0 items-center gap-2">
          <button
            type="button"
            disabled={totalCaptured === 0}
            onClick={() => downloadSerpFile("csv")}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50 disabled:opacity-50"
          >
            <Download className="h-3.5 w-3.5" />
            Download PAA &amp; PASF CSV
          </button>
          <button
            type="button"
            disabled={totalCaptured === 0}
            onClick={() => downloadSerpFile("json")}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50 disabled:opacity-50"
          >
            <Download className="h-3.5 w-3.5" />
            JSON
          </button>
        </div>
      </div>

      {/* Diagnostics / Warnings */}
      {insights?.warnings && insights.warnings.length > 0 && (
        <div className="rounded-xl border border-slate-200 bg-slate-100 px-4 py-2.5 text-xs text-slate-700">
          {insights.warnings.map((w, i) => (
            <p key={i}>{w}</p>
          ))}
        </div>
      )}

      {/* Live Lookup Bar */}
      <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
        <form onSubmit={handleSubmit} className="flex flex-col gap-3 sm:flex-row">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={queryInput}
              onChange={(e) => setQueryInput(e.target.value)}
              placeholder="Enter any keyword or question to query Google SERP..."
              className="w-full rounded-xl border border-slate-300 py-2 pl-9 pr-3 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>
          <select
            value={serpCountry}
            onChange={(e) => setSerpCountry(e.target.value)}
            aria-label="SERP country"
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700"
          >
            <option value="IN">IN (India)</option>
            <option value="US">US (United States)</option>
            <option value="GB">GB (UK)</option>
            <option value="CA">CA (Canada)</option>
            <option value="AU">AU (Australia)</option>
            <option value="GLOBAL">Global</option>
          </select>
          <button
            type="submit"
            disabled={isLoading || !queryInput.trim()}
            className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white shadow-xs transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isLoading && !activeDigQuery ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Sparkles className="h-3.5 w-3.5" />
            )}
            {isLoading && !activeDigQuery ? "Pulling from Google..." : "Pull PAA & PASF"}
          </button>
        </form>

        {quickChips.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-1.5">
            <span className="text-[11px] font-medium text-slate-500">Quick seeds:</span>
            {quickChips.map((chip) => (
              <button
                key={chip}
                type="button"
                disabled={isLoading}
                onClick={() => {
                  setQueryInput(chip);
                  void runLookup(chip, true);
                }}
                className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs text-slate-700 transition hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700 disabled:opacity-50"
              >
                {chip}
              </button>
            ))}
          </div>
        )}

        {lookupError && (
          <p className="mt-2 text-xs text-rose-600">{lookupError}</p>
        )}
      </div>

      {/* Explicit Dig Deeper Feedback */}
      {lookupFeedback && (
        <div
          ref={statusBannerRef}
          className="rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-3 text-xs text-indigo-950"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span>
              <strong>{lookupFeedback.isDig ? "Dig Deeper" : "Lookup"}</strong> for{" "}
              <code className="rounded bg-white px-1.5 py-0.5 font-semibold">
                {lookupFeedback.query}
              </code>{" "}
              ({serpCountry}):{" "}
              <strong>
                +{deltaPaa} PAA, +{deltaPasf} PASF, +{deltaAc} Autocomplete
              </strong>
            </span>
            <button
              type="button"
              onClick={() => setLookupFeedback(null)}
              className="text-[11px] font-medium text-indigo-700 hover:underline"
            >
              Dismiss
            </button>
          </div>
          {deltaPaa === 0 && deltaPasf === 0 && (
            <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[11px] text-indigo-900">
              <span>Google showed no new PAA/PASF boxes for that phrasing. Try question forms:</span>
              {[
                `how much does ${lookupFeedback.query} cost`,
                `what is ${lookupFeedback.query}`,
                `best ${lookupFeedback.query} reviews`,
              ].map((variant) => (
                <button
                  key={variant}
                  type="button"
                  disabled={isLoading}
                  onClick={() => {
                    setQueryInput(variant);
                    void runLookup(variant, false);
                  }}
                  className="rounded border border-indigo-300 bg-white px-2 py-0.5 font-medium text-indigo-700 hover:bg-indigo-100"
                >
                  {variant}
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Filter */}
      {(paaList.length > 0 || pasfList.length > 0) && (
        <div className="relative max-w-md">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={filterText}
            onChange={(e) => setFilterText(e.target.value)}
            placeholder="Filter questions or related searches..."
            className="w-full rounded-xl border border-slate-300 bg-white py-2 pl-9 pr-3 text-sm focus:border-indigo-500 focus:outline-none"
          />
        </div>
      )}

      {/* Two-Column Results */}
      <div className="grid gap-6 lg:grid-cols-2">
        {/* People Also Ask */}
        <section className="flex flex-col rounded-2xl border border-slate-200 bg-white shadow-xs">
          <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3.5">
            <div className="flex items-center gap-2">
              <HelpCircle className="h-4 w-4 text-indigo-600" />
              <h3 className="text-sm font-semibold text-slate-900">
                People Also Ask
              </h3>
              <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-xs font-semibold text-indigo-700">
                {filteredPaa.length}
              </span>
            </div>
            {filteredPaa.length > 0 && (
              <button
                type="button"
                onClick={() =>
                  void copyList(
                    "paa",
                    filteredPaa.map((p) => p.question)
                  )
                }
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-600 hover:bg-slate-50"
              >
                {copiedKey === "paa" ? (
                  <>
                    <Check className="h-3.5 w-3.5 text-emerald-600" /> Copied
                  </>
                ) : (
                  <>
                    <Copy className="h-3.5 w-3.5" /> Copy all
                  </>
                )}
              </button>
            )}
          </div>

          <div className="divide-y divide-slate-100">
            {filteredPaa.map((item, idx) => {
              const isDigging = activeDigQuery === item.question;
              const alreadyPulled = queriedSet.has(item.question.toLowerCase());
              return (
                <div key={`${item.question}-${idx}`} className="p-4">
                  <div className="flex items-start justify-between gap-2">
                    <h4 className="text-sm font-semibold text-slate-900">{item.question}</h4>
                    <div className="flex shrink-0 items-center gap-1.5">
                      {item.source_query && (
                        <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-600">
                          {item.source_query}
                        </span>
                      )}
                      <button
                        type="button"
                        disabled={isLoading}
                        onClick={() => {
                          setQueryInput(item.question);
                          void runLookup(item.question, true);
                        }}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] font-medium text-slate-700 hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700 disabled:opacity-50"
                      >
                        {isDigging && <Loader2 className="h-3 w-3 animate-spin" />}
                        {isDigging ? "Digging..." : alreadyPulled ? "Dig again" : "Dig deeper"}
                      </button>
                    </div>
                  </div>
                  {item.snippet && (
                    <p className="mt-1.5 text-xs leading-relaxed text-slate-600">{item.snippet}</p>
                  )}
                  {item.link && (
                    <a
                      href={item.link}
                      target="_blank"
                      rel="noreferrer"
                      className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-700"
                    >
                      <span className="max-w-[280px] truncate">{item.title || item.link}</span>
                      <ExternalLink className="h-3 w-3 shrink-0" />
                    </a>
                  )}
                </div>
              );
            })}
            {filteredPaa.length === 0 && (
              <div className="px-4 py-10 text-center text-xs text-slate-500">
                <p>No &ldquo;People also ask&rdquo; questions captured yet.</p>
                {insights?.verified && (
                  <p className="mt-1 text-slate-400">
                    Google does not show PAA boxes for every local or brand phrase. Click a
                    quick seed above or type a broader cost/how-to question.
                  </p>
                )}
              </div>
            )}
          </div>
        </section>

        {/* People Also Search For */}
        <section className="flex flex-col rounded-2xl border border-slate-200 bg-white shadow-xs">
          <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3.5">
            <div className="flex items-center gap-2">
              <Search className="h-4 w-4 text-emerald-600" />
              <h3 className="text-sm font-semibold text-slate-900">
                People Also Search For
              </h3>
              <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-700">
                {filteredPasf.length}
              </span>
            </div>
            {filteredPasf.length > 0 && (
              <button
                type="button"
                onClick={() =>
                  void copyList(
                    "pasf",
                    filteredPasf.map((r) => r.query)
                  )
                }
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-600 hover:bg-slate-50"
              >
                {copiedKey === "pasf" ? (
                  <>
                    <Check className="h-3.5 w-3.5 text-emerald-600" /> Copied
                  </>
                ) : (
                  <>
                    <Copy className="h-3.5 w-3.5" /> Copy all
                  </>
                )}
              </button>
            )}
          </div>

          <div className="divide-y divide-slate-100">
            {filteredPasf.map((item, idx) => {
              const isDigging = activeDigQuery === item.query;
              const alreadyPulled = queriedSet.has(item.query.toLowerCase());
              return (
                <div
                  key={`${item.query}-${idx}`}
                  className="flex items-center justify-between gap-3 px-4 py-3"
                >
                  <div className="min-w-0">
                    <div className="truncate text-sm font-medium text-slate-900">
                      {item.query}
                    </div>
                    {item.source_query && (
                      <div className="text-[11px] text-slate-500">
                        From: {item.source_query}
                        {alreadyPulled ? " • ✓ Pulled" : ""}
                      </div>
                    )}
                  </div>
                  <button
                    type="button"
                    disabled={isLoading}
                    onClick={() => {
                      setQueryInput(item.query);
                      void runLookup(item.query, true);
                    }}
                    className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700 transition hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700 disabled:opacity-50"
                  >
                    {isDigging && <Loader2 className="h-3 w-3 animate-spin" />}
                    {isDigging ? "Digging..." : alreadyPulled ? "Dig again" : "Dig deeper"}
                  </button>
                </div>
              );
            })}
            {filteredPasf.length === 0 && (
              <div className="px-4 py-10 text-center text-xs text-slate-500">
                No &ldquo;People also search for&rdquo; queries captured yet.
              </div>
            )}
          </div>
        </section>
      </div>

      {/* Free Google Autocomplete Suggestions */}
      {autocompleteList.length > 0 && (
        <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-indigo-600" />
              <h3 className="text-sm font-semibold text-slate-900">
                Google Autocomplete Suggestions
              </h3>
              <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-700">
                {autocompleteList.length}
              </span>
            </div>
            <button
              type="button"
              onClick={() => void copyList("autocomplete", autocompleteList)}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-600 hover:bg-slate-50"
            >
              {copiedKey === "autocomplete" ? (
                <>
                  <Check className="h-3.5 w-3.5 text-emerald-600" /> Copied
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5" /> Copy all
                </>
              )}
            </button>
          </div>
          <div className="flex flex-wrap gap-2">
            {autocompleteList.map((sug) => (
              <button
                key={sug}
                type="button"
                disabled={isLoading}
                onClick={() => {
                  setQueryInput(sug);
                  void runLookup(sug, true);
                }}
                className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700 disabled:opacity-50"
              >
                {sug}
              </button>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
