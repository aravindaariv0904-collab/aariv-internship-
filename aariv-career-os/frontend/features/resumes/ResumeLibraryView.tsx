"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  FileText,
  RefreshCw,
  ShieldCheck,
  Trash2,
  Upload,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { api, ApiError } from "@/lib/api";
import type { EvidenceItem, ResumeDetail, ResumeSummary } from "@/types/api";

function extractionBadge(status: string): string {
  switch (status) {
    case "EXTRACTED":
      return "border-emerald-500/40 bg-emerald-500/10 text-emerald-300";
    case "INCOMPLETE_SCANNED":
      return "border-amber-500/40 bg-amber-500/15 text-amber-200";
    default:
      return "border-red-500/40 bg-red-500/15 text-red-300";
  }
}

function evidenceBadge(status: EvidenceItem["verification_status"]): string {
  switch (status) {
    case "USER_CONFIRMED":
      return "border-emerald-500/40 bg-emerald-500/10 text-emerald-300";
    case "RESUME_EXTRACTED":
      return "border-gold-500/40 bg-gold-500/10 text-gold-300";
    case "MISSING":
      return "border-red-500/40 bg-red-500/10 text-red-300";
    default:
      return "border-amber-500/40 bg-amber-500/10 text-amber-200";
  }
}

