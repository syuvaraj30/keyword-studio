import { useState, type FormEvent } from "react";
import {
  CheckCircle2,
  Copy,
  ExternalLink,
  Loader2,
  RefreshCw,
  Send,
  ShieldCheck,
} from "lucide-react";
import {
  pollStage3Job,
  publishViaAuthorizedApi,
  recheckBacklinkRecord,
  startStage3BatchJob,
  updateOutreachRecord,
  verifyPublishedBacklinkUrl,
} from "../../stage3Api";
import {
  OUTREACH_STATUSES,
  type CampaignWorkspaceState,
  type OutreachPublishRecord,
} from "../../stage3Types";

interface OutreachProps {
  workspace: CampaignWorkspaceState;
  onRefresh: () => Promise<void>;
  onError: (msg: string) => void;
}

export function OutreachManagerPanel({ workspace, onRefresh, onError }: OutreachProps) {
  const [pubDrafts, setPubDrafts] = useState<Record<string, string>>({});
  const [verifyingId, setVerifyingId] = useState<string | null>(null);
  const [apiModalRecord, setApiModalRecord] = useState<OutreachPublishRecord | null>(null);
  const [apiMode, setApiMode] = useState<"wordpress" | "webhook">("wordpress");
  const [apiEndpoint, setApiEndpoint] = useState("");
  const [wpUser, setWpUser] = useState("");
  const [wpPass, setWpPass] = useState("");
  const [publishingApi, setPublishingApi] = useState(false);

  const handleStatusChange = async (id: string, status: string) => {
    await updateOutreachRecord(id, { status });
    await onRefresh();
  };

  const handleSubmitAndVerify = async (rec: OutreachPublishRecord) => {
    const pubUrl = (pubDrafts[rec.outreach_id] ?? rec.published_url ?? "").trim();
    if (!pubUrl) {
      onError("Enter the published URL before verifying.");
      return;
    }
    setVerifyingId(rec.outreach_id);
    try {
      await verifyPublishedBacklinkUrl(workspace.campaign.campaign_id, {
        published_url: pubUrl,
        target_url: rec.target_url,
        prospect_id: rec.prospect_id,
        outreach_id: rec.outreach_id,
        website_name: rec.website_name,
      });
      await onRefresh();
    } catch (err) {
      onError(err instanceof Error ? err.message : "Verification failed");
    } finally {
      setVerifyingId(null);
    }
  };

  const handleApiPublish = async (e: FormEvent) => {
    e.preventDefault();
    if (!apiModalRecord) return;
    setPublishingApi(true);
    try {
      await publishViaAuthorizedApi(apiModalRecord.outreach_id, {
        mode: apiMode,
        endpoint_url: apiEndpoint.trim(),
        username: wpUser.trim() || undefined,
        application_password: wpPass.trim() || undefined,
      });
      setApiModalRecord(null);
      await onRefresh();
    } catch (err) {
      onError(err instanceof Error ? err.message : "Authorized publish failed");
    } finally {
      setPublishingApi(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-sky-200 bg-sky-50 px-4 py-3 text-xs text-sky-950">
        <strong>7. Outreach &amp; Publishing Manager:</strong> Supports Manual publishing kits (you open the site &amp; handle any sign-in/CAPTCHA yourself), Email outreach drafts, WordPress REST API, and Authorized Webhooks.
      </div>

      {workspace.outreach_records.map((rec) => {
        const asset = workspace.content_assets.find((a) => a.asset_id === rec.asset_id);
        const pubVal = pubDrafts[rec.outreach_id] ?? rec.published_url ?? "";
        return (
          <div key={rec.outreach_id} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs text-xs space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h4 className="text-sm font-bold text-slate-900">{rec.website_name}</h4>
                  <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px]">{rec.opportunity_category}</span>
                  <span className="rounded bg-indigo-50 px-2 py-0.5 text-[11px] font-semibold text-indigo-700">
                    {rec.publishing_method}
                  </span>
                </div>
                <div className="mt-1 text-slate-500">
                  Target: <span className="font-mono">{rec.target_url}</span> • Anchor: <strong>{rec.anchor_text}</strong>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <select
                  value={rec.status}
                  onChange={(e) => void handleStatusChange(rec.outreach_id, e.target.value)}
                  className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-semibold text-slate-800"
                >
                  {OUTREACH_STATUSES.map((s) => (
                    <option key={s} value={s}>{s}</option>
                  ))}
                </select>
                <a
                  href={rec.website_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-3 py-1.5 font-semibold text-white hover:bg-slate-800"
                >
                  Open Website <ExternalLink className="h-3 w-3" />
                </a>
                {asset && (
                  <button
                    type="button"
                    onClick={() => {
                      setApiModalRecord(rec);
                      setApiEndpoint("");
                    }}
                    className="inline-flex items-center gap-1 rounded-lg border border-indigo-300 bg-indigo-50 px-2.5 py-1.5 font-semibold text-indigo-700 hover:bg-indigo-100"
                  >
                    <Send className="h-3 w-3" /> API / WordPress Publish
                  </button>
                )}
              </div>
            </div>

            {/* Manual Copy Bar */}
            {asset && (
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => void navigator.clipboard.writeText(`${asset.headline}\n\n${asset.body_content}`)}
                  className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 hover:bg-slate-50"
                >
                  <Copy className="h-3 w-3" /> Copy Content
                </button>
                <button
                  type="button"
                  onClick={() => void navigator.clipboard.writeText(asset.short_bio)}
                  className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 hover:bg-slate-50"
                >
                  <Copy className="h-3 w-3" /> Copy Bio
                </button>
                <button
                  type="button"
                  onClick={() => void navigator.clipboard.writeText(rec.target_url)}
                  className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 hover:bg-slate-50"
                >
                  <Copy className="h-3 w-3" /> Copy Link
                </button>
                {rec.email_subject && (
                  <button
                    type="button"
                    onClick={() => void navigator.clipboard.writeText(`Subject: ${rec.email_subject}\n\n${rec.email_body}`)}
                    className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 hover:bg-slate-50"
                  >
                    <Copy className="h-3 w-3" /> Copy Outreach Email
                  </button>
                )}
              </div>
            )}

            {rec.api_response_note && (
              <p className="text-[11px] font-medium text-emerald-700">{rec.api_response_note}</p>
            )}

            {/* Published URL + Direct Verification */}
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
              <input
                type="url"
                value={pubVal}
                onChange={(e) => setPubDrafts((p) => ({ ...p, [rec.outreach_id]: e.target.value }))}
                placeholder="Paste live published URL once posted..."
                className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
              />
              <button
                type="button"
                disabled={verifyingId === rec.outreach_id}
                onClick={() => void handleSubmitAndVerify(rec)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-3.5 py-1.5 font-semibold text-white hover:bg-emerald-800 disabled:opacity-60"
              >
                {verifyingId === rec.outreach_id ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <CheckCircle2 className="h-3.5 w-3.5" />}
                Save URL &amp; Verify Backlink
              </button>
            </div>
          </div>
        );
      })}

      {workspace.outreach_records.length === 0 && (
        <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-xs text-slate-500">
          Generate a content kit in Module 6 to create outreach &amp; publishing records automatically.
        </div>
      )}

      {/* WordPress / Authorized API Publishing Modal */}
      {apiModalRecord && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4">
          <form onSubmit={handleApiPublish} className="w-full max-w-md space-y-3 rounded-2xl bg-white p-5 shadow-xl text-xs">
            <h4 className="text-sm font-bold text-slate-900">
              Authorized API Publishing — {apiModalRecord.website_name}
            </h4>
            <select
              value={apiMode}
              onChange={(e) => setApiMode(e.target.value as "wordpress" | "webhook")}
              className="w-full rounded-lg border border-slate-300 px-3 py-2"
            >
              <option value="wordpress">WordPress REST API (Application Password)</option>
              <option value="webhook">Authorized Webhook / Custom API (JSON POST)</option>
            </select>
            <input
              type="url"
              required
              value={apiEndpoint}
              onChange={(e) => setApiEndpoint(e.target.value)}
              placeholder={apiMode === "wordpress" ? "https://partner-site.com" : "https://hook.make.com/..."}
              className="w-full rounded-lg border border-slate-300 px-3 py-2"
            />
            {apiMode === "wordpress" && (
              <div className="grid gap-2 sm:grid-cols-2">
                <input required value={wpUser} onChange={(e) => setWpUser(e.target.value)} placeholder="WP Username" className="rounded-lg border border-slate-300 px-3 py-2" />
                <input required type="password" value={wpPass} onChange={(e) => setWpPass(e.target.value)} placeholder="Application Password" className="rounded-lg border border-slate-300 px-3 py-2" />
              </div>
            )}
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setApiModalRecord(null)} className="rounded-lg border border-slate-300 px-3 py-1.5">
                Cancel
              </button>
              <button type="submit" disabled={publishingApi} className="rounded-lg bg-indigo-600 px-4 py-1.5 font-semibold text-white">
                {publishingApi ? "Publishing..." : "Publish Now"}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}

interface VerifProps {
  mode: "verification" | "monitoring";
  workspace: CampaignWorkspaceState;
  onRefresh: () => Promise<void>;
  onError: (msg: string) => void;
}

export function VerificationAndMonitoringPanel({
  mode,
  workspace,
  onRefresh,
  onError,
}: VerifProps) {
  const [pubUrl, setPubUrl] = useState("");
  const [targetUrl, setTargetUrl] = useState(workspace.campaign.website_url);
  const [verifying, setVerifying] = useState(false);
  const [recheckId, setRecheckId] = useState<string | null>(null);
  const [monFilter, setMonFilter] = useState<"ALL" | "ACTIVE" | "LOST" | "CHANGED">("ALL");
  const [batchMsg, setBatchMsg] = useState<string | null>(null);

  const handleManualVerify = async (e: FormEvent) => {
    e.preventDefault();
    setVerifying(true);
    try {
      await verifyPublishedBacklinkUrl(workspace.campaign.campaign_id, {
        published_url: pubUrl.trim(),
        target_url: targetUrl.trim() || workspace.campaign.website_url,
      });
      setPubUrl("");
      await onRefresh();
    } catch (err) {
      onError(err instanceof Error ? err.message : "Verification error");
    } finally {
      setVerifying(false);
    }
  };

  const handleRecheck = async (id: string) => {
    setRecheckId(id);
    try {
      await recheckBacklinkRecord(id);
      await onRefresh();
    } catch (err) {
      onError(err instanceof Error ? err.message : "Recheck failed");
    } finally {
      setRecheckId(null);
    }
  };

  const handleRecheckAll = async () => {
    setBatchMsg("Starting monitoring recheck...");
    const job = await startStage3BatchJob(workspace.campaign.campaign_id, "recheck_all");
    const timer = window.setInterval(async () => {
      try {
        const st = await pollStage3Job(job.job_id);
        setBatchMsg(`${st.message} (${st.progress}%)`);
        if (st.status === "completed" || st.status === "failed") {
          window.clearInterval(timer);
          setBatchMsg(null);
          await onRefresh();
        }
      } catch {
        window.clearInterval(timer);
        setBatchMsg(null);
      }
    }, 900);
  };

  const visibleLinks = workspace.backlinks.filter((b) => {
    if (monFilter === "ACTIVE") return b.verification_status === "Verified live";
    if (monFilter === "LOST") return b.verification_status === "Lost";
    if (monFilter === "CHANGED") return b.has_changed;
    return true;
  });

  return (
    <div className="space-y-5">
      {mode === "verification" && (
        <form onSubmit={handleManualVerify} className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
            <ShieldCheck className="h-4 w-4 text-emerald-600" />
            8. Real Backend Backlink Verification Engine
          </h3>
          <p className="text-xs text-slate-500">
            Fetches the actual published page (with SSRF &amp; redirect protection), checks HTTP status, parses &lt;a&gt; tags, destination URL, anchor text, rel attributes (nofollow/sponsored/UGC/dofollow), canonical URL, and indexability headers.
          </p>
          <div className="grid gap-3 sm:grid-cols-2">
            <input
              type="url"
              required
              value={pubUrl}
              onChange={(e) => setPubUrl(e.target.value)}
              placeholder="Published URL to inspect (e.g. https://blog.example/post)"
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
            <input
              type="url"
              value={targetUrl}
              onChange={(e) => setTargetUrl(e.target.value)}
              placeholder="Expected client target URL"
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
          </div>
          <div className="flex justify-end">
            <button
              type="submit"
              disabled={verifying}
              className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-700 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-800 disabled:opacity-60"
            >
              {verifying ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <CheckCircle2 className="h-3.5 w-3.5" />}
              Run Live Verification
            </button>
          </div>
        </form>
      )}

      {mode === "monitoring" && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
          <div className="flex flex-wrap gap-1.5 text-xs">
            {(["ALL", "ACTIVE", "LOST", "CHANGED"] as const).map((f) => (
              <button
                key={f}
                type="button"
                onClick={() => setMonFilter(f)}
                className={`rounded-lg px-3 py-1.5 font-semibold ${
                  monFilter === f ? "bg-slate-900 text-white" : "border border-slate-200 text-slate-700"
                }`}
              >
                {f}
              </button>
            ))}
          </div>
          <button
            type="button"
            disabled={!workspace.backlinks.length || Boolean(batchMsg)}
            onClick={() => void handleRecheckAll()}
            className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            {batchMsg || "Recheck All Backlinks"}
          </button>
        </div>
      )}

      {/* Backlinks Table */}
      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Published URL → Target URL</th>
                <th className="px-4 py-3">Anchor Extracted</th>
                <th className="px-4 py-3">HTTP / Indexability</th>
                <th className="px-4 py-3">Link Type / Rel</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Recheck</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {visibleLinks.map((b) => (
                <tr key={b.backlink_id} className="align-top">
                  <td className="px-4 py-3">
                    <div className="font-semibold text-slate-900">{b.website_name}</div>
                    <div className="font-mono text-[11px] text-indigo-600">{b.published_url}</div>
                    <div className="font-mono text-[11px] text-slate-500">→ {b.observed_destination_url || b.target_url}</div>
                    {b.canonical_url && (
                      <div className="text-[10px] text-slate-400">Canonical: {b.canonical_url}</div>
                    )}
                  </td>
                  <td className="px-4 py-3 font-medium text-slate-800">{b.extracted_anchor_text || "—"}</td>
                  <td className="px-4 py-3">
                    <div>HTTP {b.http_status ?? "—"}</div>
                    <div className="text-[11px] text-slate-500">{b.indexable_indicator}</div>
                  </td>
                  <td className="px-4 py-3">
                    <span className="font-semibold">{b.link_type}</span>
                    {b.rel_attributes.length > 0 && (
                      <div className="text-[10px] text-slate-500">rel=&ldquo;{b.rel_attributes.join(" ")}&rdquo;</div>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-flex rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                        b.verification_status === "Verified live"
                          ? "bg-emerald-50 text-emerald-800"
                          : b.verification_status === "Lost"
                          ? "bg-rose-50 text-rose-800"
                          : "bg-amber-50 text-amber-800"
                      }`}
                    >
                      {b.verification_status}
                    </span>
                    {b.change_summary && (
                      <div className="mt-1 text-[10px] text-amber-700">{b.change_summary}</div>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <button
                      type="button"
                      disabled={recheckId === b.backlink_id}
                      onClick={() => void handleRecheck(b.backlink_id)}
                      className="inline-flex items-center gap-1 rounded border border-slate-300 px-2.5 py-1 hover:bg-slate-50"
                    >
                      <RefreshCw className={`h-3 w-3 ${recheckId === b.backlink_id ? "animate-spin" : ""}`} />
                      Recheck
                    </button>
                  </td>
                </tr>
              ))}
              {visibleLinks.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                    No verified or monitored backlink records yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Immutable Monitoring History */}
      {mode === "monitoring" && workspace.monitoring_history.length > 0 && (
        <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
          <h4 className="mb-2.5 text-xs font-bold uppercase tracking-wider text-slate-500">
            Immutable Monitoring History (Never Deleted)
          </h4>
          <div className="space-y-1.5 text-xs">
            {workspace.monitoring_history.slice(0, 20).map((h) => (
              <div key={h.history_id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-50 px-3 py-2">
                <span>
                  <strong className="text-slate-900">{h.current_status}</strong> — {h.published_url} ({h.link_type})
                  {h.change_details.length > 0 && (
                    <span className="ml-2 text-amber-700">[{h.change_details.join("; ")}]</span>
                  )}
                </span>
                <span className="font-mono text-[11px] text-slate-400">
                  {new Date(h.checked_at).toLocaleString()}
                </span>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
