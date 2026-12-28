"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import {
  Activity,
  BarChart3,
  ClipboardCheck,
  FileSearch,
  Landmark,
  Layers,
  LogOut,
  Settings,
  User,
  Workflow,
} from "lucide-react";
import { Sidebar, SidebarBody, SidebarLink } from "@/components/ui/sidebar";
import { useAuth } from "@/lib/auth/AuthContext";
import { fetchEntities } from "@/lib/api";
import type { Entity } from "@/types";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Overview", icon: BarChart3 },
  { href: "/liquidity", label: "Liquidity", icon: Landmark },
  { href: "/stress", label: "Stress Check", icon: Activity },
  { href: "/funding", label: "Funding Plan", icon: Layers },
  { href: "/treasury", label: "Approvals", icon: ClipboardCheck },
  { href: "/workflows", label: "Workflows", icon: Workflow },
  { href: "/audit", label: "Audit Log", icon: FileSearch },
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
  const { session, ready, selectedEntityId, setSelectedEntityId, logout } = useAuth();
  const [entities, setEntities] = useState<Entity[]>([]);
  const [open, setOpen] = useState(false);

  // Strictly enforce Sign In / Sign Up before viewing any dashboard page
  useEffect(() => {
    if (ready && !session) {
      router.replace("/login");
    }
  }, [ready, session, router]);

  useEffect(() => {
    if (!session) return;
    fetchEntities()
      .then((rows) => {
        setEntities(rows);
        if (rows.length > 0 && !rows.some((e) => e.entity_id === selectedEntityId)) {
          setSelectedEntityId(rows[0].entity_id);
        }
      })
      .catch(() => setEntities([]));
  }, [session, selectedEntityId, setSelectedEntityId]);

  if (!ready || !session) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F8F9FA]">
        <div className="flex items-center gap-2 rounded-full border border-[#E8E6F2] bg-white px-5 py-2.5 text-xs font-bold text-[#844FC1] shadow-soft">
          <span className="h-2.5 w-2.5 animate-ping rounded-full bg-[#844FC1]" />
          Redirecting to Sign In…
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen w-full flex-col bg-[#F8F9FA] text-[#2E334D] md:flex-row">
      {/* Collapsible animated hover sidebar (desktop) + slide-out drawer (mobile) */}
      <Sidebar open={open} setOpen={setOpen}>
        <SidebarBody className="justify-between gap-6">
          <div className="flex flex-1 flex-col overflow-x-hidden overflow-y-auto">
            {/* Brand logo swaps smoothly between mark (collapsed) and full lockup (expanded) */}
            <Link
              href="/dashboard"
              className="flex h-14 items-center justify-center py-1 transition-transform duration-200 hover:scale-[1.03]"
            >
              {open ? (
                <motion.img
                  key="full-logo"
                  initial={{ opacity: 0, scale: 0.92 }}
                  animate={{ opacity: 1, scale: 1 }}
                  transition={{ duration: 0.2 }}
                  src="/logo.png"
                  alt="MoneyFlow"
                  className="h-12 w-auto object-contain"
                />
              ) : (
                <motion.img
                  key="mark-logo"
                  initial={{ opacity: 0, scale: 0.85 }}
                  animate={{ opacity: 1, scale: 1 }}
                  transition={{ duration: 0.2 }}
                  src="/logo-mark.png"
                  alt="MoneyFlow"
                  className="h-8 w-auto object-contain"
                />
              )}
            </Link>

            <nav className="mt-6 flex flex-col gap-1.5">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                const active = pathname === item.href || pathname.startsWith(item.href + "/");
                return (
                  <SidebarLink
                    key={item.href}
                    active={active}
                    onClick={() => setOpen(false)}
                    link={{
                      label: item.label,
                      href: item.href,
                      icon: (
                        <Icon
                          className={`h-5 w-5 flex-shrink-0 ${
                            active ? "text-white" : "text-current"
                          }`}
                        />
                      ),
                    }}
                  />
                );
              })}
            </nav>
          </div>

          <div className="flex flex-col gap-2 border-t border-[#E8E6F2] pt-3">
            {session.role === "admin" ? (
              <SidebarLink
                active={pathname.startsWith("/settings/llm")}
                onClick={() => setOpen(false)}
                link={{
                  label: "LLM Settings",
                  href: "/settings/llm",
                  icon: <Settings className="h-5 w-5 flex-shrink-0" />,
                }}
              />
            ) : null}

            {/* User badge */}
            <div
              className={`flex items-center gap-2.5 rounded-2xl border border-[#E8E6F2] bg-[#F8F9FA] p-2 ${
                open ? "justify-start" : "justify-center"
              }`}
            >
              <div className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full bg-[#F3ECFA] text-[#844FC1]">
                <User className="h-4 w-4" />
              </div>
              {open ? (
                <motion.div
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  className="min-w-0"
                >
                  <p className="truncate text-xs font-bold text-[#2E334D]">{session.username}</p>
                  <p className="truncate text-[10px] font-bold uppercase tracking-wider text-[#21BF06]">
                    {session.role.replaceAll("_", " ")}
                  </p>
                </motion.div>
              ) : null}
            </div>

            {/* Sign out button */}
            <button
              type="button"
              onClick={() => {
                logout();
                router.replace("/login");
              }}
              className={`flex items-center gap-2.5 rounded-2xl border border-[#E8E6F2] bg-white px-3 py-2 text-xs font-bold text-[#6C7293] transition-all duration-200 hover:border-[#F8CBD2] hover:bg-[#FEF0F2] hover:text-[#D1354C] active:scale-[0.98] ${
                open ? "justify-center" : "justify-center px-0"
              }`}
              title="Sign Out"
            >
              <LogOut className="h-4 w-4 flex-shrink-0" />
              {open ? <span>Sign Out</span> : null}
            </button>
          </div>
        </SidebarBody>
      </Sidebar>

      {/* Main content area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Clean airy top header */}
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-[#E8E6F2] bg-white/85 px-6 py-4 backdrop-blur-md">
          <div>
            <p className="text-[11px] font-bold uppercase tracking-wider text-[#844FC1]">
              {breadcrumb}
            </p>
            <h1 className="text-xl font-extrabold text-[#2E334D]">{title}</h1>
          </div>

          <div className="flex items-center gap-3">
            <label className="flex items-center gap-2 text-xs font-semibold text-[#6C7293]">
              <span>Entity</span>
              <select
                value={selectedEntityId}
                onChange={(e) => setSelectedEntityId(e.target.value)}
                className="rounded-xl border border-[#E8E6F2] bg-[#F8F9FA] px-3 py-1.5 text-xs font-bold text-[#2E334D] transition-all duration-200 focus:border-[#844FC1] focus:bg-white focus:outline-none"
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

        <main className="flex-1 p-4 sm:p-6 animate-mf-fade-up">{children}</main>
      </div>
    </div>
  );
}
