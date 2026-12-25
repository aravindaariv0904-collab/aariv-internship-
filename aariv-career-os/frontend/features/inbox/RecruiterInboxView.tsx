"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardCopy,
  Link2,
  Lock,
  Mail,
  RefreshCw,
  Save,
  ShieldAlert,
  Sparkles,
  Unlink,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { ApiError, api } from "@/lib/api";
import type {
  EmailClassification,
  GmailConnectionStatus,
  RecruiterMessage,
  RecruiterResponseStatus,
} from "@/types/api";

const CLASSIFICATION_OPTIONS: { value: string; label: string }[] = [
  { value: "", label: "All classifications" },
  { value: "INTERVIEW_INVITATION", label: "Interview Invitation" },
  { value: "OFFER_SELECTION", label: "Offer / Selection" },
  { value: "ASSESSMENT_INVITE", label: "Assessment Invite" },
  { value: "APPLICATION_CONFIRMATION", label: "Application Confirmation" },
  { value: "RECRUITER_FOLLOWUP", label: "Recruiter Follow-Up" },
  { value: "REJECTION", label: "Rejection" },
  { value: "INTERNSHIP_ALERT", label: "Internship Alert" },
  { value: "UNRELATED", label: "Unrelated" },
];

const CLASSIFICATION_BADGE: Record<EmailClassification, string> = {
  OFFER_SELECTION: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
  INTERVIEW_INVITATION: "border-gold-500/40 bg-gold-500/15 text-gold-300",
  ASSESSMENT_INVITE: "border-sky-500/40 bg-sky-500/15 text-sky-300",
  APPLICATION_CONFIRMATION: "border-teal-500/40 bg-teal-500/15 text-teal-300",
  RECRUITER_FOLLOWUP: "border-amber-500/40 bg-amber-500/15 text-amber-300",
  REJECTION: "border-rose-500/40 bg-rose-500/15 text-rose-300",
  INTERNSHIP_ALERT: "border-indigo-500/40 bg-indigo-500/15 text-indigo-300",
  UNRELATED: "border-obsidian-600 bg-obsidian-800 text-zinc-400",
};

const CONNECTION_BADGE: Record<GmailConnectionStatus["connection_status"], string> = {
  CONNECTED: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
  PENDING_OAUTH: "border-amber-500/40 bg-amber-500/15 text-amber-300",
  TOKEN_EXPIRED: "border-rose-500/40 bg-rose-500/15 text-rose-300",
  REVOKED: "border-zinc-600 bg-obsidian-800 text-zinc-400",
  NOT_CONNECTED: "border-obsidian-600 bg-obsidian-800 text-zinc-400",
};

