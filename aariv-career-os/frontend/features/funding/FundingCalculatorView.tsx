"use client";

import React, { useState } from "react";
import { AlertTriangle, Calculator, CheckCircle2, XCircle } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { api, ApiError } from "@/lib/api";
import type { FundingCalculationInput, FundingCalculationResult } from "@/types/api";

const DEFAULT_FORM: FundingCalculationInput = {
  currency: "EUR",
  work_mode: "onsite",
  country: "Germany",
  internship_type: "private",
  stipend_is_confirmed: true,
  confirmed_stipend: "1200.00",
  confirmed_travel_support: "0.00",
  confirmed_accommodation_support: "0.00",
  other_confirmed_support: "0.00",
  flight_cost: "900.00",
  visa_cost: "150.00",
  insurance_cost: "200.00",
  accommodation_cost: "1800.00",
  food_cost: "600.00",
  local_transport_cost: "120.00",
  other_mandatory_cost: "0.00",
  travel_coverage_confirmed: false,
  accommodation_coverage_confirmed: false,
  location_matches_preference: true,
};

export function FundingCalculatorView() {
  const [form, setForm] = useState<FundingCalculationInput>(DEFAULT_FORM);
  const [result, setResult] = useState<FundingCalculationResult | null>(null);
  const [calculating, setCalculating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function updateField<K extends keyof FundingCalculationInput>(
    key: K,
    value: FundingCalculationInput[K]
  ) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  async function handleCalculate(e: React.FormEvent) {
    e.preventDefault();
    setCalculating(true);
    setError(null);
    try {
      const res = await api.calculateFunding(form);
      setResult(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to calculate funding.");
    } finally {
      setCalculating(false);
    }
  }

  return (
    <AppShell
      title="Funding & International Expense Calculator"
      subtitle="Deterministic net financial benefit = confirmed support − unavoidable expenses"
    >
      {error && (
        <div
          role="alert"
          className="mb-5 rounded-xl border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-200"
        >
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        <form
          onSubmit={handleCalculate}
          className="lg:col-span-3 rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-6 space-y-5"
        >
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-3">
            <div>
              <label htmlFor="currency" className="block text-xs text-zinc-400">
                Currency
              </label>
              <input
                id="currency"
                value={form.currency}
                onChange={(e) => updateField("currency", e.target.value.toUpperCase())}
                className="mt-1 w-full rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
              />
            </div>
            <div>
              <label htmlFor="country" className="block text-xs text-zinc-400">
                Country
              </label>
              <input
                id="country"
                value={form.country}
                onChange={(e) => updateField("country", e.target.value)}
                className="mt-1 w-full rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs text-zinc-100"
              />
            </div>
            <div>
              <label htmlFor="work_mode" className="block text-xs text-zinc-400">
                Work Mode
              </label>
              <select
                id="work_mode"
                value={form.work_mode}
                onChange={(e) =>
                  updateField("work_mode", e.target.value as FundingCalculationInput["work_mode"])
                }
                className="mt-1 w-full rounded-lg border border-obsidian-700 bg-obsidian-950 px-2.5 py-2 text-xs text-zinc-100"
              >
                <option value="remote">Remote</option>
                <option value="hybrid">Hybrid</option>
                <option value="onsite">On-site</option>
              </select>
            </div>
            <div>
              <label htmlFor="internship_type" className="block text-xs text-zinc-400">
                Internship Type
              </label>
              <select
                id="internship_type"
                value={form.internship_type}
                onChange={(e) =>
                  updateField(
                    "internship_type",
                    e.target.value as FundingCalculationInput["internship_type"]
                  )
                }
                className="mt-1 w-full rounded-lg border border-obsidian-700 bg-obsidian-950 px-2.5 py-2 text-xs text-zinc-100"
              >
                <option value="private">Private</option>
                <option value="research">Research</option>
                <option value="government">Government</option>
                <option value="aicte">AICTE</option>
                <option value="public_sector">Public Sector</option>
                <option value="startup">Startup</option>
              </select>
            </div>
          </div>

          <div>
            <h2 className="text-xs font-semibold uppercase tracking-wider text-gold-400 mb-3">
              Confirmed Financial Support
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <MoneyInput
                id="confirmed_stipend"
                label="Confirmed Stipend / Salary"
                value={form.confirmed_stipend}
                onChange={(v) => updateField("confirmed_stipend", v)}
              />
              <MoneyInput
                id="confirmed_travel_support"
                label="Confirmed Travel / Flight Support"
                value={form.confirmed_travel_support}
                onChange={(v) => updateField("confirmed_travel_support", v)}
              />
              <MoneyInput
                id="confirmed_accommodation_support"
                label="Confirmed Accommodation Support"
                value={form.confirmed_accommodation_support}
                onChange={(v) => updateField("confirmed_accommodation_support", v)}
              />
              <MoneyInput
                id="other_confirmed_support"
                label="Other Confirmed Allowance (Food/Visa)"
                value={form.other_confirmed_support}
                onChange={(v) => updateField("other_confirmed_support", v)}
              />
            </div>
          </div>

          <div>
            <h2 className="text-xs font-semibold uppercase tracking-wider text-zinc-400 mb-3">
              Estimated Unavoidable Expenses
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3">
              <MoneyInput
                id="flight_cost"
                label="Flights"
                value={form.flight_cost}
                onChange={(v) => updateField("flight_cost", v)}
              />
              <MoneyInput
                id="visa_cost"
                label="Visa & Permits"
                value={form.visa_cost}
                onChange={(v) => updateField("visa_cost", v)}
              />
              <MoneyInput
                id="insurance_cost"
                label="Health Insurance"
                value={form.insurance_cost}
                onChange={(v) => updateField("insurance_cost", v)}
              />
              <MoneyInput
                id="accommodation_cost"
                label="Accommodation"
                value={form.accommodation_cost}
                onChange={(v) => updateField("accommodation_cost", v)}
              />
              <MoneyInput
                id="food_cost"
                label="Food & Groceries"
                value={form.food_cost}
                onChange={(v) => updateField("food_cost", v)}
              />
              <MoneyInput
                id="local_transport_cost"
                label="Local Transport"
                value={form.local_transport_cost}
                onChange={(v) => updateField("local_transport_cost", v)}
              />
              <MoneyInput
                id="other_mandatory_cost"
                label="Other Mandatory Costs"
                value={form.other_mandatory_cost}
                onChange={(v) => updateField("other_mandatory_cost", v)}
              />
            </div>
          </div>

          <div className="flex flex-wrap gap-4 text-xs text-zinc-300 pt-1">
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={form.stipend_is_confirmed}
                onChange={(e) => updateField("stipend_is_confirmed", e.target.checked)}
                className="accent-gold-500"
              />
              Stipend Confirmed in Writing
            </label>
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={form.travel_coverage_confirmed}
                onChange={(e) => updateField("travel_coverage_confirmed", e.target.checked)}
                className="accent-gold-500"
              />
              Travel Reimbursement Confirmed
            </label>
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={form.accommodation_coverage_confirmed}
                onChange={(e) => updateField("accommodation_coverage_confirmed", e.target.checked)}
                className="accent-gold-500"
              />
              Accommodation Confirmed
            </label>
          </div>

          <button
            type="submit"
            disabled={calculating}
            className="inline-flex items-center gap-2 rounded-lg bg-gold-500 px-5 py-2.5 text-xs font-semibold text-obsidian-950 hover:bg-gold-400 disabled:opacity-50"
          >
            <Calculator className="h-4 w-4" />
            {calculating ? "Calculating..." : "Run Deterministic Funding Evaluation"}
          </button>
        </form>

        {/* Results Panel */}
        <section className="lg:col-span-2 rounded-xl border border-obsidian-700/80 bg-obsidian-900 p-6 space-y-4">
          <h2 className="text-sm font-semibold text-zinc-100">Evaluation Result</h2>

          {!result ? (
            <p className="text-xs text-zinc-400 leading-relaxed">
              Enter confirmed support and unavoidable expenses to deterministically classify funding
              tier (Priority 1–6 or Excluded) and compute net financial benefit.
            </p>
          ) : (
            <div className="space-y-4">
              <div className="rounded-xl border border-obsidian-700 bg-obsidian-950 p-4 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs text-zinc-400">Funding Classification</span>
                  <span className="rounded border border-gold-500/40 bg-gold-500/10 px-2 py-0.5 font-mono text-xs text-gold-300">
                    {result.funding_status}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-xs text-zinc-400">Priority Tier</span>
                  <span className="font-mono text-xs text-zinc-100">
                    {result.priority_rank ? `Priority ${result.priority_rank}` : "Excluded / Unranked"}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-xs text-zinc-400">Policy Action</span>
                  <span className="font-mono text-xs text-zinc-100">{result.policy_action}</span>
                </div>
              </div>

              <dl className="space-y-2 text-xs">
                <div className="flex justify-between py-1.5 border-b border-obsidian-800">
                  <dt className="text-zinc-400">Total Confirmed Support</dt>
                  <dd className="font-mono text-emerald-300">
                    +{result.total_confirmed_support} {result.currency}
                  </dd>
                </div>
                <div className="flex justify-between py-1.5 border-b border-obsidian-800">
                  <dt className="text-zinc-400">Unavoidable Expenses</dt>
                  <dd className="font-mono text-red-300">
                    -{result.unavoidable_expenses} {result.currency}
                  </dd>
                </div>
                <div className="flex justify-between py-2 text-sm font-semibold">
                  <dt className="text-zinc-200">Net Financial Benefit</dt>
                  <dd
                    className={`font-mono ${
                      Number(result.net_financial_benefit) >= 0
                        ? "text-emerald-300"
                        : "text-red-300"
                    }`}
                  >
                    {result.net_financial_benefit} {result.currency}
                  </dd>
                </div>
              </dl>

              <div
                className={`rounded-lg border p-3 text-xs flex items-start gap-2 ${
                  result.excluded
                    ? "border-red-500/40 bg-red-500/10 text-red-200"
                    : result.requires_explicit_approval
                      ? "border-amber-500/40 bg-amber-500/10 text-amber-200"
                      : "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
                }`}
              >
                {result.excluded ? (
                  <XCircle className="h-4 w-4 shrink-0 mt-0.5" />
                ) : result.requires_explicit_approval ? (
                  <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                ) : (
                  <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5" />
                )}
                <span>{result.reasoning}</span>
              </div>

              {result.assumptions.length > 0 && (
                <div className="space-y-1.5">
                  <h3 className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
                    Unverified Assumptions & Warnings
                  </h3>
                  <ul className="list-disc pl-4 space-y-1 text-xs text-amber-200">
                    {result.assumptions.map((a) => (
                      <li key={a}>{a}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </section>
      </div>
    </AppShell>
  );
}

function MoneyInput({
  id,
  label,
  value,
  onChange,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <div>
      <label htmlFor={id} className="block text-xs text-zinc-400">
        {label}
      </label>
      <input
        id={id}
        type="number"
        step="0.01"
        min="0"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="mt-1 w-full rounded-lg border border-obsidian-700 bg-obsidian-950 px-3 py-2 text-xs font-mono text-zinc-100"
      />
    </div>
  );
}
