"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Bell,
  Briefcase,
  Calculator,
  Compass,
  Cpu,
  FileText,
  LayoutDashboard,
  LogOut,
  Mail,
  Menu,
  PauseCircle,
  Shield,
  UserCircle,
  X,
} from "lucide-react";
import { useAuth } from "@/hooks/useAuth";
import { api } from "@/lib/api";

interface NavItem {
  label: string;
  href: string;
  icon: React.ComponentType<{ className?: string }>;
  phase?: string;
}

const NAV_ITEMS: NavItem[] = [
  { label: "Dashboard", href: "/", icon: LayoutDashboard },
  { label: "Opportunities", href: "/opportunities", icon: Compass },
  { label: "Applications", href: "/applications", icon: Briefcase },
  { label: "Recruiter Inbox", href: "/inbox", icon: Mail },
  { label: "Resume Library", href: "/resumes", icon: FileText },
  { label: "Funding Calculator", href: "/funding", icon: Calculator },
  { label: "Career Profile", href: "/profile", icon: UserCircle },
  { label: "Automation Center", href: "/automation", icon: Cpu },
  { label: "Notifications", href: "/notifications", icon: Bell },
  { label: "Security & Settings", href: "/settings", icon: Shield },
];

export function AppShell({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
}) {
  const { user, loading, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [pausing, setPausing] = useState(false);
  const [pauseFeedback, setPauseFeedback] = useState<string | null>(null);

  useEffect(() => {
    if (!loading && !user) {
      router.replace("/login");
    }
  }, [loading, user, router]);

  async function handleQuickPause() {
    setPausing(true);
    setPauseFeedback(null);
    try {
      await api.pauseAutomation();
      setPauseFeedback("All automation paused.");
    } catch {
      setPauseFeedback("Unable to update automation state.");
    } finally {
      setPausing(false);
    }
  }

  async function handleLogout() {
    await logout();
    router.replace("/login");
  }

  if (loading || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-obsidian-950 text-zinc-400">
        <div className="rounded-lg border border-obsidian-700 bg-obsidian-900 px-6 py-4 text-sm">
          Verifying authenticated session...
        </div>
      </div>
    );
  }

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between bg-obsidian-900 border-r border-obsidian-700/70">
      <div>
        <div className="flex items-center justify-between px-5 py-5 border-b border-obsidian-700/70">
          <div>
            <div className="flex items-center gap-2">
              <span className="inline-block h-2.5 w-2.5 rounded-full bg-gold-400" />
              <span className="text-sm font-semibold tracking-wider text-zinc-100">
                AARIV CAREER OS
              </span>
            </div>
            <p className="mt-1 text-[11px] text-zinc-400">Free-Tier Autonomous MVP</p>
          </div>
          <button
            type="button"
            onClick={() => setDrawerOpen(false)}
            className="lg:hidden rounded p-1 text-zinc-400 hover:bg-obsidian-800 hover:text-zinc-100"
            aria-label="Close navigation menu"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="px-3 py-4 space-y-1" aria-label="Primary Navigation">
          {NAV_ITEMS.map((item) => {
            const active = pathname === item.href;
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setDrawerOpen(false)}
                className={`flex items-center justify-between rounded-lg px-3 py-2 text-sm transition-colors ${
                  active
                    ? "bg-obsidian-800 text-gold-300 border border-gold-500/30"
                    : "text-zinc-300 hover:bg-obsidian-850 hover:text-zinc-100"
                }`}
              >
                <span className="flex items-center gap-3">
                  <Icon className={`h-4 w-4 ${active ? "text-gold-400" : "text-zinc-400"}`} />
                  <span>{item.label}</span>
                </span>
                {item.phase && (
                  <span className="rounded bg-obsidian-800 px-1.5 py-0.5 text-[10px] font-mono text-zinc-400 border border-obsidian-700">
                    {item.phase}
                  </span>
                )}
              </Link>
            );
          })}
        </nav>
      </div>

      <div className="border-t border-obsidian-700/70 p-4 space-y-3">
        <button
          type="button"
          onClick={handleQuickPause}
          disabled={pausing}
          className="flex w-full items-center justify-center gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs font-medium text-amber-200 hover:bg-amber-500/20 disabled:opacity-50"
        >
          <PauseCircle className="h-4 w-4" />
          {pausing ? "Pausing..." : "Pause All Automation"}
        </button>
        {pauseFeedback && <p className="text-[11px] text-amber-300 text-center">{pauseFeedback}</p>}

        <div className="flex items-center justify-between pt-2 border-t border-obsidian-700/50">
          <div className="min-w-0">
            <p className="truncate text-xs font-medium text-zinc-200">{user.full_name}</p>
            <p className="truncate text-[11px] text-zinc-400">{user.email}</p>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            className="rounded-md p-2 text-zinc-400 hover:bg-obsidian-800 hover:text-zinc-100"
            title="Sign out"
            aria-label="Sign out"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-obsidian-950 flex">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block w-64 shrink-0 sticky top-0 h-screen">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {drawerOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="w-72 max-w-[85vw] h-full shadow-2xl">{sidebarContent}</div>
          <div
            className="flex-1 bg-black/60"
            onClick={() => setDrawerOpen(false)}
            aria-hidden="true"
          />
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-30 flex items-center justify-between border-b border-obsidian-700/70 bg-obsidian-950/90 backdrop-blur px-4 sm:px-8 py-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              className="lg:hidden rounded-md p-2 text-zinc-300 hover:bg-obsidian-800"
              aria-label="Open navigation menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0">
              <h1 className="truncate text-lg sm:text-xl font-semibold text-zinc-100">{title}</h1>
              {subtitle && <p className="truncate text-xs text-zinc-400">{subtitle}</p>}
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span className="hidden sm:inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs text-emerald-300">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
              PostgreSQL Connected
            </span>
          </div>
        </header>

        <main className="flex-1 px-4 sm:px-8 py-6 max-w-7xl w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}
