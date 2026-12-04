"use client";

import React, { createContext, useContext, useEffect, useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { apiFetch, getStoredToken, setStoredToken, User, Workspace } from "./api";

interface AuthContextValue {
  user: User | null;
  workspace: Workspace | null;
  loading: boolean;
  setSession: (token: string, user: User, workspace: Workspace) => void;
  logout: () => void;
  refreshWorkspace: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 15_000,
            retry: 1,
          },
        },
      })
  );

  const [user, setUser] = useState<User | null>(null);
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshWorkspace = async () => {
    const ws = await apiFetch<Workspace>("/api/v1/workspaces/current");
    setWorkspace(ws);
  };

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setLoading(false);
      return;
    }
    Promise.all([
      apiFetch<User>("/api/v1/auth/me"),
      apiFetch<Workspace>("/api/v1/workspaces/current"),
    ])
      .then(([u, w]) => {
        setUser(u);
        setWorkspace(w);
      })
      .catch(() => {
        setStoredToken(null);
      })
      .finally(() => setLoading(false));
  }, []);

  const setSession = (token: string, u: User, w: Workspace) => {
    setStoredToken(token);
    setUser(u);
    setWorkspace(w);
  };

  const logout = () => {
    setStoredToken(null);
    setUser(null);
    setWorkspace(null);
    queryClient.clear();
  };

  return (
    <QueryClientProvider client={queryClient}>
      <AuthContext.Provider
        value={{ user, workspace, loading, setSession, logout, refreshWorkspace }}
      >
        {children}
      </AuthContext.Provider>
    </QueryClientProvider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside Providers");
  return ctx;
}