export function ResumeLibraryView() {
  const [resumes, setResumes] = useState<ResumeSummary[]>([]);
  const [selectedDetail, setSelectedDetail] = useState<ResumeDetail | null>(null);
  const [evidence, setEvidence] = useState<EvidenceItem[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [label, setLabel] = useState("");
  const [uploading, setUploading] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    try {
      const [resList, evList] = await Promise.all([api.listResumes(), api.listEvidence()]);
      setResumes(resList);
      setEvidence(evList);
      if (resList.length > 0) {
        const active = resList.find((r) => r.is_active) || resList[0];
        const detail = await api.getResumeDetail(active.id);
        setSelectedDetail(detail);
      } else {
        setSelectedDetail(null);
      }
    } catch {
      setErrorMsg("Unable to load Resume Library from backend.");
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleUpload(e: React.FormEvent) {
    e.preventDefault();
    if (!file) {
      setErrorMsg("Please choose a PDF file to upload.");
      return;
    }
    setUploading(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await api.uploadResume(file, label);
      setStatusMsg(res.message);
      setFile(null);
      setLabel("");
      await loadAll();
      setSelectedDetail(res.resume);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Resume upload failed.");
    } finally {
      setUploading(false);
    }
  }

  async function handleSelectDetail(id: string) {
    setErrorMsg(null);
    const detail = await api.getResumeDetail(id);
    setSelectedDetail(detail);
  }

  async function handleActivate(id: string, approve: boolean) {
    setErrorMsg(null);
    const detail = await api.activateResume(id, approve);
    setSelectedDetail(detail);
    setStatusMsg(
      `Selected resume v${detail.version} as active${detail.approved ? " and approved for preparation" : ""}.`
    );
    await loadAll();
  }

  async function handleReextract(id: string) {
    setErrorMsg(null);
    const detail = await api.extractResume(id);
    setSelectedDetail(detail);
    setStatusMsg(`Re-extracted resume v${detail.version} (${detail.extraction_status}).`);
    await loadAll();
  }

  async function handleDelete(id: string) {
    setErrorMsg(null);
    await api.deleteResume(id);
    setStatusMsg("Resume deleted from private storage and evidence registry updated.");
    await loadAll();
  }

  return (
    <AppShell
      title="Resume Library & Career Evidence Registry"
      subtitle="Private PDF storage (zero public URLs), PyMuPDF page-by-page extraction, and verifiable provenance"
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

      {/* Upload Panel */}
      <form
        onSubmit={handleUpload}
        className="mb-6 rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-5 space-y-4"
      >
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-zinc-100 flex items-center gap-2">
              <Upload className="h-4 w-4 text-gold-400" />
              Upload Private PDF Resume
            </h2>
            <p className="text-xs text-zinc-400 mt-0.5">
              PDF only · Signature & MIME validated · Stored privately · Never sent to external
              LLMs
            </p>
          </div>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 items-end">
          <div>
            <label htmlFor="resume_label" className="block text-xs text-zinc-400">
              Version Label (optional)
            </label>
            <input
              id="resume_label"
              type="text"
              value={label}
              onChange={(e) => setLabel(e.target.value)}
              placeholder="e.g., AI/ML & SWE Internship Resume"
              className="mt-1 w-full rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
            />
          </div>
          <div>
            <label htmlFor="resume_file" className="block text-xs text-zinc-400">
              PDF Document (.pdf, max 5 MB)
            </label>
            <input
              id="resume_file"
              type="file"
              accept=".pdf,application/pdf"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="mt-1 w-full rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-1.5 text-xs text-zinc-200"
            />
          </div>
          <button
            type="submit"
            disabled={uploading}
            className="rounded-lg bg-gold-500 px-4 py-2 text-xs font-semibold text-obsidian-950 hover:bg-gold-400 disabled:opacity-50"
          >
            {uploading ? "Validating & Extracting..." : "Upload & Extract PDF"}
          </button>
        </div>
      </form>

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        {/* Version List */}
        <section className="lg:col-span-2 rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-5 space-y-3">
          <h2 className="text-sm font-semibold text-zinc-100">
            Stored Resume Versions ({resumes.length})
          </h2>
          {resumes.length === 0 ? (
            <p className="text-xs text-zinc-500">No resumes uploaded yet.</p>
          ) : (
            <div className="space-y-2.5">
              {resumes.map((r) => (
                <div
                  key={r.id}
                  onClick={() => void handleSelectDetail(r.id)}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") void handleSelectDetail(r.id);
                  }}
                  className={`rounded-xl border p-3.5 cursor-pointer transition-colors ${
                    selectedDetail?.id === r.id
                      ? "border-gold-500/50 bg-obsidian-850"
                      : "border-obsidian-800 bg-obsidian-950/70 hover:border-obsidian-700"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-mono text-xs text-gold-300">v{r.version}</span>
                        {r.is_active && (
                          <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-mono text-emerald-300">
                            ACTIVE
                          </span>
                        )}
                        {r.approved && (
                          <span className="rounded bg-gold-500/15 px-1.5 py-0.5 text-[10px] font-mono text-gold-300">
                            APPROVED
                          </span>
                        )}
                      </div>
                      <p className="mt-1 text-xs font-medium text-zinc-100 truncate">{r.label}</p>
                      <p className="text-[11px] font-mono text-zinc-400 truncate">
                        {r.original_filename} · {r.page_count ?? 0} pg · sha256:
                        {r.file_hash.slice(0, 10)}
                      </p>
                    </div>
                    <span
                      className={`rounded border px-1.5 py-0.5 text-[10px] font-mono shrink-0 ${extractionBadge(
                        r.extraction_status
                      )}`}
                    >
                      {r.extraction_status}
                    </span>
                  </div>

                  <div className="mt-3 flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        void handleActivate(r.id, true);
                      }}
                      className="rounded border border-obsidian-700 bg-obsidian-800 px-2.5 py-1 text-[11px] text-zinc-200 hover:bg-obsidian-700"
                    >
                      Set Active & Approve
                    </button>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        void handleReextract(r.id);
                      }}
                      className="inline-flex items-center gap-1 rounded border border-obsidian-700 bg-obsidian-800 px-2 py-1 text-[11px] text-zinc-300 hover:bg-obsidian-700"
                    >
                      <RefreshCw className="h-3 w-3" /> Re-Extract
                    </button>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        void handleDelete(r.id);
                      }}
                      className="ml-auto rounded p-1 text-zinc-500 hover:text-red-400"
                      aria-label={`Delete resume v${r.version}`}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Page-by-Page Extraction Preview */}
        <section className="lg:col-span-3 rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-5 space-y-4">
          <h2 className="text-sm font-semibold text-zinc-100 flex items-center gap-2">
            <FileText className="h-4 w-4 text-gold-400" />
            Page-by-Page Extraction Preview
          </h2>
          {!selectedDetail ? (
            <p className="text-xs text-zinc-500">
              Select or upload a PDF resume to inspect page-level extraction quality.
            </p>
          ) : (
            <div className="space-y-3">
              <div className="flex flex-wrap gap-3 text-xs text-zinc-300">
                <span>
                  Quality:{" "}
                  <strong className="font-mono text-gold-300">
                    {selectedDetail.extraction_quality ?? "UNKNOWN"}
                  </strong>
                </span>
                <span>Pages: {selectedDetail.page_count ?? 0}</span>
                <span>Size: {(selectedDetail.file_size_bytes / 1024).toFixed(1)} KB</span>
              </div>

              {selectedDetail.extraction_error && (
                <div className="flex items-start gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-200">
                  <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                  <div>
                    <p>{selectedDetail.extraction_error}</p>
                    <p className="mt-1 text-[11px] text-amber-300/80">{selectedDetail.ocr_note}</p>
                  </div>
                </div>
              )}

              <div className="space-y-2.5 max-h-96 overflow-y-auto pr-1">
                {selectedDetail.pages.map((p) => (
                  <div
                    key={p.page_number}
                    className="rounded-lg border border-obsidian-800 bg-obsidian-950 p-3.5 text-xs"
                  >
                    <div className="flex justify-between text-[11px] font-mono text-zinc-400 mb-1.5">
                      <span>Page {p.page_number}</span>
                      <span>{p.char_count} characters</span>
                    </div>
                    <pre className="whitespace-pre-wrap font-sans text-zinc-300 text-xs leading-relaxed">
                      {p.text_preview || "(No extractable text layer on this page)"}
                    </pre>
                  </div>
                ))}
              </div>
            </div>
          )}
        </section>
      </div>

      {/* Career Evidence Registry */}
      <section className="mt-6 rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-zinc-100 flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-gold-400" />
            Career Evidence Registry ({evidence.length} traceable items)
          </h2>
          <span className="text-[11px] text-zinc-400">
            Resume-extracted facts are never auto-promoted to User-Confirmed
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 max-h-80 overflow-y-auto pr-1">
          {evidence.map((item) => (
            <div
              key={item.id}
              className="rounded-lg border border-obsidian-800 bg-obsidian-950/70 p-3 text-xs space-y-1.5"
            >
              <div className="flex flex-wrap items-center justify-between gap-1.5">
                <span className="font-mono text-[10px] text-zinc-400 uppercase">
                  {item.category} · {item.source_field_or_page ?? item.source_type}
                </span>
                <span
                  className={`rounded border px-1.5 py-0.5 text-[10px] font-mono ${evidenceBadge(
                    item.verification_status
                  )}`}
                >
                  {item.verification_status}
                </span>
              </div>
              <p className="text-zinc-200 leading-relaxed">{item.claim_text}</p>
            </div>
          ))}
        </div>
      </section>
    </AppShell>
  );
}
