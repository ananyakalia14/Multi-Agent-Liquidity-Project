"use client";

import { createContext, useContext, useEffect, useState } from "react";
import type { AuthSession, UserRole } from "@/types";
import { loginToken } from "@/lib/api";

interface AuthContextValue {
  session: AuthSession | null;
  selectedEntityId: string;
  setSelectedEntityId: (id: string) => void;
  login: (username: string, role: UserRole) => Promise<void>;
  logout: () => void;
  ready: boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = useState<AuthSession | null>(null);
  const [selectedEntityId, setSelectedEntityId] = useState<string>("BANK-DEMO-001");
  const [ready, setReady] = useState(false);

  useEffect(() => {
    try {
      const raw = window.localStorage.getItem("liquidityos_session");
      if (raw) {
        setSession(JSON.parse(raw) as AuthSession);
      }
    } catch {
      // ignore corrupted storage
    } finally {
      setReady(true);
    }
  }, []);

  async function login(username: string, role: UserRole) {
    const res = await loginToken(username, role);
    setSession(res);
    window.localStorage.setItem("liquidityos_session", JSON.stringify(res));
  }

  function logout() {
    setSession(null);
    window.localStorage.removeItem("liquidityos_session");
  }

  return (
    <AuthContext.Provider
      value={{ session, selectedEntityId, setSelectedEntityId, login, logout, ready }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
