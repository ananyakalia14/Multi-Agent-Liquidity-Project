"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  ArrowRight,
  Lock,
  Mail,
  ShieldCheck,
  User as UserIcon,
} from "lucide-react";
import { useAuth } from "@/lib/auth/AuthContext";
import type { UserRole } from "@/types";

const CLOUD_AUTH = process.env.NEXT_PUBLIC_CLOUD_AUTH === 'true';

export default function LoginPage() {
  const router = useRouter();
  const { session, ready, login, signup } = useAuth();
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [username, setUsername] = useState(CLOUD_AUTH ? "" : "carol_approver");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [role, setRole] = useState<UserRole>("treasury_approver");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (ready && session) {
      router.replace("/dashboard");
    }
  }, [ready, session, router]);

  function switchMode(next: "signin" | "signup") {
    setMode(next);
    setError(null);
    if (next === "signup" && username === "carol_approver") {
      setUsername("");
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);

    if (mode === "signup") {
      if (username.trim().length < 2) {
        setError("Please enter a username (at least 2 characters).");
        return;
      }
      if (!email.includes("@")) {
        setError("Please enter a valid email address.");
        return;
      }
      if (password.length < 6) {
        setError("Password must be at least 6 characters.");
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
        await signup(username.trim(), email.trim(), password, role);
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
    <div className="relative flex min-h-screen flex-col items-center justify-center overflow-hidden bg-[#F8F9FA] px-4 py-10">
      {/* Ambient floating gradient blobs */}
      <div className="pointer-events-none absolute -top-28 -left-24 h-80 w-80 rounded-full bg-[#844FC1]/18 blur-3xl animate-mf-blob" />
      <div className="pointer-events-none absolute -bottom-24 -right-20 h-80 w-80 rounded-full bg-[#21BF06]/14 blur-3xl animate-mf-blob-delay" />
      <div className="pointer-events-none absolute top-1/4 right-10 h-60 w-60 rounded-full bg-[#3B86D1]/14 blur-3xl animate-mf-blob" />

      {/* Main auth card */}
      <div className="relative z-10 w-full max-w-md overflow-hidden rounded-3xl border border-[#E8E6F2] bg-white p-8 shadow-[0_12px_40px_rgba(132,79,193,0.10)] animate-mf-fade-up">
        {/* Top rainbow accent bar */}
        <div
          className="absolute inset-x-0 top-0 h-1.5"
          style={{
            background: "linear-gradient(90deg, #844FC1, #3B86D1, #21BF06)",
          }}
        />

        {/* Logo & welcome */}
        <div className="mb-6 flex flex-col items-center text-center">
          <img
            src="/logo.png"
            alt="MoneyFlow"
            className="mb-3 h-20 w-auto object-contain"
          />
          <h1 className="text-xl font-extrabold text-[#2E334D]">
            {mode === "signin" ? "Welcome back!" : "Create your account"}
          </h1>
          <p className="mt-1 text-xs font-medium text-[#6C7293]">
            {mode === "signin"
              ? "Sign in to access your MoneyFlow dashboard"
              : "Join MoneyFlow to explore smart treasury workflows"}
          </p>
        </div>

        {/* Animated sliding pill tab switcher */}
        {!CLOUD_AUTH && <div className="relative mb-6 grid grid-cols-2 rounded-2xl bg-[#F3ECFA] p-1">
          <div
            className={`absolute inset-y-1 w-[calc(50%-4px)] rounded-xl bg-white shadow-sm transition-all duration-300 ease-out ${
              mode === "signin" ? "left-1" : "left-[calc(50%+3px)]"
            }`}
          />
          <button
            type="button"
            onClick={() => switchMode("signin")}
            className={`relative z-10 rounded-xl py-2 text-xs font-bold transition-colors duration-200 ${
              mode === "signin" ? "text-[#844FC1]" : "text-[#6C7293] hover:text-[#2E334D]"
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => switchMode("signup")}
            className={`relative z-10 rounded-xl py-2 text-xs font-bold transition-colors duration-200 ${
              mode === "signup" ? "text-[#844FC1]" : "text-[#6C7293] hover:text-[#2E334D]"
            }`}
          >
            Sign Up
          </button>
        </div>}

        {/* Form */}
        <form key={mode} onSubmit={handleSubmit} className="space-y-3.5 animate-mf-pop">
          <div>
            <label className="mb-1 block text-xs font-bold text-[#2E334D]">
              {CLOUD_AUTH ? "Email" : mode === "signin" ? "Username or Email" : "Username"}
            </label>
            <div className="relative">
              <UserIcon className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-[#6C7293]" />
              <input
                type="text"
                required
                placeholder={CLOUD_AUTH ? "you@example.com" : mode === "signin" ? "carol_approver" : "your_name"}
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="w-full rounded-xl border border-[#E8E6F2] bg-[#F8F9FA] py-2.5 pr-3 pl-10 text-sm text-[#2E334D] transition-all duration-200 placeholder:text-[#9CA3BD] focus:border-[#844FC1] focus:bg-white focus:ring-4 focus:ring-[#844FC1]/12 focus:outline-none"
              />
            </div>
          </div>

          {mode === "signup" ? (
            <div>
              <label className="mb-1 block text-xs font-bold text-[#2E334D]">Email</label>
              <div className="relative">
                <Mail className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-[#6C7293]" />
                <input
                  type="email"
                  required
                  placeholder="you@example.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full rounded-xl border border-[#E8E6F2] bg-[#F8F9FA] py-2.5 pr-3 pl-10 text-sm text-[#2E334D] transition-all duration-200 placeholder:text-[#9CA3BD] focus:border-[#844FC1] focus:bg-white focus:ring-4 focus:ring-[#844FC1]/12 focus:outline-none"
                />
              </div>
            </div>
          ) : null}

          <div>
            <label className="mb-1 block text-xs font-bold text-[#2E334D]">
              Password {!CLOUD_AUTH && mode === "signin" ? <span className="font-normal text-[#6C7293]">(optional for quick demo)</span> : null}
            </label>
            <div className="relative">
              <Lock className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-[#6C7293]" />
              <input
                type="password"
                required={CLOUD_AUTH || mode === "signup"}
                placeholder={CLOUD_AUTH ? "Enter your password" : mode === "signin" ? "Enter password if registered" : "At least 6 characters"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-xl border border-[#E8E6F2] bg-[#F8F9FA] py-2.5 pr-3 pl-10 text-sm text-[#2E334D] transition-all duration-200 placeholder:text-[#9CA3BD] focus:border-[#844FC1] focus:bg-white focus:ring-4 focus:ring-[#844FC1]/12 focus:outline-none"
              />
            </div>
          </div>

          {mode === "signup" ? (
            <div>
              <label className="mb-1 block text-xs font-bold text-[#2E334D]">
                Confirm Password
              </label>
              <div className="relative">
                <Lock className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-[#6C7293]" />
                <input
                  type="password"
                  required
                  placeholder="Re-enter password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  className="w-full rounded-xl border border-[#E8E6F2] bg-[#F8F9FA] py-2.5 pr-3 pl-10 text-sm text-[#2E334D] transition-all duration-200 placeholder:text-[#9CA3BD] focus:border-[#844FC1] focus:bg-white focus:ring-4 focus:ring-[#844FC1]/12 focus:outline-none"
                />
              </div>
            </div>
          ) : null}

          {!CLOUD_AUTH && <div>
            <label className="mb-1 block text-xs font-bold text-[#2E334D]">Role</label>
            <select
              value={role}
              onChange={(e) => setRole(e.target.value as UserRole)}
              className="w-full rounded-xl border border-[#E8E6F2] bg-[#F8F9FA] px-3.5 py-2.5 text-sm font-medium text-[#2E334D] transition-all duration-200 focus:border-[#844FC1] focus:bg-white focus:ring-4 focus:ring-[#844FC1]/12 focus:outline-none"
            >
              <option value="treasury_analyst">Treasury Analyst</option>
              <option value="treasury_approver">Treasury Approver</option>
              <option value="auditor">Auditor (Read-Only)</option>
              <option value="admin">Administrator</option>
            </select>
          </div>}

          {error ? (
            <p className="rounded-xl border border-[#F8CBD2] bg-[#FEF0F2] px-3.5 py-2 text-xs font-semibold text-[#D1354C] animate-mf-pop">
              {error}
            </p>
          ) : null}

          <button
            type="submit"
            disabled={loading}
            className="mt-2 flex w-full items-center justify-center gap-2 rounded-xl bg-[#844FC1] py-3 text-sm font-bold text-white shadow-pill transition-all duration-200 hover:scale-[1.01] hover:bg-[#6B3AA6] active:scale-[0.98] disabled:opacity-60"
          >
            <span>
              {loading
                ? mode === "signin"
                  ? "Signing in…"
                  : "Creating account…"
                : mode === "signin"
                ? "Sign In to MoneyFlow"
                : "Create Account"}
            </span>
            {!loading ? <ArrowRight className="h-4 w-4" /> : null}
          </button>
        </form>

        <div className="mt-5 flex items-center justify-center gap-1.5 text-[11px] font-medium text-[#6C7293]">
          <ShieldCheck className="h-3.5 w-3.5 text-[#21BF06]" />
          <span>Protected by server-side FastAPI JWT &amp; RBAC</span>
        </div>
      </div>
    </div>
  );
}
