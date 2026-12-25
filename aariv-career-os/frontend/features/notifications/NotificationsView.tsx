"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  Bell,
  CheckCheck,
  CheckCircle2,
  ExternalLink,
  Lock,
  RefreshCw,
  Send,
  ShieldCheck,
  Smartphone,
  Sparkles,
  Trash2,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { ApiError, api } from "@/lib/api";
import {
  getPwaCapabilities,
  registerPwaServiceWorker,
  requestBrowserNotificationPermission,
  type PwaCapabilities,
} from "@/lib/pwaNotifications";
import type {
  DeviceTokenItem,
  NotificationEventType,
  NotificationItem,
  NotificationPreferences,
  NotificationSystemStatus,
} from "@/types/api";

const PREF_TOGGLES: { key: keyof NotificationPreferences; label: string }[] = [
  { key: "interview_invitation", label: "Interviews" },
  { key: "assessment_invite", label: "Assessments" },
  { key: "offer_selection", label: "Offers / Selections" },
  { key: "recruiter_reply", label: "Recruiter Replies" },
  { key: "application_submitted", label: "Verified Submissions" },
  { key: "approval_required", label: "Approval Exceptions" },
  { key: "action_required", label: "Action Required" },
  { key: "new_opportunity", label: "Eligible Opportunities" },
  { key: "deadline_reminder", label: "Deadline Reminders" },
  { key: "automation_error", label: "Automation Errors" },
  { key: "lock_screen_redact_employer", label: "Redact Employer on Lock Screen" },
];

const DELIVERY_BADGE: Record<string, string> = {
  DELIVERED: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
  LOGGED_LOCAL_ONLY: "border-amber-500/40 bg-amber-500/15 text-amber-300",
  NO_ACTIVE_DEVICE: "border-obsidian-600 bg-obsidian-800 text-zinc-400",
  SKIPPED_BY_PREFERENCE: "border-obsidian-600 bg-obsidian-800 text-zinc-400",
  PARTIAL_FAILURE: "border-amber-500/40 bg-amber-500/15 text-amber-200",
  FAILED: "border-rose-500/40 bg-rose-500/15 text-rose-300",
  PENDING: "border-sky-500/40 bg-sky-500/15 text-sky-300",
};

const TEST_EVENT_OPTIONS: { value: NotificationEventType; label: string; link: string }[] = [
  { value: "INTERVIEW_INVITATION", label: "Interview Alert", link: "/inbox" },
  { value: "ASSESSMENT_INVITE", label: "Assessment Invite", link: "/inbox" },
  { value: "APPLICATION_SUBMITTED", label: "Verified Submission", link: "/applications" },
  { value: "NEW_OPPORTUNITY", label: "New Eligible Internship", link: "/opportunities" },
  { value: "DEADLINE_REMINDER", label: "Deadline Reminder", link: "/opportunities" },
  { value: "AUTOMATION_ERROR", label: "Automation Notice", link: "/automation" },
];

