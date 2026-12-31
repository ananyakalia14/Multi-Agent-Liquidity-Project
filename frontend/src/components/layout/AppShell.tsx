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
  Scale,
  Settings,
  ShieldCheck,
  User,
  Workflow,
} from "lucide-react";
import { Sidebar, SidebarBody, SidebarLink } from "@/components/ui/sidebar";
import { useAuth } from "@/lib/auth/AuthContext";
import { fetchEntities } from "@/lib/api";
import type { Entity } from "@/types";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Overview", icon: BarChart3 },
  { href: "/studio", label: "Decision Studio", icon: Scale },
  { href: "/liquidity", label: "Liquidity Intelligence", icon: Landmark },
  { href: "/stress", label: "Stress Intelligence", icon: Activity },
  { href: "/funding", label: "Funding Optimisation", icon: Layers },
  { href: "/treasury", label: "Treasury Actions", icon: ClipboardCheck },
  { href: "/workflows", label: "Workflow Monitoring", icon: Workflow },
  { href: "/audit", label: "Audit & Governance", icon: FileSearch },
  { href: "/governance", label: "Value & Governance", icon: ShieldCheck },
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
      <div className="flex min-h-screen items-center justify-center bg-[#F7F8FA]">
        <div className="flex items-center gap-2 rounded-lg border border-[#E4E7EC] bg-white px-4 py-2.5 text-xs font-medium text-[#344054] shadow-soft">
          <span className="h-2 w-2 animate-pulse rounded-full bg-[#5B2D90]" />
          Redirecting to Sign In…
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-screen w-full flex-col overflow-hidden bg-[#F7F8FA] text-[#101828] md:flex-row">
      {/* Collapsible institutional sidebar */}
      <Sidebar open={open} setOpen={setOpen}>
        <SidebarBody className="justify-between gap-4">
          <div className="flex flex-1 flex-col overflow-x-hidden overflow-y-auto">
            <Link
              href="/dashboard"
              title="MoneyFlow Overview"
              className="flex h-12 items-center justify-center border-b border-[#E4E7EC] pb-3"
            >
              {open ? (
                <motion.img
                  key="full-logo"
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  transition={{ duration: 0.16 }}
                  src="/logo.png"
                  alt="MoneyFlow"
                  className="h-9 w-auto object-contain"
                />
              ) : (
                <motion.img
                  key="mark-logo"
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  transition={{ duration: 0.16 }}
                  src="/logo-mark.png"
                  alt="MoneyFlow"
                  className="h-7 w-auto object-contain"
                />
              )}
            </Link>

            <nav className="mt-4 flex flex-col gap-0.5" aria-label="Main navigation">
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
                      icon: <Icon className="h-[18px] w-[18px] flex-shrink-0" />,
                    }}
                  />
                );
              })}
            </nav>
          </div>

          <div className="flex flex-col gap-2 border-t border-[#E4E7EC] pt-3">
            {session.role === "admin" ? (
              <SidebarLink
                active={pathname.startsWith("/settings/llm")}
                onClick={() => setOpen(false)}
                link={{
                  label: "LLM Settings",
                  href: "/settings/llm",
                  icon: <Settings className="h-[18px] w-[18px] flex-shrink-0" />,
                }}
              />
            ) : null}

            <div
              title={!open ? `${session.username} (${session.role.replaceAll("_", " ")})` : undefined}
              className={`flex items-center gap-2.5 rounded-lg border border-[#E4E7EC] bg-[#F9FAFB] p-2 ${
                open ? "justify-start" : "justify-center"
              }`}
            >
              <div className="flex h-7 w-7 flex-shrink-0 items-center justify-center rounded-md bg-[#F5F1FA] text-[#5B2D90]">
                <User className="h-3.5 w-3.5" />
              </div>
              {open ? (
                <div className="min-w-0">
                  <p className="truncate text-xs font-semibold text-[#101828]">
                    {session.username}
                  </p>
                  <p className="truncate text-[10px] font-medium uppercase tracking-wider text-[#667085]">
                    {session.role.replaceAll("_", " ")}
                  </p>
                </div>
              ) : null}
            </div>

            <button
              type="button"
              title="Sign Out"
              onClick={() => {
                logout();
                router.replace("/login");
              }}
              className="flex items-center justify-center gap-2 rounded-lg border border-[#E4E7EC] bg-white px-2.5 py-2 text-xs font-medium text-[#475467] transition-colors duration-150 hover:border-[#FECDCA] hover:bg-[#FEF3F2] hover:text-[#B42318]"
            >
              <LogOut className="h-3.5 w-3.5 flex-shrink-0" />
              {open ? <span>Sign Out</span> : null}
            </button>
          </div>
        </SidebarBody>
      </Sidebar>

      {/* Main content area */}
      <div className="flex min-h-0 min-w-0 flex-1 flex-col overflow-y-auto overflow-x-hidden">
        <header className="sticky top-0 z-20 flex flex-wrap items-center justify-between gap-3 border-b border-[#E4E7EC] bg-white px-4 py-3.5 sm:px-6">
          <div className="min-w-0">
            <p className="text-[11px] font-medium text-[#667085]">{breadcrumb}</p>
            <h1 className="truncate text-lg font-semibold tracking-tight text-[#101828]">
              {title}
            </h1>
          </div>

          <div className="flex items-center gap-2.5">
            <label className="flex items-center gap-2 text-xs font-medium text-[#667085]">
              <span className="hidden sm:inline">Entity</span>
              <select
                value={selectedEntityId}
                onChange={(e) => setSelectedEntityId(e.target.value)}
                className="mf-select"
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

        <main className="mx-auto w-full max-w-[1600px] flex-1 p-4 sm:p-6 animate-mf-fade-up">
          {children}
        </main>
      </div>
    </div>
  );
}
