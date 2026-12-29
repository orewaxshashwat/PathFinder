"use client";

import { motion } from "framer-motion";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { ArrowRight, CheckCircle2, Cpu, GitBranch, Layers, Search, ShieldCheck, Zap } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import type { ThemeMode } from "@/context/theme";

gsap.registerPlugin(ScrollTrigger);

interface CapabilityItem {
  id: string;
  index: string;
  label: string;
  tag: string;
  title: string;
  description: string;
  metrics: Array<{ label: string; value: string }>;
  icon: ReactNode;
  preview: ReactNode;
}

const CAPABILITIES: CapabilityItem[] = [
  {
    id: "profiler",
    index: "01",
    label: "Read First",
    tag: "RUST · PYO3 V2",
    title: "Deterministic repo profiling before a single token is spent.",
    description:
      "GitHub trees, manifests, AST symbols, docstrings-safe scanners, and monorepo import graphs run in parallel inside Rust via rayon and petgraph — handing the model verified ground truth.",
    metrics: [
      { label: "400-file profile", value: "3.27x faster" },
      { label: "Tree SHA-256 (1k)", value: "4.82x faster" },
      { label: "LLM tokens used", value: "0" },
    ],
    icon: <GitBranch className="h-4 w-4" />,
    preview: (
      <div className="space-y-3 font-mono-tech text-xs">
        <div className="flex items-center justify-between border-b border-white/10 pb-2.5 text-white/55">
          <span>pathfinder_core::profile_repository_native</span>
          <span className="text-emerald-400">18.489 ms</span>
        </div>
        {[
          { path: "apps/api/app/agents/m4_graph.py", syms: "M4Workflow · _merge_verified_deep_gaps", deps: "6 edges" },
          { path: "apps/api/app/analysis/gap_engine.py", syms: "analyze_gaps · canonicalize_concept", deps: "2 edges" },
          { path: "crates/pathfinder_core/src/lib.rs", syms: "RustKnowledgeIndex · RustBlastGraph", deps: "4 mods" },
          { path: "apps/api/app/retrieval/hybrid_rag.py", syms: "HybridRAG · retrieve_balanced", deps: "5 edges" },
        ].map((row) => (
          <div key={row.path} className="rounded-xl border border-white/10 bg-white/[0.04] p-3">
            <div className="flex items-center justify-between gap-3">
              <span className="text-white truncate">{row.path}</span>
              <span className="shrink-0 text-[10px] text-white/45">{row.deps}</span>
            </div>
            <div className="mt-1 text-[11px] text-white/50 truncate">{row.syms}</div>
          </div>
        ))}
      </div>
    ),
  },
  {
    id: "rag",
    index: "02",
    label: "Hybrid RAG",
    tag: "SQLITE FTS5 · CHROMA",
    title: "Balanced multi-query retrieval with zero paper starvation.",
    description:
      "Every uploaded PDF, PPTX, or TXT gets its own SHA-256-isolated Chroma collection alongside SQLite FTS5 BM25. Planner sub-queries fuse via Reciprocal Rank Fusion (k = 60) with a min_per_doc = 2 guarantee.",
    metrics: [
      { label: "Fusion formula", value: "RRF k=60" },
      { label: "Per-doc guarantee", value: "min 2 chunks" },
      { label: "Isolation", value: "SHA-256" },
    ],
    icon: <Search className="h-4 w-4" />,
    preview: (
      <div className="space-y-3 font-mono-tech text-xs">
        <div className="flex items-center justify-between border-b border-white/10 pb-2.5 text-white/55">
          <span>hybrid_rag::retrieve_balanced</span>
          <span className="text-sky-400">2 docs balanced</span>
        </div>
        {[
          { cite: "[thermo_eq.pdf · p.2]", fts: "#1", vec: "#2", rrf: "0.0325", bar: "96%" },
          { cite: "[heat_transfer.pdf · p.4]", fts: "#3", vec: "#1", rrf: "0.0323", bar: "92%" },
          { cite: "[appendix_int4.pdf · p.1]", fts: "backfill", vec: "#4", rrf: "0.0156", bar: "54%" },
        ].map((item) => (
          <div key={item.cite} className="rounded-xl border border-white/10 bg-white/[0.04] p-3">
            <div className="flex items-center justify-between">
              <span className="text-white">{item.cite}</span>
              <span className="text-emerald-400 tabular-nums">rrf {item.rrf}</span>
            </div>
            <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-white/10">
              <div className="h-full rounded-full bg-white" style={{ width: item.bar }} />
            </div>
            <div className="mt-1.5 flex gap-4 text-[10px] text-white/45">
              <span>FTS5: {item.fts}</span>
              <span>Chroma: {item.vec}</span>
            </div>
          </div>
        ))}
      </div>
    ),
  },
  {
    id: "gaps",
    index: "03",
    label: "Gap Matrix",
    tag: "M4 + M5.5 HYBRID",
    title: "Finds what is missing, assumed, conflicting, or unimplemented.",
    description:
      "Aligns up to 10 papers and 3 repos across coverage, prerequisite, contradiction, and Paper ↔ Repo implementation gaps — pairing canonical alias normalization with citation-verified LLM deep_gaps.",
    metrics: [
      { label: "Gap categories", value: "4 types" },
      { label: "Repos compared", value: "Up to 3" },
      { label: "LLM bridge links", value: "TinySearch" },
    ],
    icon: <Layers className="h-4 w-4" />,
    preview: (
      <div className="space-y-2.5 text-xs">
        <div className="flex items-center justify-between border-b border-white/10 pb-2.5 font-mono-tech text-white/55">
          <span>gap_report.concept_matrix</span>
          <span className="text-amber-400">deterministic + llm_verified</span>
        </div>
        <div className="grid grid-cols-4 gap-2 px-2 py-1 font-mono-tech text-[10px] text-white/40 uppercase tracking-wider">
          <span>Concept</span>
          <span>Paper A</span>
          <span>Paper B</span>
          <span>Repo</span>
        </div>
        {[
          { term: "authentication", a: "covered", b: "assumed", r: "covered" },
          { term: "equilibrium", a: "covered", b: "missing", r: "missing" },
          { term: "transient", a: "missing", b: "covered", r: "covered" },
          { term: "rate-limit", a: "covered", b: "covered", r: "missing" },
        ].map((row) => {
          const badge = (st: string) =>
            st === "covered"
              ? "bg-emerald-500/20 text-emerald-300 border-emerald-400/20"
              : st === "assumed"
                ? "bg-amber-500/20 text-amber-300 border-amber-400/20"
                : "bg-rose-500/20 text-rose-300 border-rose-400/20";
          return (
            <div key={row.term} className="grid grid-cols-4 items-center gap-2 rounded-lg border border-white/10 bg-white/[0.03] px-2.5 py-2">
              <span className="font-mono-tech text-white/90 truncate">{row.term}</span>
              <span className={`rounded-full border px-2 py-0.5 text-center text-[10px] ${badge(row.a)}`}>{row.a}</span>
              <span className={`rounded-full border px-2 py-0.5 text-center text-[10px] ${badge(row.b)}`}>{row.b}</span>
              <span className={`rounded-full border px-2 py-0.5 text-center text-[10px] ${badge(row.r)}`}>{row.r}</span>
            </div>
          );
        })}
      </div>
    ),
  },
  {
    id: "audit",
    index: "04",
    label: "Grounding Audit",
    tag: "ANTI-HALLUCINATION",
    title: "Every cited path, symbol, doc, and URL is checked mechanically.",
    description:
      "After synthesis, our deterministic verifier audits every file path against the repo tree, every symbol against AST output, and every URL against TinySearch/TinyFetch — blocking low-score outputs from entering cache.",
    metrics: [
      { label: "Cache gate", value: ">= 0.75" },
      { label: "Degraded cache", value: "Blocked" },
      { label: "Secret storage", value: "RAM only" },
    ],
    icon: <ShieldCheck className="h-4 w-4" />,
    preview: (
      <div className="space-y-3 font-mono-tech text-xs">
        <div className="flex items-center justify-between border-b border-white/10 pb-2.5">
          <span className="text-white/55">verifier::grounding_report</span>
          <span className="rounded-full bg-emerald-500/20 px-2.5 py-0.5 text-emerald-300 tabular-nums">
            score 0.80
          </span>
        </div>
        <div className="space-y-2">
          {[
            { kind: "PATH", label: "apps/api/app/main.py", ok: true },
            { kind: "SYMBOL", label: "RateLimitGuard", ok: true },
            { kind: "URL", label: "arxiv.org/abs/2501.12345", ok: true },
            { kind: "PATH", label: "app/phantom_route.py", ok: false },
          ].map((item) => (
            <div
              key={item.label}
              className={`flex items-center justify-between rounded-xl border p-2.5 ${
                item.ok
                  ? "border-white/10 bg-white/[0.04] text-white"
                  : "border-rose-500/30 bg-rose-500/10 text-rose-200"
              }`}
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <span className="text-[10px] text-white/45 w-12 shrink-0">{item.kind}</span>
                <span className="truncate">{item.label}</span>
              </div>
              <span className="text-[10px] uppercase tracking-wider shrink-0">
                {item.ok ? "verified" : "flagged"}
              </span>
            </div>
          ))}
        </div>
      </div>
    ),
  },
  {
    id: "rust",
    index: "05",
    label: "Rust PyO3 Core",
    tag: "NATIVE EXTENSION",
    title: "Zero-JSON FFI and lazy pushdown beat Python 8 out of 8.",
    description:
      "Stateful RustKnowledgeIndex and integer-indexed RustBlastGraph release the GIL across repeated queries, while lazy borrowed PyDict scanners eliminate unnecessary copies on cold paths.",
    metrics: [
      { label: "Indexed cache 2k", value: "30.56x" },
      { label: "Cold lazy cache 2k", value: "15.28x" },
      { label: "Rust unit tests", value: "6 / 6" },
    ],
    icon: <Cpu className="h-4 w-4" />,
    preview: (
      <div className="space-y-2 font-mono-tech text-[11px]">
        <div className="flex items-center justify-between border-b border-white/10 pb-2 text-white/55">
          <span>rust-pyo3-v2 · CPython 3.14</span>
          <span className="text-emerald-400">8 / 8 faster</span>
        </div>
        {[
          { label: "Knowledge Match (indexed 2k)", py: "21.27 ms", rs: "0.70 ms", mult: "30.56x", w: "100%" },
          { label: "Knowledge Match (cold 2k)", py: "21.27 ms", rs: "1.39 ms", mult: "15.28x", w: "78%" },
          { label: "SHA-256 Tree Hash (1k)", py: "0.89 ms", rs: "0.18 ms", mult: "4.82x", w: "50%" },
          { label: "SQLite Lookup (500 rows)", py: "29.69 ms", rs: "8.38 ms", mult: "3.54x", w: "42%" },
          { label: "Repo Profile (400 files)", py: "60.40 ms", rs: "18.49 ms", mult: "3.27x", w: "39%" },
        ].map((row) => (
          <div key={row.label} className="space-y-0.5">
            <div className="flex items-center justify-between text-[11px]">
              <span className="text-white/85">{row.label}</span>
              <span className="text-emerald-300 tabular-nums">{row.mult}</span>
            </div>
            <div className="h-1 w-full overflow-hidden rounded-full bg-white/10">
              <div className="h-full rounded-full bg-white/90" style={{ width: row.w }} />
            </div>
            <div className="flex justify-between text-[10px] text-white/40 tabular-nums">
              <span>Python {row.py}</span>
              <span>Rust {row.rs}</span>
            </div>
          </div>
        ))}
      </div>
    ),
  },
  {
    id: "cache",
    index: "06",
    label: "Knowledge Cache",
    tag: "HIT_EXACT · HIT_REFINE",
    title: "Verified-only memory with blob-SHA delta diffing.",
    description:
      "Public high-score answers return instantly at 0 LLM tokens on HIT_EXACT. When a repo moves to a newer commit, HIT_REFINE computes exact added/modified/removed blob SHAs without extra API calls.",
    metrics: [
      { label: "Private repos", value: "Bypassed" },
      { label: "HIT_EXACT cost", value: "0 tokens" },
      { label: "Pytest suite", value: "50 / 50" },
    ],
    icon: <Zap className="h-4 w-4" />,
    preview: (
      <div className="space-y-3 font-mono-tech text-xs">
        <div className="flex items-center justify-between border-b border-white/10 pb-2.5 text-white/55">
          <span>knowledge_cache::lookup</span>
          <span className="text-fuchsia-300">HIT_REFINE</span>
        </div>
        <div className="rounded-xl border border-white/10 bg-white/[0.04] p-3.5 space-y-2">
          <div className="flex items-center gap-2 text-emerald-400">
            <CheckCircle2 className="h-3.5 w-3.5" />
            <span>Verified public match · sim 0.9120</span>
          </div>
          <div className="text-white/55">commit a1b2c3d4 → e5f60718 (blob-SHA delta)</div>
          <div className="pt-1 space-y-1 text-[11px]">
            <div className="text-emerald-300">+ apps/api/app/analysis/gap_engine.py</div>
            <div className="text-amber-300">~ apps/api/app/agents/m4_graph.py</div>
            <div className="text-white/40">142 unchanged files skipped (0 fetches)</div>
          </div>
        </div>
      </div>
    ),
  },
];

