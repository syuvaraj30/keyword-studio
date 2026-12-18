import { useState, type FormEvent } from "react";
import {
  AlertTriangle,
  Anchor as AnchorIcon,
  Briefcase,
  Check,
  Loader2,
  Plus,
  Save,
  Sparkles,
  Users,
} from "lucide-react";
import {
  analyzeCompetitors,
  generateAnchors,
  updateAnchor,
  updateBusinessProfile,
} from "../../stage3Api";
import type { CampaignWorkspaceState } from "../../stage3Types";

interface BusinessAnalysisPanelProps {
  workspace: CampaignWorkspaceState;
  onRefresh: () => Promise<void>;
  onError: (msg: string) => void;
}

export function BusinessAnalysisPanel({
  workspace,
  onRefresh,
  onError,
}: BusinessAnalysisPanelProps) {
  const c = workspace.campaign;
  const [businessName, setBusinessName] = useState(c.business_name);
  const [websiteUrl, setWebsiteUrl] = useState(c.website_url);
  const [category, setCategory] = useState(c.business_category);
  const [country, setCountry] = useState(c.target_country);
  const [description, setDescription] = useState(c.business_description);
  const [servicesText, setServicesText] = useState(c.products_services.join(", "));
  const [keywordsText, setKeywordsText] = useState(c.target_keywords.join(", "));
  const [landingPagesText, setLandingPagesText] = useState(c.target_landing_pages.join(", "));
  const [positioning, setPositioning] = useState(c.seo_positioning_summary);
  const [saving, setSaving] = useState(false);
  const [savedNotice, setSavedNotice] = useState(false);

  const handleSave = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSavedNotice(false);
    try {
      await updateBusinessProfile(c.campaign_id, {
        business_name: businessName.trim(),
        website_url: websiteUrl.trim(),
        business_category: category.trim(),
        target_country: country.trim(),
        business_description: description.trim(),
        products_services: servicesText.split(",").map((s) => s.trim()).filter(Boolean),
        target_keywords: keywordsText.split(",").map((s) => s.trim()).filter(Boolean),
        target_landing_pages: landingPagesText.split(",").map((s) => s.trim()).filter(Boolean),
        seo_positioning_summary: positioning.trim(),
      });
      await onRefresh();
      setSavedNotice(true);
      window.setTimeout(() => setSavedNotice(false), 2000);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to save profile");
    } finally {
      setSaving(false);
    }
  };

  return (
    <form
      onSubmit={handleSave}
      className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="flex items-center gap-2 text-base font-bold text-slate-900">
            <Briefcase className="h-4 w-4 text-indigo-600" />
            1. Structured SEO Business Profile
          </h3>
          <p className="mt-0.5 text-xs text-slate-500">
            Auto-hydrated from Stage 0, Stage 1 keywords, and Stage 2 landing pages. Edit freely—facts remain grounded.
          </p>
        </div>
        <button
          type="submit"
          disabled={saving}
          className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
        >
          {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : savedNotice ? <Check className="h-3.5 w-3.5" /> : <Save className="h-3.5 w-3.5" />}
          {savedNotice ? "Profile Saved" : "Save Business Profile"}
        </button>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div>
          <label className="mb-1 block text-xs font-semibold text-slate-700">Business Name</label>
          <input value={businessName} onChange={(e) => setBusinessName(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs" />
        </div>
        <div>
          <label className="mb-1 block text-xs font-semibold text-slate-700">Website URL</label>
          <input value={websiteUrl} onChange={(e) => setWebsiteUrl(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs" />
        </div>
        <div>
          <label className="mb-1 block text-xs font-semibold text-slate-700">Business Category</label>
          <input value={category} onChange={(e) => setCategory(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs" />
        </div>
        <div>
          <label className="mb-1 block text-xs font-semibold text-slate-700">Target Country</label>
          <input value={country} onChange={(e) => setCountry(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs" />
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label className="mb-1 block text-xs font-semibold text-slate-700">Products &amp; Services</label>
          <input value={servicesText} onChange={(e) => setServicesText(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs" />
        </div>
        <div>
          <label className="mb-1 block text-xs font-semibold text-slate-700">Target Landing Pages</label>
          <input value={landingPagesText} onChange={(e) => setLandingPagesText(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs" />
        </div>
      </div>

      <div>
        <label className="mb-1 block text-xs font-semibold text-slate-700">Target Keywords</label>
        <input value={keywordsText} onChange={(e) => setKeywordsText(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs" />
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label className="mb-1 block text-xs font-semibold text-slate-700">Business Description</label>
          <textarea rows={3} value={description} onChange={(e) => setDescription(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs" />
        </div>
        <div>
          <label className="mb-1 block text-xs font-semibold text-slate-700">AI SEO Positioning Summary</label>
          <textarea rows={3} value={positioning} onChange={(e) => setPositioning(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs" />
        </div>
      </div>

      {(c.ideal_publisher_types.length > 0 || c.value_angles_for_outreach.length > 0) && (
        <div className="grid gap-4 rounded-xl border border-slate-200 bg-slate-50 p-4 sm:grid-cols-2 text-xs">
          <div>
            <div className="mb-1 font-bold text-slate-700">Ideal Publisher Types</div>
            <ul className="list-disc pl-4 space-y-0.5 text-slate-600">
              {c.ideal_publisher_types.map((t, i) => <li key={i}>{t}</li>)}
            </ul>
          </div>
          <div>
            <div className="mb-1 font-bold text-slate-700">Outreach Value Angles</div>
            <ul className="list-disc pl-4 space-y-0.5 text-slate-600">
              {c.value_angles_for_outreach.map((t, i) => <li key={i}>{t}</li>)}
            </ul>
          </div>
        </div>
      )}
    </form>
  );
}

interface CompetitorPanelProps {
  workspace: CampaignWorkspaceState;
  onRefresh: () => Promise<void>;
  onError: (msg: string) => void;
}

export function CompetitorIntelPanel({
  workspace,
  onRefresh,
  onError,
}: CompetitorPanelProps) {
  const [compInput, setCompInput] = useState("");
  const [loading, setLoading] = useState(false);

  const handleAnalyze = async (e: FormEvent) => {
    e.preventDefault();
    const urls = compInput.split(/[\n,]+/).map((u) => u.trim()).filter(Boolean);
    if (!urls.length) return;
    setLoading(true);
    try {
      await analyzeCompetitors(workspace.campaign.campaign_id, urls);
      setCompInput("");
      await onRefresh();
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to analyze competitors");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-950">
        <strong>AI-GENERATED OPPORTUNITY SUGGESTIONS:</strong> Competitor insights below analyze market positioning and suggest search queries—never fabricating referring domain totals or third-party backlink counts.
      </div>

      <form onSubmit={handleAnalyze} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
        <label className="mb-1.5 flex items-center gap-2 text-xs font-bold text-slate-800">
          <Users className="h-4 w-4 text-indigo-600" />
          4. Analyze Competitor Websites (one URL per line or comma-separated)
        </label>
        <div className="flex flex-col gap-2 sm:flex-row">
          <input
            type="text"
            value={compInput}
            onChange={(e) => setCompInput(e.target.value)}
            placeholder="https://competitor1.com, https://competitor2.com"
            className="flex-1 rounded-xl border border-slate-300 px-3 py-2 text-xs focus:border-indigo-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={loading || !compInput.trim()}
            className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Plus className="h-3.5 w-3.5" />}
            Analyze Competitors
          </button>
        </div>
      </form>

      <div className="grid gap-4 md:grid-cols-2">
        {workspace.competitors.map((comp) => (
          <article key={comp.competitor_id} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs space-y-2.5 text-xs">
            <div className="flex items-center justify-between gap-2">
              <h4 className="text-sm font-bold text-slate-900">{comp.competitor_name}</h4>
              <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-800 ring-1 ring-amber-200">
                AI SUGGESTION
              </span>
            </div>
            <p className="font-mono text-[11px] text-indigo-600">{comp.competitor_url}</p>
            <p className="text-slate-700">{comp.positioning_summary}</p>
            <div>
              <span className="font-semibold text-slate-700">Discovery Search Queries:</span>
              <div className="mt-1 flex flex-wrap gap-1.5">
                {comp.backlink_opportunity_searches.map((q, idx) => (
                  <code key={idx} className="rounded bg-slate-100 px-2 py-0.5 text-[11px] text-slate-800">{q}</code>
                ))}
              </div>
            </div>
            <div>
              <span className="font-semibold text-slate-700">Shared Client Opportunities:</span>
              <ul className="mt-1 list-disc pl-4 text-slate-600">
                {comp.shared_opportunity_suggestions.map((s, idx) => <li key={idx}>{s}</li>)}
              </ul>
            </div>
          </article>
        ))}
      </div>
    </div>
  );
}

interface AnchorPanelProps {
  workspace: CampaignWorkspaceState;
  onRefresh: () => Promise<void>;
  onError: (msg: string) => void;
}

export function AnchorStrategyPanel({
  workspace,
  onRefresh,
  onError,
}: AnchorPanelProps) {
  const [generating, setGenerating] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState("");

  const handleGenerate = async () => {
    setGenerating(true);
    try {
      await generateAnchors(
        workspace.campaign.campaign_id,
        workspace.campaign.target_landing_pages,
        workspace.campaign.target_keywords
      );
      await onRefresh();
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to generate anchors");
    } finally {
      setGenerating(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
        <div>
          <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
            <AnchorIcon className="h-4 w-4 text-indigo-600" />
            5. Intelligent Anchor Text Strategy (All 7 Natural Anchor Categories)
          </h3>
          <p className="mt-0.5 text-xs text-slate-500">
            Tracks usage counts and flags unnatural or repetitive exact-match anchors without forcing arbitrary percentage ratios.
          </p>
        </div>
        <button
          type="button"
          disabled={generating}
          onClick={() => void handleGenerate()}
          className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
        >
          {generating ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
          Generate 7-Type Anchor Plan
        </button>
      </div>

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Anchor Type</th>
                <th className="px-4 py-3">Anchor Text</th>
                <th className="px-4 py-3">Landing Page</th>
                <th className="px-4 py-3">Usage / Health</th>
                <th className="px-4 py-3">Approved</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {workspace.anchors.map((a) => (
                <tr key={a.anchor_id} className="align-top">
                  <td className="px-4 py-3 font-semibold text-indigo-700">{a.anchor_type}</td>
                  <td className="px-4 py-3">
                    {editingId === a.anchor_id ? (
                      <div className="flex gap-1.5">
                        <input
                          value={editDraft}
                          onChange={(e) => setEditDraft(e.target.value)}
                          className="rounded border border-slate-300 px-2 py-1 text-xs"
                        />
                        <button
                          type="button"
                          onClick={async () => {
                            await updateAnchor(a.anchor_id, { anchor_text: editDraft });
                            setEditingId(null);
                            await onRefresh();
                          }}
                          className="rounded bg-indigo-600 px-2 py-1 text-white"
                        >
                          Save
                        </button>
                      </div>
                    ) : (
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-slate-900">{a.anchor_text}</span>
                        <button
                          type="button"
                          onClick={() => {
                            setEditingId(a.anchor_id);
                            setEditDraft(a.anchor_text);
                          }}
                          className="text-[11px] text-indigo-600 hover:underline"
                        >
                          Edit
                        </button>
                      </div>
                    )}
                    <div className="mt-0.5 text-[11px] text-slate-500">{a.rationale}</div>
                  </td>
                  <td className="px-4 py-3 font-mono text-[11px] text-slate-600">{a.target_landing_page}</td>
                  <td className="px-4 py-3">
                    <div className="font-medium text-slate-700">{a.usage_count} use(s)</div>
                    {a.repetition_warning && (
                      <div className="mt-1 inline-flex items-center gap-1 rounded bg-amber-50 px-1.5 py-0.5 text-[10px] text-amber-800">
                        <AlertTriangle className="h-3 w-3 shrink-0" /> {a.repetition_warning}
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <input
                      type="checkbox"
                      checked={a.approved}
                      onChange={async (e) => {
                        await updateAnchor(a.anchor_id, { approved: e.target.checked });
                        await onRefresh();
                      }}
                      className="h-4 w-4 rounded text-indigo-600"
                    />
                  </td>
                </tr>
              ))}
              {workspace.anchors.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                    Click &ldquo;Generate 7-Type Anchor Plan&rdquo; to create natural anchor variations per landing page.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
