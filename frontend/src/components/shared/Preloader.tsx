"use client";

import { useEffect, useState } from "react";

export function MoneyFlowPreloader() {
  const [phase, setPhase] = useState<"visible" | "fading" | "hidden">("visible");

  useEffect(() => {
    const fadeTimer = window.setTimeout(() => setPhase("fading"), 1250);
    const hideTimer = window.setTimeout(() => setPhase("hidden"), 1700);
    return () => {
      window.clearTimeout(fadeTimer);
      window.clearTimeout(hideTimer);
    };
  }, []);

  if (phase === "hidden") return null;

  return (
    <div
      role="status"
      aria-label="Loading MoneyFlow"
      className={`fixed inset-0 z-[100] flex items-center justify-center overflow-hidden bg-[#F7F8FA] transition-opacity duration-400 ease-out ${
        phase === "fading" ? "pointer-events-none opacity-0" : "opacity-100"
      }`}
    >
      <div className="relative flex w-64 flex-col items-center justify-center">
        <div className="relative flex h-28 w-full items-center justify-center">
          <div className="pointer-events-none absolute inset-x-0 top-1/2 flex h-20 w-full -translate-y-1/2 flex-col justify-between overflow-hidden py-1 opacity-55">
            <span className="h-1 w-14 rounded-full bg-gradient-to-r from-transparent via-[#5B2D90] to-[#7C4DBA] animate-mf-stream-1" />
            <span className="h-1 w-20 rounded-full bg-gradient-to-r from-transparent via-[#0E8A5E] to-[#2E6DA4] animate-mf-stream-2" />
            <span className="h-1 w-12 rounded-full bg-gradient-to-r from-transparent via-[#2E6DA4] to-[#5B2D90] animate-mf-stream-3" />
            <span className="h-1 w-16 rounded-full bg-gradient-to-r from-transparent via-[#5B2D90] to-[#0E8A5E] animate-mf-stream-4" />
          </div>

          <div className="pointer-events-none absolute h-24 w-24 rounded-full border border-[#5B2D90]/25 animate-mf-ring-pulse" />

          <img
            src="/logo-mark.png"
            alt=""
            className="relative z-10 h-16 w-auto select-none object-contain animate-mf-coin-arrive"
          />
        </div>

        <img
          src="/logo-wordmark.png"
          alt="MoneyFlow"
          className="mt-3 h-6 w-auto select-none object-contain animate-mf-word-reveal"
        />

        <div className="mt-5 h-0.5 w-32 overflow-hidden rounded-full bg-[#E4E7EC]">
          <div
            className="h-full w-full rounded-full animate-mf-fill-bar"
            style={{
              background: "linear-gradient(90deg, #5B2D90 0%, #2E6DA4 55%, #0E8A5E 100%)",
            }}
          />
        </div>
      </div>
    </div>
  );
}