export function NotificationsView() {
  const [sysStatus, setSysStatus] = useState<NotificationSystemStatus | null>(null);
  const [devices, setDevices] = useState<DeviceTokenItem[]>([]);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [pwaCaps, setPwaCaps] = useState<PwaCapabilities | null>(null);
  const [swMessage, setSwMessage] = useState<string | null>(null);

  const [loading, setLoading] = useState(true);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [banner, setBanner] = useState<{ kind: "info" | "error"; text: string } | null>(null);

  // Filters
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [typeFilter, setTypeFilter] = useState("");

  // Device registration form
  const [deviceLabel, setDeviceLabel] = useState("Android Chrome PWA");
  const [fcmTokenInput, setFcmTokenInput] = useState("");
  const [platform, setPlatform] = useState<"android_pwa" | "web_pwa" | "android">("android_pwa");

  // Test push selector
  const [testEventType, setTestEventType] = useState<NotificationEventType>("INTERVIEW_INVITATION");

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [statusData, devList, notifList] = await Promise.all([
        api.notificationStatus(),
        api.listDevices(),
        api.listNotifications({
          unread_only: unreadOnly,
          notification_type: typeFilter || undefined,
        }),
      ]);
      setSysStatus(statusData);
      setDevices(devList);
      setNotifications(notifList);
    } catch (err) {
      const detail = err instanceof ApiError ? err.detail : "Failed to load notifications.";
      setBanner({ kind: "error", text: detail });
    } finally {
      setLoading(false);
    }
  }, [unreadOnly, typeFilter]);

  useEffect(() => {
    setPwaCaps(getPwaCapabilities());
    void loadAll();
  }, [loadAll]);

  async function handleEnablePwaPush() {
    setBusyAction("pwa_enable");
    setBanner(null);
    const swRes = await registerPwaServiceWorker();
    const perm = await requestBrowserNotificationPermission();
    setPwaCaps(getPwaCapabilities());
    if (swRes.ok) {
      setSwMessage(`Service Worker active (${swRes.scope}). Notification permission: ${perm}.`);
    } else {
      setBanner({ kind: "error", text: swRes.error || "Service worker registration failed." });
    }
    setBusyAction(null);
  }

  async function handleRegisterDevice(e: React.FormEvent) {
    e.preventDefault();
    if (fcmTokenInput.trim().length < 20) {
      setBanner({
        kind: "error",
        text: "Please enter a valid FCM registration token (at least 20 characters).",
      });
      return;
    }
    setBusyAction("register_device");
    setBanner(null);
    try {
      const created = await api.registerDevice({
        fcm_token: fcmTokenInput.trim(),
        platform,
        device_label: deviceLabel.trim() || "Android Chrome PWA",
      });
      setFcmTokenInput("");
      setBanner({
        kind: "info",
        text: `Registered device "${created.device_label}" (${created.token_fingerprint}) with lock-screen privacy enabled.`,
      });
      await loadAll();
    } catch (err) {
      const detail = err instanceof ApiError ? err.detail : "Failed to register FCM device token.";
      setBanner({ kind: "error", text: detail });
    } finally {
      setBusyAction(null);
    }
  }

  async function handleTogglePreference(
    dev: DeviceTokenItem,
    key: keyof NotificationPreferences
  ) {
    setBusyAction(`pref-${dev.id}-${key}`);
    setBanner(null);
    try {
      const nextPrefs: NotificationPreferences = {
        ...dev.preferences,
        [key]: !dev.preferences[key],
      };
      const updated = await api.updateDevicePreferences(dev.id, {
        device_label: dev.device_label,
        active: dev.active,
        preferences: nextPrefs,
      });
      setDevices((prev) => prev.map((d) => (d.id === updated.id ? updated : d)));
    } catch (err) {
      const detail = err instanceof ApiError ? err.detail : "Failed to update preferences.";
      setBanner({ kind: "error", text: detail });
    } finally {
      setBusyAction(null);
    }
  }

  async function handleRevokeDevice(deviceId: string) {
    setBusyAction(`revoke-${deviceId}`);
    setBanner(null);
    try {
      await api.revokeDevice(deviceId);
      setBanner({ kind: "info", text: "Device token revoked and deleted." });
      await loadAll();
    } catch (err) {
      const detail = err instanceof ApiError ? err.detail : "Failed to revoke device.";
      setBanner({ kind: "error", text: detail });
    } finally {
      setBusyAction(null);
    }
  }

  async function handleSendTestPush() {
    setBusyAction("test_push");
    setBanner(null);
    try {
      const opt = TEST_EVENT_OPTIONS.find((o) => o.value === testEventType);
      const created = await api.sendTestPush({
        event_type: testEventType,
        employer_name: "MockCorp Labs",
        deep_link: opt?.link ?? "/notifications",
      });
      setBanner({
        kind: "info",
        text: `Test notification recorded (${created.delivery_status}). Lock-screen preview: "${created.push_title} — ${created.push_body}"`,
      });
      await loadAll();
    } catch (err) {
      const detail = err instanceof ApiError ? err.detail : "Failed to send test alert.";
      setBanner({ kind: "error", text: detail });
    } finally {
      setBusyAction(null);
    }
  }

  async function handleScanProactive() {
    setBusyAction("scan");
    setBanner(null);
    try {
      const res = await api.scanProactiveAlerts();
      setBanner({ kind: "info", text: res.note });
      await loadAll();
    } catch (err) {
      const detail = err instanceof ApiError ? err.detail : "Failed to scan upcoming alerts.";
      setBanner({ kind: "error", text: detail });
    } finally {
      setBusyAction(null);
    }
  }

  async function handleMarkRead(id: string) {
    setBusyAction(`read-${id}`);
    try {
      const updated = await api.markNotificationRead(id);
      setNotifications((prev) => prev.map((n) => (n.id === updated.id ? updated : n)));
      setSysStatus((prev) =>
        prev ? { ...prev, unread_count: Math.max(0, prev.unread_count - 1) } : prev
      );
    } finally {
      setBusyAction(null);
    }
  }

  async function handleMarkAllRead() {
    setBusyAction("read_all");
    try {
      const res = await api.markAllNotificationsRead();
      setBanner({ kind: "info", text: `Marked ${res.marked_read_count} notification(s) as read.` });
      await loadAll();
    } finally {
      setBusyAction(null);
    }
  }

  async function handleRetry(id: string) {
    setBusyAction(`retry-${id}`);
    setBanner(null);
    try {
      const updated = await api.retryNotification(id);
      setNotifications((prev) => prev.map((n) => (n.id === updated.id ? updated : n)));
      setBanner({
        kind: "info",
        text: `Retry completed with delivery status: ${updated.delivery_status}.`,
      });
    } catch (err) {
      const detail = err instanceof ApiError ? err.detail : "Retry failed.";
      setBanner({ kind: "error", text: detail });
    } finally {
      setBusyAction(null);
    }
  }

  return (
    <AppShell
      title="Notifications"
      subtitle="Android Chrome PWA + Firebase Cloud Messaging (Free Spark Plan) with lock-screen privacy"
    >
      <div className="space-y-6">
        {/* Safety & Privacy Boundary Banner */}
        <div className="rounded-xl border border-gold-500/35 bg-gold-500/10 p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div className="flex items-start gap-3">
            <Lock className="h-5 w-5 text-gold-400 shrink-0 mt-0.5" />
            <div>
              <p className="text-sm font-semibold text-gold-200">
                Android PWA + FCM Only — Lock-Screen Privacy Enforced
              </p>
              <p className="text-xs text-zinc-300 mt-0.5">
                Push alerts never expose sensitive recruiter email bodies, sender addresses, or
                tokens on lock screens. Notification workflows cannot modify application
                authorization, enable Gmail sending, or trigger real employer portal submissions.
              </p>
            </div>
          </div>
          <span className="inline-flex items-center gap-1.5 self-start sm:self-center rounded-full border border-emerald-500/40 bg-emerald-500/15 px-3 py-1 text-[11px] font-medium text-emerald-300 shrink-0">
            <ShieldCheck className="h-3.5 w-3.5" />
            Read-Only Boundary
          </span>
        </div>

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

        {/* Diagnostics Summary Row */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="rounded-xl border border-obsidian-700 bg-obsidian-900 p-4">
            <p className="text-xs text-zinc-400">FCM Server Delivery</p>
            <p className="mt-1 text-sm font-semibold text-zinc-100">
              {sysStatus?.fcm_configured ? "Configured (HTTP v1)" : "Local History Only"}
            </p>
            <p className="mt-1 text-[11px] text-zinc-400">
              {sysStatus?.fcm_configured
                ? "Live free Spark-plan push active"
                : "See docs/FIREBASE_FCM_SETUP.md"}
            </p>
          </div>
          <div className="rounded-xl border border-obsidian-700 bg-obsidian-900 p-4">
            <p className="text-xs text-zinc-400">Active Android PWA Devices</p>
            <p className="mt-1 text-xl font-semibold text-gold-300">
              {sysStatus?.active_devices_count ?? 0}
            </p>
            <p className="mt-1 text-[11px] text-zinc-400">
              Permission: {pwaCaps?.permission ?? "checking"}
            </p>
          </div>
          <div className="rounded-xl border border-obsidian-700 bg-obsidian-900 p-4">
            <p className="text-xs text-zinc-400">Unread Alerts</p>
            <p className="mt-1 text-xl font-semibold text-zinc-100">
              {sysStatus?.unread_count ?? 0}
            </p>
            <p className="mt-1 text-[11px] text-zinc-400">Deep-linked to dashboard</p>
          </div>
          <div className="rounded-xl border border-obsidian-700 bg-obsidian-900 p-4">
            <p className="text-xs text-zinc-400">Delivery Failures</p>
            <p
              className={`mt-1 text-xl font-semibold ${
                (sysStatus?.failed_count ?? 0) > 0 ? "text-rose-400" : "text-emerald-400"
              }`}
            >
              {sysStatus?.failed_count ?? 0}
            </p>
            <p className="mt-1 text-[11px] text-zinc-400">Visible with one-click retry</p>
          </div>
        </div>

        {/* Android PWA & Device Registration Card */}
        <section className="rounded-xl border border-obsidian-700 bg-obsidian-900 p-5 space-y-4">
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-3">
            <div>
              <div className="flex items-center gap-2">
                <Smartphone className="h-5 w-5 text-gold-400" />
                <h2 className="text-base font-semibold text-zinc-100">
                  Android Chrome PWA &amp; FCM Device Registration
                </h2>
              </div>
              <p className="text-xs text-zinc-400 mt-1">
                Install this Next.js app to your Android Home Screen via{" "}
                <code>/manifest.webmanifest</code>, enable the Service Worker (
                <code>/firebase-messaging-sw.js</code>), and register your FCM token below.
              </p>
              {swMessage && <p className="text-xs text-emerald-300 mt-1">{swMessage}</p>}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={handleEnablePwaPush}
                disabled={busyAction !== null}
                className="inline-flex items-center gap-1.5 rounded-lg border border-gold-500/40 bg-gold-500/15 px-3 py-2 text-xs font-medium text-gold-200 hover:bg-gold-500/25 disabled:opacity-40"
              >
                <Bell className="h-3.5 w-3.5" />
                Enable PWA Service Worker
              </button>

              <button
                type="button"
                onClick={handleScanProactive}
                disabled={busyAction !== null}
                className="inline-flex items-center gap-1.5 rounded-lg border border-obsidian-600 bg-obsidian-800 px-3 py-2 text-xs font-medium text-zinc-200 hover:bg-obsidian-700 disabled:opacity-40"
              >
                <Sparkles className="h-3.5 w-3.5 text-gold-400" />
                Scan Deadlines &amp; Eligible Roles
              </button>
            </div>
          </div>

          <form
            onSubmit={handleRegisterDevice}
            className="grid grid-cols-1 md:grid-cols-12 gap-3 pt-3 border-t border-obsidian-800"
          >
            <input
              type="text"
              aria-label="Device label"
              value={deviceLabel}
              onChange={(e) => setDeviceLabel(e.target.value)}
              placeholder="Device label (e.g., Pixel 8 — Chrome PWA)"
              className="md:col-span-3 rounded-lg border border-obsidian-600 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
            />
            <select
              aria-label="Device platform"
              value={platform}
              onChange={(e) =>
                setPlatform(e.target.value as "android_pwa" | "web_pwa" | "android")
              }
              className="md:col-span-2 rounded-lg border border-obsidian-600 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
            >
              <option value="android_pwa">Android Chrome PWA</option>
              <option value="web_pwa">Desktop Web PWA</option>
              <option value="android">Android FCM</option>
            </select>
            <input
              type="text"
              aria-label="FCM device token"
              value={fcmTokenInput}
              onChange={(e) => setFcmTokenInput(e.target.value)}
              placeholder="Paste Firebase Cloud Messaging registration token..."
              className="md:col-span-5 rounded-lg border border-obsidian-600 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100 font-mono"
            />
            <button
              type="submit"
              disabled={busyAction !== null}
              className="md:col-span-2 rounded-lg border border-gold-500/40 bg-gold-500/15 px-3 py-2 text-xs font-medium text-gold-200 hover:bg-gold-500/25 disabled:opacity-40"
            >
              Register Device
            </button>
          </form>

          {/* Registered Devices & Preference Toggles */}
          {devices.length > 0 && (
            <div className="space-y-3 pt-2">
              {devices.map((dev) => (
                <div
                  key={dev.id}
                  className="rounded-lg border border-obsidian-700 bg-obsidian-950/70 p-4 space-y-3"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-xs font-semibold text-zinc-100">
                        {dev.device_label || "Registered Device"}
                      </span>
                      <code className="rounded bg-obsidian-800 px-2 py-0.5 text-[11px] text-zinc-300">
                        {dev.token_fingerprint}
                      </code>
                      <span className="rounded-full border border-obsidian-600 bg-obsidian-800 px-2 py-0.5 text-[10px] text-zinc-300">
                        {dev.platform}
                      </span>
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[10px] ${
                          dev.active
                            ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                            : "border-rose-500/40 bg-rose-500/10 text-rose-300"
                        }`}
                      >
                        {dev.active ? "ACTIVE" : "INACTIVE / UNREGISTERED"}
                      </span>
                    </div>

                    <button
                      type="button"
                      onClick={() => handleRevokeDevice(dev.id)}
                      disabled={busyAction !== null}
                      className="inline-flex items-center gap-1 rounded-md border border-rose-500/40 bg-rose-500/10 px-2.5 py-1 text-[11px] text-rose-200 hover:bg-rose-500/20"
                    >
                      <Trash2 className="h-3 w-3" />
                      Revoke
                    </button>
                  </div>

                  {dev.last_error && (
                    <p className="text-[11px] text-rose-300 flex items-center gap-1.5">
                      <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                      {dev.last_error}
                    </p>
                  )}

                  <div className="flex flex-wrap gap-2">
                    {PREF_TOGGLES.map((t) => {
                      const enabled = Boolean(dev.preferences?.[t.key]);
                      return (
                        <button
                          key={t.key}
                          type="button"
                          onClick={() => handleTogglePreference(dev, t.key)}
                          disabled={busyAction !== null}
                          className={`rounded-md border px-2.5 py-1 text-[11px] transition-colors ${
                            enabled
                              ? "border-gold-500/40 bg-gold-500/15 text-gold-200"
                              : "border-obsidian-700 bg-obsidian-900 text-zinc-500"
                          }`}
                        >
                          {enabled ? "✓ " : "○ "}
                          {t.label}
                        </button>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Diagnostic Test Alert Bar */}
        <section className="rounded-xl border border-obsidian-700 bg-obsidian-900 p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-xs font-medium text-zinc-200">Test Lock-Screen Push:</span>
            <select
              aria-label="Test push event type"
              value={testEventType}
              onChange={(e) => setTestEventType(e.target.value as NotificationEventType)}
              className="rounded-lg border border-obsidian-600 bg-obsidian-950 px-2.5 py-1.5 text-xs text-zinc-100"
            >
              {TEST_EVENT_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={handleSendTestPush}
              disabled={busyAction !== null}
              className="inline-flex items-center gap-1.5 rounded-lg border border-gold-500/40 bg-gold-500/15 px-3 py-1.5 text-xs font-medium text-gold-200 hover:bg-gold-500/25 disabled:opacity-40"
            >
              <Send className="h-3.5 w-3.5" />
              Send Test Alert
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <select
              aria-label="Filter notifications by type"
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
              className="rounded-lg border border-obsidian-600 bg-obsidian-950 px-2.5 py-1.5 text-xs text-zinc-100"
            >
              <option value="">All event types</option>
              <option value="INTERVIEW_INVITATION">Interview Invitation</option>
              <option value="ASSESSMENT_INVITE">Assessment Invite</option>
              <option value="OFFER_SELECTION">Offer / Selection</option>
              <option value="RECRUITER_REPLY">Recruiter Reply</option>
              <option value="APPLICATION_SUBMITTED">Verified Submission</option>
              <option value="APPROVAL_REQUIRED">Approval Required</option>
              <option value="NEW_OPPORTUNITY">New Opportunity</option>
              <option value="DEADLINE_REMINDER">Deadline Reminder</option>
              <option value="AUTOMATION_ERROR">Automation Error</option>
            </select>

            <label className="flex items-center gap-1.5 text-xs text-zinc-300 cursor-pointer">
              <input
                type="checkbox"
                checked={unreadOnly}
                onChange={(e) => setUnreadOnly(e.target.checked)}
              />
              <span>Unread only</span>
            </label>

            <button
              type="button"
              onClick={handleMarkAllRead}
              disabled={busyAction !== null}
              className="inline-flex items-center gap-1 rounded-lg border border-obsidian-600 bg-obsidian-800 px-2.5 py-1.5 text-xs text-zinc-200 hover:bg-obsidian-700"
            >
              <CheckCheck className="h-3.5 w-3.5" />
              Mark All Read
            </button>
          </div>
        </section>

        {/* Notification History Feed */}
        {loading ? (
          <div className="rounded-xl border border-obsidian-700 bg-obsidian-900 p-8 text-center text-sm text-zinc-400">
            Loading notifications...
          </div>
        ) : notifications.length === 0 ? (
          <div className="rounded-xl border border-obsidian-700 bg-obsidian-900 p-8 text-center space-y-2">
            <p className="text-sm font-medium text-zinc-200">No notifications yet</p>
            <p className="text-xs text-zinc-400">
              Proactive alerts appear here when interviews, assessments, recruiter replies, verified
              submissions, or approaching deadlines are detected.
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {notifications.map((n) => {
              const badge =
                DELIVERY_BADGE[n.delivery_status] ??
                "border-obsidian-600 bg-obsidian-800 text-zinc-300";
              return (
                <article
                  key={n.id}
                  className={`rounded-xl border p-4 space-y-3 ${
                    n.read_at
                      ? "border-obsidian-800 bg-obsidian-900/70"
                      : "border-gold-500/35 bg-obsidian-900"
                  }`}
                >
                  <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
                    <div className="space-y-1 min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="rounded-full border border-obsidian-600 bg-obsidian-800 px-2.5 py-0.5 text-[10px] font-medium text-zinc-200">
                          {n.notification_type}
                        </span>
                        <span className={`rounded-full border px-2.5 py-0.5 text-[10px] ${badge}`}>
                          {n.delivery_status}
                        </span>
                        {n.is_sample && (
                          <span className="rounded-full border border-purple-500/40 bg-purple-500/15 px-2 py-0.5 text-[10px] font-semibold text-purple-300">
                            TEST / SAMPLE
                          </span>
                        )}
                        {!n.read_at && (
                          <span className="h-2 w-2 rounded-full bg-gold-400" title="Unread" />
                        )}
                      </div>

                      <h3 className="text-sm font-semibold text-zinc-100">{n.title}</h3>
                      <p className="text-xs text-zinc-300">{n.message}</p>
                      <p className="text-[11px] text-zinc-500">
                        {new Date(n.created_at).toLocaleString()} • Attempts: {n.delivery_attempts}
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center gap-2 shrink-0">
                      {n.deep_link && (
                        <Link
                          href={n.deep_link}
                          className="inline-flex items-center gap-1 rounded-lg border border-gold-500/40 bg-gold-500/10 px-2.5 py-1.5 text-xs font-medium text-gold-200 hover:bg-gold-500/20"
                        >
                          <ExternalLink className="h-3.5 w-3.5" />
                          Open Record
                        </Link>
                      )}

                      {n.delivery_status !== "DELIVERED" &&
                        n.delivery_status !== "SKIPPED_BY_PREFERENCE" && (
                          <button
                            type="button"
                            onClick={() => handleRetry(n.id)}
                            disabled={busyAction !== null}
                            className="inline-flex items-center gap-1 rounded-lg border border-obsidian-600 bg-obsidian-800 px-2.5 py-1.5 text-xs text-zinc-200 hover:bg-obsidian-700"
                          >
                            <RefreshCw className="h-3.5 w-3.5" />
                            Retry Push
                          </button>
                        )}

                      {!n.read_at && (
                        <button
                          type="button"
                          onClick={() => handleMarkRead(n.id)}
                          disabled={busyAction !== null}
                          className="inline-flex items-center gap-1 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1.5 text-xs text-emerald-200 hover:bg-emerald-500/20"
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          Mark Read
                        </button>
                      )}
                    </div>
                  </div>

                  {/* Lock-screen redacted push preview */}
                  {n.push_title && (
                    <div className="rounded-lg border border-obsidian-800 bg-obsidian-950/70 px-3 py-2 text-[11px] text-zinc-400">
                      <span className="font-medium text-gold-300">Lock-Screen Push Preview:</span>{" "}
                      <strong className="text-zinc-200">{n.push_title}</strong> — {n.push_body}
                    </div>
                  )}

                  {/* Visible Delivery Failure Diagnostics */}
                  {n.last_delivery_error && (
                    <div
                      role="alert"
                      className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-[11px] text-amber-200 flex items-center gap-2"
                    >
                      <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                      <span>{n.last_delivery_error}</span>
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
