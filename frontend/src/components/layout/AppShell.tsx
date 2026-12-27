"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  Building2,
  ClipboardCheck,
  FileSearch,
  Landmark,
  Layers,
  LogOut,
  Settings,
  ShieldAlert,
  User,
  Workflow,
} from "lucide-react";
import { useAuth } from "@/lib/auth/AuthContext";
import { fetchEntities } from "@/lib/api";
import type { Entity } from "@/types";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Overview", icon: BarChart3 },
  { href: "/liquidity", label: "Liquidity Intelligence", icon: Landmark },
  { href: "/stress", label: "Stress Intelligence", icon: Activity },
  { href: "/funding", label: "Funding Optimisation", icon: Layers },
  { href: "/treasury", label: "Treasury Action Centre", icon: ClipboardCheck },
  { href: "/workflows", label: "Workflow Monitoring", icon: Workflow },
  { href: "/audit", label: "Audit & Governance", icon: FileSearch },
];

export function AppShell({
  title,
  breadcrumb,
  children,
}: {
  title: string;
  breadcrumb: string;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const { session, selectedEntityId, setSelectedEntityId, logout } = useAuth();
  const [entities, setEntities] = useState<Entity[]>([]);

  useEffect(() => {
    fetchEntities()
      .then((rows) => {
        setEntities(rows);
        if (rows.length > 0 && !rows.some((e) => e.entity_id === selectedEntityId)) {
          setSelectedEntityId(rows[0].entity_id);
        }
      })
      .catch(() => setEntities([]));
  }, [selectedEntityId, setSelectedEntityId]);

  return (
    <div className="flex min-h-screen bg-[#F5F7FA] text-[#1E293B]">
      {/* Fixed dark navy sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 flex w-64 flex-col bg-[#14243A] text-slate-200">
        <div className="flex items-center gap-2.5 border-b border-[#1E3350] bg-[#0D1929] px-5 py-4">
          <div className="flex h-8 w-8 items-center justify-center rounded bg-[#1E3350] text-white">
            <Building2 className="h-4 w-4" />
          </div>
          <div>
            <p className="text-sm font-semibold tracking-tight text-white">LiquidityOS</p>
            <p className="text-[11px] text-slate-400">Treasury Intelligence</p>
          </div>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href || pathname.startsWith(item.href + "/");
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-3 rounded px-3 py-2 text-sm transition-colors ${
                  active
                    ? "bg-[#1E3350] font-medium text-white"
                    : "text-slate-300 hover:bg-[#1E3350]/60 hover:text-white"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-[#1E3350] px-4 py-3 text-xs">
          {session?.role === "admin" ? (
            <Link
              href="/settings/llm"
              className="mb-2 flex w-full items-center gap-2 rounded px-2.5 py-1.5 text-slate-300 hover:bg-[#1E3350] hover:text-white"
            >
              <Settings className="h-3.5 w-3.5" />
              LLM Settings
            </Link>
          ) : null}
          <div className="mb-3 flex items-center gap-2 rounded bg-[#0D1929] px-2.5 py-2">
            <User className="h-3.5 w-3.5 text-slate-400" />
            <div className="min-w-0">
              <p className="truncate font-medium text-white">
                {session ? session.username : "Guest (Read-Only)"}
              </p>
              <p className="truncate text-[10px] uppercase tracking-wider text-slate-400">
                {session ? session.role.replaceAll("_", " ") : "Sign in for approvals"}
              </p>
            </div>
          </div>
          {session ? (
            <button
              onClick={() => {
                logout();
                router.push("/login");
              }}
              className="flex w-full items-center gap-2 rounded px-2.5 py-1.5 text-slate-300 hover:bg-[#1E3350] hover:text-white"
            >
              <LogOut className="h-3.5 w-3.5" />
              Logout
            </button>
          ) : (
            <Link
              href="/login"
              className="flex w-full items-center justify-center rounded bg-[#1E3350] px-2.5 py-1.5 font-medium text-white hover:bg-[#274166]"
            >
              Sign In (JWT)
            </Link>
          )}
        </div>
      </aside>

      {/* Main content area */}
      <div className="flex flex-1 flex-col pl-64">
        {/* Persistent synthetic data banner */}
        <div className="flex items-center justify-between border-b border-[#EFE0B9] bg-[#FDF8EE] px-6 py-1.5 text-xs font-medium text-[#9A6712]">
          <span className="flex items-center gap-1.5">
            <ShieldAlert className="h-3.5 w-3.5" />
            SYNTHETIC DATA ENVIRONMENT — All displayed banking records are synthetic; live execution is disabled.
          </span>
          <span className="uppercase tracking-wider">Simulation Only</span>
        </div>

        {/* Top header */}
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-[#E3E8EF] bg-white px-6 py-4">
          <div>
            <p className="text-xs text-[#64748B]">{breadcrumb}</p>
            <h1 className="text-lg font-semibold text-[#1E293B]">{title}</h1>
          </div>

          <div className="flex items-center gap-3">
            <label className="flex items-center gap-2 text-xs text-[#64748B]">
              <span>Entity</span>
              <select
                value={selectedEntityId}
                onChange={(e) => setSelectedEntityId(e.target.value)}
                className="rounded border border-[#E3E8EF] bg-white px-2.5 py-1.5 text-xs font-medium text-[#1E293B]"
              >
                {entities.length > 0 ? (
                  entities.map((ent) => (
                    <option key={ent.entity_id} value={ent.entity_id}>
                      {ent.entity_id} ({ent.base_currency})
                    </option>
                  ))
                ) : (
                  <option value={selectedEntityId}>{selectedEntityId}</option>
                )}
              </select>
            </label>
          </div>
        </header>

        <main className="flex-1 p-6">{children}</main>
      </div>
    </div>
  );
}
