import { useEffect, useMemo, useState, type FormEvent } from "react";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  Download,
  ExternalLink,
  FileText,
  Image as ImageIcon,
  Link2,
  Loader2,
  ShieldCheck,
  Sparkles,
  Trash2,
  Video,
} from "lucide-react";
import {
  deleteSeoSubmission,
  generateSeoOutreach,
  getSeoOutreachExportUrl,
  listSeoSubmissions,
  listWebsites,
  updateSeoSubmission,
  verifySeoBacklink,
} from "../api";
import type { KeywordSearchOutput, SeoSiteSubmissionItem } from "../types";

interface SeoBacklinksTabProps {
  run: KeywordSearchOutput;
  onUnauthorized: () => void;
}

const STATUS_BADGE: Record<string, string> = {
  READY_TO_POST: "bg-indigo-50 text-indigo-700 ring-indigo-600/20",
  MANUAL_VERIFICATION_REQUIRED: "bg-amber-50 text-amber-800 ring-amber-600/20",
  USER_POSTED: "bg-sky-50 text-sky-700 ring-sky-600/20",
  BACKLINK_VERIFIED: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  LINK_NOT_FOUND: "bg-rose-50 text-rose-700 ring-rose-600/20",
};

export function SeoBacklinksTab({ run, onUnauthorized }: SeoBacklinksTabProps) {
  const suggestedAnchors = useMemo(
    () =>
      run.keywords
        .filter((k) => k.is_selected)
        .slice(0, 8)
        .map((k) => k.keyword_text),
    [run.keywords]
  );

  const [targetBacklinkUrl, setTargetBacklinkUrl] = useState("");
  const [targetSitesText, setTargetSitesText] = useState(
    "https://medium.com\nhttps://www.linkedin.com\nhttps://www.justdial.com"
  );
  const [anchorsText, setAnchorsText] = useState(suggestedAnchors.join(", "));
  const [includeText, setIncludeText] = useState(true);
  const [includeImage, setIncludeImage] = useState(true);
  const [includeVideo, setIncludeVideo] = useState(true);

  const [submissions, setSubmissions] = useState<SeoSiteSubmissionItem[]>([]);
  const [isGenerating, setIsGenerating] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [activeAssetTab, setActiveAssetTab] = useState<
    Record<string, "text" | "image" | "video">
  >({});
  const [publishedDrafts, setPublishedDrafts] = useState<Record<string, string>>({});
  const [verifyingId, setVerifyingId] = useState<string | null>(null);

  useEffect(() => {
    setAnchorsText(suggestedAnchors.join(", "));
  }, [suggestedAnchors]);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const [sites, items] = await Promise.all([
          listWebsites(run.metadata.run_id),
          listSeoSubmissions(run.metadata.run_id),
        ]);
        if (cancelled) return;
        setSubmissions(items);
        if (!targetBacklinkUrl) {
          if (sites.length > 0) {
            setTargetBacklinkUrl(`${window.location.origin}${sites[0].base_url}`);
          } else {
            const slug = run.business_name.toLowerCase().replace(/[^a-z0-9]+/g, "");
            setTargetBacklinkUrl(`https://${slug || "example"}.com`);
          }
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
  }, [run.metadata.run_id, run.business_name, onUnauthorized]);

  const copyText = async (key: string, value: string) => {
    await navigator.clipboard.writeText(value);
    setCopiedKey(key);
    window.setTimeout(() => setCopiedKey(null), 1800);
  };

  const handleGenerate = async (e: FormEvent) => {
    e.preventDefault();
    const siteLines = targetSitesText
      .split(/[\n,]+/)
      .map((s) => s.trim())
      .filter(Boolean);
    if (!siteLines.length) {
      setErrorMsg("Enter at least one target website URL.");
      return;
    }

    setIsGenerating(true);
    setErrorMsg(null);
    try {
      const anchors = anchorsText
        .split(",")
        .map((a) => a.trim())
        .filter(Boolean);

      const created = await generateSeoOutreach({
        run_id: run.metadata.run_id,
        business_name: run.business_name,
        target_backlink_url: targetBacklinkUrl.trim(),
        target_sites: siteLines,
        anchor_keywords: anchors,
        include_text: includeText,
        include_image: includeImage,
        include_video: includeVideo,
      });
      setSubmissions((prev) => [...created, ...prev]);
    } catch (err) {
      if (err instanceof Error && err.name === "UnauthorizedError") {
        onUnauthorized();
        return;
      }
      setErrorMsg(err instanceof Error ? err.message : "Failed to generate outreach packages");
    } finally {
      setIsGenerating(false);
    }
  };

  const handleVerify = async (item: SeoSiteSubmissionItem) => {
    const pubUrl = (publishedDrafts[item.submission_id] ?? item.published_url ?? "").trim();
    if (!pubUrl) {
      setErrorMsg("Paste the live published URL before verifying the backlink.");
      return;
    }
    setVerifyingId(item.submission_id);
    setErrorMsg(null);
    try {
      const updated = await verifySeoBacklink(item.submission_id, pubUrl);
      setSubmissions((prev) =>
        prev.map((s) => (s.submission_id === updated.submission_id ? updated : s))
      );
    } catch (err) {
      if (err instanceof Error && err.name === "UnauthorizedError") {
        onUnauthorized();
        return;
      }
      setErrorMsg(err instanceof Error ? err.message : "Failed to verify published URL");
    } finally {
      setVerifyingId(null);
    }
  };

  const handleMarkPosted = async (item: SeoSiteSubmissionItem) => {
    const pubUrl = (publishedDrafts[item.submission_id] ?? item.published_url ?? "").trim();
    try {
      const updated = await updateSeoSubmission(item.submission_id, {
        status: "USER_POSTED",
        published_url: pubUrl || undefined,
      });
      setSubmissions((prev) =>
        prev.map((s) => (s.submission_id === updated.submission_id ? updated : s))
      );
    } catch (err) {
      if (err instanceof Error && err.name === "UnauthorizedError") {
        onUnauthorized();
      }
    }
  };

  const handleDelete = async (submissionId: string) => {
    try {
      await deleteSeoSubmission(submissionId);
      setSubmissions((prev) => prev.filter((s) => s.submission_id !== submissionId));
    } catch (err) {
      if (err instanceof Error && err.name === "UnauthorizedError") {
        onUnauthorized();
      }
    }
  };

  const verifiedCount = submissions.filter((s) => s.status === "BACKLINK_VERIFIED").length;

  return (
    <div className="space-y-6">
      {/* Human-in-the-loop compliance notice */}
      <div className="rounded-xl border border-sky-200 bg-sky-50/80 px-4 py-3 text-xs leading-relaxed text-sky-950">
        <div className="flex items-start gap-2">
          <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-sky-700" />
          <div>
            <p className="font-semibold">
              Compliant Off-Page SEO &amp; Multi-Format Content Workflow (You Handle Sign-In &amp; CAPTCHA)
            </p>
            <p className="mt-0.5 text-sky-900">
              1. Enter the target sites you want to publish on. 2. Generate tailored{" "}
              <strong>Text Posts</strong>, <strong>Downloadable Graphics</strong>, and{" "}
              <strong>Video Scripts</strong> anchored to your keywords. 3. Open each site to sign in
              and complete any CAPTCHA/verification directly, post your assets, and paste the live URL
              back here to verify the backlink (`dofollow` / `nofollow` + HTTP status).
            </p>
          </div>
        </div>
      </div>

      {/* Intake Form */}
      <form
        onSubmit={handleGenerate}
        className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-base font-bold text-slate-900">
              <Link2 className="h-4 w-4 text-indigo-600" />
              Stage 3: Off-Page SEO &amp; Backlink Publishing Kits
            </h2>
            <p className="mt-0.5 text-xs text-slate-600">
              Generates tailored text, image, and video packages specifically for the sites you provide.
            </p>
          </div>
          {submissions.length > 0 && (
            <a
              href={getSeoOutreachExportUrl(run.metadata.run_id)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <Download className="h-3.5 w-3.5" /> Export All Kits (CSV)
            </a>
          )}
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">
              Target Website URL to Build Backlinks For <span className="text-rose-500">*</span>
            </label>
            <input
              type="url"
              required
              value={targetBacklinkUrl}
              onChange={(e) => setTargetBacklinkUrl(e.target.value)}
              placeholder="https://yourbusiness.com"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">
              Anchor Keywords (comma-separated from Stage 1)
            </label>
            <input
              type="text"
              value={anchorsText}
              onChange={(e) => setAnchorsText(e.target.value)}
              placeholder="keyword 1, keyword 2"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>
        </div>

        <div>
          <label className="mb-1 block text-xs font-semibold text-slate-700">
            Sites Provided By You (one URL per line — directories, guest blogs, social, video platforms)
          </label>
          <textarea
            rows={4}
            required
            value={targetSitesText}
            onChange={(e) => setTargetSitesText(e.target.value)}
            placeholder={"https://medium.com\nhttps://www.linkedin.com\nhttps://www.houzz.in"}
            className="w-full rounded-xl border border-slate-300 px-3 py-2 font-mono text-xs focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-4 text-xs font-medium text-slate-700">
            <label className="inline-flex items-center gap-1.5">
              <input
                type="checkbox"
                checked={includeText}
                onChange={(e) => setIncludeText(e.target.checked)}
                className="h-3.5 w-3.5 rounded text-indigo-600"
              />
              <FileText className="h-3.5 w-3.5 text-indigo-600" />
              Text Article / Profile + Anchor
            </label>
            <label className="inline-flex items-center gap-1.5">
              <input
                type="checkbox"
                checked={includeImage}
                onChange={(e) => setIncludeImage(e.target.checked)}
                className="h-3.5 w-3.5 rounded text-indigo-600"
              />
              <ImageIcon className="h-3.5 w-3.5 text-emerald-600" />
              Image Asset &amp; Caption
            </label>
            <label className="inline-flex items-center gap-1.5">
              <input
                type="checkbox"
                checked={includeVideo}
                onChange={(e) => setIncludeVideo(e.target.checked)}
                className="h-3.5 w-3.5 rounded text-indigo-600"
              />
              <Video className="h-3.5 w-3.5 text-amber-600" />
              Video Script &amp; Description
            </label>
          </div>

          <button
            type="submit"
            disabled={isGenerating}
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-xs font-semibold text-white shadow-xs transition hover:bg-indigo-700 disabled:opacity-60"
          >
            {isGenerating ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Sparkles className="h-4 w-4" />
            )}
            {isGenerating ? "Preparing Site Kits..." : "Inspect Sites & Prepare Kits"}
          </button>
        </div>

        {errorMsg && (
          <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
            {errorMsg}
          </div>
        )}
      </form>

      {/* Queue Summary */}
      {submissions.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
          <span>
            <strong>{submissions.length}</strong> target site kit(s) prepared •{" "}
            <strong className="text-emerald-700">{verifiedCount}</strong> verified live backlink(s)
          </span>
        </div>
      )}

      {/* Per-Site Outreach Cards */}
      <div className="space-y-4">
        {submissions.map((item) => {
          const tab = activeAssetTab[item.submission_id] || "text";
          const pubInput = publishedDrafts[item.submission_id] ?? item.published_url ?? "";
          return (
            <article
              key={item.submission_id}
              className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs"
            >
              {/* Card Header */}
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-200 bg-slate-50 px-5 py-3.5">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-sm font-bold text-slate-900">
                      {item.site_title || item.target_site_domain}
                    </h3>
                    <span
                      className={`inline-flex rounded-full px-2.5 py-0.5 text-[11px] font-semibold ring-1 ring-inset ${
                        STATUS_BADGE[item.status] || STATUS_BADGE.READY_TO_POST
                      }`}
                    >
                      {item.status.replace(/_/g, " ")}
                    </span>
                    <span className="rounded bg-white px-2 py-0.5 text-[11px] font-medium text-slate-600 ring-1 ring-slate-200">
                      {item.platform_type}
                    </span>
                  </div>
                  <div className="mt-1 flex flex-wrap items-center gap-3 text-xs text-slate-500">
                    <span>Anchor: <strong className="text-slate-700">{item.anchor_text}</strong></span>
                    <span className="truncate max-w-md font-mono text-[11px]">{item.target_site_url}</span>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <a
                    href={item.target_site_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-800"
                  >
                    Open Site to Sign In &amp; Post <ExternalLink className="h-3 w-3" />
                  </a>
                  <button
                    type="button"
                    onClick={() => void handleDelete(item.submission_id)}
                    title="Delete submission"
                    className="rounded-lg border border-slate-200 bg-white p-1.5 text-slate-400 hover:text-rose-600"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>

              {item.gate_notice && (
                <div className="flex items-center gap-2 border-b border-amber-200 bg-amber-50/70 px-5 py-2 text-[11px] text-amber-900">
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-600" />
                  <span>{item.gate_notice}</span>
                </div>
              )}

              {/* Asset Switcher Tabs */}
              <div className="flex gap-1 border-b border-slate-200 px-5 pt-2.5 text-xs font-semibold">
                {item.text_package && (
                  <button
                    type="button"
                    onClick={() =>
                      setActiveAssetTab((p) => ({ ...p, [item.submission_id]: "text" }))
                    }
                    className={`border-b-2 px-3 py-2 transition ${
                      tab === "text"
                        ? "border-indigo-600 text-indigo-700"
                        : "border-transparent text-slate-500 hover:text-slate-800"
                    }`}
                  >
                    Text Post &amp; Backlink
                  </button>
                )}
                {item.image_package && (
                  <button
                    type="button"
                    onClick={() =>
                      setActiveAssetTab((p) => ({ ...p, [item.submission_id]: "image" }))
                    }
                    className={`border-b-2 px-3 py-2 transition ${
                      tab === "image"
                        ? "border-emerald-600 text-emerald-700"
                        : "border-transparent text-slate-500 hover:text-slate-800"
                    }`}
                  >
                    Image Visual &amp; Caption
                  </button>
                )}
                {item.video_package && (
                  <button
                    type="button"
                    onClick={() =>
                      setActiveAssetTab((p) => ({ ...p, [item.submission_id]: "video" }))
                    }
                    className={`border-b-2 px-3 py-2 transition ${
                      tab === "video"
                        ? "border-amber-600 text-amber-700"
                        : "border-transparent text-slate-500 hover:text-slate-800"
                    }`}
                  >
                    Video Script &amp; Description
                  </button>
                )}
              </div>

              {/* Asset Content Body */}
              <div className="p-5 text-xs">
                {tab === "text" && item.text_package && (
                  <div className="space-y-3">
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <span className="font-semibold uppercase text-slate-400">Headline</span>
                        <h4 className="text-sm font-bold text-slate-900">
                          {item.text_package.headline}
                        </h4>
                      </div>
                      <button
                        type="button"
                        onClick={() =>
                          void copyText(
                            `${item.submission_id}-text`,
                            `${item.text_package?.headline}\n\n${item.text_package?.body_copy}`
                          )
                        }
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50"
                      >
                        {copiedKey === `${item.submission_id}-text` ? (
                          <><Check className="h-3.5 w-3.5 text-emerald-600" /> Copied</>
                        ) : (
                          <><Copy className="h-3.5 w-3.5" /> Copy Text Post</>
                        )}
                      </button>
                    </div>
                    <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-slate-700 whitespace-pre-line">
                      {item.text_package.body_copy}
                    </div>
                    <div className="grid gap-3 sm:grid-cols-2">
                      <div className="rounded-lg border border-slate-200 p-2.5">
                        <div className="mb-1 flex items-center justify-between">
                          <span className="font-semibold text-slate-500">Short Bio / Summary</span>
                          <button
                            type="button"
                            onClick={() =>
                              void copyText(`${item.submission_id}-bio`, item.text_package?.summary_bio || "")
                            }
                            className="text-indigo-600 hover:underline"
                          >
                            {copiedKey === `${item.submission_id}-bio` ? "Copied" : "Copy"}
                          </button>
                        </div>
                        <p className="text-slate-700">{item.text_package.summary_bio}</p>
                      </div>
                      <div className="rounded-lg border border-slate-200 p-2.5">
                        <div className="mb-1 flex items-center justify-between">
                          <span className="font-semibold text-slate-500">HTML Link Snippet</span>
                          <button
                            type="button"
                            onClick={() =>
                              void copyText(`${item.submission_id}-html`, item.text_package?.html_snippet || "")
                            }
                            className="text-indigo-600 hover:underline"
                          >
                            {copiedKey === `${item.submission_id}-html` ? "Copied" : "Copy"}
                          </button>
                        </div>
                        <code className="block break-all text-[11px] text-slate-800">
                          {item.text_package.html_snippet}
                        </code>
                      </div>
                    </div>
                  </div>
                )}

                {tab === "image" && item.image_package && (
                  <div className="grid gap-4 sm:grid-cols-[240px_1fr]">
                    <div className="space-y-2">
                      <img
                        src={item.image_package.svg_data_uri}
                        alt={item.image_package.alt_text}
                        className="w-full rounded-xl border border-slate-200"
                      />
                      <a
                        href={item.image_package.svg_data_uri}
                        download={`${item.target_site_domain}_visual.svg`}
                        className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 font-semibold text-slate-700 hover:bg-slate-50"
                      >
                        <Download className="h-3.5 w-3.5" /> Download Graphic (SVG)
                      </a>
                    </div>
                    <div className="space-y-2.5">
                      <div>
                        <span className="font-semibold text-slate-500">Image Title:</span>{" "}
                        <span className="font-bold text-slate-900">{item.image_package.image_title}</span>
                      </div>
                      <div>
                        <span className="font-semibold text-slate-500">Alt Text:</span>{" "}
                        <span className="text-slate-700">{item.image_package.alt_text}</span>
                      </div>
                      <div>
                        <div className="mb-1 flex items-center justify-between">
                          <span className="font-semibold text-slate-500">Post Caption (with Link):</span>
                          <button
                            type="button"
                            onClick={() =>
                              void copyText(`${item.submission_id}-imgcap`, item.image_package?.caption || "")
                            }
                            className="text-indigo-600 hover:underline"
                          >
                            {copiedKey === `${item.submission_id}-imgcap` ? "Copied" : "Copy Caption"}
                          </button>
                        </div>
                        <p className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-slate-700">
                          {item.image_package.caption}
                        </p>
                      </div>
                      <p className="text-[11px] text-slate-500">
                        Visual Direction: {item.image_package.design_brief}
                      </p>
                    </div>
                  </div>
                )}

                {tab === "video" && item.video_package && (
                  <div className="space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <h4 className="text-sm font-bold text-slate-900">
                          {item.video_package.video_title} ({item.video_package.duration_seconds}s)
                        </h4>
                        <p className="mt-0.5 text-indigo-700">
                          <strong>Hook:</strong> &ldquo;{item.video_package.hook_line}&rdquo;
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => {
                          const vp = item.video_package;
                          if (!vp) return;
                          const scriptTxt = [
                            `${vp.video_title}\nHook: ${vp.hook_line}\n`,
                            ...vp.scenes.map(
                              (sc) => `[${sc.timecode}] (${sc.visual_direction}) VO: ${sc.voiceover_line} | On-Screen: ${sc.on_screen_text}`
                            ),
                            `\nDescription:\n${vp.description_with_link}\n${vp.hashtags.join(" ")}`,
                          ].join("\n");
                          void copyText(`${item.submission_id}-vid`, scriptTxt);
                        }}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50"
                      >
                        {copiedKey === `${item.submission_id}-vid` ? (
                          <><Check className="h-3.5 w-3.5 text-emerald-600" /> Copied</>
                        ) : (
                          <><Copy className="h-3.5 w-3.5" /> Copy Script &amp; Description</>
                        )}
                      </button>
                    </div>

                    <div className="overflow-x-auto rounded-xl border border-slate-200">
                      <table className="w-full text-left text-xs">
                        <thead className="bg-slate-50 text-[11px] font-semibold text-slate-500">
                          <tr>
                            <th className="px-3 py-2">Time</th>
                            <th className="px-3 py-2">Visual Shot</th>
                            <th className="px-3 py-2">Voiceover Line</th>
                            <th className="px-3 py-2">On-Screen Text</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {item.video_package.scenes.map((sc, i) => (
                            <tr key={i}>
                              <td className="px-3 py-2 font-mono text-[11px] text-slate-600">{sc.timecode}</td>
                              <td className="px-3 py-2 text-slate-700">{sc.visual_direction}</td>
                              <td className="px-3 py-2 text-slate-900">{sc.voiceover_line}</td>
                              <td className="px-3 py-2 font-medium text-indigo-700">{sc.on_screen_text}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>

                    <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                      <div className="font-semibold text-slate-500">Video Description &amp; Hashtags</div>
                      <p className="mt-1 text-slate-800">{item.video_package.description_with_link}</p>
                      <p className="mt-1 font-medium text-indigo-600">
                        {item.video_package.hashtags.join(" ")}
                      </p>
                    </div>
                  </div>
                )}

                {/* Live Backlink Verification Bar */}
                <div className="mt-4 flex flex-col gap-2 border-t border-slate-200 pt-3 sm:flex-row sm:items-center">
                  <input
                    type="url"
                    value={pubInput}
                    onChange={(e) =>
                      setPublishedDrafts((p) => ({
                        ...p,
                        [item.submission_id]: e.target.value,
                      }))
                    }
                    placeholder="After posting, paste your live published post URL here to verify the backlink..."
                    className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs focus:border-indigo-500 focus:outline-none"
                  />
                  <div className="flex shrink-0 items-center gap-2">
                    <button
                      type="button"
                      onClick={() => void handleMarkPosted(item)}
                      className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      Mark Posted
                    </button>
                    <button
                      type="button"
                      disabled={verifyingId === item.submission_id}
                      onClick={() => void handleVerify(item)}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-800 disabled:opacity-60"
                    >
                      {verifyingId === item.submission_id ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <CheckCircle2 className="h-3.5 w-3.5" />
                      )}
                      Verify Backlink
                    </button>
                  </div>
                </div>

                {item.verified_http_status !== null && (
                  <div className="mt-2 flex flex-wrap items-center gap-3 text-[11px] text-slate-600">
                    <span>HTTP Status: <strong>{item.verified_http_status}</strong></span>
                    <span>
                      Backlink Found:{" "}
                      <strong className={item.backlink_found ? "text-emerald-700" : "text-rose-700"}>
                        {item.backlink_found ? "Yes" : "No"}
                      </strong>
                    </span>
                    {item.rel_attribute && (
                      <span>Rel Attribute: <strong>{item.rel_attribute}</strong></span>
                    )}
                  </div>
                )}
              </div>
            </article>
          );
        })}
      </div>
    </div>
  );
}
