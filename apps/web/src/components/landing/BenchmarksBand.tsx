"use client";

import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { useEffect, useRef } from "react";
import type { ThemeMode } from "@/context/theme";
import { RulerTicks } from "./RulerTicks";

gsap.registerPlugin(ScrollTrigger);

interface BenchmarkRow {
  workload: string;
  pythonMs: string;
  rustMs: string;
  speedup: string;
  barPct: number;
  note: string;
}

const BENCHMARKS: BenchmarkRow[] = [
  { workload: "Knowledge Matcher (indexed 2k)", pythonMs: "21.272", rustMs: "0.696", speedup: "30.56x", barPct: 100, note: "RustKnowledgeIndex + rayon" },
  { workload: "Knowledge Matcher (cold 2k lazy)", pythonMs: "21.272", rustMs: "1.392", speedup: "15.28x", barPct: 78, note: "Borrowed PyDict pruning" },
  { workload: "SHA-256 Tree Hash (1,000 files)", pythonMs: "0.886", rustMs: "0.184", speedup: "4.82x", barPct: 58, note: "Zero-copy slice sort" },
  { workload: "SQLite Cache Lookup (500 rows)", pythonMs: "29.688", rustMs: "8.377", speedup: "3.54x", barPct: 48, note: "Metadata scan + index" },
  { workload: "Repo Profile (400 Py+TS files)", pythonMs: "60.400", rustMs: "18.489", speedup: "3.27x", barPct: 45, note: "Parallel extract + graph" },
  { workload: "Blast-Radius (indexed 1.5k, d=8)", pythonMs: "0.036", rustMs: "0.028", speedup: "1.29x", barPct: 26, note: "Cached RustBlastGraph" },
  { workload: "Blast-Radius (indexed 1.5k, full)", pythonMs: "2.729", rustMs: "2.228", speedup: "1.22x", barPct: 24, note: "Integer NodeIndex BFS" },
  { workload: "Blast-Radius (cold 1.5k, d=8)", pythonMs: "0.036", rustMs: "0.033", speedup: "1.09x", barPct: 21, note: "Lazy borrowed PyDict BFS" },
];

