"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { SessionInfo, User } from "@/types/api";

interface AuthContextValue {
  user: User | null;
  session: SessionInfo | null;
  loading: boolean;
  refresh: () => Promise<void>;
  setAuthState: (user: User | null, session: SessionInfo | null) => void;
  logout: () => Promise<void>;
  logoutAll: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [session, setSession] = useState<SessionInfo | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      const data = await api.me();
      setUser(data.user);
      setSession(data.session);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setUser(null);
        setSession(null);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const setAuthState = useCallback((nextUser: User | null, nextSession: SessionInfo | null) => {
    setUser(nextUser);
    setSession(nextSession);
    setLoading(false);
  }, []);

  const logout = useCallback(async () => {
    await api.logout();
    setUser(null);
    setSession(null);
  }, []);

  const logoutAll = useCallback(async () => {
    await api.logoutAll();
    setUser(null);
    setSession(null);
  }, []);

  return (
    <AuthContext.Provider
      value={{ user, session, loading, refresh, setAuthState, logout, logoutAll }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
