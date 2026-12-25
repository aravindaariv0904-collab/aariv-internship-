"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  CalendarClock,
  CheckCircle2,
  Database,
  ShieldAlert,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { api } from "@/lib/api";
import type { DashboardSummary, ReadinessResponse } from "@/types/api";

export function DashboardView() {
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [readiness, setReadiness] = useState<ReadinessResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const [dash, ready] = await Promise.all([api.dashboardSummary(), api.healthReady()]);
        if (active) {
          setSummary(dash);
          setReadiness(ready);
        }
      } catch {
        if (active) {
          setError("Unable to load live dashboard metrics from backend.");
        }
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, []);

  const metricCards = summary
    ? [
        { label: "Verified Opportunities", value: summary.metrics.verified_opportunities },
        { label: "Eligible Matches", value: summary.metrics.eligible_opportunities },
        { label: "Applications Submitted", value: summary.metrics.applications_submitted },
        { label: "Awaiting Response", value: summary.metrics.applications_awaiting_response },
        { label: "Interviews", value: summary.metrics.interviews },
        { label: "Offers", value: summary.metrics.offers },
        { label: "Rejections", value: summary.metrics.rejections },
        { label: "Deadlines (7d)", value: summary.metrics.upcoming_deadlines_7d },
      ]
    : [];

  return (
    <AppShell
      title="Career Operations Dashboard"
      subtitle="Live PostgreSQL telemetry — zero synthetic listings or simulated submissions"
    >
      {error && (
        <div
          role="alert"
          className="mb-6 rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-200"
        >
          {error}
        </div>
      )}

      {summary && !summary.cgpa_last_confirmed_at && (
        <div className="mb-6 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 rounded-xl border border-gold-500/40 bg-gold-500/10 px-5 py-4">
          <div className="flex items-start gap-3">
            <AlertTriangle className="h-5 w-5 text-gold-400 shrink-0 mt-0.5" />
            <div>
              <p className="text-sm font-medium text-gold-300">
                Action Required: Confirm your current CGPA & academic semester
              </p>
              <p className="text-xs text-zinc-300 mt-0.5">
                Initial profile facts (CGPA 8.73, Grad 2029) are not assumed current until you
                reconfirm them in your Career Profile.
              </p>
            </div>
          </div>
          <Link
            href="/profile"
            className="shrink-0 rounded-lg bg-gold-500 px-3.5 py-2 text-xs font-semibold text-obsidian-950 hover:bg-gold-400 text-center"
          >
            Confirm Profile
          </Link>
        </div>
      )}

      {/* Metrics Grid */}
      <section aria-label="Pipeline Metrics" className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {metricCards.map((card) => (
          <div
            key={card.label}
            className="rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-4 sm:p-5"
          >
            <p className="text-xs text-zinc-400">{card.label}</p>
            <p className="mt-2 text-2xl sm:text-3xl font-semibold font-mono text-zinc-100">
              {card.value}
            </p>
          </div>
        ))}
      </section>

      {/* System & Automation Health */}
      <div className="mt-6 grid grid-cols-1 lg:grid-cols-2 gap-6">
        <section className="rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-5">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-zinc-100 flex items-center gap-2">
              <Activity className="h-4 w-4 text-gold-400" />
              Automation & Free-Tier Health
            </h2>
            <span
              className={`rounded-full px-2.5 py-0.5 text-xs font-medium border ${
                summary?.automation.automation_enabled
                  ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                  : "border-amber-500/40 bg-amber-500/10 text-amber-300"
              }`}
            >
              {summary?.automation.automation_enabled ? "Active" : "Safely Paused"}
            </span>
          </div>

          <dl className="mt-4 space-y-2.5 text-xs">
            <div className="flex justify-between py-1.5 border-b border-obsidian-800">
              <dt className="text-zinc-400">Auto-Submit Gate</dt>
              <dd className="font-mono text-zinc-200">
                {summary?.automation.auto_submit_enabled ? "ENABLED" : "DISABLED (Policy Lock)"}
              </dd>
            </div>
            <div className="flex justify-between py-1.5 border-b border-obsidian-800">
              <dt className="text-zinc-400">Last Successful Discovery</dt>
              <dd className="font-mono text-zinc-200">
                {summary?.automation.last_successful_discovery_at
                  ? new Date(summary.automation.last_successful_discovery_at).toLocaleString()
                  : "Not yet executed (Phase 2/4)"}
              </dd>
            </div>
            <div className="flex justify-between py-1.5 border-b border-obsidian-800">
              <dt className="text-zinc-400">Failed / Retrying Jobs</dt>
              <dd className="font-mono text-zinc-200">
                {summary?.automation.failed_jobs_count ?? 0} failed /{" "}
                {summary?.automation.active_retry_jobs_count ?? 0} retrying
              </dd>
            </div>
            <div className="flex justify-between py-1.5">
              <dt className="text-zinc-400">Database & Vector Search</dt>
              <dd className="font-mono text-emerald-300 flex items-center gap-1.5">
                <Database className="h-3.5 w-3.5" />
                {readiness?.database_connected ? "PostgreSQL Ready" : "Checking..."}
                {readiness?.pgvector_available ? " + pgvector" : ""}
              </dd>
            </div>
          </dl>

          {summary?.automation.free_tier_notice && (
            <p className="mt-4 rounded-lg border border-obsidian-700 bg-obsidian-950 p-3 text-xs text-zinc-400">
              {summary.automation.free_tier_notice}
            </p>
          )}
        </section>

        {/* Recent Audit Activity */}
        <section className="rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-5">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-zinc-100 flex items-center gap-2">
              <CalendarClock className="h-4 w-4 text-gold-400" />
              Recent Audit Activity
            </h2>
            <Link href="/settings" className="text-xs text-gold-300 hover:underline">
              Full Audit Log
            </Link>
          </div>

          <div className="mt-4 space-y-2.5 max-h-64 overflow-y-auto pr-1">
            {summary?.recent_activity.length ? (
              summary.recent_activity.map((item) => (
                <div
                  key={item.id}
                  className="flex items-start justify-between gap-3 rounded-lg border border-obsidian-800 bg-obsidian-950/70 px-3 py-2.5 text-xs"
                >
                  <div className="flex items-start gap-2.5 min-w-0">
                    {item.outcome === "SUCCESS" ? (
                      <CheckCircle2 className="h-4 w-4 text-emerald-400 shrink-0 mt-0.5" />
                    ) : (
                      <ShieldAlert className="h-4 w-4 text-amber-400 shrink-0 mt-0.5" />
                    )}
                    <div className="min-w-0">
                      <p className="font-mono text-zinc-200 truncate">{item.action}</p>
                      <p className="text-[11px] text-zinc-400">
                        {item.resource_type} · {item.outcome}
                      </p>
                    </div>
                  </div>
                  <span className="text-[11px] font-mono text-zinc-500 shrink-0">
                    {new Date(item.timestamp).toLocaleTimeString()}
                  </span>
                </div>
              ))
            ) : (
              <p className="text-xs text-zinc-500">No audit activity recorded yet.</p>
            )}
          </div>
        </section>
      </div>
    </AppShell>
  );
}