/** Dual-theme architectural benchmark band matching the upper page palette in light mode. */
export function BenchmarksBand({ theme = "light" }: { theme?: ThemeMode }) {
  const ref = useRef<HTMLElement>(null);
  const isDark = theme === "dark";

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const bars = el.querySelectorAll<HTMLDivElement>("[data-bench-bar]");
    if (prefersReduced) {
      bars.forEach((b) => {
        b.style.transform = "scaleX(1)";
      });
      return;
    }

    const ctx = gsap.context(() => {
      gsap.fromTo(
        bars,
        { scaleX: 0 },
        {
          scaleX: 1,
          duration: 0.9,
          stagger: 0.06,
          ease: "power3.out",
          transformOrigin: "left center",
          scrollTrigger: {
            trigger: el,
            start: "top 75%",
            once: true,
          },
        },
      );
    }, el);
    return () => ctx.revert();
  }, []);

  return (
    <section
      id="benchmarks"
      ref={ref}
      className={`relative py-28 sm:py-36 px-6 md:px-14 lg:px-20 border-t transition-colors duration-300 ${
        isDark
          ? "bg-[#18191c] text-white border-white/10"
          : "bg-[#f4f4f5] text-[#0d0d10] border-black/10"
      }`}
    >
      <RulerTicks tone={isDark ? "dark" : "light"} />
      <div className="mx-auto max-w-7xl">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 mb-16">
          <div className="lg:col-span-7">
            <p
              className={`font-mono-tech text-[11px] uppercase tracking-[0.22em] mb-3 ${
                isDark ? "text-white/45" : "text-black/45"
              }`}
            >
              Verified Native Benchmarks · rust-pyo3-v2
            </p>
            <h2 className="text-4xl sm:text-5xl lg:text-6xl font-semibold tracking-[-0.035em] leading-[0.98]">
              8 out of 8 faster
              <br />
              <span className={isDark ? "text-white/40" : "text-black/35"}>
                than pure Python.
              </span>
            </h2>
          </div>
          <div className="lg:col-span-5 flex flex-col justify-end gap-4">
            <p
              className={`text-sm sm:text-[15px] leading-relaxed ${
                isDark ? "text-white/55" : "text-black/60"
              }`}
            >
              Measured apples-to-apples via{" "}
              <code className={`font-mono-tech ${isDark ? "text-white/80" : "text-black/85"}`}>
                evals/benchmark_rust_vs_python.py
              </code>{" "}
              on CPython 3.14. Zero JSON serialization on hot paths — automatic Python fallback if unbuilt.
            </p>
            <div
              className={`flex flex-wrap gap-3 font-mono-tech text-[11px] ${
                isDark ? "text-white/70" : "text-black/70"
              }`}
            >
              <span
                className={`rounded-full border px-3 py-1 ${
                  isDark ? "border-white/15" : "border-black/15 bg-white/70"
                }`}
              >
                83.8% Python
              </span>
              <span
                className={`rounded-full border px-3 py-1 ${
                  isDark ? "border-white/15" : "border-black/15 bg-white/70"
                }`}
              >
                16.2% Rust
              </span>
              <span
                className={`rounded-full border px-3 py-1 ${
                  isDark
                    ? "border-emerald-400/30 bg-emerald-500/10 text-emerald-300"
                    : "border-emerald-600/25 bg-emerald-500/10 text-emerald-800"
                }`}
              >
                50/50 pytest · 6/6 cargo
              </span>
            </div>
          </div>
        </div>

        <div className="relative">
          {/* Subtle refracted ambient light & architectural grid behind the glass benchmark slab */}
          <div aria-hidden="true" className="pointer-events-none absolute -inset-x-6 -inset-y-8 overflow-hidden rounded-[44px]">
            <div
              className={`absolute left-[8%] top-[18%] h-56 w-56 rounded-full blur-3xl ${
                isDark ? "bg-sky-400/18" : "bg-sky-400/22"
              }`}
            />
            <div
              className={`absolute left-[44%] bottom-[12%] h-52 w-64 rounded-full blur-3xl ${
                isDark ? "bg-white/12" : "bg-slate-400/24"
              }`}
            />
            <div
              className={`absolute right-[8%] top-[28%] h-56 w-56 rounded-full blur-3xl ${
                isDark ? "bg-emerald-400/16" : "bg-emerald-400/20"
              }`}
            />
            <div
              className="absolute inset-0 opacity-45"
              style={{
                backgroundImage: isDark
                  ? "linear-gradient(to right, rgba(255,255,255,0.08) 1px, transparent 1px), linear-gradient(to bottom, rgba(255,255,255,0.08) 1px, transparent 1px)"
                  : "linear-gradient(to right, rgba(13,13,16,0.07) 1px, transparent 1px), linear-gradient(to bottom, rgba(13,13,16,0.07) 1px, transparent 1px)",
                backgroundSize: "40px 40px",
                maskImage: "radial-gradient(ellipse 90% 88% at 50% 50%, black 35%, transparent 100%)",
              }}
            />
          </div>

          <div
            className={`relative z-10 overflow-hidden rounded-3xl p-2.5 sm:p-4 divide-y ${
              isDark
                ? "glass-slab-dark divide-white/10"
                : "glass-slab-light divide-black/[0.08]"
            }`}
          >
            {/* Subtle top-left glass reflection arc */}
            <div
              aria-hidden="true"
              className="pointer-events-none absolute -top-16 -left-16 h-44 w-44 rounded-full blur-3xl"
              style={{ background: isDark ? "rgba(255,255,255,0.08)" : "rgba(255,255,255,0.8)" }}
            />
            {BENCHMARKS.map((row) => (
              <div
                key={row.workload}
                className={`group relative overflow-hidden grid grid-cols-1 md:grid-cols-12 gap-3 md:gap-6 items-center py-4 sm:py-5 px-3 sm:px-4 rounded-2xl transition-all duration-300 ${
                  isDark ? "hover:bg-white/[0.055]" : "hover:bg-white/55"
                }`}
              >
                <div
                  aria-hidden="true"
                  className="pointer-events-none absolute inset-0 -translate-x-full group-hover:translate-x-full transition-transform duration-1000 ease-out"
                  style={{
                    background: isDark
                      ? "linear-gradient(115deg, transparent 30%, rgba(255,255,255,0.09) 50%, transparent 70%)"
                      : "linear-gradient(115deg, transparent 30%, rgba(255,255,255,0.68) 50%, transparent 70%)",
                  }}
                />
                <div className="relative z-10 md:col-span-4">
                  <div
                    className={`text-sm sm:text-[15px] font-medium ${
                      isDark ? "text-white" : "text-[#0d0d10]/90 [text-shadow:0_1px_0_rgba(255,255,255,0.85)]"
                    }`}
                  >
                    {row.workload}
                  </div>
                  <div
                    className={`font-mono-tech text-[11px] mt-0.5 ${
                      isDark ? "text-white/48" : "text-black/50 [text-shadow:0_1px_0_rgba(255,255,255,0.65)]"
                    }`}
                  >
                    {row.note}
                  </div>
                </div>
                <div className="relative z-10 md:col-span-5">
                  <div
                    className={`h-2 w-full rounded-full overflow-hidden ${
                      isDark
                        ? "bg-white/10 shadow-[inset_0_1px_2px_rgba(0,0,0,0.6)]"
                        : "bg-black/[0.08] shadow-[inset_0_1px_2px_rgba(13,13,16,0.12)]"
                    }`}
                  >
                    <div
                      data-bench-bar
                      className={`h-full rounded-full will-change-transform ${
                        isDark ? "bg-white" : "bg-[#0d0d10]"
                      }`}
                      style={{ width: `${row.barPct}%`, transform: "scaleX(0)" }}
                    />
                  </div>
                </div>
                <div className="relative z-10 md:col-span-3 flex items-center justify-between md:justify-end gap-5 font-mono-tech text-xs tabular-nums">
                  <span className={isDark ? "text-white/48" : "text-black/50"}>
                    {row.pythonMs} → {row.rustMs} ms
                  </span>
                  <span
                    className={`text-sm font-semibold min-w-[58px] text-right ${
                      isDark ? "text-white" : "text-[#0d0d10] [text-shadow:0_1px_0_rgba(255,255,255,0.85)]"
                    }`}
                  >
                    {row.speedup}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
