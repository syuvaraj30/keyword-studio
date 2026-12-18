import { useState, type FormEvent } from "react";
import {
  Check,
  Copy,
  Download,
  FileText,
  Loader2,
  RefreshCw,
  Save,
  Sparkles,
} from "lucide-react";
import {
  generateContentKits,
  getStage3ExportUrl,
  regenerateContentSection,
  updateContentAsset,
} from "../../stage3Api";
import {
  CONTENT_FORMATS,
  type CampaignWorkspaceState,
  type ContentAssetRecord,
} from "../../stage3Types";

interface ContentStudioPanelProps {
  workspace: CampaignWorkspaceState;
  preselectedProspectIds: string[];
  onRefresh: () => Promise<void>;
  onError: (msg: string) => void;
}

export function ContentStudioPanel({
  workspace,
  preselectedProspectIds,
  onRefresh,
  onError,
}: ContentStudioPanelProps) {
  const [selectedProspects, setSelectedProspects] = useState<string[]>(
    preselectedProspectIds.length > 0
      ? preselectedProspectIds
      : workspace.prospects.slice(0, 2).map((p) => p.prospect_id)
  );
  const [contentFormat, setContentFormat] = useState<string>(CONTENT_FORMATS[0]);
  const [anchorChoice, setAnchorChoice] = useState(
    workspace.anchors[0]?.anchor_text ||
      workspace.campaign.target_keywords[0] ||
      workspace.campaign.business_name
  );
  const [destUrl, setDestUrl] = useState(
    workspace.campaign.target_landing_pages[0] || workspace.campaign.website_url
  );
  const [generating, setGenerating] = useState(false);

  const [editingId, setEditingId] = useState<string | null>(null);
  const [editHeadline, setEditHeadline] = useState("");
  const [editBody, setEditBody] = useState("");
  const [editBio, setEditBio] = useState("");
  const [regenKey, setRegenKey] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const handleGenerate = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedProspects.length) {
      onError("Select at least one prospect to generate a content kit.");
      return;
    }
    setGenerating(true);
    try {
      await generateContentKits(workspace.campaign.campaign_id, {
        prospect_ids: selectedProspects,
        content_format: contentFormat,
        anchor_text: anchorChoice.trim() || undefined,
        destination_url: destUrl.trim() || undefined,
      });
      await onRefresh();
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to generate content kits");
    } finally {
      setGenerating(false);
    }
  };

  const handleCopy = async (key: string, text: string) => {
    await navigator.clipboard.writeText(text);
    setCopiedKey(key);
    window.setTimeout(() => setCopiedKey(null), 1800);
  };

  const downloadAssetTxt = (a: ContentAssetRecord) => {
    const content = [
      `Website: ${a.website_name}`,
      `Format: ${a.content_format}`,
      `Headline: ${a.headline}`,
      `Anchor Text: ${a.suggested_anchor_text}`,
      `Destination URL: ${a.destination_url}`,
      `Meta Description: ${a.meta_description}`,
      ``,
      `--- BODY CONTENT ---`,
      a.body_content,
      ``,
      `--- SHORT BIO ---`,
      a.short_bio,
      ``,
      `--- IMAGE BRIEF ---`,
      `Prompt: ${a.image_prompt}`,
      `Caption: ${a.image_caption}`,
      `Alt Text: ${a.alt_text}`,
      ``,
      `--- PUBLISHING INSTRUCTIONS ---`,
      a.publishing_instructions,
    ].join("\n");
    const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${a.website_name.toLowerCase().replace(/[^a-z0-9]+/g, "_")}_kit.txt`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  };

  const handleRegenSection = async (
    assetId: string,
    section: "headline" | "body_content" | "short_bio" | "image_prompt" | "publishing_instructions"
  ) => {
    setRegenKey(`${assetId}-${section}`);
    try {
      await regenerateContentSection(assetId, section);
      await onRefresh();
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to regenerate section");
    } finally {
      setRegenKey(null);
    }
  };

  return (
    <div className="space-y-5">
      {/* Studio Generator Bar */}
      <form onSubmit={handleGenerate} className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="flex items-center gap-2 text-base font-bold text-slate-900">
              <FileText className="h-4 w-4 text-indigo-600" />
              6. AI Content Generation Studio (12 Tailored Formats)
            </h3>
            <p className="mt-0.5 text-xs text-slate-500">
              Generates unique, grounded articles, directory listings, infographics, outreach emails, press releases &amp; video scripts tailored per prospect.
            </p>
          </div>
          {workspace.content_assets.length > 0 && (
            <a
              href={getStage3ExportUrl(workspace.campaign.campaign_id, "content")}
              className="inline-flex items-center gap-1 rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <Download className="h-3.5 w-3.5" /> Export Kits CSV
            </a>
          )}
        </div>

        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">Content Format (A–L)</label>
            <select
              value={contentFormat}
              onChange={(e) => setContentFormat(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
            >
              {CONTENT_FORMATS.map((fmt) => (
                <option key={fmt} value={fmt}>{fmt}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">Anchor Text</label>
            <input
              value={anchorChoice}
              onChange={(e) => setAnchorChoice(e.target.value)}
              list="stage3-anchors"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
            <datalist id="stage3-anchors">
              {workspace.anchors.map((a) => (
                <option key={a.anchor_id} value={a.anchor_text} />
              ))}
            </datalist>
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">Destination URL</label>
            <input
              value={destUrl}
              onChange={(e) => setDestUrl(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
          </div>
        </div>

        <div>
          <label className="mb-1.5 block text-xs font-semibold text-slate-700">
            Select Prospects for Bulk / Single Kit Generation ({selectedProspects.length} selected)
          </label>
          <div className="flex max-h-32 flex-wrap gap-1.5 overflow-y-auto rounded-xl border border-slate-200 bg-slate-50 p-2.5">
            {workspace.prospects.map((p) => {
              const checked = selectedProspects.includes(p.prospect_id);
              return (
                <label
                  key={p.prospect_id}
                  className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border px-2.5 py-1 text-[11px] font-medium ${
                    checked
                      ? "border-indigo-500 bg-indigo-50 text-indigo-800"
                      : "border-slate-200 bg-white text-slate-700"
                  }`}
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() =>
                      setSelectedProspects((prev) =>
                        prev.includes(p.prospect_id)
                          ? prev.filter((id) => id !== p.prospect_id)
                          : [...prev, p.prospect_id]
                      )
                    }
                    className="h-3 w-3 rounded text-indigo-600"
                  />
                  {p.website_name}
                </label>
              );
            })}
          </div>
        </div>

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={generating || !selectedProspects.length}
            className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-5 py-2.5 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            {generating ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
            Generate {selectedProspects.length > 1 ? `${selectedProspects.length} Kits` : "Content Kit"}
          </button>
        </div>
      </form>

      {/* Generated Content Asset Cards */}
      <div className="space-y-4">
        {workspace.content_assets.map((a) => {
          const isEditing = editingId === a.asset_id;
          return (
            <article key={a.asset_id} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-3 text-xs">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-[11px] font-bold text-indigo-700">
                      {a.content_format}
                    </span>
                    <span className="font-semibold text-slate-600">Target: {a.website_name}</span>
                    {a.approved && (
                      <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-bold text-emerald-700">
                        Approved
                      </span>
                    )}
                  </div>
                  <h4 className="mt-1 text-sm font-bold text-slate-900">{a.headline}</h4>
                </div>

                <div className="flex flex-wrap gap-1.5">
                  <button
                    type="button"
                    onClick={() =>
                      void handleCopy(`${a.asset_id}-all`, `${a.headline}\n\n${a.body_content}\n\n${a.short_bio}`)
                    }
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50"
                  >
                    {copiedKey === `${a.asset_id}-all` ? <Check className="h-3 w-3 text-emerald-600" /> : <Copy className="h-3 w-3" />}
                    Copy
                  </button>
                  <button
                    type="button"
                    onClick={() => downloadAssetTxt(a)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50"
                  >
                    <Download className="h-3 w-3" /> Download
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      if (isEditing) {
                        setEditingId(null);
                      } else {
                        setEditingId(a.asset_id);
                        setEditHeadline(a.headline);
                        setEditBody(a.body_content);
                        setEditBio(a.short_bio);
                      }
                    }}
                    className="rounded-lg border border-slate-200 px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50"
                  >
                    {isEditing ? "Cancel" : "Edit"}
                  </button>
                  <button
                    type="button"
                    onClick={async () => {
                      await updateContentAsset(a.asset_id, { approved: !a.approved });
                      await onRefresh();
                    }}
                    className={`rounded-lg px-2.5 py-1 font-semibold ${
                      a.approved
                        ? "border border-emerald-300 bg-emerald-50 text-emerald-800"
                        : "bg-emerald-700 text-white hover:bg-emerald-800"
                    }`}
                  >
                    {a.approved ? "Approved ✓" : "Approve Kit"}
                  </button>
                </div>
              </div>

              {isEditing ? (
                <div className="space-y-2.5">
                  <input value={editHeadline} onChange={(e) => setEditHeadline(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-1.5 font-semibold" />
                  <textarea rows={5} value={editBody} onChange={(e) => setEditBody(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2" />
                  <input value={editBio} onChange={(e) => setEditBio(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-1.5" />
                  <button
                    type="button"
                    onClick={async () => {
                      await updateContentAsset(a.asset_id, {
                        headline: editHeadline,
                        body_content: editBody,
                        short_bio: editBio,
                      });
                      setEditingId(null);
                      await onRefresh();
                    }}
                    className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 font-semibold text-white"
                  >
                    <Save className="h-3.5 w-3.5" /> Save Changes
                  </button>
                </div>
              ) : (
                <div className="space-y-3">
                  <div className="whitespace-pre-line rounded-xl border border-slate-200 bg-slate-50 p-3 text-slate-700">
                    {a.body_content}
                  </div>
                  <div className="flex flex-wrap gap-2 text-[11px]">
                    <button
                      type="button"
                      disabled={regenKey !== null}
                      onClick={() => void handleRegenSection(a.asset_id, "headline")}
                      className="inline-flex items-center gap-1 rounded border border-slate-200 px-2 py-0.5 text-slate-600 hover:bg-slate-50"
                    >
                      <RefreshCw className="h-3 w-3" /> Regen Headline
                    </button>
                    <button
                      type="button"
                      disabled={regenKey !== null}
                      onClick={() => void handleRegenSection(a.asset_id, "body_content")}
                      className="inline-flex items-center gap-1 rounded border border-slate-200 px-2 py-0.5 text-slate-600 hover:bg-slate-50"
                    >
                      <RefreshCw className="h-3 w-3" /> Regen Article
                    </button>
                    <button
                      type="button"
                      disabled={regenKey !== null}
                      onClick={() => void handleRegenSection(a.asset_id, "image_prompt")}
                      className="inline-flex items-center gap-1 rounded border border-slate-200 px-2 py-0.5 text-slate-600 hover:bg-slate-50"
                    >
                      <RefreshCw className="h-3 w-3" /> Regen Image Brief
                    </button>
                  </div>
                </div>
              )}

              <div className="grid gap-3 border-t border-slate-100 pt-3 sm:grid-cols-3 text-[11px]">
                <div>
                  <span className="font-semibold text-slate-500">Short Bio:</span>{" "}
                  <span className="text-slate-700">{a.short_bio}</span>
                </div>
                <div>
                  <span className="font-semibold text-slate-500">Anchor → URL:</span>{" "}
                  <strong className="text-indigo-700">{a.suggested_anchor_text}</strong> →{" "}
                  <span className="font-mono">{a.destination_url}</span>
                </div>
                <div>
                  <span className="font-semibold text-slate-500">Publishing Notes:</span>{" "}
                  <span className="text-slate-600">{a.publishing_instructions}</span>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-4 rounded-xl border border-slate-200 bg-slate-50/60 p-3 text-[11px]">
                {a.svg_data_uri && (
                  <img src={a.svg_data_uri} alt={a.alt_text} className="h-16 w-24 rounded border border-slate-200 object-cover" />
                )}
                <div className="space-y-1 flex-1">
                  <div><strong>Image Prompt:</strong> {a.image_prompt}</div>
                  <div><strong>Caption:</strong> {a.image_caption} | <strong>Alt:</strong> {a.alt_text}</div>
                  <div className="text-emerald-800"><strong>AI Quality Evaluation:</strong> {a.quality_evaluation_notes}</div>
                </div>
              </div>
            </article>
          );
        })}
      </div>
    </div>
  );
}
