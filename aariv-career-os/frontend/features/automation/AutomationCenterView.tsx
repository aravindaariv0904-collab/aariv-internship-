"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  PauseCircle,
  Play,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { api, ApiError } from "@/lib/api";
import type { AuthorizationPolicy, AutomationJob } from "@/types/api";

function statusClass(status: string): string {
  switch (status) {
    case "COMPLETED":
      return "border-emerald-500/40 bg-emerald-500/10 text-emerald-300";
    case "FAILED":
      return "border-red-500/40 bg-red-500/15 text-red-300";
    case "PAUSED":
      return "border-amber-500/40 bg-amber-500/15 text-amber-200";
    default:
      return "border-gold-500/40 bg-gold-500/10 text-gold-300";
  }
}

export function AutomationCenterView() {
  const [policy, setPolicy] = useState<AuthorizationPolicy | null>(null);
  const [jobs, setJobs] = useState<AutomationJob[]>([]);
  const [mode, setMode] = useState<"fixture_safe" | "registered_sources">("fixture_safe");
  const [maxItems, setMaxItems] = useState(10);
  const [running, setRunning] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    try {
      const [pol, jobList] = await Promise.all([api.getPolicy(), api.listAutomationJobs(30)]);
      setPolicy(pol);
      setJobs(jobList);
    } catch {
      setErrorMsg("Unable to load automation policy and job telemetry.");
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleToggleDiscoveryAutomation() {
    if (!policy) return;
    setErrorMsg(null);
    const nextEnabled = !policy.automation_enabled;
    const updated = await api.updatePolicy({
      automation_enabled: nextEnabled,
      auto_submit_enabled: false, // Hard-locked off in Phase 4
      allowed_opportunity_categories: policy.allowed_opportunity_categories,
    });
    setPolicy(updated);
    setStatusMsg(
      nextEnabled
        ? "Discovery orchestration enabled. Automatic application submission remains locked off."
        : "Global automation paused."
    );
  }

  async function handleRunDiscovery() {
    setRunning(true);
    setStatusMsg(null);
    setErrorMsg(null);
    try {
      const job = await api.triggerDiscoveryRun({
        mode,
        max_items: maxItems,
        max_retries: 2,
        timeout_seconds: 15,
      });
      if (job.status === "PAUSED") {
        setStatusMsg(
          "Orchestrator respected your pause kill switch. Enable Discovery Automation above to run."
        );
      } else if (job.status === "COMPLETED") {
        setStatusMsg(`LangGraph orchestration job ${job.id.slice(0, 8)} completed cleanly.`);
      } else {
        setStatusMsg(`Job ${job.id.slice(0, 8)} ended with status ${job.status}.`);
      }
      await loadAll();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Failed to run discovery workflow.");
    } finally {
      setRunning(false);
    }
  }

  async function handleResume(jobId: string) {
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const job = await api.resumeAutomationJob(jobId);
      setStatusMsg(`Resumed job ${job.id.slice(0, 8)} from PostgreSQL checkpoint -> ${job.status}.`);
      await loadAll();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Failed to resume job.");
    }
  }

  const lastCompleted = jobs.find((j) => j.status === "COMPLETED");
  const failedCount = jobs.filter((j) => j.status === "FAILED").length;

  return (
    <AppShell
      title="Automation Center (LangGraph Orchestrator)"
      subtitle="Typed multi-agent discovery & deterministic analysis with checkpoints, retries, and prompt-injection defense"
    >
      {statusMsg && (
        <div className="mb-5 flex items-center gap-2 rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-200">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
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

      {/* Safety Boundaries & Policy Banner */}
      <div className="mb-6 grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-5 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs text-zinc-400">Discovery Orchestration</span>
            <span
              className={`rounded-full border px-2 py-0.5 text-[10px] font-mono ${
                policy?.automation_enabled
                  ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                  : "border-amber-500/40 bg-amber-500/10 text-amber-200"
              }`}
            >
              {policy?.automation_enabled ? "ENABLED" : "PAUSED"}
            </span>
          </div>
          <p className="text-xs text-zinc-400">
            Last successful run:{" "}
            <span className="font-mono text-zinc-200">
              {lastCompleted?.completed_at
                ? new Date(lastCompleted.completed_at).toLocaleString()
                : "Never"}
            </span>
          </p>
          <button
            type="button"
            onClick={() => void handleToggleDiscoveryAutomation()}
            className="mt-2 inline-flex items-center gap-1.5 rounded-lg border border-obsidian-700 bg-obsidian-800 px-3 py-1.5 text-xs font-medium text-zinc-100 hover:bg-obsidian-700"
          >
            {policy?.automation_enabled ? (
              <>
                <PauseCircle className="h-3.5 w-3.5 text-amber-300" /> Pause Automation
              </>
            ) : (
              <>
                <Play className="h-3.5 w-3.5 text-emerald-300" /> Enable Discovery Automation
              </>
            )}
          </button>
        </div>

        <div className="rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-5 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs text-zinc-400">Auto-Submission Gate</span>
            <span className="rounded-full border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 text-[10px] font-mono text-amber-200">
              LOCKED OFF
            </span>
          </div>
          <p className="text-xs text-zinc-400">
            Agents coordinate Discovery, Authenticity, Eligibility, Funding, and Audit only.
            Application submission, recruiter emails, and account access remain disabled until
            Phases 6 & 7.
          </p>
        </div>

        <div className="rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-5 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs text-zinc-400">Job Health (Free-Tier Recovery)</span>
            <span className="font-mono text-xs text-zinc-200">{failedCount} failed</span>
          </div>
          <p className="text-xs text-zinc-400">
            Every LangGraph node writes a durable PostgreSQL checkpoint so interrupted free-tier
            runs can resume safely without repeating completed stages.
          </p>
        </div>
      </div>

      {/* Run Launcher */}
      <section className="mb-6 rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-5">
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
          <div className="space-y-3 flex-1">
            <h2 className="text-sm font-semibold text-zinc-100 flex items-center gap-2">
              <Cpu className="h-4 w-4 text-gold-400" />
              Run LangGraph Discovery & Deterministic Analysis Pipeline
            </h2>
            <div className="flex flex-wrap gap-3">
              <div>
                <label htmlFor="discovery_mode" className="block text-[11px] text-zinc-400">
                  Discovery Source Mode
                </label>
                <select
                  id="discovery_mode"
                  value={mode}
                  onChange={(e) =>
                    setMode(e.target.value as "fixture_safe" | "registered_sources")
                  }
                  className="mt-1 rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
                >
                  <option value="fixture_safe">
                    Safe Offline Fixtures (Clearly Labeled Samples + Prompt-Injection Test)
                  </option>
                  <option value="registered_sources">
                    Registered Official ATS Sources (Greenhouse / Lever Public JSON)
                  </option>
                </select>
              </div>
              <div>
                <label htmlFor="max_items" className="block text-[11px] text-zinc-400">
                  Max Candidates
                </label>
                <input
                  id="max_items"
                  type="number"
                  min={1}
                  max={50}
                  value={maxItems}
                  onChange={(e) => setMaxItems(Number(e.target.value))}
                  className="mt-1 w-24 rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs font-mono text-zinc-100"
                />
              </div>
            </div>
          </div>

          <div className="flex gap-2">
            <button
              type="button"
              disabled={running}
              onClick={() => void handleRunDiscovery()}
              className="inline-flex items-center gap-2 rounded-lg bg-gold-500 px-4 py-2.5 text-xs font-semibold text-obsidian-950 hover:bg-gold-400 disabled:opacity-50"
            >
              <Play className="h-4 w-4" />
              {running ? "Running Pipeline..." : "Trigger Pipeline Run"}
            </button>
            <button
              type="button"
              onClick={() => void loadAll()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-obsidian-700 bg-obsidian-800 px-3 py-2 text-xs text-zinc-200 hover:bg-obsidian-700"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </button>
          </div>
        </div>
      </section>

      {/* Job History & Checkpoints */}
      <section className="rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-5 space-y-4">
        <h2 className="text-sm font-semibold text-zinc-100">
          Orchestration Job History & Agent Traces ({jobs.length})
        </h2>

        {jobs.length === 0 ? (
          <p className="text-xs text-zinc-500">
            No orchestration jobs executed yet. Enable Discovery Automation and trigger a safe
            pipeline run above.
          </p>
        ) : (
          <div className="space-y-3">
            {jobs.map((job) => {
              const cp = job.summary?.checkpoint;
              const auditOut = job.summary?.audit_output;
              const canResume = job.status === "FAILED" || job.status === "PAUSED";
              return (
                <article
                  key={job.id}
                  className="rounded-xl border border-obsidian-800 bg-obsidian-950/70 p-4 space-y-3"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`rounded border px-2 py-0.5 text-[10px] font-mono ${statusClass(
                          job.status
                        )}`}
                      >
                        {job.status}
                      </span>
                      <span className="font-mono text-xs text-zinc-200">
                        {job.job_type} · {job.id.slice(0, 8)}
                      </span>
                      <span className="text-[11px] text-zinc-400">
                        mode: {job.summary?.mode ?? "default"} · retries: {job.retry_count}
                      </span>
                      {cp?.last_completed_stage && (
                        <span className="rounded bg-obsidian-900 border border-obsidian-700 px-2 py-0.5 text-[10px] font-mono text-zinc-300">
                          checkpoint: {cp.last_completed_stage}
                        </span>
                      )}
                    </div>

                    <div className="flex items-center gap-2">
                      {canResume && (
                        <button
                          type="button"
                          onClick={() => void handleResume(job.id)}
                          className="inline-flex items-center gap-1 rounded-lg border border-gold-500/40 bg-gold-500/10 px-2.5 py-1 text-[11px] font-medium text-gold-300 hover:bg-gold-500/20"
                        >
                          <RotateCcw className="h-3 w-3" />
                          Resume from Checkpoint
                        </button>
                      )}
                      <span className="text-[11px] font-mono text-zinc-500">
                        {new Date(job.scheduled_at).toLocaleString()}
                      </span>
                    </div>
                  </div>

                  {job.error_code && (
                    <div className="flex items-center gap-2 rounded border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
                      <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                      <span>
                        {job.error_code}: {job.summary?.error_message || job.summary?.message}
                      </span>
                    </div>
                  )}

                  {cp && cp.prompt_injection_warnings > 0 && (
                    <div className="flex items-center gap-2 rounded border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-200">
                      <ShieldAlert className="h-3.5 w-3.5 shrink-0" />
                      <span>
                        Prompt-injection defense quarantined {cp.prompt_injection_warnings} untrusted
                        external directive(s) without affecting deterministic policy.
                      </span>
                    </div>
                  )}

                  {cp?.traces && cp.traces.length > 0 && (
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2">
                      {cp.traces.map((t, idx) => (
                        <div
                          key={`${t.stage}-${idx}`}
                          className="rounded-lg border border-obsidian-800 bg-obsidian-900 p-2.5 text-[11px]"
                        >
                          <div className="flex items-center justify-between">
                            <span className="font-mono text-zinc-200">{t.stage}</span>
                            <span className="font-mono text-[10px] text-gold-300">
                              {t.status === "SKIPPED_FROM_CHECKPOINT" ? "CACHED" : t.status}
                            </span>
                          </div>
                          <p className="mt-1 text-zinc-400">
                            {t.agent_name} · {t.attempts}x · {t.duration_ms}ms
                          </p>
                        </div>
                      ))}
                    </div>
                  )}

                  {auditOut && (
                    <div className="flex flex-wrap items-center justify-between gap-2 border-t border-obsidian-800 pt-2 text-[11px] text-zinc-400">
                      <span className="inline-flex items-center gap-1.5 text-emerald-300">
                        <ShieldCheck className="h-3.5 w-3.5" />
                        Auto-submit disabled verified · {auditOut.recommendations.length} evaluated
                      </span>
                      <span className="font-mono">
                        Qualifies:{" "}
                        {
                          auditOut.recommendations.filter(
                            (r) => r.advisory_bucket === "QUALIFIES_FOR_PREPARATION"
                          ).length
                        }{" "}
                        · Excluded/Ineligible:{" "}
                        {
                          auditOut.recommendations.filter(
                            (r) => r.advisory_bucket === "REJECTED_OR_EXCLUDED"
                          ).length
                        }
                      </span>
                    </div>
                  )}
                </article>
              );
            })}
          </div>
        )}
      </section>
    </AppShell>
  );
}
