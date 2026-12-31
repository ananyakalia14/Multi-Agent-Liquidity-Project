"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ArrowRight, Lock, Mail, ShieldCheck, User as UserIcon } from "lucide-react";
import { useAuth } from "@/lib/auth/AuthContext";
import type { UserRole } from "@/types";

export default function LoginPage() {
  const router = useRouter();
  const { session, ready, login, signup } = useAuth();
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [role, setRole] = useState<UserRole>("treasury_analyst");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (ready && session) {
      router.replace("/dashboard");
    }
  }, [ready, session, router]);

  function switchMode(next: "signin" | "signup") {
    setMode(next);
    setError(null); setNotice("");
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null); setNotice("");

    if (mode === "signup") {
      if (!email.includes("@")) {
        setError("Please enter a valid email address.");
        return;
      }
      if (password.length < 8) {
        setError("Password must be at least 8 characters.");
        return;
      }
      if (password !== confirmPassword) {
        setError("Passwords do not match.");
        return;
      }
    }

    setLoading(true);
    try {
      if (mode === "signup") {
        await signup("", email.trim(), password, role);
        setMode("signin"); setUsername(email.trim()); setPassword(""); setConfirmPassword("");
        setNotice("Check your email to confirm your account, then sign in here.");
        return;
      } else {
        await login(username.trim(), role, password || undefined);
      }
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  }

  if (!ready || session) {
    return null;
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-[#F7F8FA] px-4 py-10">
      <div className="w-full max-w-[420px] overflow-hidden rounded-xl border border-[#E4E7EC] bg-white shadow-card animate-mf-fade-up">
        <div className="h-1 bg-[#5B2D90]" />

        <div className="p-7 sm:p-8">
          <div className="mb-6 flex flex-col items-center text-center">
            <img
              src="/logo.png"
              alt="MoneyFlow"
              className="mb-4 h-14 w-auto object-contain"
            />
            <h1 className="text-lg font-semibold tracking-tight text-[#101828]">
              {mode === "signin" ? "Sign in to MoneyFlow" : "Create your account"}
            </h1>
            <p className="mt-1 text-xs text-[#667085]">
              {mode === "signin"
                ? "Institutional Treasury Intelligence & Liquidity Platform"
                : "Register to access treasury workflows and approvals"}
            </p>
          </div>

          {/* Clean institutional tab switcher */}
          <div className="mb-5 grid grid-cols-2 rounded-lg border border-[#E4E7EC] bg-[#F9FAFB] p-1">
            <button
              type="button"
              onClick={() => switchMode("signin")}
              className={`rounded-md py-1.5 text-xs font-semibold transition-colors duration-150 ${
                mode === "signin"
                  ? "bg-white text-[#5B2D90] shadow-soft"
                  : "text-[#667085] hover:text-[#101828]"
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => switchMode("signup")}
              className={`rounded-md py-1.5 text-xs font-semibold transition-colors duration-150 ${
                mode === "signup"
                  ? "bg-white text-[#5B2D90] shadow-soft"
                  : "text-[#667085] hover:text-[#101828]"
              }`}
            >
              Sign Up
            </button>
          </div>

          <form key={mode} onSubmit={handleSubmit} className="space-y-3.5 animate-mf-pop">
            {mode === "signin" && <div>
              <label className="mb-1.5 block text-xs font-medium text-[#344054]">
                Email
              </label>
              <div className="relative">
                <UserIcon className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-[#98A2B3]" />
                <input
                  type="email"
                  required
                  placeholder="you@example.com"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="mf-input w-full py-2.5 pl-9 pr-3 text-sm"
                />
              </div>
            </div>}

            {mode === "signup" ? (
              <div>
                <label className="mb-1.5 block text-xs font-medium text-[#344054]">
                  Work Email
                </label>
                <div className="relative">
                  <Mail className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-[#98A2B3]" />
                  <input
                    type="email"
                    required
                    placeholder="name@institution.com"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="mf-input w-full py-2.5 pl-9 pr-3 text-sm"
                  />
                </div>
              </div>
            ) : null}

            <div>
              <label className="mb-1.5 block text-xs font-medium text-[#344054]">
                Password
              </label>
              <div className="relative">
                <Lock className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-[#98A2B3]" />
                <input
                  type="password"
                  required
                  placeholder={
                    mode === "signin" ? "Enter your password" : "Minimum 8 characters"
                  }
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="mf-input w-full py-2.5 pl-9 pr-3 text-sm"
                />
              </div>
            </div>

            {mode === "signup" ? (
              <div>
                <label className="mb-1.5 block text-xs font-medium text-[#344054]">
                  Confirm Password
                </label>
                <div className="relative">
                  <Lock className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-[#98A2B3]" />
                  <input
                    type="password"
                    required
                    placeholder="Re-enter password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    className="mf-input w-full py-2.5 pl-9 pr-3 text-sm"
                  />
                </div>
              </div>
            ) : null}

            {mode === "signup" && <div>
              <label className="mb-1.5 block text-xs font-medium text-[#344054]">Demo role</label>
              <select
                value={role}
                onChange={(e) => setRole(e.target.value as UserRole)}
                className="mf-select w-full py-2.5 text-sm"
              >
                <option value="treasury_analyst">Treasury Analyst</option>
                <option value="treasury_approver">Treasury Approver</option>
                <option value="auditor">Auditor (Read-Only)</option>
              </select>
              <p className="mt-1 text-xs text-[#667085]">All roles operate on synthetic data only. Admin access is restricted.</p>
            </div>}

            {notice && <p className="rounded-lg bg-green-50 p-3 text-xs text-green-800">{notice}</p>}
            {error ? (
              <p className="rounded-lg border border-[#FECDCA] bg-[#FEF3F2] px-3 py-2 text-xs font-medium text-[#B42318]">
                {error}
              </p>
            ) : null}

            <button
              type="submit"
              disabled={loading}
              className="mf-btn-primary mt-1 w-full py-2.5 text-sm"
            >
              <span>
                {loading
                  ? mode === "signin"
                    ? "Signing in…"
                    : "Creating account…"
                  : mode === "signin"
                  ? "Sign In"
                  : "Create Account"}
              </span>
              {!loading ? <ArrowRight className="h-4 w-4" /> : null}
            </button>
          </form>

          <div className="mt-6 flex items-center justify-center gap-1.5 border-t border-[#E4E7EC] pt-4 text-[11px] text-[#667085]">
            <ShieldCheck className="h-3.5 w-3.5 text-[#067647]" />
            <span>Protected by Supabase Auth &amp; server-side RBAC</span>
          </div>
        </div>
      </div>
    </div>
  );
}
