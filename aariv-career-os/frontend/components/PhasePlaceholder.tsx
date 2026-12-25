"use client";

import Link from "next/link";
import { Construction } from "lucide-react";
import { AppShell } from "@/components/AppShell";

export function PhasePlaceholder({
  title,
  phaseLabel,
  summary,
  plannedDeliverables,
}: {
  title: string;
  phaseLabel: string;
  summary: string;
  plannedDeliverables: string[];
}) {
  return (
    <AppShell title={title} subtitle={`${phaseLabel} — In Development`}>
      <div className="rounded-xl border border-obsidian-700 bg-obsidian-900 p-6 sm:p-8 max-w-3xl">
        <div className="flex items-center gap-3 text-gold-400">
          <Construction className="h-5 w-5" />
          <span className="text-xs font-mono uppercase tracking-wider">{phaseLabel}</span>
        </div>
        <h2 className="mt-3 text-lg font-semibold text-zinc-100">
          {title} is scheduled for implementation
        </h2>
        <p className="mt-2 text-sm text-zinc-400 leading-relaxed">{summary}</p>
        <div className="mt-5">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
            Planned Deliverables
          </h3>
          <ul className="mt-2 space-y-1.5 text-sm text-zinc-300 list-disc pl-5">
            {plannedDeliverables.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
        <div className="mt-6 flex flex-wrap gap-3">
          <Link
            href="/"
            className="rounded-lg border border-obsidian-700 bg-obsidian-800 px-4 py-2 text-xs font-medium text-zinc-200 hover:bg-obsidian-700"
          >
            Return to Dashboard
          </Link>
          <Link
            href="/profile"
            className="rounded-lg bg-gold-500 px-4 py-2 text-xs font-semibold text-obsidian-950 hover:bg-gold-400"
          >
            Review Career Profile
          </Link>
        </div>
      </div>
    </AppShell>
  );
}
