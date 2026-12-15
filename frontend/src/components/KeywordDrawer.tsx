import { X, ShieldCheck, AlertTriangle } from "lucide-react";
import type { KeywordOutputItem, RecommendedChannel, SearchIntent } from "../types";
import { Sparkline } from "./Sparkline";

interface KeywordDrawerProps {
  keyword: KeywordOutputItem;
  onClose: () => void;
  onUpdate: (patch: {
    is_selected?: boolean;
    search_intent?: SearchIntent;
    recommended_channel?: RecommendedChannel;
  }) => Promise<void>;
}

export function KeywordDrawer({ keyword, onClose, onUpdate }: KeywordDrawerProps) {
  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/30 backdrop-blur-[1px]">
      <div className="flex h-full w-full max-w-md flex-col bg-white shadow-2xl">
        <div className="flex items-start justify-between border-b border-slate-200 px-5 py-4">
          <div>
            <h3 className="text-lg font-bold text-slate-900">{keyword.keyword_text}</h3>
            <p className="text-xs text-slate-500">Cluster: {keyword.cluster_name}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto p-5 text-sm">
          {/* Provenance */}
          <div
            className={`flex items-center gap-2 rounded-xl px-3.5 py-2.5 text-xs font-medium ${
              keyword.metrics_verified
                ? "bg-emerald-50 text-emerald-800"
                : "bg-amber-50 text-amber-900"
            }`}
          >
            {keyword.metrics_verified ? (
              <>
                <ShieldCheck className="h-4 w-4 shrink-0" />
                <span>Verified metrics from {keyword.metrics_provider}</span>
              </>
            ) : (
              <>
                <AlertTriangle className="h-4 w-4 shrink-0" />
                <span>AI-generated candidate (no verified search metrics attached)</span>
              </>
            )}
          </div>

          {/* Metrics Grid */}
          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-xl border border-slate-200 p-3">
              <div className="text-xs text-slate-500">Monthly Searches</div>
              <div className="mt-0.5 text-lg font-bold tabular-nums text-slate-900">
                {keyword.avg_monthly_searches !== null
                  ? keyword.avg_monthly_searches.toLocaleString()
                  : "Unverified"}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 p-3">
              <div className="text-xs text-slate-500">CPC (Avg)</div>
              <div className="mt-0.5 text-lg font-bold tabular-nums text-slate-900">
                {keyword.cpc_avg !== null ? `$${keyword.cpc_avg.toFixed(2)}` : "Unverified"}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 p-3">
              <div className="text-xs text-slate-500">Competition</div>
              <div className="mt-0.5 text-base font-semibold text-slate-900">
                {keyword.competition_level !== "UNSPECIFIED"
                  ? `${keyword.competition_level}${
                      keyword.competition_index !== null ? ` (${keyword.competition_index})` : ""
                    }`
                  : "Unverified"}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 p-3">
              <div className="text-xs text-slate-500">AI Priority Score</div>
              <div className="mt-0.5 text-lg font-bold tabular-nums text-indigo-600">
                {keyword.priority_score}/100
              </div>
            </div>
          </div>

          {/* Trend */}
          {keyword.monthly_searches.length > 1 && (
            <div className="rounded-xl border border-slate-200 p-3.5">
              <div className="mb-2 text-xs font-semibold text-slate-600">
                12-Month Search Volume Trend
              </div>
              <Sparkline points={keyword.monthly_searches} width={340} height={56} />
            </div>
          )}

          {/* AI Rationale */}
          {keyword.rationale && (
            <div>
              <h4 className="mb-1 text-xs font-semibold uppercase tracking-wider text-slate-500">
                AI Strategy Rationale
              </h4>
              <p className="rounded-xl bg-slate-50 p-3 text-xs leading-relaxed text-slate-700">
                {keyword.rationale}
              </p>
            </div>
          )}

          {/* Editable Classification */}
          <div className="space-y-3 border-t border-slate-200 pt-4">
            <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Curate Classification
            </h4>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Search Intent</label>
              <select
                value={keyword.search_intent}
                onChange={(e) => onUpdate({ search_intent: e.target.value as SearchIntent })}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="transactional">Transactional</option>
                <option value="commercial">Commercial</option>
                <option value="informational">Informational</option>
                <option value="navigational">Navigational</option>
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Recommended Channel
              </label>
              <select
                value={keyword.recommended_channel}
                onChange={(e) =>
                  onUpdate({ recommended_channel: e.target.value as RecommendedChannel })
                }
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="SEO_SERVICE_PAGE">SEO Service Page</option>
                <option value="SEO_BLOG">SEO Blog</option>
                <option value="GOOGLE_ADS">Paid Search</option>
                <option value="BOTH">SEO + Paid</option>
              </select>
            </div>

            <label className="flex cursor-pointer items-center gap-2 pt-1 text-sm font-medium text-slate-800">
              <input
                type="checkbox"
                checked={keyword.is_selected}
                onChange={(e) => onUpdate({ is_selected: e.target.checked })}
                className="h-4 w-4 rounded border-slate-300 text-indigo-600"
              />
              Include in selected export list
            </label>
          </div>
        </div>
      </div>
    </div>
  );
}
