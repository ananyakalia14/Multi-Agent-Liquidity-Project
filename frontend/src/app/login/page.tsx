"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Building2, ShieldAlert } from "lucide-react";
import { useAuth } from "@/lib/auth/AuthContext";
import type { UserRole } from "@/types";

export default function LoginPage() {
  const router = useRouter();
  const { login } = useAuth();
  const [username, setUsername] = useState("carol_approver");
  const [role, setRole] = useState<UserRole>("treasury_approver");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await login(username.trim(), role);
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-[#F5F7FA] px-4">
      <div className="mb-4 flex items-center gap-2 rounded border border-[#EFE0B9] bg-[#FDF8EE] px-3 py-1.5 text-xs font-medium text-[#9A6712]">
        <ShieldAlert className="h-3.5 w-3.5" />
        SYNTHETIC DATA ENVIRONMENT — Dev JWT Authentication
      </div>

      <div className="w-full max-w-md rounded-md border border-[#E3E8EF] bg-white p-8 shadow-sm">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded bg-[#14243A] text-white">
            <Building2 className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-lg font-semibold text-[#1E293B]">LiquidityOS</h1>
            <p className="text-xs text-[#64748B]">Enterprise Treasury Operations Sign In</p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="mb-1 block text-xs font-medium text-[#1E293B]">Username</label>
            <input
              type="text"
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full rounded border border-[#E3E8EF] px-3 py-2 text-sm text-[#1E293B] focus:border-[#14243A] focus:outline-none"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-[#1E293B]">Role</label>
            <select
              value={role}
              onChange={(e) => setRole(e.target.value as UserRole)}
              className="w-full rounded border border-[#E3E8EF] bg-white px-3 py-2 text-sm text-[#1E293B] focus:border-[#14243A] focus:outline-none"
            >
              <option value="treasury_analyst">Treasury Analyst</option>
              <option value="treasury_approver">Treasury Approver</option>
              <option value="auditor">Auditor (Read-Only)</option>
              <option value="admin">Administrator</option>
            </select>
          </div>

          {error ? (
            <p className="rounded border border-[#F3CACA] bg-[#FDF2F2] px-3 py-2 text-xs text-[#C54848]">
              {error}
            </p>
          ) : null}

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded bg-[#14243A] py-2.5 text-sm font-medium text-white hover:bg-[#1E3350] disabled:opacity-60"
          >
            {loading ? "Signing in…" : "Sign In"}
          </button>
        </form>

        <p className="mt-5 text-center text-[11px] text-[#64748B]">
          Role permissions & separation of duties are enforced server-side by FastAPI.
        </p>
      </div>
    </div>
  );
}
