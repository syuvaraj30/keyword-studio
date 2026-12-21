import { useState, type FormEvent } from "react";
import { CheckCircle2, KeyRound, Link2Off, Loader2, ShieldAlert, X } from "lucide-react";
import {
  connectGoogleAdsAccount,
  connectMetaAccount,
  disconnectAdAccount,
} from "../../adsApi";
import type { AdAccountsStatusResponse } from "../../adsTypes";

interface AdAccountsPanelProps {
  status: AdAccountsStatusResponse | null;
  onRefresh: () => Promise<void>;
  onClose: () => void;
}

export function AdAccountsPanel({ status, onRefresh, onClose }: AdAccountsPanelProps) {
  // Meta form
  const [metaName, setMetaName] = useState(status?.meta.account_name || "Primary Meta Ad Account");
  const [metaAccountId, setMetaAccountId] = useState(status?.meta.account_identifier || "");
  const [metaPageId, setMetaPageId] = useState(status?.meta.secondary_identifier || "");
  const [metaToken, setMetaToken] = useState("");
  const [metaBusy, setMetaBusy] = useState(false);

  // Google form
  const [googleName, setGoogleName] = useState(status?.google.account_name || "Primary Google Ads");
  const [googleCustomerId, setGoogleCustomerId] = useState(status?.google.account_identifier || "");
  const [googleLoginId, setGoogleLoginId] = useState(status?.google.secondary_identifier || "");
  const [googleDevToken, setGoogleDevToken] = useState("");
  const [googleAccessToken, setGoogleAccessToken] = useState("");
  const [googleBusy, setGoogleBusy] = useState(false);

  const [feedback, setFeedback] = useState<string | null>(null);

  const handleSaveMeta = async (e: FormEvent) => {
    e.preventDefault();
    setMetaBusy(true);
    setFeedback(null);
    try {
      const res = await connectMetaAccount({
        account_name: metaName.trim(),
        ad_account_id: metaAccountId.trim(),
        page_id: metaPageId.trim(),
        access_token: metaToken.trim(),
      });
      setMetaToken("");
      setFeedback(`Meta Ads saved: ${res.verification_message}`);
      await onRefresh();
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : "Failed connecting Meta Ads");
    } finally {
      setMetaBusy(false);
    }
  };

  const handleSaveGoogle = async (e: FormEvent) => {
    e.preventDefault();
    setGoogleBusy(true);
    setFeedback(null);
    try {
      const res = await connectGoogleAdsAccount({
        account_name: googleName.trim(),
        customer_id: googleCustomerId.trim(),
        login_customer_id: googleLoginId.trim(),
        developer_token: googleDevToken.trim(),
        access_token: googleAccessToken.trim(),
      });
      setGoogleAccessToken("");
      setGoogleDevToken("");
      setFeedback(`Google Ads saved: ${res.verification_message}`);
      await onRefresh();
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : "Failed connecting Google Ads");
    } finally {
      setGoogleBusy(false);
    }
  };

  const handleDisconnect = async (platform: "meta" | "google") => {
    await disconnectAdAccount(platform);
    setFeedback(`${platform === "meta" ? "Meta Ads" : "Google Ads"} disconnected.`);
    await onRefresh();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-[1px]">
      <div className="max-h-[92vh] w-full max-w-3xl overflow-y-auto rounded-2xl border border-slate-200 bg-white p-6 shadow-2xl">
        <div className="mb-5 flex items-start justify-between gap-4 border-b border-slate-200 pb-4">
          <div>
            <h3 className="flex items-center gap-2 text-lg font-bold text-slate-900">
              <KeyRound className="h-5 w-5 text-indigo-600" />
              Connect Meta Ads &amp; Google Ads Accounts
            </h3>
            <p className="mt-1 text-xs text-slate-500">
              Credentials are stored server-side for automated publishing and live results syncing, and are always masked in UI responses.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {feedback && (
          <div className="mb-4 rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-2.5 text-xs font-medium text-indigo-900">
            {feedback}
          </div>
        )}

        <div className="grid gap-6 md:grid-cols-2">
          {/* Meta Ads Form */}
          <form onSubmit={handleSaveMeta} className="space-y-3 rounded-2xl border border-slate-200 bg-slate-50/50 p-4">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-bold text-slate-900">Meta Ads (Facebook / Instagram)</h4>
              {status?.meta.connected ? (
                <span
                  className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                    status.meta.verified
                      ? "bg-emerald-50 text-emerald-700"
                      : "bg-amber-50 text-amber-800"
                  }`}
                >
                  {status.meta.verified ? <CheckCircle2 className="h-3 w-3" /> : <ShieldAlert className="h-3 w-3" />}
                  {status.meta.verified ? "Verified" : "Saved (Unverified)"}
                </span>
              ) : (
                <span className="text-[11px] text-slate-400">Not connected</span>
              )}
            </div>

            {status?.meta.connected && (
              <div className="rounded-lg bg-white p-2.5 text-[11px] text-slate-600 ring-1 ring-slate-200">
                <div>Account: <strong>{status.meta.account_name}</strong> ({status.meta.account_identifier})</div>
                <div>Token: <code>{status.meta.token_masked}</code> • {status.meta.verification_message}</div>
                <button
                  type="button"
                  onClick={() => void handleDisconnect("meta")}
                  className="mt-1.5 inline-flex items-center gap-1 font-semibold text-rose-600 hover:underline"
                >
                  <Link2Off className="h-3 w-3" /> Disconnect Meta
                </button>
              </div>
            )}

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Account Label</label>
              <input
                type="text"
                value={metaName}
                onChange={(e) => setMetaName(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Ad Account ID *</label>
              <input
                type="text"
                required
                placeholder="act_1234567890"
                value={metaAccountId}
                onChange={(e) => setMetaAccountId(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Facebook Page ID *</label>
              <input
                type="text"
                required
                placeholder="1029384756"
                value={metaPageId}
                onChange={(e) => setMetaPageId(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">System User / Marketing API Token *</label>
              <input
                type="password"
                required
                placeholder="EAAB..."
                value={metaToken}
                onChange={(e) => setMetaToken(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
              />
            </div>
            <button
              type="submit"
              disabled={metaBusy}
              className="flex w-full items-center justify-center gap-1.5 rounded-xl bg-indigo-600 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
            >
              {metaBusy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              Verify &amp; Connect Meta Ads
            </button>
          </form>

          {/* Google Ads Form */}
          <form onSubmit={handleSaveGoogle} className="space-y-3 rounded-2xl border border-slate-200 bg-slate-50/50 p-4">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-bold text-slate-900">Google Ads</h4>
              {status?.google.connected ? (
                <span
                  className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                    status.google.verified
                      ? "bg-emerald-50 text-emerald-700"
                      : "bg-amber-50 text-amber-800"
                  }`}
                >
                  {status.google.verified ? <CheckCircle2 className="h-3 w-3" /> : <ShieldAlert className="h-3 w-3" />}
                  {status.google.verified ? "Verified" : "Saved (Unverified)"}
                </span>
              ) : (
                <span className="text-[11px] text-slate-400">Not connected</span>
              )}
            </div>

            {status?.google.connected && (
              <div className="rounded-lg bg-white p-2.5 text-[11px] text-slate-600 ring-1 ring-slate-200">
                <div>Account: <strong>{status.google.account_name}</strong> ({status.google.account_identifier})</div>
                <div>Token: <code>{status.google.token_masked}</code> • {status.google.verification_message}</div>
                <button
                  type="button"
                  onClick={() => void handleDisconnect("google")}
                  className="mt-1.5 inline-flex items-center gap-1 font-semibold text-rose-600 hover:underline"
                >
                  <Link2Off className="h-3 w-3" /> Disconnect Google Ads
                </button>
              </div>
            )}

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Account Label</label>
              <input
                type="text"
                value={googleName}
                onChange={(e) => setGoogleName(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Customer ID *</label>
                <input
                  type="text"
                  required
                  placeholder="123-456-7890"
                  value={googleCustomerId}
                  onChange={(e) => setGoogleCustomerId(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">MCC ID (optional)</label>
                <input
                  type="text"
                  placeholder="987-654-3210"
                  value={googleLoginId}
                  onChange={(e) => setGoogleLoginId(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
                />
              </div>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Developer Token *</label>
              <input
                type="password"
                required
                placeholder="Google Ads Dev Token"
                value={googleDevToken}
                onChange={(e) => setGoogleDevToken(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">OAuth Access Token *</label>
              <input
                type="password"
                required
                placeholder="ya29...."
                value={googleAccessToken}
                onChange={(e) => setGoogleAccessToken(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
              />
            </div>
            <button
              type="submit"
              disabled={googleBusy}
              className="flex w-full items-center justify-center gap-1.5 rounded-xl bg-slate-900 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-60"
            >
              {googleBusy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              Verify &amp; Connect Google Ads
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
