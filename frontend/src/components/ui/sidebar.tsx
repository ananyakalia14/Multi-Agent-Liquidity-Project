"use client";

import { cn } from "@/lib/utils";
import Link, { LinkProps } from "next/link";
import React, { useState, createContext, useContext } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Menu, X } from "lucide-react";

interface Links {
  label: string;
  href: string;
  icon: React.JSX.Element | ReactNode;
}

type ReactNode = React.ReactNode;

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
        "hidden h-screen flex-shrink-0 border-r border-[#E4E7EC] bg-white px-2.5 py-4 md:sticky md:top-0 md:flex md:flex-col",
        className
      )}
      initial={false}
      animate={{
        width: animate ? (open ? "244px" : "68px") : "244px",
      }}
      transition={{
        duration: 0.22,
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
        "flex h-14 w-full flex-row items-center justify-between border-b border-[#E4E7EC] bg-white px-4 py-3 md:hidden"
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
        className="rounded-lg border border-[#E4E7EC] p-2 text-[#344054] transition-colors hover:bg-[#F9FAFB]"
      >
        <Menu className="h-4 w-4" />
      </button>
      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ x: "-100%", opacity: 0 }}
            animate={{ x: 0, opacity: 1 }}
            exit={{ x: "-100%", opacity: 0 }}
            transition={{
              duration: 0.22,
              ease: [0.22, 1, 0.36, 1],
            }}
            className={cn(
              "fixed inset-0 z-[100] flex h-full w-full flex-col justify-between bg-white p-5",
              className
            )}
          >
            <button
              type="button"
              aria-label="Close navigation menu"
              className="absolute top-4 right-4 z-50 rounded-lg border border-[#E4E7EC] p-2 text-[#344054] transition-colors hover:bg-[#F9FAFB]"
              onClick={() => setOpen(false)}
            >
              <X className="h-4 w-4" />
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
      title={!open && animate ? link.label : undefined}
      className={cn(
        "group/sidebar relative flex items-center justify-start gap-2.5 rounded-md px-2.5 py-2 text-[13px] font-medium transition-colors duration-150",
        active
          ? "bg-[#F5F1FA] font-semibold text-[#5B2D90]"
          : "text-[#475467] hover:bg-[#F9FAFB] hover:text-[#101828]",
        !open && animate ? "md:justify-center md:px-0" : "",
        className
      )}
      {...props}
    >
      {active ? (
        <span className="absolute top-1.5 bottom-1.5 left-0 w-[3px] rounded-r bg-[#5B2D90]" />
      ) : null}
      <span
        className={cn(
          "flex h-5 w-5 flex-shrink-0 items-center justify-center",
          active ? "text-[#5B2D90]" : "text-[#667085] group-hover/sidebar:text-[#344054]"
        )}
      >
        {link.icon}
      </span>
      <motion.span
        initial={false}
        animate={{
          display: animate ? (open ? "inline-block" : "none") : "inline-block",
          opacity: animate ? (open ? 1 : 0) : 1,
        }}
        transition={{ duration: 0.14 }}
        className="!m-0 inline-block whitespace-pre !p-0 text-current"
      >
        {link.label}
      </motion.span>
    </Link>
  );
};
