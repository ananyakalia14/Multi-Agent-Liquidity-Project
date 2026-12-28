"use client";

import { createContext, useContext, useEffect, useState } from "react";
import type { AuthSession, UserRole } from "@/types";
import { loginToken } from "@/lib/api";

interface LocalAccount {
  username: string;
  email: string;
  passwordHash: string;
  role: UserRole;
  createdAt: string;
}

interface AuthContextValue {
  session: AuthSession | null;
  selectedEntityId: string;
  setSelectedEntityId: (id: string) => void;
  login: (username: string, role: UserRole, password?: string) => Promise<void>;
  signup: (username: string, email: string, password: string, role: UserRole) => Promise<void>;
  logout: () => void;
  ready: boolean;
}

const CLOUD_AUTH = process.env.NEXT_PUBLIC_CLOUD_AUTH === 'true';
const SESSION_KEY = "moneyflow_session";
const USERS_KEY = "moneyflow_users";

const AuthContext = createContext<AuthContextValue | null>(null);

async function hashPassword(password: string): Promise<string> {
  if (typeof crypto !== "undefined" && crypto.subtle) {
    const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(password));
    return Array.from(new Uint8Array(buf))
      .map((b) => b.toString(16).padStart(2, "0"))
      .join("");
  }
  return btoa(password);
}

function readAccounts(): LocalAccount[] {
  try {
    const raw = window.localStorage.getItem(USERS_KEY);
    return raw ? (JSON.parse(raw) as LocalAccount[]) : [];
  } catch {
    return [];
  }
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = useState<AuthSession | null>(null);
  const [selectedEntityId, setSelectedEntityId] = useState<string>("BANK-DEMO-001");
  const [ready, setReady] = useState(false);

  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(SESSION_KEY);
      if (raw) {
        setSession(JSON.parse(raw) as AuthSession);
      }
    } catch {
      // ignore corrupted storage
    } finally {
      setReady(true);
    }
  }, []);

  async function login(username: string, role: UserRole, password?: string) {
    const cleanUser = username.trim();
    if (CLOUD_AUTH) {
      const res = await loginToken(cleanUser, role, password);
      setSession(res);
      window.localStorage.setItem(SESSION_KEY, JSON.stringify(res));
      return;
    }
    const accounts = readAccounts();
    const existing = accounts.find(
      (a) =>
        a.username.toLowerCase() === cleanUser.toLowerCase() ||
        a.email.toLowerCase() === cleanUser.toLowerCase()
    );

    if (existing) {
      if (!password) {
        throw new Error("Please enter your password for this registered account.");
      }
      const hashed = await hashPassword(password);
      if (hashed !== existing.passwordHash) {
        throw new Error("Incorrect password. Please try again.");
      }
      const res = await loginToken(existing.username, existing.role);
      setSession(res);
      window.localStorage.setItem(SESSION_KEY, JSON.stringify(res));
      return;
    }

    const res = await loginToken(cleanUser, role);
    setSession(res);
    window.localStorage.setItem(SESSION_KEY, JSON.stringify(res));
  }

  async function signup(username: string, email: string, password: string, role: UserRole) {
    if (CLOUD_AUTH) throw new Error('Ask your MoneyFlow administrator to grant access.');
    const cleanUser = username.trim();
    const cleanEmail = email.trim().toLowerCase();
    const accounts = readAccounts();

    if (
      accounts.some(
        (a) =>
          a.username.toLowerCase() === cleanUser.toLowerCase() ||
          a.email.toLowerCase() === cleanEmail
      )
    ) {
      throw new Error("An account with that username or email already exists.");
    }

    const passwordHash = await hashPassword(password);
    const nextAccounts: LocalAccount[] = [
      ...accounts,
      {
        username: cleanUser,
        email: cleanEmail,
        passwordHash,
        role,
        createdAt: new Date().toISOString(),
      },
    ];
    window.localStorage.setItem(USERS_KEY, JSON.stringify(nextAccounts));

    const res = await loginToken(cleanUser, role);
    setSession(res);
    window.localStorage.setItem(SESSION_KEY, JSON.stringify(res));
  }

  function logout() {
    setSession(null);
    window.localStorage.removeItem(SESSION_KEY);
    window.localStorage.removeItem("liquidityos_session");
  }

  return (
    <AuthContext.Provider
      value={{ session, selectedEntityId, setSelectedEntityId, login, signup, logout, ready }}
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
