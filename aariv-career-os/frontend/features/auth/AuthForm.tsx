"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Lock, ShieldCheck } from "lucide-react";
import { useAuth } from "@/hooks/useAuth";
import { api, ApiError } from "@/lib/api";

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const router = useRouter();
  const { setAuthState } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("Aravind");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);

    if (mode === "register" && password.length < 10) {
      setError("Password must be at least 10 characters long.");
      return;
    }

    setSubmitting(true);
    try {
      const response =
        mode === "register"
          ? await api.register({ email, password, full_name: fullName })
          : await api.login({ email, password });

      setAuthState(response.user, response.session);
      router.replace("/");
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.detail);
      } else {
        setError("Unable to reach AARIV Career OS API. Verify backend is running.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-obsidian-950 px-4 py-12">
      <div className="w-full max-w-md rounded-2xl border border-obsidian-700 bg-obsidian-900 p-8 shadow-2xl">
        <div className="flex items-center gap-2.5">
          <span className="h-3 w-3 rounded-full bg-gold-400" />
          <span className="text-sm font-semibold tracking-wider text-zinc-100">
            AARIV CAREER OS
          </span>
        </div>

        <h1 className="mt-5 text-2xl font-semibold text-zinc-100">
          {mode === "register" ? "Initialize Personal Workspace" : "Sign in to Career OS"}
        </h1>
        <p className="mt-1.5 text-sm text-zinc-400">
          {mode === "register"
            ? "Creates your encrypted owner account and seeds your editable career profile."
            : "Protected by Argon2id hashing and HttpOnly server-tracked sessions."}
        </p>

        {error && (
          <div
            role="alert"
            className="mt-5 rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-3 text-xs text-red-200"
          >
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          {mode === "register" && (
            <div>
              <label htmlFor="full_name" className="block text-xs font-medium text-zinc-300">
                Full Name
              </label>
              <input
                id="full_name"
                type="text"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="mt-1.5 w-full rounded-lg border border-obsidian-700 bg-obsidian-950 px-3.5 py-2.5 text-sm text-zinc-100 focus:border-gold-400 focus:outline-none"
              />
            </div>
          )}

          <div>
            <label htmlFor="email" className="block text-xs font-medium text-zinc-300">
              Email Address
            </label>
            <input
              id="email"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="mt-1.5 w-full rounded-lg border border-obsidian-700 bg-obsidian-950 px-3.5 py-2.5 text-sm text-zinc-100 focus:border-gold-400 focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="password" className="block text-xs font-medium text-zinc-300">
              Password
            </label>
            <input
              id="password"
              type="password"
              required
              minLength={mode === "register" ? 10 : 1}
              autoComplete={mode === "register" ? "new-password" : "current-password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={mode === "register" ? "Minimum 10 characters" : "Enter password"}
              className="mt-1.5 w-full rounded-lg border border-obsidian-700 bg-obsidian-950 px-3.5 py-2.5 text-sm text-zinc-100 focus:border-gold-400 focus:outline-none"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-lg bg-gold-500 px-4 py-2.5 text-sm font-semibold text-obsidian-950 hover:bg-gold-400 disabled:opacity-50 transition-colors flex items-center justify-center gap-2"
          >
            <Lock className="h-4 w-4" />
            {submitting
              ? "Authenticating..."
              : mode === "register"
                ? "Create Owner Account"
                : "Sign In"}
          </button>
        </form>

        <div className="mt-6 flex items-center justify-between border-t border-obsidian-700/70 pt-4 text-xs text-zinc-400">
          <span className="flex items-center gap-1.5">
            <ShieldCheck className="h-4 w-4 text-gold-400" />
            Zero tokens in localStorage
          </span>
          {mode === "login" ? (
            <Link href="/register" className="text-gold-300 hover:underline">
              First-time setup
            </Link>
          ) : (
            <Link href="/login" className="text-gold-300 hover:underline">
              Already registered? Sign in
            </Link>
          )}
        </div>
      </div>
    </div>
  );
}
