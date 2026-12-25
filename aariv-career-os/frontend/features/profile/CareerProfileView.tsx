"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, History, Plus, Save, Trash2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { api, ApiError } from "@/lib/api";
import type {
  CareerProfile,
  CareerProfileUpdatePayload,
  FullCareerProfileResponse,
  Project,
  Skill,
} from "@/types/api";

function csvToList(value: string): string[] {
  return value
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

export function CareerProfileView() {
  const [bundle, setBundle] = useState<FullCareerProfileResponse | null>(null);
  const [versions, setVersions] = useState<CareerProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Form fields
  const [degree, setDegree] = useState("");
  const [discipline, setDiscipline] = useState("");
  const [specialization, setSpecialization] = useState("");
  const [institution, setInstitution] = useState("");
  const [country, setCountry] = useState("India");
  const [city, setCity] = useState("");
  const [graduationYear, setGraduationYear] = useState(2029);
  const [cgpa, setCgpa] = useState("");
  const [confirmCgpa, setConfirmCgpa] = useState(false);
  const [academicYear, setAcademicYear] = useState("");
  const [semester, setSemester] = useState("");
  const [availability, setAvailability] = useState("");
  const [duration, setDuration] = useState("");
  const [workAuth, setWorkAuth] = useState("");
  const [nationality, setNationality] = useState("India");
  const [remotePref, setRemotePref] = useState<CareerProfile["remote_preference"]>("remote_first");
  const [primaryLang, setPrimaryLang] = useState("Python");
  const [dsaLang, setDsaLang] = useState("C++");
  const [preferredRolesCsv, setPreferredRolesCsv] = useState("");
  const [preferredLocsCsv, setPreferredLocsCsv] = useState("");
  const [interestsCsv, setInterestsCsv] = useState("");
  const [portfolioUrl, setPortfolioUrl] = useState("");
  const [githubUrl, setGithubUrl] = useState("");
  const [linkedinUrl, setLinkedinUrl] = useState("");
  const [contactEmail, setContactEmail] = useState("");
  const [contactPhone, setContactPhone] = useState("");
  const [changeNote, setChangeNote] = useState("");

  // New skill / project / cert forms
  const [newSkillName, setNewSkillName] = useState("");
  const [newSkillProf, setNewSkillProf] = useState<Skill["proficiency"]>("intermediate");
  const [newSkillEvidence, setNewSkillEvidence] = useState("");

  const [newProjName, setNewProjName] = useState("");
  const [newProjDesc, setNewProjDesc] = useState("");
  const [newProjTech, setNewProjTech] = useState("");
  const [newProjRepo, setNewProjRepo] = useState("");

  const [newCertTitle, setNewCertTitle] = useState("");
  const [newCertIssuer, setNewCertIssuer] = useState("");
  const [newCertDate, setNewCertDate] = useState("");

  const hydrateForm = useCallback((p: CareerProfile) => {
    setDegree(p.degree);
    setDiscipline(p.discipline);
    setSpecialization(p.specialization ?? "");
    setInstitution(p.institution);
    setCountry(p.country);
    setCity(p.city ?? "");
    setGraduationYear(p.graduation_year);
    setCgpa(p.cgpa ?? "");
    setConfirmCgpa(Boolean(p.cgpa_last_confirmed_at));
    setAcademicYear(p.current_academic_year ?? "");
    setSemester(p.semester ?? "");
    setAvailability(p.availability_window ?? "");
    setDuration(p.preferred_internship_duration ?? "");
    setWorkAuth(p.work_authorization ?? "");
    setNationality(p.nationality ?? "India");
    setRemotePref(p.remote_preference);
    setPrimaryLang(p.primary_language ?? "");
    setDsaLang(p.dsa_language ?? "");
    setPreferredRolesCsv(p.preferred_roles.join(", "));
    setPreferredLocsCsv(p.preferred_locations.join(", "));
    setInterestsCsv(p.technical_interests.join(", "));
    setPortfolioUrl(p.portfolio_url ?? "");
    setGithubUrl(p.github_url ?? "");
    setLinkedinUrl(p.linkedin_url ?? "");
    setContactEmail(p.contact_email ?? "");
    setContactPhone(p.contact_phone ?? "");
    setChangeNote("");
  }, []);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [profileBundle, versionList] = await Promise.all([
        api.getProfile(),
        api.profileVersions(),
      ]);
      setBundle(profileBundle);
      setVersions(versionList);
      hydrateForm(profileBundle.profile);
    } catch {
      setErrorMsg("Failed to load career profile.");
    } finally {
      setLoading(false);
    }
  }, [hydrateForm]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleSaveProfile(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setStatusMsg(null);
    setErrorMsg(null);

    const payload: CareerProfileUpdatePayload = {
      degree,
      discipline,
      specialization: specialization || null,
      institution,
      country,
      city: city || null,
      graduation_year: Number(graduationYear),
      cgpa: cgpa.trim() ? cgpa.trim() : null,
      cgpa_scale: "10.00",
      confirm_cgpa_current: confirmCgpa,
      current_academic_year: academicYear || null,
      semester: semester || null,
      availability_window: availability || null,
      preferred_internship_duration: duration || null,
      work_authorization: workAuth || null,
      nationality: nationality || null,
      preferred_roles: csvToList(preferredRolesCsv),
      preferred_locations: csvToList(preferredLocsCsv),
      remote_preference: remotePref,
      primary_language: primaryLang || null,
      dsa_language: dsaLang || null,
      technical_interests: csvToList(interestsCsv),
      portfolio_url: portfolioUrl || null,
      github_url: githubUrl || null,
      linkedin_url: linkedinUrl || null,
      contact_email: contactEmail || null,
      contact_phone: contactPhone || null,
      change_note: changeNote || null,
    };

    try {
      const updated = await api.updateProfile(payload);
      setStatusMsg(`Saved Career Profile Version v${updated.profile_version}.`);
      await loadAll();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Unable to save profile.");
    } finally {
      setSaving(false);
    }
  }

  async function handleAddSkill(e: React.FormEvent) {
    e.preventDefault();
    if (!newSkillName.trim()) return;
    setErrorMsg(null);
    try {
      await api.addSkill({
        skill_name: newSkillName.trim(),
        category: "technical",
        proficiency: newSkillProf,
        evidence_url: newSkillEvidence.trim() || null,
        verified: Boolean(newSkillEvidence.trim()),
      });
      setNewSkillName("");
      setNewSkillEvidence("");
      await loadAll();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Could not add skill.");
    }
  }

  async function handleAddProject(e: React.FormEvent) {
    e.preventDefault();
    if (!newProjName.trim() || !newProjDesc.trim()) return;
    setErrorMsg(null);
    try {
      const evidenceStatus: Project["evidence_status"] = newProjRepo.trim()
        ? "verified"
        : "unverified";
      await api.addProject({
        project_name: newProjName.trim(),
        description: newProjDesc.trim(),
        technologies: csvToList(newProjTech),
        repository_url: newProjRepo.trim() || null,
        evidence_status: evidenceStatus,
      });
      setNewProjName("");
      setNewProjDesc("");
      setNewProjTech("");
      setNewProjRepo("");
      await loadAll();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Could not add project.");
    }
  }

  async function handleAddCertification(e: React.FormEvent) {
    e.preventDefault();
    if (!newCertTitle.trim() || !newCertIssuer.trim()) return;
    setErrorMsg(null);
    try {
      await api.addCertification({
        title: newCertTitle.trim(),
        issuer: newCertIssuer.trim(),
        issued_date: newCertDate.trim() || null,
        verified: false,
      });
      setNewCertTitle("");
      setNewCertIssuer("");
      setNewCertDate("");
      await loadAll();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Could not add certification.");
    }
  }

  return (
    <AppShell
      title="Career Profile"
      subtitle={
        bundle
          ? `Version v${bundle.profile.profile_version} (${bundle.total_versions} total snapshots stored in PostgreSQL)`
          : "Loading versioned profile..."
      }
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

      {loading ? (
        <div className="rounded-xl border border-obsidian-700 bg-obsidian-900 p-8 text-sm text-zinc-400">
          Loading profile from PostgreSQL...
        </div>
      ) : (
        <div className="space-y-6">
          {/* Core Versioned Profile Editor */}
          <form
            onSubmit={handleSaveProfile}
            className="rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-6 space-y-6"
          >
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 border-b border-obsidian-800 pb-4">
              <div>
                <h2 className="text-base font-semibold text-zinc-100">
                  Academic & Career Facts (Versioned)
                </h2>
                <p className="text-xs text-zinc-400 mt-0.5">
                  Every save creates a new immutable profile version so eligibility assessments
                  remain traceable.
                </p>
              </div>
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center justify-center gap-2 rounded-lg bg-gold-500 px-4 py-2 text-xs font-semibold text-obsidian-950 hover:bg-gold-400 disabled:opacity-50"
              >
                <Save className="h-4 w-4" />
                {saving ? "Saving Version..." : "Save New Profile Version"}
              </button>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              <Field label="Degree" value={degree} onChange={setDegree} required />
              <Field label="Discipline" value={discipline} onChange={setDiscipline} required />
              <Field
                label="Specialization"
                value={specialization}
                onChange={setSpecialization}
              />
              <Field
                label="Institution"
                value={institution}
                onChange={setInstitution}
                required
              />
              <Field label="Country" value={country} onChange={setCountry} required />
              <Field label="City" value={city} onChange={setCity} />
              <Field
                label="Graduation Year"
                type="number"
                value={String(graduationYear)}
                onChange={(v) => setGraduationYear(Number(v))}
                required
              />
              <Field label="Current CGPA (out of 10)" value={cgpa} onChange={setCgpa} />
              <Field
                label="Current Academic Year"
                value={academicYear}
                onChange={setAcademicYear}
                placeholder="e.g., 2nd Year"
              />
              <Field
                label="Current Semester"
                value={semester}
                onChange={setSemester}
                placeholder="e.g., Semester 4"
              />
              <Field
                label="Availability Window"
                value={availability}
                onChange={setAvailability}
                placeholder="e.g., May 2027 - July 2027"
              />
              <Field
                label="Preferred Internship Duration"
                value={duration}
                onChange={setDuration}
                placeholder="e.g., 8-12 weeks"
              />
              <Field
                label="Nationality"
                value={nationality}
                onChange={setNationality}
              />
              <Field
                label="Work Authorization"
                value={workAuth}
                onChange={setWorkAuth}
              />
              <div>
                <label className="block text-xs font-medium text-zinc-400">
                  Remote Work Preference
                </label>
                <select
                  value={remotePref}
                  onChange={(e) =>
                    setRemotePref(e.target.value as CareerProfile["remote_preference"])
                  }
                  className="mt-1.5 w-full rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-sm text-zinc-100 focus:border-gold-400 focus:outline-none"
                >
                  <option value="remote_only">Remote Only</option>
                  <option value="remote_first">Remote First</option>
                  <option value="hybrid_ok">Hybrid Acceptable (India)</option>
                  <option value="onsite_ok">On-site Acceptable (India)</option>
                </select>
              </div>
              <Field
                label="Primary Language"
                value={primaryLang}
                onChange={setPrimaryLang}
              />
              <Field label="DSA Language" value={dsaLang} onChange={setDsaLang} />
              <Field label="Portfolio URL" value={portfolioUrl} onChange={setPortfolioUrl} />
              <Field label="GitHub URL" value={githubUrl} onChange={setGithubUrl} />
              <Field
                label="LinkedIn URL (Export-based)"
                value={linkedinUrl}
                onChange={setLinkedinUrl}
              />
              <Field label="Contact Email" value={contactEmail} onChange={setContactEmail} />
              <Field label="Contact Phone" value={contactPhone} onChange={setContactPhone} />
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <Field
                label="Preferred Roles (comma-separated)"
                value={preferredRolesCsv}
                onChange={setPreferredRolesCsv}
              />
              <Field
                label="Preferred Locations (comma-separated)"
                value={preferredLocsCsv}
                onChange={setPreferredLocsCsv}
              />
              <Field
                label="Technical Interests (comma-separated)"
                value={interestsCsv}
                onChange={setInterestsCsv}
              />
            </div>

            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 rounded-lg border border-obsidian-700 bg-obsidian-950 p-4">
              <label className="flex items-center gap-2.5 text-xs text-zinc-200 cursor-pointer">
                <input
                  type="checkbox"
                  checked={confirmCgpa}
                  onChange={(e) => setConfirmCgpa(e.target.checked)}
                  className="h-4 w-4 rounded border-obsidian-700 bg-obsidian-900 accent-gold-500"
                />
                <span>
                  I confirm that my CGPA ({cgpa || "unset"}) and graduation year ({graduationYear})
                  are currently accurate.
                </span>
              </label>
              <input
                type="text"
                value={changeNote}
                onChange={(e) => setChangeNote(e.target.value)}
                placeholder="Optional change note for version history"
                className="sm:w-72 rounded-lg border border-obsidian-700 bg-obsidian-900 px-3 py-1.5 text-xs text-zinc-100 focus:border-gold-400 focus:outline-none"
              />
            </div>
          </form>

          {/* Skills, Projects & Certifications Grid */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Skills */}
            <section className="rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-5 space-y-4">
              <h3 className="text-sm font-semibold text-zinc-100">Verified Skills</h3>
              <form onSubmit={handleAddSkill} className="space-y-2">
                <input
                  type="text"
                  value={newSkillName}
                  onChange={(e) => setNewSkillName(e.target.value)}
                  placeholder="Skill name (e.g., PyTorch)"
                  className="w-full rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
                />
                <div className="flex gap-2">
                  <select
                    value={newSkillProf}
                    onChange={(e) => setNewSkillProf(e.target.value as Skill["proficiency"])}
                    className="flex-1 rounded-lg border border-obsidian-700 bg-obsidian-950 px-2.5 py-2 text-xs text-zinc-100"
                  >
                    <option value="beginner">Beginner</option>
                    <option value="intermediate">Intermediate</option>
                    <option value="advanced">Advanced</option>
                    <option value="expert">Expert</option>
                  </select>
                  <button
                    type="submit"
                    className="inline-flex items-center gap-1 rounded-lg bg-obsidian-800 border border-obsidian-700 px-3 py-2 text-xs font-medium text-gold-300 hover:bg-obsidian-700"
                  >
                    <Plus className="h-3.5 w-3.5" /> Add
                  </button>
                </div>
                <input
                  type="url"
                  value={newSkillEvidence}
                  onChange={(e) => setNewSkillEvidence(e.target.value)}
                  placeholder="Evidence URL (GitHub/Portfolio, optional)"
                  className="w-full rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
                />
              </form>
              <ul className="space-y-2">
                {bundle?.skills.map((s) => (
                  <li
                    key={s.id}
                    className="flex items-center justify-between rounded-lg border border-obsidian-800 bg-obsidian-950/70 px-3 py-2 text-xs"
                  >
                    <div>
                      <span className="font-medium text-zinc-100">{s.skill_name}</span>
                      <span className="ml-2 text-zinc-400">({s.proficiency})</span>
                    </div>
                    <button
                      type="button"
                      onClick={async () => {
                        await api.deleteSkill(s.id);
                        await loadAll();
                      }}
                      className="text-zinc-500 hover:text-red-400"
                      aria-label={`Delete skill ${s.skill_name}`}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </li>
                ))}
              </ul>
            </section>

            {/* Projects */}
            <section className="rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-5 space-y-4">
              <h3 className="text-sm font-semibold text-zinc-100">Project Evidence</h3>
              <form onSubmit={handleAddProject} className="space-y-2">
                <input
                  type="text"
                  value={newProjName}
                  onChange={(e) => setNewProjName(e.target.value)}
                  placeholder="Project title"
                  className="w-full rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
                />
                <textarea
                  rows={2}
                  value={newProjDesc}
                  onChange={(e) => setNewProjDesc(e.target.value)}
                  placeholder="Truthful summary of what you built"
                  className="w-full rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
                />
                <input
                  type="text"
                  value={newProjTech}
                  onChange={(e) => setNewProjTech(e.target.value)}
                  placeholder="Technologies (comma-separated)"
                  className="w-full rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
                />
                <div className="flex gap-2">
                  <input
                    type="url"
                    value={newProjRepo}
                    onChange={(e) => setNewProjRepo(e.target.value)}
                    placeholder="Repository URL"
                    className="flex-1 rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
                  />
                  <button
                    type="submit"
                    className="inline-flex items-center gap-1 rounded-lg bg-obsidian-800 border border-obsidian-700 px-3 py-2 text-xs font-medium text-gold-300 hover:bg-obsidian-700"
                  >
                    <Plus className="h-3.5 w-3.5" /> Add
                  </button>
                </div>
              </form>
              <ul className="space-y-2">
                {bundle?.projects.map((p) => (
                  <li
                    key={p.id}
                    className="rounded-lg border border-obsidian-800 bg-obsidian-950/70 px-3 py-2.5 text-xs"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <p className="font-medium text-zinc-100">{p.project_name}</p>
                      <button
                        type="button"
                        onClick={async () => {
                          await api.deleteProject(p.id);
                          await loadAll();
                        }}
                        className="text-zinc-500 hover:text-red-400"
                        aria-label={`Delete project ${p.project_name}`}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                    <p className="mt-1 text-zinc-400 line-clamp-2">{p.description}</p>
                  </li>
                ))}
              </ul>
            </section>

            {/* Certifications */}
            <section className="rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-5 space-y-4">
              <h3 className="text-sm font-semibold text-zinc-100">Certifications</h3>
              <form onSubmit={handleAddCertification} className="space-y-2">
                <input
                  type="text"
                  value={newCertTitle}
                  onChange={(e) => setNewCertTitle(e.target.value)}
                  placeholder="Certification title"
                  className="w-full rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
                />
                <input
                  type="text"
                  value={newCertIssuer}
                  onChange={(e) => setNewCertIssuer(e.target.value)}
                  placeholder="Issuing organization"
                  className="w-full rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
                />
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={newCertDate}
                    onChange={(e) => setNewCertDate(e.target.value)}
                    placeholder="Issued YYYY-MM"
                    className="flex-1 rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
                  />
                  <button
                    type="submit"
                    className="inline-flex items-center gap-1 rounded-lg bg-obsidian-800 border border-obsidian-700 px-3 py-2 text-xs font-medium text-gold-300 hover:bg-obsidian-700"
                  >
                    <Plus className="h-3.5 w-3.5" /> Add
                  </button>
                </div>
              </form>
              <ul className="space-y-2">
                {bundle?.certifications.map((c) => (
                  <li
                    key={c.id}
                    className="flex items-center justify-between rounded-lg border border-obsidian-800 bg-obsidian-950/70 px-3 py-2 text-xs"
                  >
                    <div>
                      <p className="font-medium text-zinc-100">{c.title}</p>
                      <p className="text-[11px] text-zinc-400">
                        {c.issuer}
                        {c.issued_date ? ` · ${c.issued_date}` : ""}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={async () => {
                        await api.deleteCertification(c.id);
                        await loadAll();
                      }}
                      className="text-zinc-500 hover:text-red-400"
                      aria-label={`Delete certification ${c.title}`}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          </div>

          {/* Version History */}
          <section className="rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-5">
            <h3 className="text-sm font-semibold text-zinc-100 flex items-center gap-2">
              <History className="h-4 w-4 text-gold-400" />
              Profile Version History
            </h3>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-obsidian-800 text-zinc-400">
                  <tr>
                    <th className="py-2 pr-4">Version</th>
                    <th className="py-2 pr-4">CGPA</th>
                    <th className="py-2 pr-4">Grad Year</th>
                    <th className="py-2 pr-4">Change Note</th>
                    <th className="py-2">Saved At</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-obsidian-800/70 text-zinc-300">
                  {versions.map((v) => (
                    <tr key={v.id}>
                      <td className="py-2.5 pr-4 font-mono">
                        v{v.profile_version}
                        {v.is_current && (
                          <span className="ml-2 rounded bg-gold-500/15 px-1.5 py-0.5 text-[10px] text-gold-300">
                            CURRENT
                          </span>
                        )}
                      </td>
                      <td className="py-2.5 pr-4 font-mono">{v.cgpa ?? "—"}</td>
                      <td className="py-2.5 pr-4 font-mono">{v.graduation_year}</td>
                      <td className="py-2.5 pr-4 text-zinc-400">{v.change_note ?? "—"}</td>
                      <td className="py-2.5 font-mono text-zinc-500">
                        {new Date(v.created_at).toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}
    </AppShell>
  );
}

function Field({
  label,
  value,
  onChange,
  type = "text",
  required = false,
  placeholder,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  type?: string;
  required?: boolean;
  placeholder?: string;
}) {
  return (
    <div>
      <label className="block text-xs font-medium text-zinc-400">{label}</label>
      <input
        type={type}
        required={required}
        value={value}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        className="mt-1.5 w-full rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-sm text-zinc-100 focus:border-gold-400 focus:outline-none"
      />
    </div>
  );
}