/**
 * Premotio-inspired interactive Library section with desktop scroll-pinning:
 * scrolling steps smoothly through `01 Read First` -> `06 Knowledge Cache`, while
 * clicking any item smoothly scrolls to that layer (and works directly on mobile).
 */
export function CapabilityShowcase({ theme = "light" }: { theme?: ThemeMode }) {
  const [activeIdx, setActiveIdx] = useState<number>(0);
  const active = CAPABILITIES[activeIdx] ?? CAPABILITIES[0];
  const isDark = theme === "dark";

  const sectionRef = useRef<HTMLElement>(null);
  const triggerRef = useRef<ScrollTrigger | null>(null);
  const progressBarRef = useRef<HTMLDivElement>(null);
  const lastIdxRef = useRef<number>(0);

  useEffect(() => {
    const el = sectionRef.current;
    if (!el) return;

    const mm = gsap.matchMedia();
    mm.add("(min-width: 1024px)", () => {
      const count = CAPABILITIES.length;
      const st = ScrollTrigger.create({
        trigger: el,
        start: "top top",
        end: "+=280%",
        pin: true,
        scrub: 0.25,
        anticipatePin: 1,
        onUpdate: (self) => {
          const p = self.progress;
          if (progressBarRef.current) {
            progressBarRef.current.style.transform = `scaleX(${Math.max(0.02, p)})`;
          }
          const nextIdx = Math.min(count - 1, Math.floor(p * count));
          if (nextIdx !== lastIdxRef.current) {
            lastIdxRef.current = nextIdx;
            setActiveIdx(nextIdx);
          }
        },
      });
      triggerRef.current = st;
      return () => {
        st.kill();
        triggerRef.current = null;
      };
    });

    const timer = window.setTimeout(() => ScrollTrigger.refresh(), 180);
    return () => {
      window.clearTimeout(timer);
      mm.revert();
    };
  }, []);

  const handleSelect = (idx: number) => {
    const st = triggerRef.current;
    if (st) {
      // Aim near the middle of step `idx`'s scroll band for crisp landing.
      const frac = (idx + 0.35) / CAPABILITIES.length;
      const targetY = st.start + (st.end - st.start) * Math.min(0.99, frac);
      window.scrollTo({ top: targetY, behavior: "smooth" });
    } else {
      lastIdxRef.current = idx;
      setActiveIdx(idx);
    }
  };

  return (
    <section
      id="capabilities"
      ref={sectionRef}
      className={`relative lg:h-screen flex flex-col justify-center py-20 lg:pt-[84px] lg:pb-[54px] px-6 md:px-14 lg:px-16 xl:px-20 overflow-hidden transition-colors duration-300 ${
        isDark ? "bg-[#18191c] text-white" : "bg-[#f4f4f5] text-[#0d0d10]"
      }`}
    >
      <div className="mx-auto max-w-7xl w-full flex flex-col justify-center">
        <div
          className={`mb-5 lg:mb-6 flex flex-col gap-2.5 md:flex-row md:items-end md:justify-between border-b pb-4 ${
            isDark ? "border-white/12" : "border-black/10"
          }`}
        >
          <div>
            <p
              className={`font-mono-tech text-[10px] uppercase tracking-[0.22em] mb-1.5 ${
                isDark ? "text-white/45" : "text-black/45"
              }`}
            >
              System Architecture · Scroll to step 01 — 06
            </p>
            <h2 className="text-2xl sm:text-3xl xl:text-[42px] font-semibold tracking-[-0.035em] leading-[1.02]">
              Engineered to verify,{" "}
              <span className={isDark ? "text-white/45" : "text-black/40"}>not improvise.</span>
            </h2>
          </div>

          <div className="max-w-xs space-y-2">
            <p
              className={`text-xs leading-snug ${
                isDark ? "text-white/55" : "text-black/55"
              }`}
            >
              Scroll — or click any layer — to inspect each Rust primitive and anti-hallucination gate.
            </p>
            <div className={`hidden lg:block h-[2px] w-full overflow-hidden rounded-full ${isDark ? "bg-white/12" : "bg-black/10"}`}>
              <div
                ref={progressBarRef}
                className={`h-full w-full origin-left will-change-transform ${isDark ? "bg-white" : "bg-[#0d0d10]"}`}
                style={{ transform: "scaleX(0.02)" }}
              />
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-9 items-center">
          {/* Stacked vertical category list inside an optical frosted glass slab */}
          <div className="relative lg:col-span-5">
            {/* Soft refracted light + hairline grid behind the glass panel */}
            <div aria-hidden="true" className="pointer-events-none absolute -inset-5 overflow-hidden rounded-[36px]">
              <div
                className={`absolute -left-6 top-[18%] h-40 w-40 rounded-full blur-3xl ${
                  isDark ? "bg-sky-400/20" : "bg-sky-400/24"
                }`}
              />
              <div
                className={`absolute right-[6%] bottom-[14%] h-44 w-44 rounded-full blur-3xl ${
                  isDark ? "bg-emerald-400/18" : "bg-emerald-400/22"
                }`}
              />
              <div
                className="absolute inset-0 opacity-40"
                style={{
                  backgroundImage: isDark
                    ? "linear-gradient(to right, rgba(255,255,255,0.08) 1px, transparent 1px), linear-gradient(to bottom, rgba(255,255,255,0.08) 1px, transparent 1px)"
                    : "linear-gradient(to right, rgba(13,13,16,0.07) 1px, transparent 1px), linear-gradient(to bottom, rgba(13,13,16,0.07) 1px, transparent 1px)",
                  backgroundSize: "32px 32px",
                  maskImage: "radial-gradient(ellipse 90% 90% at 50% 50%, black 35%, transparent 100%)",
                }}
              />
            </div>

            <div
              role="tablist"
              aria-label="PathFinder capabilities"
              className={`relative z-10 flex flex-col gap-1 rounded-3xl p-2 sm:p-2.5 overflow-hidden ${
                isDark ? "glass-slab-dark" : "glass-slab-light"
              }`}
            >
              {/* Subtle top-left glass reflection arc */}
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -top-12 -left-12 h-32 w-32 rounded-full blur-2xl"
                style={{ background: isDark ? "rgba(255,255,255,0.08)" : "rgba(255,255,255,0.8)" }}
              />
              {CAPABILITIES.map((item, idx) => {
                const isActive = idx === activeIdx;
                return (
                  <button
                    key={item.id}
                    type="button"
                    role="tab"
                    aria-selected={isActive}
                    onFocus={() => setActiveIdx(idx)}
                    onClick={() => handleSelect(idx)}
                    className={`group relative flex items-center justify-between gap-3 rounded-2xl px-3 sm:px-3.5 py-2.5 sm:py-3 text-left transition-colors duration-200 cursor-pointer ${
                      isDark
                        ? isActive
                          ? "text-white"
                          : "text-white/38 hover:text-white/75"
                        : isActive
                          ? "text-[#0d0d10]"
                          : "text-black/38 hover:text-black/75"
                    }`}
                  >
                    {isActive && (
                      <motion.span
                        layoutId="cap-active-glass"
                        transition={{ type: "spring", stiffness: 360, damping: 32 }}
                        aria-hidden="true"
                        className={`absolute inset-0 rounded-2xl border ${
                          isDark
                            ? "border-white/20 bg-white/[0.1] shadow-[inset_0_1px_0_rgba(255,255,255,0.22),0_8px_20px_-8px_rgba(0,0,0,0.6)]"
                            : "border-white/90 bg-white/70 shadow-[inset_0_1px_0_rgba(255,255,255,1),inset_0_-1px_0_rgba(13,13,16,0.06),0_10px_24px_-12px_rgba(13,13,16,0.22)]"
                        }`}
                      />
                    )}
                    <div className="relative z-10 flex items-center gap-2.5 min-w-0">
                      <span className="relative flex h-5 w-5 items-center justify-center shrink-0">
                        {isActive && (
                          <motion.span
                            layoutId="cap-active-arrow"
                            transition={{ type: "spring", stiffness: 420, damping: 32 }}
                            className="inline-flex items-center justify-center"
                          >
                            <ArrowRight className="h-4 w-4" strokeWidth={2.2} />
                          </motion.span>
                        )}
                      </span>
                      <span className="font-mono-tech text-[11px] tabular-nums opacity-65 shrink-0">
                        {item.index}
                      </span>
                      <span
                        className={`text-xl sm:text-2xl xl:text-[27px] font-semibold tracking-[-0.03em] leading-none whitespace-nowrap ${
                          isDark ? "" : "[text-shadow:0_1px_0_rgba(255,255,255,0.85)]"
                        }`}
                      >
                        {item.label}
                      </span>
                    </div>
                    <span
                      className={`relative z-10 hidden xl:inline shrink-0 whitespace-nowrap font-mono-tech text-[10px] uppercase tracking-[0.14em] transition-opacity ${
                        isActive ? "opacity-65" : "opacity-0 group-hover:opacity-45"
                      }`}
                    >
                      {item.tag}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Right interactive preview card — instant keyed motion avoids AnimatePresence mode="wait" desync */}
          <div className="lg:col-span-7">
            <div
              className={`relative overflow-hidden rounded-[24px] text-white p-5 sm:p-6 border flex flex-col justify-between ${
                isDark
                  ? "bg-[#121316] border-white/14 shadow-[0_28px_80px_-24px_rgba(0,0,0,0.45)]"
                  : "bg-[#08080a] border-black/10 shadow-[0_28px_72px_-24px_rgba(0,0,0,0.35)]"
              }`}
            >
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -top-24 -right-24 h-64 w-64 rounded-full bg-white/[0.06] blur-3xl"
              />
              <motion.div
                key={active.id}
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
                className="relative z-10 flex flex-col gap-4"
              >
                <div>
                  <div className="flex items-center justify-between gap-4 mb-3">
                    <span className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/[0.06] px-2.5 py-0.5 font-mono-tech text-[10px] uppercase tracking-[0.16em] text-white/75">
                      {active.icon}
                      {active.tag}
                    </span>
                    <span className="font-mono-tech text-[11px] text-white/40 tabular-nums">
                      {active.index} / 06
                    </span>
                  </div>

                  <h3 className="text-lg sm:text-xl xl:text-[24px] font-semibold tracking-[-0.025em] leading-[1.15] max-w-xl">
                    {active.title}
                  </h3>
                  <p className="mt-1.5 text-xs sm:text-[13px] leading-relaxed text-white/55 max-w-xl">
                    {active.description}
                  </p>
                </div>

                <div className="rounded-xl border border-white/10 bg-black/55 p-3.5">
                  {active.preview}
                </div>

                <div className="grid grid-cols-3 gap-4 border-t border-white/10 pt-3">
                  {active.metrics.map((m) => (
                    <div key={m.label}>
                      <div className="font-mono-tech text-[10px] uppercase tracking-[0.14em] text-white/40">
                        {m.label}
                      </div>
                      <div className="mt-0.5 text-sm sm:text-base font-semibold tracking-tight tabular-nums text-white">
                        {m.value}
                      </div>
                    </div>
                  ))}
                </div>
              </motion.div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
