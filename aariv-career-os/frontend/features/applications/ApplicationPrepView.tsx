"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Briefcase,
  CheckCircle2,
  ClipboardCheck,
  FileCheck2,
  Plus,
  ShieldAlert,
  Sparkles,
  XCircle,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { api, ApiError } from "@/lib/api";
import type {
  ApplicationAnswer,
  ApplicationPreparation,
  Opportunity,
  ResumeSummary,
} from "@/types/api";

function prepStateClass(state: string): string {
  switch (state) {
    case "APPROVED_FOR_PREPARATION":
    case "READY_FOR_APPROVAL":
      return "border-emerald-500/40 bg-emerald-500/10 text-emerald-300";
    case "BLOCKED":
      return "border-red-500/40 bg-red-500/15 text-red-300";
    case "NEEDS_USER_INPUT":
    case "NEEDS_REVIEW":
      return "border-amber-500/40 bg-amber-500/15 text-amber-200";
    default:
      return "border-gold-500/40 bg-gold-500/10 text-gold-300";
  }
}

export function ApplicationPrepView() {
  const [preps, setPreps] = useState<ApplicationPreparation[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [opportunities, setOpportunities] = useState<Opportunity[]>([]);
  const [resumes, setResumes] = useState<ResumeSummary[]>([]);

  // Create preparation form
  const [chosenOppId, setChosenOppId] = useState("");
  const [chosenResumeId, setChosenResumeId] = useState("");

  // Add custom question form
  const [newQText, setNewQText] = useState("");
  const [newQType, setNewQType] = useState("short_text");
  const [newQMaxWords, setNewQMaxWords] = useState("");
  const [newQMaxChars, setNewQMaxChars] = useState("");

  // Local draft edits map (answerId -> edited string)
  const [draftEdits, setDraftEdits] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    try {
      const [prepList, oppRes, resList] = await Promise.all([
        api.listPreparations(),
        api.listOpportunities({ include_samples: true }),
        api.listResumes(),
      ]);
      setPreps(prepList);
      setOpportunities(oppRes.items);
      setResumes(resList);
      if (!chosenOppId && oppRes.items.length > 0) {
        setChosenOppId(oppRes.items[0].id);
      }
      if (!chosenResumeId && resList.length > 0) {
        const active = resList.find((r) => r.is_active) || resList[0];
        setChosenResumeId(active.id);
      }
      if (!selectedId && prepList.length > 0) {
        setSelectedId(prepList[0].id);
      }
    } catch {
      setErrorMsg("Unable to load application preparation workspace.");
    }
  }, [chosenOppId, chosenResumeId, selectedId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const selectedPrep = preps.find((p) => p.id === selectedId) || null;

  useEffect(() => {
    if (selectedPrep) {
      const next: Record<string, string> = {};
      for (const a of selectedPrep.answers) {
        next[a.id] = a.answer;
      }
      setDraftEdits(next);
    }
  }, [selectedPrep]);

  function replacePrepInList(updated: ApplicationPreparation) {
    setPreps((prev) => {
      const exists = prev.some((p) => p.id === updated.id);
      return exists ? prev.map((p) => (p.id === updated.id ? updated : p)) : [updated, ...prev];
    });
    setSelectedId(updated.id);
  }

  async function handleCreatePreparation(e: React.FormEvent) {
    e.preventDefault();
    if (!chosenOppId) return;
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const created = await api.createPreparation({
        opportunity_id: chosenOppId,
        resume_id: chosenResumeId || null,
      });
      replacePrepInList(created);
      setStatusMsg(`Preparation workspace ready (${created.preparation_status}).`);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Failed to initialize preparation.");
    } finally {
      setBusy(false);
    }
  }

  async function handleExtractStandardQuestions() {
    if (!selectedPrep) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const updated = await api.extractQuestions(selectedPrep.id, {
        include_standard_opportunity_questions: true,
      });
      replacePrepInList(updated);
      setStatusMsg("Extracted structured application questions for review.");
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Failed to extract questions.");
    } finally {
      setBusy(false);
    }
  }

  async function handleAddCustomQuestion(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedPrep || !newQText.trim()) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const updated = await api.extractQuestions(selectedPrep.id, {
        include_standard_opportunity_questions: false,
        questions: [
          {
            question: newQText.trim(),
            question_type: newQType,
            is_required: true,
            constraints: {
              max_words: newQMaxWords ? Number(newQMaxWords) : null,
              max_chars: newQMaxChars ? Number(newQMaxChars) : null,
              requires_personal_confirmation:
                newQType === "legal_declaration" || newQType === "work_authorization",
            },
          },
        ],
      });
      replacePrepInList(updated);
      setNewQText("");
      setNewQMaxWords("");
      setNewQMaxChars("");
      setStatusMsg("Added custom application question.");
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Failed to add question.");
    } finally {
      setBusy(false);
    }
  }

  async function handleGenerateDrafts() {
    if (!selectedPrep) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const updated = await api.generateDrafts(selectedPrep.id);
      replacePrepInList(updated);
      setStatusMsg(`Generated evidence-backed drafts -> ${updated.preparation_status}.`);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Draft generation failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveAnswer(ans: ApplicationAnswer) {
    if (!selectedPrep) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const updated = await api.editDraftAnswer(selectedPrep.id, ans.id, {
        answer: draftEdits[ans.id] ?? "",
        mark_reviewed: true,
      });
      replacePrepInList(updated);
      setStatusMsg("Saved edit and ran deterministic evidence & limit validation.");
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Failed to save answer.");
    } finally {
      setBusy(false);
    }
  }

  async function handleApprovePreparation() {
    if (!selectedPrep) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const updated = await api.reviewPreparation(selectedPrep.id, {
        approve_for_preparation: true,
        review_notes: "Reviewed in Application Preparation Workspace (Phase 5).",
      });
      replacePrepInList(updated);
      setStatusMsg(
        "Preparation package marked APPROVED_FOR_PREPARATION. No application was submitted."
      );
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Approval blocked by validation rules.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AppShell
      title="Application Preparation Workspace"
      subtitle="Evidence-based drafting, deterministic claim/limit validation & review — submission disabled until Phase 6"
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

      {/* Create / Link Preparation Package */}
      <form
        onSubmit={handleCreatePreparation}
        className="mb-6 rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-5"
      >
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <h2 className="text-sm font-semibold text-zinc-100 flex items-center gap-2">
            <Briefcase className="h-4 w-4 text-gold-400" />
            Prepare Application Package for an Opportunity
          </h2>
          <span className="rounded-full border border-amber-500/40 bg-amber-500/10 px-2.5 py-0.5 text-[10px] font-mono text-amber-200">
            SUBMISSION DISABLED (PHASE 5 PREPARATION ONLY)
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 items-end">
          <div>
            <label htmlFor="prep_opportunity" className="block text-xs text-zinc-400">
              Opportunity
            </label>
            <select
              id="prep_opportunity"
              value={chosenOppId}
              onChange={(e) => setChosenOppId(e.target.value)}
              className="mt-1 w-full rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
            >
              {opportunities.length === 0 && <option value="">No opportunities yet</option>}
              {opportunities.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.employer_name} — {o.title}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="prep_resume" className="block text-xs text-zinc-400">
              Resume Version
            </label>
            <select
              id="prep_resume"
              value={chosenResumeId}
              onChange={(e) => setChosenResumeId(e.target.value)}
              className="mt-1 w-full rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
            >
              <option value="">(Use active resume if available)</option>
              {resumes.map((r) => (
                <option key={r.id} value={r.id}>
                  v{r.version} — {r.label} ({r.extraction_status})
                </option>
              ))}
            </select>
          </div>
          <button
            type="submit"
            disabled={busy || !chosenOppId}
            className="rounded-lg bg-gold-500 px-4 py-2 text-xs font-semibold text-obsidian-950 hover:bg-gold-400 disabled:opacity-50"
          >
            Open / Create Preparation
          </button>
        </div>
      </form>

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        {/* Saved Preparations Sidebar */}
        <aside className="rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-4 space-y-2.5">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
            Preparation Packages ({preps.length})
          </h3>
          {preps.length === 0 ? (
            <p className="text-xs text-zinc-500">
              No preparation packages created yet. Select an opportunity above to begin.
            </p>
          ) : (
            preps.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => setSelectedId(p.id)}
                className={`w-full text-left rounded-lg border p-3 transition-colors ${
                  selectedPrep?.id === p.id
                    ? "border-gold-500/50 bg-obsidian-850"
                    : "border-obsidian-800 bg-obsidian-950/60 hover:border-obsidian-700"
                }`}
              >
                <span
                  className={`inline-block rounded border px-1.5 py-0.5 text-[10px] font-mono ${prepStateClass(
                    p.preparation_status
                  )}`}
                >
                  {p.preparation_status}
                </span>
                <p className="mt-1.5 text-xs font-medium text-zinc-100 line-clamp-1">
                  {p.opportunity_title}
                </p>
                <p className="text-[11px] text-zinc-400">{p.employer_name}</p>
              </button>
            ))
          )}
        </aside>

        {/* Active Preparation Editor */}
        <div className="lg:col-span-3 space-y-5">
          {!selectedPrep ? (
            <div className="rounded-xl border border-obsidian-700 bg-obsidian-900 p-8 text-sm text-zinc-400">
              Select a preparation package to inspect resume matching, extracted questions, and
              evidence-backed drafts.
            </div>
          ) : (
            <>
              {/* Header & Review Checklist */}
              <section className="rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-5 space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`rounded border px-2 py-0.5 text-[11px] font-mono ${prepStateClass(
                          selectedPrep.preparation_status
                        )}`}
                      >
                        {selectedPrep.preparation_status}
                      </span>
                      {selectedPrep.resume && (
                        <span className="rounded bg-obsidian-800 px-2 py-0.5 text-[11px] font-mono text-zinc-300">
                          Resume v{selectedPrep.resume.version}: {selectedPrep.resume.label}
                        </span>
                      )}
                    </div>
                    <h2 className="mt-2 text-base font-semibold text-zinc-100">
                      {selectedPrep.opportunity_title} — {selectedPrep.employer_name}
                    </h2>
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleExtractStandardQuestions()}
                      className="rounded-lg border border-obsidian-700 bg-obsidian-800 px-3 py-1.5 text-xs text-zinc-200 hover:bg-obsidian-700"
                    >
                      Extract Standard Questions
                    </button>
                    <button
                      type="button"
                      disabled={busy || selectedPrep.answers.length === 0}
                      onClick={() => void handleGenerateDrafts()}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-gold-500 px-3.5 py-1.5 text-xs font-semibold text-obsidian-950 hover:bg-gold-400 disabled:opacity-50"
                    >
                      <Sparkles className="h-3.5 w-3.5" />
                      Generate Evidence Drafts
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleApprovePreparation()}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-3.5 py-1.5 text-xs font-semibold text-emerald-200 hover:bg-emerald-500/25 disabled:opacity-50"
                    >
                      <FileCheck2 className="h-3.5 w-3.5" />
                      Approve Preparation (No Submit)
                    </button>
                  </div>
                </div>

                {/* Resume-to-Opportunity Match Summary */}
                {selectedPrep.match_summary && (
                  <div className="rounded-lg border border-obsidian-800 bg-obsidian-950 p-4 space-y-2 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-zinc-200 flex items-center gap-1.5">
                        <ClipboardCheck className="h-4 w-4 text-gold-400" />
                        Resume-to-Opportunity Evidence Match
                      </span>
                      <span className="font-mono text-gold-300">
                        Phase 3 Eligibility Authority:{" "}
                        {selectedPrep.match_summary.eligibility_authority_status}
                      </span>
                    </div>
                    <p className="text-zinc-400">
                      Supported skills:{" "}
                      <span className="text-emerald-300">
                        {selectedPrep.match_summary.supported_skills.join(", ") || "None matched"}
                      </span>{" "}
                      · Missing skills:{" "}
                      <span className="text-amber-300">
                        {selectedPrep.match_summary.missing_skills.join(", ") || "None"}
                      </span>
                    </p>
                    <p className="text-zinc-400">
                      {selectedPrep.match_summary.education_compatibility}
                    </p>
                    {selectedPrep.match_summary.resume_extraction_limitations.length > 0 && (
                      <div className="flex items-start gap-1.5 text-amber-200">
                        <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                        <span>
                          {selectedPrep.match_summary.resume_extraction_limitations.join(" | ")}
                        </span>
                      </div>
                    )}
                    <p className="text-[11px] text-zinc-500">
                      {selectedPrep.match_summary.advisory_note}
                    </p>
                  </div>
                )}
              </section>

              {/* Add Custom Question */}
              <form
                onSubmit={handleAddCustomQuestion}
                className="rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-4 grid grid-cols-1 md:grid-cols-6 gap-2.5 items-end"
              >
                <div className="md:col-span-3">
                  <label className="block text-[11px] text-zinc-400">
                    Add Application Question
                  </label>
                  <input
                    value={newQText}
                    onChange={(e) => setNewQText(e.target.value)}
                    placeholder="Paste exact portal question wording..."
                    className="mt-1 w-full rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-1.5 text-xs text-zinc-100"
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-zinc-400">Type</label>
                  <select
                    value={newQType}
                    onChange={(e) => setNewQType(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-obsidian-700 bg-obsidian-950 px-2 py-1.5 text-xs text-zinc-100"
                  >
                    <option value="short_text">Short Text</option>
                    <option value="long_text">Long Text</option>
                    <option value="education_experience">Education/Exp</option>
                    <option value="availability">Availability</option>
                    <option value="work_authorization">Work Auth</option>
                    <option value="legal_declaration">Legal Declaration</option>
                    <option value="numeric">Numeric</option>
                    <option value="yes_no">Yes / No</option>
                    <option value="custom">Custom</option>
                  </select>
                </div>
                <div className="flex gap-1.5">
                  <input
                    type="number"
                    min={1}
                    value={newQMaxWords}
                    onChange={(e) => setNewQMaxWords(e.target.value)}
                    placeholder="Max words"
                    className="w-1/2 rounded-lg border border-obsidian-700 bg-obsidian-950 px-2 py-1.5 text-xs text-zinc-100"
                  />
                  <input
                    type="number"
                    min={1}
                    value={newQMaxChars}
                    onChange={(e) => setNewQMaxChars(e.target.value)}
                    placeholder="Max chars"
                    className="w-1/2 rounded-lg border border-obsidian-700 bg-obsidian-950 px-2 py-1.5 text-xs text-zinc-100"
                  />
                </div>
                <button
                  type="submit"
                  disabled={busy}
                  className="inline-flex items-center justify-center gap-1 rounded-lg border border-obsidian-700 bg-obsidian-800 px-3 py-1.5 text-xs text-gold-300 hover:bg-obsidian-700"
                >
                  <Plus className="h-3.5 w-3.5" /> Add
                </button>
              </form>

              {/* Questions & Draft Editor */}
              <section className="space-y-3">
                {selectedPrep.answers.map((ans) => {
                  const val = draftEdits[ans.id] ?? "";
                  const words = val.trim() ? val.trim().split(/\s+/).length : 0;
                  const chars = val.length;
                  const maxW = ans.constraints_json?.max_words;
                  const maxC = ans.constraints_json?.max_chars;

                  return (
                    <article
                      key={ans.id}
                      className="rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-4 space-y-3"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="rounded bg-obsidian-800 px-1.5 py-0.5 text-[10px] font-mono text-zinc-300">
                              {ans.question_type}
                            </span>
                            <span
                              className={`rounded border px-2 py-0.5 text-[10px] font-mono ${prepStateClass(
                                ans.draft_status
                              )}`}
                            >
                              {ans.draft_status}
                            </span>
                            <span className="text-[10px] font-mono text-zinc-500">
                              review: {ans.user_review_status}
                            </span>
                          </div>
                          <h4 className="mt-1.5 text-xs font-semibold text-zinc-100">
                            {ans.question}
                          </h4>
                        </div>

                        <span className="text-[11px] font-mono text-zinc-400">
                          {words}w{maxW ? ` / ${maxW}w` : ""} · {chars}c{maxC ? ` / ${maxC}c` : ""}
                        </span>
                      </div>

                      {ans.validation_errors.length > 0 && (
                        <div className="flex items-start gap-2 rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-200">
                          <XCircle className="h-4 w-4 shrink-0 mt-0.5" />
                          <span>{ans.validation_errors.join(" | ")}</span>
                        </div>
                      )}

                      {ans.missing_information.length > 0 && (
                        <div className="flex items-start gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
                          <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" />
                          <span>{ans.missing_information.join(" | ")}</span>
                        </div>
                      )}

                      <textarea
                        rows={3}
                        value={val}
                        onChange={(e) =>
                          setDraftEdits((prev) => ({ ...prev, [ans.id]: e.target.value }))
                        }
                        placeholder={
                          ans.draft_status === "USER_INPUT_REQUIRED"
                            ? "Requires your explicit personal answer..."
                            : "Enter or edit truthful evidence-backed response..."
                        }
                        className="w-full rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100 focus:border-gold-400 focus:outline-none"
                      />

                      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                        <span className="font-mono text-zinc-400">
                          Evidence IDs: {ans.supporting_evidence_ids.length} linked · Source:{" "}
                          {ans.answer_source}
                        </span>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleSaveAnswer(ans)}
                          className="rounded-lg border border-obsidian-700 bg-obsidian-800 px-3 py-1.5 text-xs font-medium text-gold-300 hover:bg-obsidian-700 disabled:opacity-50"
                        >
                          Save & Re-Validate
                        </button>
                      </div>
                    </article>
                  );
                })}
              </section>
            </>
          )}
        </div>
      </div>
    </AppShell>
  );
}
