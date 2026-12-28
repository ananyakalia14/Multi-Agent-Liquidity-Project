"use client";

import { useEffect, useState } from "react";

export function MoneyFlowPreloader() {
  const [phase, setPhase] = useState<"visible" | "fading" | "hidden">("visible");

  useEffect(() => {
    const fadeTimer = window.setTimeout(() => setPhase("fading"), 1550);
    const hideTimer = window.setTimeout(() => setPhase("hidden"), 2050);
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
      className={`fixed inset-0 z-[100] flex items-center justify-center overflow-hidden bg-[#F8F9FA] transition-all duration-500 ease-out ${
        phase === "fading"
          ? "pointer-events-none scale-105 opacity-0"
          : "scale-100 opacity-100"
      }`}
    >
      {/* Perfectly centered ambient aura */}
      <div
        className="pointer-events-none absolute h-[420px] w-[420px] rounded-full opacity-25 blur-3xl"
        style={{
          background:
            "radial-gradient(circle, rgba(132,79,193,0.45) 0%, rgba(59,134,209,0.22) 48%, rgba(33,191,6,0.18) 78%, transparent 100%)",
        }}
      />

      {/* Centered choreography stage */}
      <div className="relative flex w-64 flex-col items-center justify-center">
        {/* Coin mark + perfectly concentric pulse ring + flowing speed trails */}
        <div className="relative flex h-32 w-full items-center justify-center">
          {/* Flowing horizontal speed capsules behind coin */}
          <div className="pointer-events-none absolute inset-x-0 top-1/2 flex h-24 w-full -translate-y-1/2 flex-col justify-between overflow-hidden py-1 opacity-70">
            <span className="h-1.5 w-14 rounded-full bg-gradient-to-r from-transparent via-[#844FC1] to-[#3B86D1] animate-mf-stream-1" />
            <span className="h-1.5 w-20 rounded-full bg-gradient-to-r from-transparent via-[#21BF06] to-[#3B86D1] animate-mf-stream-2" />
            <span className="h-1 w-12 rounded-full bg-gradient-to-r from-transparent via-[#3B86D1] to-[#844FC1] animate-mf-stream-3" />
            <span className="h-1.5 w-16 rounded-full bg-gradient-to-r from-transparent via-[#844FC1] to-[#21BF06] animate-mf-stream-4" />
          </div>

          {/* Concentric pulse ripple */}
          <div className="pointer-events-none absolute h-28 w-28 rounded-full border-2 border-[#844FC1]/30 animate-mf-ring-pulse" />

          {/* Perfectly concentric orbiting accent dots */}
          <div className="pointer-events-none absolute h-32 w-32 animate-mf-orbit">
            <span className="absolute top-0 left-1/2 h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-[#844FC1] shadow-[0_0_10px_rgba(132,79,193,0.6)]" />
            <span className="absolute bottom-0 left-1/2 h-2 w-2 -translate-x-1/2 translate-y-1/2 rounded-full bg-[#3B86D1] shadow-[0_0_10px_rgba(59,134,209,0.6)]" />
          </div>

          {/* Actual MoneyFlow flying coin mark — arrives with smooth momentum */}
          <img
            src="/logo-mark.png"
            alt=""
            className="relative z-10 h-20 w-auto select-none object-contain drop-shadow-[0_10px_22px_rgba(33,191,6,0.22)] animate-mf-coin-arrive"
          />
        </div>

        {/* Actual MoneyFlow wordmark — perfectly aligned beneath the coin */}
        <img
          src="/logo-wordmark.png"
          alt="MoneyFlow"
          className="mt-4 h-7 w-auto select-none object-contain animate-mf-word-reveal"
        />

        {/* Sleek single gradient progress sweep */}
        <div className="mt-5 h-1 w-36 overflow-hidden rounded-full bg-[#E8E6F2]">
          <div
            className="h-full w-full rounded-full animate-mf-fill-bar"
            style={{
              background: "linear-gradient(90deg, #844FC1 0%, #3B86D1 50%, #21BF06 100%)",
            }}
          />
        </div>
      </div>
    </div>
  );
}
