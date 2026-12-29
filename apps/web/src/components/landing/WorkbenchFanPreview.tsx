"use client";

import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { ArrowUpRight, CheckCircle2, FileCode2, GitBranch, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef } from "react";
import type { ThemeMode } from "@/context/theme";

gsap.registerPlugin(ScrollTrigger);

/**
 * Premotio-signature "editor framed behind fanned cards":
 * crisp live-styled PathFinder Workbench mockup surrounded by 4 floating proof cards
 * that fan outward smoothly with scroll depth.
 */
export function WorkbenchFanPreview({ theme }: { theme: ThemeMode }) {
  const isDark = theme === "dark";
  const wrapRef = useRef<HTMLElement>(null);

  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (prefersReduced) return;

    const ctx = gsap.context(() => {
      const fanCards = el.querySelectorAll<HTMLDivElement>("[data-fan-card]");
      fanCards.forEach((card) => {
        const tx = Number(card.dataset.tx ?? 0);
        const ty = Number(card.dataset.ty ?? 0);
        const rot = Number(card.dataset.rot ?? 0);
        gsap.fromTo(
          card,
          { x: tx * 0.25, y: ty * 0.25, rotate: rot * 0.35, opacity: 0.55 },
          {
            x: tx,
            y: ty,
            rotate: rot,
            opacity: 1,
            ease: "none",
            scrollTrigger: {
              trigger: el,
              start: "top 82%",
              end: "bottom 28%",
              scrub: 0.55,
            },
          },
        );
      });

      gsap.fromTo(
        el.querySelector("[data-editor-frame]"),
        { y: 42, scale: 0.94 },
        {
          y: 0,
          scale: 1,
          ease: "none",
          scrollTrigger: {
            trigger: el,
            start: "top 85%",
            end: "center 52%",
            scrub: 0.5,
          },
        },
      );
    }, el);

    return () => ctx.revert();
  }, []);

  const cardBase = isDark
    ? "border-white/14 bg-[#202126]/92 text-white shadow-[0_24px_60px_rgba(0,0,0,0.45)]"
    : "border-black/12 bg-white/95 text-[#0d0d10] shadow-[0_24px_60px_-16px_rgba(0,0,0,0.22)]";

  return (
    <section
      ref={wrapRef}
      className={`relative overflow-hidden py-28 sm:py-40 px-6 md:px-14 lg:px-20 border-t transition-colors duration-300 ${
        isDark ? "bg-[#18191c] text-white border-white/10" : "bg-[#f4f4f5] text-[#0d0d10] border-black/10"
      }`}
    >
      <div className="mx-auto max-w-6xl text-center mb-16">
        <p className={`font-mono-tech text-[11px] uppercase tracking-[0.22em] mb-4 ${isDark ? "text-white/45" : "text-black/45"}`}>
          Inside The Workbench
        </p>
        <h2 className="text-4xl sm:text-5xl lg:text-6xl font-semibold tracking-[-0.038em] leading-[0.98]">
          One calm console.
          <br />
          <span className={isDark ? "text-white/40" : "text-black/35"}>Four proof layers live.</span>
        </h2>
      </div>

      <div className="relative mx-auto max-w-5xl py-10">
        {/* Left-top fanned card */}
        <div
          data-fan-card
          data-tx="-62"
          data-ty="-22"
          data-rot="-7"
          className={`hidden xl:block absolute -left-20 top-20 z-20 w-52 rounded-2xl border p-4 backdrop-blur-md ${cardBase}`}
        >
          <div className="flex items-center justify-between font-mono-tech text-[10px] opacity-55 mb-2">
            <span>BLUEPRINT</span>
            <GitBranch className="h-3.5 w-3.5" />
          </div>
          <div className="text-sm font-semibold">400 files profiled</div>
          <div className="mt-1 font-mono-tech text-[11px] opacity-60">rust-pyo3-v2 · 18.4 ms</div>
        </div>

        {/* Right-top fanned card */}
        <div
          data-fan-card
          data-tx="62"
          data-ty="-18"
          data-rot="6"
          className={`hidden xl:block absolute -right-20 top-20 z-20 w-52 rounded-2xl border p-4 backdrop-blur-md ${cardBase}`}
        >
          <div className="flex items-center justify-between font-mono-tech text-[10px] opacity-55 mb-2">
            <span>GROUNDING AUDIT</span>
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-500" />
          </div>
          <div className="text-2xl font-semibold tabular-nums">0.94</div>
          <div className="mt-0.5 font-mono-tech text-[11px] text-emerald-500">Cache gate PASSED</div>
        </div>

        {/* Left-bottom fanned card */}
        <div
          data-fan-card
          data-tx="-56"
          data-ty="20"
          data-rot="5"
          className={`hidden xl:block absolute -left-16 bottom-8 z-20 w-52 rounded-2xl border p-4 backdrop-blur-md ${cardBase}`}
        >
          <div className="font-mono-tech text-[10px] opacity-55 mb-1.5">DEEP GAPS MERGED</div>
          <div className="text-sm font-semibold">2 semantic · 1 dropped</div>
          <div className="mt-1 font-mono-tech text-[10px] text-amber-500">ungrounded refs stripped</div>
        </div>

        {/* Right-bottom fanned card */}
        <div
          data-fan-card
          data-tx="56"
          data-ty="22"
          data-rot="-5"
          className={`hidden xl:block absolute -right-16 bottom-10 z-20 w-52 rounded-2xl border p-4 backdrop-blur-md ${cardBase}`}
        >
          <div className="flex items-center justify-between font-mono-tech text-[10px] opacity-55 mb-1.5">
            <span>EXPORTS</span>
            <FileCode2 className="h-3.5 w-3.5" />
          </div>
          <div className="text-sm font-semibold">PDF · BibTeX · SSE</div>
          <div className="mt-1 font-mono-tech text-[11px] opacity-60">RAM-only secret headers</div>
        </div>

        {/* Central Workbench Frame */}
        <div
          data-editor-frame
          className={`relative z-10 overflow-hidden rounded-[28px] border shadow-[0_38px_100px_-28px_rgba(0,0,0,0.45)] ${
            isDark ? "border-white/14 bg-[#121316]" : "border-black/12 bg-[#0a0a0e] text-white"
          }`}
        >
          {/* Window chrome */}
          <div className="flex items-center justify-between border-b border-white/10 px-5 py-3.5">
            <div className="flex items-center gap-2">
              <span className="h-2.5 w-2.5 rounded-full bg-white/20" />
              <span className="h-2.5 w-2.5 rounded-full bg-white/20" />
              <span className="h-2.5 w-2.5 rounded-full bg-white/20" />
              <span className="ml-3 font-mono-tech text-[11px] text-white/45">
                pathfinder / workbench · live SSE stream
              </span>
            </div>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/15 border border-emerald-400/25 px-2.5 py-0.5 font-mono-tech text-[10px] text-emerald-300">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse" />
              HIT_REFINE
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-12 min-h-[340px]">
            {/* Sidebar trace */}
            <div className="md:col-span-4 border-b md:border-b-0 md:border-r border-white/10 p-5 space-y-2.5 font-mono-tech text-[11px]">
              <div className="text-[10px] uppercase tracking-[0.2em] text-white/40 mb-3">
                Execution Trace
              </div>
              {[
                { ev: "repo_profiled", meta: "18.4 ms · rust", ok: true },
                { ev: "cache_checked", meta: "HIT_REFINE · Δ2", ok: true },
                { ev: "rag_retrieved", meta: "balanced · k=60", ok: true },
                { ev: "gap_matrix_built", meta: "4 gaps · 3 docs", ok: true },
                { ev: "deep_gaps_merged", meta: "+2 verified", ok: true },
                { ev: "grounding_verified", meta: "score 0.94", ok: true },
              ].map((step) => (
                <div
                  key={step.ev}
                  className="flex items-center justify-between rounded-lg border border-white/8 bg-white/[0.03] px-3 py-2"
                >
                  <span className="flex items-center gap-2 text-white/85">
                    <CheckCircle2 className="h-3 w-3 text-emerald-400 shrink-0" />
                    {step.ev}
                  </span>
                  <span className="text-[10px] text-white/40">{step.meta}</span>
                </div>
              ))}
            </div>

            {/* Report panel */}
            <div className="md:col-span-8 p-6 flex flex-col justify-between gap-6">
              <div className="space-y-4">
                <div className="font-mono-tech text-[10px] uppercase tracking-[0.2em] text-white/40">
                  Gap Matrix &amp; Bridge Path · Paper ↔ Repo
                </div>
                <h3 className="text-xl sm:text-2xl font-semibold tracking-[-0.025em] text-white">
                  Missing boundary-condition check between solver &amp; paper Eq. (4)
                </h3>
                <p className="text-sm leading-relaxed text-white/55">
                  Both uploaded papers were represented via balanced RRF retrieval. Deterministic matching caught the stack delta while the verified LLM pass flagged an unimplemented assumption — backed by exact line citations.
                </p>

                <div className="flex flex-wrap gap-2 pt-1 font-mono-tech text-[11px]">
                  <span className="rounded-full border border-emerald-400/25 bg-emerald-500/10 px-3 py-1 text-emerald-300">
                    [paper_a.pdf · p.4]
                  </span>
                  <span className="rounded-full border border-sky-400/25 bg-sky-500/10 px-3 py-1 text-sky-300">
                    app/solver.py
                  </span>
                  <span className="rounded-full border border-amber-400/25 bg-amber-500/10 px-3 py-1 text-amber-300">
                    origin: llm_verified
                  </span>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-4 border-t border-white/10 pt-4">
                <span className="font-mono-tech text-[11px] text-white/45">
                  M6c + M6d ships the live interactive version here
                </span>
                <Link
                  href="/workbench"
                  className="inline-flex items-center gap-1.5 rounded-full bg-white px-4 py-2 text-xs font-medium text-black hover:bg-white/90 transition"
                >
                  <span>Open /workbench</span>
                  <ArrowUpRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
