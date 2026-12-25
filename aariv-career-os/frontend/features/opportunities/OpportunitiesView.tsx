"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Calculator,
  CheckCircle2,
  Database,
  ExternalLink,
  Filter,
  FlaskConical,
  Plus,
  RefreshCw,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { api, ApiError } from "@/lib/api";
import type {
  EligibilityAssessment,
  FundingAssessment,
  Opportunity,
  OpportunitySource,
} from "@/types/api";

function authBadgeClass(status: Opportunity["authenticity_status"]): string {
  switch (status) {
    case "VERIFIED":
      return "border-emerald-500/40 bg-emerald-500/10 text-emerald-300";
    case "REJECTED":
      return "border-red-500/40 bg-red-500/15 text-red-300";
    case "SUSPICIOUS":
      return "border-amber-500/40 bg-amber-500/15 text-amber-300";
    default:
      return "border-zinc-600/50 bg-zinc-800/60 text-zinc-300";
  }
}

function eligBadgeClass(status: string | null | undefined): string {
  switch (status) {
    case "PASS":
      return "border-emerald-500/40 bg-emerald-500/10 text-emerald-300";
    case "FAIL":
      return "border-red-500/40 bg-red-500/15 text-red-300";
    case "UNKNOWN":
      return "border-amber-500/40 bg-amber-500/15 text-amber-200";
    default:
      return "border-obsidian-700 bg-obsidian-950 text-zinc-400";
  }
}

