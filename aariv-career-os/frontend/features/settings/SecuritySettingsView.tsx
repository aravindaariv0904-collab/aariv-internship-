"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Download, LogOut, PauseCircle, RefreshCw, Shield, Trash2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { useAuth } from "@/hooks/useAuth";
import { api, ApiError } from "@/lib/api";
import type {
  AuditLog,
  AuthorizationPolicy,
  ProductionReadinessAudit,
  ReadinessStatus,
} from "@/types/api";

const READINESS_BADGE: Record<ReadinessStatus, string> = {
  PASS: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
  WARNING: "border-amber-500/40 bg-amber-500/15 text-amber-300",
  NOT_CONFIGURED: "border-sky-500/40 bg-sky-500/15 text-sky-300",
  NOT_TESTED: "border-obsidian-600 bg-obsidian-800 text-zinc-300",
  FAIL: "border-rose-500/40 bg-rose-500/15 text-rose-300",
  BLOCKED: "border-rose-500/50 bg-rose-500/20 text-rose-200",
};

export function SecuritySettingsView() {
  const { session, logoutAll } = useAuth();
  const router = useRouter();
  const [policy, setPolicy] = useState<AuthorizationPolicy | null>(null);
  const [logs, setLogs] = useState<AuditLog[]>([]);
  const [readiness, setReadiness] = useState<ProductionReadinessAudit | null>(null);
  const [refreshingAudit, setRefreshingAudit] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [deletePhrase, setDeletePhrase] = useState("");

  const loadData = useCallback(async () => {
    try {
      const [pol, audit, readinessData] = await Promise.all([
        api.getPolicy(),
        api.listAuditLogs(50),
        api.readinessAudit(),
      ]);
      setPolicy(pol);
      setLogs(audit);
      setReadiness(readinessData);
    } catch {
      setErrorMsg("Unable to load security policy, readiness audit, and audit logs.");
    }
  }, []);

  async function handleRefreshAudit() {
    setRefreshingAudit(true);
    try {
      const readinessData = await api.readinessAudit();
      setReadiness(readinessData);
    } finally {
      setRefreshingAudit(false);
    }
  }

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handlePauseAll() {
    setErrorMsg(null);
    const updated = await api.pauseAutomation();
    setPolicy(updated);
    setStatusMsg("Global automation kill switch engaged. All automated tasks paused.");
    await loadData();
  }

  async function handleToggleAutomation() {
    if (!policy) return;
    setErrorMsg(null);
    const nextEnabled = !policy.automation_enabled;
    const updated = await api.updatePolicy({
      automation_enabled: nextEnabled,
      auto_submit_enabled: false, // Locked off until Phase 6 policy tests are verified
      allowed_opportunity_categories: policy.allowed_opportunity_categories,
    });
    setPolicy(updated);
    setStatusMsg(
      nextEnabled
        ? `Policy v${updated.policy_version} saved: discovery automation enabled (auto-submit remains locked until Phase 6).`
        : `Policy v${updated.policy_version} saved: automation paused.`
    );
    await loadData();
  }

  async function handleExport() {
    const data = await api.exportAccountData();
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `aariv-career-os-export-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(url);
    setStatusMsg("Exported your personal career records as JSON.");
    await loadData();
  }

  async function handleLogoutAll() {
    await logoutAll();
    router.replace("/login");
  }

  async function handleDeleteAccount(e: React.FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    try {
      await api.deleteAccount(deletePhrase);
      router.replace("/register");
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Account deletion failed.");
    }
  }

  return (
    <AppShell
      title="Security & Governance Controls"
      subtitle="Human-in-the-loop kill switches, session revocation, portable export, and audit trail"
    >
      {statusMsg && (
        <div className="mb-5 rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-200">
          {statusMsg}
        </div>
      )}
      {errorMsg && (
        <div
          role="alert"
          className="mb-5 rounded-xl border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-200"
        >
          {errorMsg}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Automation & Authorization Policy */}
        <section className="rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-zinc-100 flex items-center gap-2">
              <Shield className="h-4 w-4 text-gold-400" />
              Authorization Policy (v{policy?.policy_version ?? 1})
            </h2>
            <span className="rounded-full border border-obsidian-700 bg-obsidian-950 px-2.5 py-0.5 text-xs font-mono text-zinc-300">
              {policy?.automation_enabled ? "AUTOMATION ON" : "PAUSED"}
            </span>
          </div>

          <p className="text-xs text-zinc-400 leading-relaxed">
            Real employer portal auto-submission remains locked off until explicit real-portal
            review. You can pause all automation immediately at any time.
          </p>

          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              onClick={handleToggleAutomation}
              className="rounded-lg border border-obsidian-700 bg-obsidian-800 px-4 py-2 text-xs font-medium text-zinc-100 hover:bg-obsidian-700"
            >
              {policy?.automation_enabled ? "Pause Automation" : "Enable Discovery Automation"}
            </button>
            <button
              type="button"
              onClick={handlePauseAll}
              className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/10 px-4 py-2 text-xs font-medium text-amber-200 hover:bg-amber-500/20"
            >
              <PauseCircle className="h-4 w-4" />
              Emergency Pause All
            </button>
          </div>
        </section>

        {/* Session & Personal Data Controls */}
        <section className="rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-5 space-y-4">
          <h2 className="text-sm font-semibold text-zinc-100">Sessions & Personal Data</h2>
          <p className="text-xs text-zinc-400">
            Active authenticated sessions:{" "}
            <span className="font-mono text-zinc-200">
              {session?.active_sessions_count ?? 1}
            </span>
          </p>

          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              onClick={handleLogoutAll}
              className="inline-flex items-center gap-1.5 rounded-lg border border-obsidian-700 bg-obsidian-800 px-4 py-2 text-xs font-medium text-zinc-200 hover:bg-obsidian-700"
            >
              <LogOut className="h-4 w-4" />
              Sign Out All Devices
            </button>
            <button
              type="button"
              onClick={handleExport}
              className="inline-flex items-center gap-1.5 rounded-lg bg-gold-500 px-4 py-2 text-xs font-semibold text-obsidian-950 hover:bg-gold-400"
            >
              <Download className="h-4 w-4" />
              Export Career Records (JSON)
            </button>
          </div>

          <form
            onSubmit={handleDeleteAccount}
            className="pt-4 border-t border-obsidian-800 space-y-2"
          >
            <label className="block text-xs font-medium text-red-300">
              Danger Zone — Delete Personal Data (type{" "}
              <code className="font-mono text-red-200">DELETE MY AARIV CAREER OS DATA</code>)
            </label>
            <div className="flex flex-col sm:flex-row gap-2">
              <input
                type="text"
                value={deletePhrase}
                onChange={(e) => setDeletePhrase(e.target.value)}
                placeholder="DELETE MY AARIV CAREER OS DATA"
                className="flex-1 rounded-lg border border-red-500/30 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
              />
              <button
                type="submit"
                className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-red-500/40 bg-red-500/15 px-3.5 py-2 text-xs font-medium text-red-200 hover:bg-red-500/25"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Delete All Data
              </button>
            </div>
          </form>
        </section>
      </div>

      {/* Phase 9: Live Production Readiness Dashboard */}
      <section className="mt-6 rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2.5 flex-wrap">
              <h2 className="text-sm font-semibold text-zinc-100">
                Production Readiness Audit (Live System State)
              </h2>
              {readiness && (
                <span
                  className={`rounded-full border px-2.5 py-0.5 text-[11px] font-mono font-semibold ${
                    READINESS_BADGE[readiness.overall_status]
                  }`}
                >
                  RELEASE STATUS: {readiness.overall_status}
                </span>
              )}
            </div>
            <p className="mt-1 text-xs text-zinc-400">
              Environment:{" "}
              <code className="text-zinc-200">{readiness?.deployment_environment ?? "..."}</code> •
              Last backup:{" "}
              <span className="text-zinc-300">
                {readiness?.last_successful_backup_at ?? "Not recorded"}
              </span>{" "}
              • Last restore test:{" "}
              <span className="text-zinc-300">
                {readiness?.last_successful_restore_test_at ?? "Not tested"}
              </span>
            </p>
          </div>
          <button
            type="button"
            onClick={handleRefreshAudit}
            disabled={refreshingAudit}
            className="inline-flex items-center gap-1.5 rounded-lg border border-obsidian-700 bg-obsidian-800 px-3 py-1.5 text-xs font-medium text-zinc-200 hover:bg-obsidian-700 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${refreshingAudit ? "animate-spin" : ""}`} />
            Re-run Checks
          </button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {(readiness?.checks ?? []).map((chk) => (
            <div
              key={chk.key}
              className="rounded-lg border border-obsidian-800 bg-obsidian-950/70 p-3.5 flex items-start justify-between gap-3"
            >
              <div className="min-w-0 space-y-1">
                <p className="text-xs font-semibold text-zinc-100">{chk.label}</p>
                <p className="text-[11px] text-zinc-400 leading-relaxed">{chk.detail}</p>
              </div>
              <span
                className={`shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-mono font-semibold ${
                  READINESS_BADGE[chk.status]
                }`}
              >
                {chk.status}
              </span>
            </div>
          ))}
        </div>
      </section>

      {/* Audit Log Table */}
      <section className="mt-6 rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-5">
        <h2 className="text-sm font-semibold text-zinc-100">Immutable Audit Trail</h2>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-obsidian-800 text-zinc-400">
              <tr>
                <th className="py-2 pr-4">Timestamp (UTC)</th>
                <th className="py-2 pr-4">Action</th>
                <th className="py-2 pr-4">Resource</th>
                <th className="py-2 pr-4">Outcome</th>
                <th className="py-2">Correlation ID</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-obsidian-800/70 text-zinc-300">
              {logs.map((log) => (
                <tr key={log.id}>
                  <td className="py-2.5 pr-4 font-mono text-zinc-400">
                    {new Date(log.timestamp).toISOString()}
                  </td>
                  <td className="py-2.5 pr-4 font-mono text-zinc-100">{log.action}</td>
                  <td className="py-2.5 pr-4">{log.resource_type}</td>
                  <td className="py-2.5 pr-4">
                    <span
                      className={`rounded px-1.5 py-0.5 font-mono text-[11px] ${
                        log.outcome === "SUCCESS"
                          ? "bg-emerald-500/15 text-emerald-300"
                          : "bg-red-500/15 text-red-300"
                      }`}
                    >
                      {log.outcome}
                    </span>
                  </td>
                  <td className="py-2.5 font-mono text-zinc-500">{log.correlation_id.slice(0, 8)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </AppShell>
  );
}
