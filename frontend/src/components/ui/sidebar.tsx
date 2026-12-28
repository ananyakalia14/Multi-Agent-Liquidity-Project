"use client";

import { cn } from "@/lib/utils";
import Link, { LinkProps } from "next/link";
import React, { useState, createContext, useContext } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Menu, X } from "lucide-react";

interface Links {
  label: string;
  href: string;
  icon: React.JSX.Element | React.ReactNode;
}

interface SidebarContextProps {
  open: boolean;
  setOpen: React.Dispatch<React.SetStateAction<boolean>>;
  animate: boolean;
}

const SidebarContext = createContext<SidebarContextProps | undefined>(undefined);

export const useSidebar = () => {
  const context = useContext(SidebarContext);
  if (!context) {
    throw new Error("useSidebar must be used within a SidebarProvider");
  }
  return context;
};

export const SidebarProvider = ({
  children,
  open: openProp,
  setOpen: setOpenProp,
  animate = true,
}: {
  children: React.ReactNode;
  open?: boolean;
  setOpen?: React.Dispatch<React.SetStateAction<boolean>>;
  animate?: boolean;
}) => {
  const [openState, setOpenState] = useState(false);

  const open = openProp !== undefined ? openProp : openState;
  const setOpen = setOpenProp !== undefined ? setOpenProp : setOpenState;

  return (
    <SidebarContext.Provider value={{ open, setOpen, animate }}>
      {children}
    </SidebarContext.Provider>
  );
};

export const Sidebar = ({
  children,
  open,
  setOpen,
  animate,
}: {
  children: React.ReactNode;
  open?: boolean;
  setOpen?: React.Dispatch<React.SetStateAction<boolean>>;
  animate?: boolean;
}) => {
  return (
    <SidebarProvider open={open} setOpen={setOpen} animate={animate}>
      {children}
    </SidebarProvider>
  );
};

export const SidebarBody = (props: React.ComponentProps<typeof motion.div>) => {
  return (
    <>
      <DesktopSidebar {...props} />
      <MobileSidebar {...(props as React.ComponentProps<"div">)} />
    </>
  );
};

export const DesktopSidebar = ({
  className,
  children,
  ...props
}: React.ComponentProps<typeof motion.div>) => {
  const { open, setOpen, animate } = useSidebar();
  return (
    <motion.div
      className={cn(
        "hidden h-screen flex-shrink-0 border-r border-[#E8E6F2] bg-white px-3 py-4 shadow-[4px_0_24px_rgba(132,79,193,0.05)] md:sticky md:top-0 md:flex md:flex-col",
        className
      )}
      initial={false}
      animate={{
        width: animate ? (open ? "256px" : "74px") : "256px",
      }}
      transition={{
        duration: 0.28,
        ease: [0.22, 1, 0.36, 1],
      }}
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
      {...props}
    >
      {children}
    </motion.div>
  );
};

export const MobileSidebar = ({
  className,
  children,
  ...props
}: React.ComponentProps<"div">) => {
  const { open, setOpen } = useSidebar();
  return (
    <div
      className={cn(
        "flex h-14 w-full flex-row items-center justify-between border-b border-[#E8E6F2] bg-white px-4 py-3 md:hidden"
      )}
      {...props}
    >
      <Link href="/dashboard" className="flex items-center">
        <img src="/logo.png" alt="MoneyFlow" className="h-8 w-auto object-contain" />
      </Link>
      <button
        type="button"
        aria-label="Open navigation menu"
        onClick={() => setOpen(!open)}
        className="rounded-xl p-2 text-[#6C7293] transition-colors hover:bg-[#F3ECFA] hover:text-[#844FC1]"
      >
        <Menu className="h-5 w-5" />
      </button>
      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ x: "-100%", opacity: 0 }}
            animate={{ x: 0, opacity: 1 }}
            exit={{ x: "-100%", opacity: 0 }}
            transition={{
              duration: 0.28,
              ease: [0.22, 1, 0.36, 1],
            }}
            className={cn(
              "fixed inset-0 z-[100] flex h-full w-full flex-col justify-between bg-white p-6",
              className
            )}
          >
            <button
              type="button"
              aria-label="Close navigation menu"
              className="absolute top-5 right-5 z-50 rounded-xl p-2 text-[#6C7293] transition-colors hover:bg-[#F3ECFA] hover:text-[#844FC1]"
              onClick={() => setOpen(false)}
            >
              <X className="h-5 w-5" />
            </button>
            {children}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};

export const SidebarLink = ({
  link,
  active = false,
  className,
  onClick,
  ...props
}: {
  link: Links;
  active?: boolean;
  className?: string;
  onClick?: () => void;
} & Omit<LinkProps, "href">) => {
  const { open, animate } = useSidebar();
  return (
    <Link
      href={link.href}
      onClick={onClick}
      className={cn(
        "group/sidebar flex items-center justify-start gap-3 rounded-2xl px-3 py-2.5 text-sm font-semibold transition-all duration-200",
        active
          ? "bg-[#844FC1] text-white shadow-pill"
          : "text-[#6C7293] hover:bg-[#F3ECFA] hover:text-[#844FC1]",
        !open && animate ? "md:justify-center md:px-0" : "",
        className
      )}
      {...props}
    >
      <span className="flex h-5 w-5 flex-shrink-0 items-center justify-center">
        {link.icon}
      </span>
      <motion.span
        initial={false}
        animate={{
          display: animate ? (open ? "inline-block" : "none") : "inline-block",
          opacity: animate ? (open ? 1 : 0) : 1,
        }}
        transition={{ duration: 0.18 }}
        className={cn(
          "!m-0 inline-block whitespace-pre !p-0 transition duration-150 group-hover/sidebar:translate-x-0.5",
          active ? "text-white" : "text-current"
        )}
      >
        {link.label}
      </motion.span>
    </Link>
  );
};