export function OpportunitiesView() {
  const [opportunities, setOpportunities] = useState<Opportunity[]>([]);
  const [sources, setSources] = useState<OpportunitySource[]>([]);
  const [loading, setLoading] = useState(true);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Filters & sorting
  const [q, setQ] = useState("");
  const [workMode, setWorkMode] = useState("");
  const [domain, setDomain] = useState("");
  const [authFilter, setAuthFilter] = useState("");
  const [paidOnly, setPaidOnly] = useState(false);
  const [internationalOnly, setInternationalOnly] = useState(false);
  const [governmentOnly, setGovernmentOnly] = useState(false);
  const [includeSamples, setIncludeSamples] = useState(true);
  const [sortBy, setSortBy] = useState("discovered_at");

  // Panels
  const [showAddOpp, setShowAddOpp] = useState(false);
  const [showSources, setShowSources] = useState(false);

  // Selected detailed assessments
  const [activeElig, setActiveElig] = useState<Record<string, EligibilityAssessment>>({});
  const [activeFund, setActiveFund] = useState<Record<string, FundingAssessment>>({});
  const [busyId, setBusyId] = useState<string | null>(null);

  // Add Source form
  const [srcName, setSrcName] = useState("");
  const [srcUrl, setSrcUrl] = useState("");
  const [srcType, setSrcType] = useState("company_portal");
  const [srcTier, setSrcTier] = useState("official");

  // Add Opportunity form
  const [employer, setEmployer] = useState("");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [officialUrl, setOfficialUrl] = useState("");
  const [applicationUrl, setApplicationUrl] = useState("");
  const [location, setLocation] = useState("Remote");
  const [country, setCountry] = useState("India");
  const [oppWorkMode, setOppWorkMode] = useState<"remote" | "hybrid" | "onsite">("remote");
  const [internshipType, setInternshipType] = useState("private");
  const [stipendAmount, setStipendAmount] = useState("");
  const [stipendCurrency, setStipendCurrency] = useState("INR");
  const [deadline, setDeadline] = useState("");
  const [reqGradYear, setReqGradYear] = useState("");
  const [reqCgpa, setReqCgpa] = useState("");
  const [reqSkills, setReqSkills] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const [oppRes, srcRes] = await Promise.all([
        api.listOpportunities({
          q: q || undefined,
          work_mode: workMode || undefined,
          domain: domain || undefined,
          authenticity_status: authFilter || undefined,
          paid_only: paidOnly,
          international_only: internationalOnly,
          government_only: governmentOnly,
          include_samples: includeSamples,
          sort_by: sortBy,
        }),
        api.listSources(),
      ]);
      setOpportunities(oppRes.items);
      setSources(srcRes);
    } catch {
      setErrorMsg("Unable to fetch opportunities from PostgreSQL.");
    } finally {
      setLoading(false);
    }
  }, [
    q,
    workMode,
    domain,
    authFilter,
    paidOnly,
    internationalOnly,
    governmentOnly,
    includeSamples,
    sortBy,
  ]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleAddSource(e: React.FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    try {
      await api.createSource({
        name: srcName,
        source_type: srcType,
        base_url: srcUrl,
        trust_tier: srcTier,
        automation_permitted: false,
      });
      setSrcName("");
      setSrcUrl("");
      setStatusMsg("Added official opportunity source to registry.");
      await loadData();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Could not add source.");
    }
  }

  async function handleCreateOpportunity(e: React.FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    setStatusMsg(null);

    const requirements: {
      requirement_type: string;
      requirement_text: string;
      required_value?: string | null;
    }[] = [];
    if (reqGradYear.trim()) {
      requirements.push({
        requirement_type: "graduation_year",
        requirement_text: `Graduation cohort: ${reqGradYear.trim()}`,
        required_value: reqGradYear.trim(),
      });
    }
    if (reqCgpa.trim()) {
      requirements.push({
        requirement_type: "cgpa",
        requirement_text: `Minimum CGPA: ${reqCgpa.trim()}`,
        required_value: reqCgpa.trim(),
      });
    }
    if (reqSkills.trim()) {
      requirements.push({
        requirement_type: "skills",
        requirement_text: `Required skills: ${reqSkills.trim()}`,
        required_value: reqSkills.trim(),
      });
    }

    try {
      const res = await api.createOpportunity({
        employer_name: employer,
        title,
        description,
        official_url: officialUrl,
        application_url: applicationUrl,
        location,
        country: country || null,
        work_mode: oppWorkMode,
        internship_type: internshipType,
        stipend_amount: stipendAmount.trim() ? stipendAmount.trim() : null,
        stipend_currency: stipendCurrency || null,
        deadline: deadline ? new Date(deadline).toISOString() : null,
        requirements,
      });
      setStatusMsg(res.message);
      setEmployer("");
      setTitle("");
      setDescription("");
      setOfficialUrl("");
      setApplicationUrl("");
      setStipendAmount("");
      setDeadline("");
      setReqGradYear("");
      setReqCgpa("");
      setReqSkills("");
      setShowAddOpp(false);
      await loadData();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Failed to save opportunity.");
    }
  }

  async function handleSeedSamples() {
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await api.seedSampleOpportunities();
      setStatusMsg(
        `Loaded ${res.total} clearly labeled SAMPLE fixtures (is_sample=true) for eligibility & funding verification.`
      );
      await loadData();
    } catch {
      setErrorMsg("Unable to seed sample fixtures.");
    }
  }

  async function handleRunEligibility(oppId: string) {
    setBusyId(oppId);
    setErrorMsg(null);
    try {
      const result = await api.evaluateEligibility(oppId, false);
      setActiveElig((prev) => ({ ...prev, [oppId]: result }));
      await loadData();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Eligibility evaluation failed.");
    } finally {
      setBusyId(null);
    }
  }

  async function handleRunFunding(oppId: string) {
    setBusyId(oppId);
    setErrorMsg(null);
    try {
      const result = await api.evaluateFunding(oppId);
      setActiveFund((prev) => ({ ...prev, [oppId]: result }));
      await loadData();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Funding evaluation failed.");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <AppShell
      title="Opportunities & Source Registry"
      subtitle="Traceable internship records, deterministic authenticity verification, and eligibility/funding evaluation"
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

      {/* Top Action Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 mb-5">
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setShowAddOpp((s) => !s)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-gold-500 px-3.5 py-2 text-xs font-semibold text-obsidian-950 hover:bg-gold-400"
          >
            <Plus className="h-4 w-4" />
            Add Opportunity
          </button>
          <button
            type="button"
            onClick={() => setShowSources((s) => !s)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-obsidian-700 bg-obsidian-900 px-3.5 py-2 text-xs font-medium text-zinc-200 hover:bg-obsidian-800"
          >
            <Database className="h-4 w-4 text-gold-400" />
            Source Registry ({sources.length})
          </button>
          <button
            type="button"
            onClick={handleSeedSamples}
            className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3.5 py-2 text-xs font-medium text-amber-200 hover:bg-amber-500/20"
          >
            <FlaskConical className="h-4 w-4" />
            Load Labeled Sample Fixtures
          </button>
        </div>

        <button
          type="button"
          onClick={() => void loadData()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-obsidian-700 bg-obsidian-900 px-3 py-2 text-xs text-zinc-300 hover:bg-obsidian-800"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {/* Source Registry Panel */}
      {showSources && (
        <section className="mb-6 rounded-xl border border-obsidian-700 bg-obsidian-900 p-5 space-y-4">
          <h2 className="text-sm font-semibold text-zinc-100">Official Source Registry</h2>
          <form onSubmit={handleAddSource} className="grid grid-cols-1 md:grid-cols-5 gap-3">
            <input
              type="text"
              required
              value={srcName}
              onChange={(e) => setSrcName(e.target.value)}
              placeholder="Source name (e.g., AICTE Portal)"
              className="rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
            />
            <input
              type="url"
              required
              value={srcUrl}
              onChange={(e) => setSrcUrl(e.target.value)}
              placeholder="https://official-careers.example"
              className="md:col-span-2 rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
            />
            <select
              value={srcType}
              onChange={(e) => setSrcType(e.target.value)}
              className="rounded-lg border border-obsidian-700 bg-obsidian-950 px-2.5 py-2 text-xs text-zinc-100"
            >
              <option value="company_portal">Company Portal</option>
              <option value="ats">Authorized ATS</option>
              <option value="government">Government</option>
              <option value="aicte">AICTE</option>
              <option value="university">University</option>
            </select>
            <div className="flex gap-2">
              <select
                value={srcTier}
                onChange={(e) => setSrcTier(e.target.value)}
                className="flex-1 rounded-lg border border-obsidian-700 bg-obsidian-950 px-2 py-2 text-xs text-zinc-100"
              >
                <option value="official">Official</option>
                <option value="authorized_ats">Authorized ATS</option>
                <option value="government">Government</option>
              </select>
              <button
                type="submit"
                className="rounded-lg bg-gold-500 px-3 py-2 text-xs font-semibold text-obsidian-950 hover:bg-gold-400"
              >
                Add
              </button>
            </div>
          </form>

          {sources.length > 0 ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
              {sources.map((s) => (
                <div
                  key={s.id}
                  className="flex items-center justify-between rounded-lg border border-obsidian-800 bg-obsidian-950/70 px-3.5 py-2.5 text-xs"
                >
                  <div className="min-w-0">
                    <p className="font-medium text-zinc-100 truncate">{s.name}</p>
                    <p className="text-[11px] font-mono text-zinc-400 truncate">
                      {s.base_url} · {s.trust_tier}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={async () => {
                      await api.deleteSource(s.id);
                      await loadData();
                    }}
                    className="text-zinc-500 hover:text-red-400 ml-2"
                    aria-label={`Delete source ${s.name}`}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-zinc-500">No official sources registered yet.</p>
          )}
        </section>
      )}

      {/* Manual Opportunity Creation Form */}
      {showAddOpp && (
        <form
          onSubmit={handleCreateOpportunity}
          className="mb-6 rounded-xl border border-obsidian-700 bg-obsidian-900 p-5 space-y-4"
        >
          <h2 className="text-sm font-semibold text-zinc-100">
            Ingest Opportunity (Auto-Deduplicates & Runs Authenticity Check)
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <input
              required
              value={employer}
              onChange={(e) => setEmployer(e.target.value)}
              placeholder="Employer name"
              className="rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
            />
            <input
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Role title (e.g., AI Engineering Intern)"
              className="md:col-span-2 rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
            />
            <input
              type="url"
              required
              value={officialUrl}
              onChange={(e) => setOfficialUrl(e.target.value)}
              placeholder="Official employer careers URL (https://...)"
              className="rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
            />
            <input
              type="url"
              required
              value={applicationUrl}
              onChange={(e) => setApplicationUrl(e.target.value)}
              placeholder="Application portal URL (https://...)"
              className="md:col-span-2 rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
            />
            <input
              required
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              placeholder="Location (e.g., Remote or Bengaluru)"
              className="rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
            />
            <input
              value={country}
              onChange={(e) => setCountry(e.target.value)}
              placeholder="Country (e.g., India, USA, Switzerland)"
              className="rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
            />
            <div className="flex gap-2">
              <select
                value={oppWorkMode}
                onChange={(e) => setOppWorkMode(e.target.value as "remote" | "hybrid" | "onsite")}
                className="flex-1 rounded-lg border border-obsidian-700 bg-obsidian-950 px-2.5 py-2 text-xs text-zinc-100"
              >
                <option value="remote">Remote</option>
                <option value="hybrid">Hybrid</option>
                <option value="onsite">On-site</option>
              </select>
              <select
                value={internshipType}
                onChange={(e) => setInternshipType(e.target.value)}
                className="flex-1 rounded-lg border border-obsidian-700 bg-obsidian-950 px-2.5 py-2 text-xs text-zinc-100"
              >
                <option value="private">Private</option>
                <option value="government">Government</option>
                <option value="aicte">AICTE</option>
                <option value="research">Research</option>
                <option value="startup">Startup</option>
              </select>
            </div>
            <div className="flex gap-2">
              <input
                type="number"
                step="0.01"
                value={stipendAmount}
                onChange={(e) => setStipendAmount(e.target.value)}
                placeholder="Confirmed stipend (leave blank if unknown)"
                className="flex-1 rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
              />
              <input
                value={stipendCurrency}
                onChange={(e) => setStipendCurrency(e.target.value)}
                placeholder="INR"
                className="w-20 rounded-lg border border-obsidian-700 bg-obsidian-950 px-2 py-2 text-xs text-zinc-100"
              />
            </div>
            <input
              type="date"
              value={deadline}
              onChange={(e) => setDeadline(e.target.value)}
              className="rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
            />
            <input
              value={reqGradYear}
              onChange={(e) => setReqGradYear(e.target.value)}
              placeholder="Req. grad years (e.g., 2028,2029)"
              className="rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
            />
            <input
              value={reqCgpa}
              onChange={(e) => setReqCgpa(e.target.value)}
              placeholder="Req. min CGPA (e.g., 8.0)"
              className="rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
            />
            <input
              value={reqSkills}
              onChange={(e) => setReqSkills(e.target.value)}
              placeholder="Req. skills CSV (e.g., Python,LLMs)"
              className="md:col-span-2 rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
            />
          </div>
          <textarea
            required
            rows={3}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Paste official opportunity description (never invent details)"
            className="w-full rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
          />
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowAddOpp(false)}
              className="rounded-lg border border-obsidian-700 px-3.5 py-2 text-xs text-zinc-300"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="rounded-lg bg-gold-500 px-4 py-2 text-xs font-semibold text-obsidian-950 hover:bg-gold-400"
            >
              Save & Verify Opportunity
            </button>
          </div>
        </form>
      )}

      {/* Search, Filters & Sorting */}
      <section className="mb-6 rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-4 space-y-3">
        <div className="flex items-center gap-2 text-xs font-semibold text-zinc-300">
          <Filter className="h-3.5 w-3.5 text-gold-400" />
          Search, Filter & Sort
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2.5">
          <input
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search employer, title, tech..."
            className="rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
          />
          <select
            value={workMode}
            onChange={(e) => setWorkMode(e.target.value)}
            className="rounded-lg border border-obsidian-700 bg-obsidian-950 px-2.5 py-2 text-xs text-zinc-100"
          >
            <option value="">All Work Modes</option>
            <option value="remote">Remote</option>
            <option value="hybrid">Hybrid</option>
            <option value="onsite">On-site</option>
          </select>
          <select
            value={domain}
            onChange={(e) => setDomain(e.target.value)}
            className="rounded-lg border border-obsidian-700 bg-obsidian-950 px-2.5 py-2 text-xs text-zinc-100"
          >
            <option value="">All Domains</option>
            <option value="ai_ml">AI / ML / GenAI</option>
            <option value="software_engineering">Software Engineering</option>
          </select>
          <select
            value={authFilter}
            onChange={(e) => setAuthFilter(e.target.value)}
            className="rounded-lg border border-obsidian-700 bg-obsidian-950 px-2.5 py-2 text-xs text-zinc-100"
          >
            <option value="">All Authenticity States</option>
            <option value="VERIFIED">VERIFIED</option>
            <option value="UNVERIFIED">UNVERIFIED</option>
            <option value="SUSPICIOUS">SUSPICIOUS</option>
            <option value="REJECTED">REJECTED</option>
          </select>
          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            className="rounded-lg border border-obsidian-700 bg-obsidian-950 px-2.5 py-2 text-xs text-zinc-100"
          >
            <option value="discovered_at">Sort: Most Recent</option>
            <option value="deadline">Sort: Soonest Deadline</option>
            <option value="stipend_desc">Sort: Highest Stipend</option>
            <option value="priority">Sort: Priority Rank</option>
          </select>
        </div>

        <div className="flex flex-wrap gap-4 pt-1 text-xs text-zinc-300">
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input
              type="checkbox"
              checked={paidOnly}
              onChange={(e) => setPaidOnly(e.target.checked)}
              className="accent-gold-500"
            />
            Paid Only
          </label>
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input
              type="checkbox"
              checked={internationalOnly}
              onChange={(e) => setInternationalOnly(e.target.checked)}
              className="accent-gold-500"
            />
            International Only
          </label>
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input
              type="checkbox"
              checked={governmentOnly}
              onChange={(e) => setGovernmentOnly(e.target.checked)}
              className="accent-gold-500"
            />
            Government / AICTE
          </label>
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input
              type="checkbox"
              checked={includeSamples}
              onChange={(e) => setIncludeSamples(e.target.checked)}
              className="accent-gold-500"
            />
            Show Clearly Labeled Sample Fixtures
          </label>
        </div>
      </section>

      {/* Opportunity List */}
      {loading ? (
        <div className="rounded-xl border border-obsidian-700 bg-obsidian-900 p-8 text-sm text-zinc-400">
          Loading opportunities from PostgreSQL...
        </div>
      ) : opportunities.length === 0 ? (
        <div className="rounded-xl border border-obsidian-700 bg-obsidian-900 p-8 text-center space-y-3">
          <p className="text-sm text-zinc-300">No opportunities match your current filters.</p>
          <p className="text-xs text-zinc-500">
            Add a verified opportunity manually or load labeled sample fixtures to test eligibility
            and funding engines.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {opportunities.map((opp) => {
            const elig = activeElig[opp.id];
            const fund = activeFund[opp.id];
            const summary = opp.latest_assessment;

            return (
              <article
                key={opp.id}
                className="rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-5 space-y-4"
              >
                <div className="flex flex-col lg:flex-row lg:items-start lg:justify-between gap-3">
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      {opp.is_sample && (
                        <span className="rounded border border-amber-500/50 bg-amber-500/15 px-2 py-0.5 text-[10px] font-mono font-semibold text-amber-200">
                          SAMPLE — NOT A REAL LISTING
                        </span>
                      )}
                      <span
                        className={`rounded border px-2 py-0.5 text-[10px] font-mono ${authBadgeClass(
                          opp.authenticity_status
                        )}`}
                      >
                        {opp.authenticity_status}
                      </span>
                      {summary?.eligibility_status && (
                        <span
                          className={`rounded border px-2 py-0.5 text-[10px] font-mono ${eligBadgeClass(
                            summary.eligibility_status
                          )}`}
                        >
                          ELIGIBILITY: {summary.eligibility_status}
                        </span>
                      )}
                      {summary?.funding_status && (
                        <span className="rounded border border-gold-500/40 bg-gold-500/10 px-2 py-0.5 text-[10px] font-mono text-gold-300">
                          {summary.priority_rank ? `P${summary.priority_rank} · ` : ""}
                          {summary.funding_status}
                        </span>
                      )}
                    </div>

                    <h3 className="text-base font-semibold text-zinc-100">{opp.title}</h3>
                    <p className="text-xs text-zinc-400">
                      <span className="text-zinc-200 font-medium">{opp.employer_name}</span> ·{" "}
                      {opp.location} ({opp.work_mode}) · {opp.internship_type} ·{" "}
                      {opp.stipend_amount !== null
                        ? `${opp.stipend_amount} ${opp.stipend_currency ?? ""}`
                        : "Compensation unspecified"}
                      {opp.deadline
                        ? ` · Deadline: ${new Date(opp.deadline).toLocaleDateString()}`
                        : " · Deadline: Unspecified"}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 shrink-0">
                    <button
                      type="button"
                      disabled={busyId === opp.id}
                      onClick={() => void handleRunEligibility(opp.id)}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-obsidian-700 bg-obsidian-800 px-3 py-1.5 text-xs font-medium text-zinc-100 hover:bg-obsidian-700 disabled:opacity-50"
                    >
                      <ShieldCheck className="h-3.5 w-3.5 text-gold-400" />
                      Evaluate Eligibility
                    </button>
                    <button
                      type="button"
                      disabled={busyId === opp.id}
                      onClick={() => void handleRunFunding(opp.id)}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-obsidian-700 bg-obsidian-800 px-3 py-1.5 text-xs font-medium text-zinc-100 hover:bg-obsidian-700 disabled:opacity-50"
                    >
                      <Calculator className="h-3.5 w-3.5 text-gold-400" />
                      Evaluate Funding
                    </button>
                    <button
                      type="button"
                      onClick={async () => {
                        await api.deleteOpportunity(opp.id);
                        await loadData();
                      }}
                      className="rounded-lg p-1.5 text-zinc-500 hover:bg-obsidian-800 hover:text-red-400"
                      aria-label={`Delete ${opp.title}`}
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </div>

                <p className="text-xs text-zinc-300 leading-relaxed">{opp.description}</p>

                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-zinc-400 border-t border-obsidian-800 pt-3">
                  <div className="flex flex-wrap gap-4">
                    <a
                      href={opp.official_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-gold-300 hover:underline"
                    >
                      Official Source <ExternalLink className="h-3 w-3" />
                    </a>
                    <a
                      href={opp.application_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-zinc-300 hover:underline"
                    >
                      Application Portal <ExternalLink className="h-3 w-3" />
                    </a>
                  </div>
                  {opp.authenticity_notes && (
                    <span className="text-zinc-400">{opp.authenticity_notes}</span>
                  )}
                </div>

                {/* Live Eligibility Evidence Breakdown */}
                {elig && (
                  <div className="rounded-lg border border-obsidian-700 bg-obsidian-950 p-4 space-y-2.5">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-semibold text-zinc-100">
                        Deterministic Eligibility Report (Profile v{elig.profile_version})
                      </span>
                      <span className="font-mono text-gold-300">
                        {elig.overall_status} · Score {elig.score}%
                      </span>
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                      {elig.criteria.map((c) => (
                        <div
                          key={`${c.criterion}-${c.required ?? ""}`}
                          className="rounded border border-obsidian-800 bg-obsidian-900/70 px-3 py-2 text-xs"
                        >
                          <div className="flex items-center justify-between">
                            <span className="font-mono text-zinc-200">{c.criterion}</span>
                            <span
                              className={`rounded border px-1.5 py-0.5 text-[10px] font-mono ${eligBadgeClass(
                                c.status
                              )}`}
                            >
                              {c.status}
                            </span>
                          </div>
                          <p className="mt-1 text-[11px] text-zinc-400">{c.evidence}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Live Funding Breakdown */}
                {fund && (
                  <div className="rounded-lg border border-obsidian-700 bg-obsidian-950 p-4 space-y-2 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-zinc-100">
                        Deterministic Funding Assessment ({fund.funding_status})
                      </span>
                      <span className="font-mono text-gold-300">
                        Net Benefit: {fund.net_benefit} {fund.currency} · Action:{" "}
                        {fund.policy_action}
                      </span>
                    </div>
                    <p className="text-zinc-300">{fund.reasoning}</p>
                    {fund.assumptions.length > 0 && (
                      <div className="flex items-start gap-2 rounded border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-[11px] text-amber-200">
                        <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                        <span>Unverified assumptions: {fund.assumptions.join(" | ")}</span>
                      </div>
                    )}
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
    </AppShell>
  );
}
