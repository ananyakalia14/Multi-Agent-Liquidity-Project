"use client";
import { createContext, useContext, useEffect, useState } from "react";
import type { AuthSession, UserRole } from "@/types";
import { loginToken } from "@/lib/api";
import { apiRequest } from "@/lib/api/client";

interface AuthContextValue {
  session: AuthSession | null;
  selectedEntityId: string;
  setSelectedEntityId: (id: string) => void;
  login: (username: string, role: UserRole, password?: string) => Promise<void>;
  signup: (username: string, email: string, password: string, role: UserRole) => Promise<void>;
  logout: () => void;
  ready: boolean;
}
const SESSION_KEY = "moneyflow_session";
const AuthContext = createContext<AuthContextValue | null>(null);
export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = useState<AuthSession|null>(null);
  const [selectedEntityId,setSelectedEntityId] = useState("BANK-DEMO-001");
  const [ready,setReady] = useState(false);
  useEffect(() => {
    let active = true;
    async function restore() {
      try {
        const raw = localStorage.getItem(SESSION_KEY);
        if (!raw) return;
        const saved = JSON.parse(raw) as AuthSession;
        const identity = await apiRequest<{role:UserRole}>("/auth/me");
        const next = {...saved, role: identity.role};
        if (active) setSession(next);
        localStorage.setItem(SESSION_KEY, JSON.stringify(next));
      } catch { localStorage.removeItem(SESSION_KEY); }
      finally { if(active) setReady(true); }
    }
    restore(); return ()=> {active=false;};
  },[]);
  async function login(username:string, _role:UserRole, password?:string) {
    if(!password) throw new Error("Enter your password.");
    const res=await loginToken(username.trim(), "treasury_analyst", password);
    localStorage.setItem(SESSION_KEY,JSON.stringify(res)); setSession(res);
  }
  async function signup(_username:string,email:string,password:string,role:UserRole) {
    await apiRequest("/auth/signup",{method:"POST",body:JSON.stringify({email:email.trim().toLowerCase(),password,role})});
  }
  function logout(){setSession(null);localStorage.removeItem(SESSION_KEY);localStorage.removeItem("liquidityos_session");}
  return <AuthContext.Provider value={{session,selectedEntityId,setSelectedEntityId,login,signup,logout,ready}}>{children}</AuthContext.Provider>;
}
export function useAuth(){ const ctx=useContext(AuthContext); if(!ctx) throw new Error("useAuth must be used inside AuthProvider"); return ctx; }