export function RecruiterInboxView() {
  const [gmailStatus, setGmailStatus] = useState<GmailConnectionStatus | null>(null);
  const [messages, setMessages] = useState<RecruiterMessage[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [banner, setBanner] = useState<{ kind: "info" | "error"; text: string } | null>(null);

  // Filters
  const [classification, setClassification] = useState("");
  const [actionRequiredOnly, setActionRequiredOnly] = useState(false);
  const [includeSamples, setIncludeSamples] = useState(true);

  // Per-message draft edits
  const [draftEdits, setDraftEdits] = useState<Record<string, string>>({});
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [statusData, msgList] = await Promise.all([
        api.gmailStatus(),
        api.listInboxMessages({
          classification: classification || undefined,
          action_required_only: actionRequiredOnly,
          include_samples: includeSamples,
        }),
      ]);
      setGmailStatus(statusData);
      setMessages(msgList);
      setDraftEdits((prev) => {
        const next = { ...prev };
        for (const m of msgList) {
          if (next[m.id] === undefined) {
            next[m.id] = m.suggested_draft ?? "";
          }
        }
        return next;
      });
    } catch (err) {
      const detail = err instanceof ApiError ? err.detail : "Failed to load Recruiter Inbox.";
      setBanner({ kind: "error", text: detail });
    } finally {
      setLoading(false);
    }
  }, [classification, actionRequiredOnly, includeSamples]);

  // Complete OAuth callback if redirected back from Google with ?code=...&state=...
  useEffect(() => {
    if (typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    const code = params.get("code");
    const state = params.get("state");
    if (code && state) {
      setBusyAction("callback");
      api
        .gmailOAuthCallback({ code, state })
        .then((updated) => {
          setGmailStatus(updated);
          setBanner({
            kind: "info",
            text: `Connected read-only Gmail account (${updated.account_email ?? "verified"}). Outbound sending remains disabled.`,
          });
          window.history.replaceState({}, document.title, window.location.pathname);
        })
        .catch((err) => {
          const detail =
            err instanceof ApiError ? err.detail : "Gmail OAuth callback validation failed.";
          setBanner({ kind: "error", text: detail });
          window.history.replaceState({}, document.title, window.location.pathname);
        })
        .finally(() => {
          setBusyAction(null);
          void loadData();
        });
    } else {
      void loadData();
    }
  }, [loadData]);

  async function handleStartOAuth() {
    setBusyAction("oauth_start");
    setBanner(null);
    try {
      const res = await api.gmailOAuthStart();
      window.location.assign(res.authorization_url);
    } catch (err) {
      const detail =
        err instanceof ApiError ? err.detail : "Unable to start read-only Gmail OAuth flow.";
      setBanner({ kind: "error", text: detail });
    } finally {
      setBusyAction(null);
    }
  }

  async function handleSyncGmail() {
    setBusyAction("sync");
    setBanner(null);
    try {
      const res = await api.gmailSync(15);
      setBanner({
        kind: "info",
        text: `Synced ${res.synced_count} message(s) (${res.linked_applications_count} linked to applications, ${res.prompt_injection_warnings} prompt-injection warning(s)).`,
      });
      await loadData();
    } catch (err) {
      const detail = err instanceof ApiError ? err.detail : "Failed to sync Gmail messages.";
      setBanner({ kind: "error", text: detail });
    } finally {
      setBusyAction(null);
    }
  }

  async function handleDisconnectGmail() {
    setBusyAction("disconnect");
    setBanner(null);
    try {
      const updated = await api.gmailDisconnect();
      setGmailStatus(updated);
      setBanner({
        kind: "info",
        text: "Gmail access revoked and encrypted tokens wiped from PostgreSQL.",
      });
    } catch (err) {
      const detail = err instanceof ApiError ? err.detail : "Failed to disconnect Gmail.";
      setBanner({ kind: "error", text: detail });
    } finally {
      setBusyAction(null);
    }
  }

  async function handleSeedSamples() {
    setBusyAction("seed");
    setBanner(null);
    try {
      const res = await api.seedSampleInbox();
      setBanner({
        kind: "info",
        text: `${res.note} (${res.synced_count} sample message(s), ${res.prompt_injection_warnings} quarantined prompt-injection test).`,
      });
      await loadData();
    } catch (err) {
      const detail = err instanceof ApiError ? err.detail : "Failed to load sample emails.";
      setBanner({ kind: "error", text: detail });
    } finally {
      setBusyAction(null);
    }
  }

  async function handleSaveDraft(
    msg: RecruiterMessage,
    nextStatus: RecruiterResponseStatus = "DRAFT_READY",
    approvedForCopy = msg.draft_approved_for_copy
  ) {
    setBusyAction(`draft-${msg.id}`);
    setBanner(null);
    try {
      const text = draftEdits[msg.id] ?? msg.suggested_draft ?? "";
      const updated = await api.updateRecruiterDraft(msg.id, {
        suggested_draft: text,
        response_status: nextStatus,
        draft_approved_for_copy: approvedForCopy,
      });
      setMessages((prev) => prev.map((m) => (m.id === updated.id ? updated : m)));
      setDraftEdits((prev) => ({ ...prev, [updated.id]: updated.suggested_draft ?? "" }));
      setBanner({
        kind: "info",
        text: "Draft saved for manual review. Outbound email sending remains disabled.",
      });
    } catch (err) {
      const detail = err instanceof ApiError ? err.detail : "Failed to save draft.";
      setBanner({ kind: "error", text: detail });
    } finally {
      setBusyAction(null);
    }
  }

  async function handleCopyDraft(msg: RecruiterMessage) {
    const text = draftEdits[msg.id] ?? msg.suggested_draft ?? "";
    if (!text.trim()) return;
    try {
      if (typeof navigator !== "undefined" && navigator.clipboard) {
        await navigator.clipboard.writeText(text);
      }
      setCopiedId(msg.id);
      setTimeout(() => setCopiedId((cur) => (cur === msg.id ? null : cur)), 2500);
      await handleSaveDraft(msg, "COPIED_FOR_MANUAL_SEND", true);
    } catch {
      setBanner({
        kind: "error",
        text: "Clipboard access was blocked by the browser; select and copy the draft text manually.",
      });
    }
  }

  return (
    <AppShell
      title="Recruiter Inbox"
      subtitle="Read-only Gmail classification, application confirmation tracking, and human-reviewed drafts"
    >
      <div className="space-y-6">
        {/* Hard Safety Banner */}
        <div className="rounded-xl border border-gold-500/35 bg-gold-500/10 p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div className="flex items-start gap-3">
            <Lock className="h-5 w-5 text-gold-400 shrink-0 mt-0.5" />
            <div>
              <p className="text-sm font-semibold text-gold-200">
                Strict Read-Only Gmail Mode — Outbound Sending Disabled
              </p>
              <p className="text-xs text-zinc-300 mt-0.5">
                Only <code className="text-gold-300">gmail.readonly</code> is permitted. Automatic
                email sending, outbound recruiter outreach, and real employer portal submission
                remain disabled. All incoming emails are sanitized as untrusted input.
              </p>
            </div>
          </div>
          <span className="inline-flex items-center gap-1.5 self-start sm:self-center rounded-full border border-emerald-500/40 bg-emerald-500/15 px-3 py-1 text-[11px] font-medium text-emerald-300 shrink-0">
            <CheckCircle2 className="h-3.5 w-3.5" />
            Read-Only Enforced
          </span>
        </div>

        {/* Status / Error Banner */}
        {banner && (
          <div
            role="status"
            className={`rounded-lg border px-4 py-3 text-xs flex items-center justify-between gap-3 ${
              banner.kind === "error"
                ? "border-rose-500/40 bg-rose-500/10 text-rose-200"
                : "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
            }`}
          >
            <span>{banner.text}</span>
            <button
              type="button"
              onClick={() => setBanner(null)}
              className="text-[11px] underline opacity-80 hover:opacity-100"
            >
              Dismiss
            </button>
          </div>
        )}

        {/* Gmail Read-Only Connection Card */}
        <section className="rounded-xl border border-obsidian-700 bg-obsidian-900 p-5 space-y-4">
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <div className="space-y-1">
              <div className="flex items-center gap-2.5 flex-wrap">
                <Mail className="h-5 w-5 text-gold-400" />
                <h2 className="text-base font-semibold text-zinc-100">
                  Gmail OAuth Connection (Read-Only)
                </h2>
                {gmailStatus && (
                  <span
                    className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${
                      CONNECTION_BADGE[gmailStatus.connection_status]
                    }`}
                  >
                    {gmailStatus.connection_status}
                  </span>
                )}
              </div>
              <p className="text-xs text-zinc-400">
                {gmailStatus?.account_email
                  ? `Connected account: ${gmailStatus.account_email}`
                  : "No Gmail account currently connected."}
                {gmailStatus?.last_synced_at
                  ? ` • Last synced: ${new Date(gmailStatus.last_synced_at).toLocaleString()}`
                  : ""}
              </p>
              {gmailStatus?.last_error && (
                <p className="text-xs text-rose-300 flex items-center gap-1.5">
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                  {gmailStatus.last_error}
                </p>
              )}
              {gmailStatus && !gmailStatus.oauth_configured && (
                <p className="text-xs text-amber-300/90 mt-1">
                  OAuth client credentials are not configured in <code>.env</code> yet. Follow{" "}
                  <code>docs/GMAIL_SETUP.md</code> to set up a free Google Cloud OAuth Client ID
                  with read-only scope, or load labeled sample emails below for offline verification.
                </p>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={handleStartOAuth}
                disabled={busyAction !== null || !gmailStatus?.oauth_configured}
                className="inline-flex items-center gap-1.5 rounded-lg border border-gold-500/40 bg-gold-500/15 px-3 py-2 text-xs font-medium text-gold-200 hover:bg-gold-500/25 disabled:opacity-40"
              >
                <Link2 className="h-3.5 w-3.5" />
                Connect Gmail (Read-Only)
              </button>

              <button
                type="button"
                onClick={handleSyncGmail}
                disabled={busyAction !== null || gmailStatus?.connection_status !== "CONNECTED"}
                className="inline-flex items-center gap-1.5 rounded-lg border border-obsidian-600 bg-obsidian-800 px-3 py-2 text-xs font-medium text-zinc-200 hover:bg-obsidian-700 disabled:opacity-40"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${busyAction === "sync" ? "animate-spin" : ""}`} />
                Sync Read-Only Inbox
              </button>

              {gmailStatus?.connection_status === "CONNECTED" ||
              gmailStatus?.connection_status === "TOKEN_EXPIRED" ? (
                <button
                  type="button"
                  onClick={handleDisconnectGmail}
                  disabled={busyAction !== null}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs font-medium text-rose-200 hover:bg-rose-500/20 disabled:opacity-40"
                >
                  <Unlink className="h-3.5 w-3.5" />
                  Disconnect &amp; Revoke
                </button>
              ) : null}

              <button
                type="button"
                onClick={handleSeedSamples}
                disabled={busyAction !== null}
                className="inline-flex items-center gap-1.5 rounded-lg border border-obsidian-600 bg-obsidian-850 px-3 py-2 text-xs font-medium text-zinc-300 hover:bg-obsidian-800 disabled:opacity-40"
              >
                <Sparkles className="h-3.5 w-3.5 text-gold-400" />
                Load Labeled Sample Emails
              </button>
            </div>
          </div>

          {gmailStatus && gmailStatus.granted_scopes.length > 0 && (
            <div className="pt-2 border-t border-obsidian-800 flex flex-wrap items-center gap-2 text-[11px] text-zinc-400">
              <span>Granted scopes:</span>
              {gmailStatus.granted_scopes.map((scope) => (
                <code
                  key={scope}
                  className="rounded bg-obsidian-800 border border-obsidian-700 px-2 py-0.5 text-emerald-300"
                >
                  {scope}
                </code>
              ))}
            </div>
          )}
        </section>

        {/* Filter Bar */}
        <section className="rounded-xl border border-obsidian-700 bg-obsidian-900 p-4 flex flex-wrap items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-4">
            <label className="flex items-center gap-2 text-xs text-zinc-300">
              <span>Classification</span>
              <select
                aria-label="Filter by classification"
                value={classification}
                onChange={(e) => setClassification(e.target.value)}
                className="rounded-lg border border-obsidian-600 bg-obsidian-950 px-2.5 py-1.5 text-xs text-zinc-100"
              >
                {CLASSIFICATION_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </label>

            <label className="flex items-center gap-2 text-xs text-zinc-300 cursor-pointer">
              <input
                type="checkbox"
                checked={actionRequiredOnly}
                onChange={(e) => setActionRequiredOnly(e.target.checked)}
                className="rounded border-obsidian-600 bg-obsidian-950"
              />
              <span>Action required only</span>
            </label>

            <label className="flex items-center gap-2 text-xs text-zinc-300 cursor-pointer">
              <input
                type="checkbox"
                checked={includeSamples}
                onChange={(e) => setIncludeSamples(e.target.checked)}
                className="rounded border-obsidian-600 bg-obsidian-950"
              />
              <span>Include labeled sample messages</span>
            </label>
          </div>

          <span className="text-xs text-zinc-400">
            Showing <strong className="text-zinc-200">{messages.length}</strong> message(s)
          </span>
        </section>

        {/* Message List */}
        {loading ? (
          <div className="rounded-xl border border-obsidian-700 bg-obsidian-900 p-8 text-center text-sm text-zinc-400">
            Loading Recruiter Inbox...
          </div>
        ) : messages.length === 0 ? (
          <div className="rounded-xl border border-obsidian-700 bg-obsidian-900 p-8 text-center space-y-2">
            <p className="text-sm font-medium text-zinc-200">No recruiter messages found</p>
            <p className="text-xs text-zinc-400">
              Connect a read-only Gmail account and click Sync, or load clearly labeled sample
              recruiter emails to test classification and review-only drafts offline.
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            {messages.map((msg) => {
              const badgeClass =
                CLASSIFICATION_BADGE[msg.classification] ??
                "border-obsidian-600 bg-obsidian-800 text-zinc-300";
              const draftText = draftEdits[msg.id] ?? msg.suggested_draft ?? "";
              const hasDraftSection =
                msg.suggested_draft !== null ||
                msg.requires_user_action ||
                draftText.trim().length > 0;

              return (
                <article
                  key={msg.id}
                  className="rounded-xl border border-obsidian-700 bg-obsidian-900 p-5 space-y-4"
                >
                  {/* Header */}
                  <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
                    <div className="space-y-1 min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span
                          className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${badgeClass}`}
                        >
                          {msg.classification}
                        </span>
                        <span className="text-[11px] text-zinc-400">
                          Confidence {Math.round(Number(msg.classification_confidence) * 100)}%
                        </span>
                        {msg.is_sample && (
                          <span className="rounded-full border border-purple-500/40 bg-purple-500/15 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-purple-300">
                            SAMPLE
                          </span>
                        )}
                        {msg.requires_user_action && (
                          <span className="rounded-full border border-amber-500/40 bg-amber-500/15 px-2 py-0.5 text-[10px] font-medium text-amber-300">
                            Action Required
                          </span>
                        )}
                      </div>

                      <h3 className="text-sm font-semibold text-zinc-100 break-words">
                        {msg.subject}
                      </h3>
                      <p className="text-xs text-zinc-400">
                        From <span className="text-zinc-200">{msg.sender}</span> •{" "}
                        {new Date(msg.received_at).toLocaleString()}
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center gap-2 shrink-0 text-[11px]">
                      {msg.matched_employer && (
                        <span className="rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 text-emerald-300">
                          Linked: {msg.matched_employer}
                        </span>
                      )}
                      {msg.confirmation_reference_extracted && (
                        <span className="rounded-md border border-teal-500/30 bg-teal-500/10 px-2.5 py-1 font-mono text-teal-300">
                          {msg.confirmation_reference_extracted}
                        </span>
                      )}
                      <span className="rounded-md border border-obsidian-600 bg-obsidian-800 px-2 py-1 text-zinc-300">
                        {msg.response_status}
                      </span>
                    </div>
                  </div>

                  {/* Prompt Injection Quarantine Alert */}
                  {msg.prompt_injection_flags.length > 0 && (
                    <div
                      role="alert"
                      className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 flex items-start gap-2.5"
                    >
                      <ShieldAlert className="h-4 w-4 text-rose-400 shrink-0 mt-0.5" />
                      <div className="text-xs text-rose-200 space-y-1">
                        <p className="font-semibold">
                          Prompt-Injection Directives Quarantined &amp; Redacted
                        </p>
                        <p className="text-rose-200/80">
                          Detected untrusted directives:{" "}
                          <code className="text-rose-100">
                            {msg.prompt_injection_flags.join(", ")}
                          </code>
                          . These instructions were neutralized and logged to the security audit
                          trail.
                        </p>
                      </div>
                    </div>
                  )}

                  {/* Sanitized Summary */}
                  <div className="rounded-lg border border-obsidian-800 bg-obsidian-950/70 p-3 text-xs text-zinc-300 leading-relaxed whitespace-pre-wrap">
                    {msg.message_summary}
                  </div>

                  {/* Draft-Only Reply Editor (NO Send Button!) */}
                  {hasDraftSection && (
                    <div className="rounded-lg border border-obsidian-700 bg-obsidian-950/60 p-4 space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <label
                          htmlFor={`draft-${msg.id}`}
                          className="text-xs font-semibold text-gold-300"
                        >
                          Review-Only Draft Reply (Copy &amp; Send Manually — Auto-Send Disabled)
                        </label>
                        {msg.draft_approved_for_copy && (
                          <span className="text-[11px] text-emerald-300">
                            Marked reviewed for manual copy
                          </span>
                        )}
                      </div>

                      <textarea
                        id={`draft-${msg.id}`}
                        rows={5}
                        value={draftText}
                        onChange={(e) =>
                          setDraftEdits((prev) => ({ ...prev, [msg.id]: e.target.value }))
                        }
                        className="w-full rounded-lg border border-obsidian-600 bg-obsidian-900 p-3 text-xs text-zinc-100 focus:border-gold-500 focus:outline-none"
                        placeholder="Write or refine a polite response for manual sending..."
                      />

                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-[11px] text-zinc-400">
                          Outbound sending is blocked at the API layer (HTTP 403).
                        </span>

                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => handleSaveDraft(msg, "DRAFT_READY", false)}
                            disabled={busyAction === `draft-${msg.id}`}
                            className="inline-flex items-center gap-1.5 rounded-lg border border-gold-500/40 bg-gold-500/15 px-3 py-1.5 text-xs font-medium text-gold-200 hover:bg-gold-500/25 disabled:opacity-40"
                          >
                            <Save className="h-3.5 w-3.5" />
                            Save Draft
                          </button>

                          <button
                            type="button"
                            onClick={() => handleCopyDraft(msg)}
                            disabled={busyAction === `draft-${msg.id}` || !draftText.trim()}
                            className="inline-flex items-center gap-1.5 rounded-lg border border-obsidian-600 bg-obsidian-800 px-3 py-1.5 text-xs font-medium text-zinc-200 hover:bg-obsidian-700 disabled:opacity-40"
                          >
                            <ClipboardCopy className="h-3.5 w-3.5" />
                            {copiedId === msg.id ? "Copied!" : "Copy Draft for Manual Send"}
                          </button>
                        </div>
                      </div>
                    </div>
                  )}
                </article>
              );
            })}
          </div>
        )}
      </div>
    </AppShell>
  );
}
