import { X, Sparkles } from "lucide-react";
import type { KeywordOutputItem, RecommendedChannel, SearchIntent } from "../types";

const FOCUS_LABELS: Record<RecommendedChannel, string> = {
  SEO_SERVICE_PAGE: "Service / Landing Page",
  SEO_BLOG: "SEO Blog / Guide",
  GOOGLE_ADS: "High-Intent Landing",
  BOTH: "Core Pillar + Conversion",
};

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
          <div className="flex items-center gap-2 rounded-xl bg-indigo-50 px-3.5 py-2.5 text-xs font-medium text-indigo-800">
            <Sparkles className="h-4 w-4 shrink-0" />
            <span>AI-discovered &amp; scored keyword candidate</span>
          </div>

          {/* AI Summary Grid */}
          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-xl border border-slate-200 p-3">
              <div className="text-xs text-slate-500">AI Priority Score</div>
              <div className="mt-0.5 text-lg font-bold tabular-nums text-indigo-600">
                {keyword.priority_score}/100
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 p-3">
              <div className="text-xs text-slate-500">Search Intent</div>
              <div className="mt-0.5 text-base font-semibold capitalize text-slate-900">
                {keyword.search_intent}
              </div>
            </div>
            <div className="col-span-2 rounded-xl border border-slate-200 p-3">
              <div className="text-xs text-slate-500">Recommended Focus</div>
              <div className="mt-0.5 text-sm font-semibold text-slate-900">
                {FOCUS_LABELS[keyword.recommended_channel]}
              </div>
            </div>
          </div>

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
                Recommended Focus
              </label>
              <select
                value={keyword.recommended_channel}
                onChange={(e) =>
                  onUpdate({ recommended_channel: e.target.value as RecommendedChannel })
                }
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="SEO_SERVICE_PAGE">Service / Landing Page</option>
                <option value="SEO_BLOG">SEO Blog / Guide</option>
                <option value="GOOGLE_ADS">High-Intent Landing</option>
                <option value="BOTH">Core Pillar + Conversion</option>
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
