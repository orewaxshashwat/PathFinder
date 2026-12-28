"use client";

import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { useEffect, useRef } from "react";

gsap.registerPlugin(ScrollTrigger);

interface BenchmarkRow {
  workload: string;
  pythonMs: string;
  rustMs: string;
  speedup: number;
  barPct: number;
  note: string;
  highlight?: boolean;
}

const BENCHMARKS: BenchmarkRow[] = [
  { workload: "Knowledge Matcher (indexed 2k)", pythonMs: "21.272", rustMs: "0.696", speedup: 30.56, barPct: 100, note: "RustKnowledgeIndex + rayon", highlight: true },
  { workload: "Knowledge Matcher (cold 2k lazy)", pythonMs: "21.272", rustMs: "1.392", speedup: 15.28, barPct: 78, note: "Borrowed PyDict pruning", highlight: true },
  { workload: "SHA-256 Tree Hash (1,000 files)", pythonMs: "0.886", rustMs: "0.184", speedup: 4.82, barPct: 58, note: "Zero-copy slice sort" },
  { workload: "SQLite Cache Lookup (500 rows)", pythonMs: "29.688", rustMs: "8.377", speedup: 3.54, barPct: 48, note: "Metadata scan + index" },
  { workload: "Repo Profile (400 Py+TS files)", pythonMs: "60.400", rustMs: "18.489", speedup: 3.27, barPct: 45, note: "Parallel extract + graph" },
  { workload: "Blast-Radius (indexed 1.5k, d=8)", pythonMs: "0.036", rustMs: "0.028", speedup: 1.29, barPct: 26, note: "Cached RustBlastGraph" },
  { workload: "Blast-Radius (indexed 1.5k, full)", pythonMs: "2.729", rustMs: "2.228", speedup: 1.22, barPct: 24, note: "Integer NodeIndex BFS" },
  { workload: "Blast-Radius (cold 1.5k, d=8)", pythonMs: "0.036", rustMs: "0.033", speedup: 1.09, barPct: 21, note: "Lazy borrowed PyDict BFS" },
];

/** Obsidian benchmark band with sliding row entrance, animated bars, and count-up multipliers. */
export function BenchmarksBand() {
  const ref = useRef<HTMLElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const rows = el.querySelectorAll<HTMLDivElement>("[data-bench-row]");
    const bars = el.querySelectorAll<HTMLDivElement>("[data-bench-bar]");
    const nums = el.querySelectorAll<HTMLSpanElement>("[data-bench-num]");

    if (prefersReduced) {
      rows.forEach((r) => {
        r.style.opacity = "1";
        r.style.transform = "none";
      });
      bars.forEach((b) => {
        b.style.transform = "scaleX(1)";
      });
      return;
    }

    const ctx = gsap.context(() => {
      gsap.fromTo(
        rows,
        { opacity: 0, x: -24 },
        {
          opacity: 1,
          x: 0,
          duration: 0.65,
          stagger: 0.055,
          ease: "power3.out",
          scrollTrigger: { trigger: el, start: "top 78%", once: true },
        },
      );
      gsap.fromTo(
        bars,
        { scaleX: 0 },
        {
          scaleX: 1,
          duration: 1.0,
          stagger: 0.06,
          ease: "power3.out",
          transformOrigin: "left center",
          scrollTrigger: { trigger: el, start: "top 76%", once: true },
        },
      );
      nums.forEach((node) => {
        const targetVal = parseFloat(node.dataset.target || "0");
        const obj = { v: 0 };
        gsap.to(obj, {
          v: targetVal,
          duration: 1.15,
          ease: "power2.out",
          scrollTrigger: { trigger: el, start: "top 76%", once: true },
          onUpdate: () => {
            node.textContent = `${obj.v.toFixed(2)}x`;
          },
        });
      });
    }, el);
    return () => ctx.revert();
  }, []);

  return (
    <section
      id="benchmarks"
      ref={ref}
      className="relative bg-[#070709] text-[#f7f6f2] py-28 sm:py-36 px-6 md:px-14 lg:px-20 border-t border-white/10"
    >
      <div className="mx-auto max-w-7xl">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 mb-16">
          <div className="lg:col-span-7">
            <p className="font-mono-tech text-[11px] uppercase tracking-[0.22em] text-[#ff4d1c] mb-3">
              Verified Native Benchmarks · rust-pyo3-v2
            </p>
            <h2 className="text-4xl sm:text-5xl lg:text-6xl font-semibold tracking-[-0.035em] leading-[0.98]">
              8 out of 8 faster
              <br />
              <span className="text-white/38">than pure Python.</span>
            </h2>
          </div>
          <div className="lg:col-span-5 flex flex-col justify-end gap-4">
            <p className="text-sm sm:text-[15px] leading-relaxed text-white/58">
              Measured apples-to-apples via{" "}
              <code className="font-mono-tech text-white/85">evals/benchmark_rust_vs_python.py</code> on CPython 3.14. Zero JSON serialization on hot paths — automatic Python fallback if unbuilt.
            </p>
            <div className="flex flex-wrap gap-2.5 font-mono-tech text-[11px] text-white/75">
              <span className="rounded-full border border-white/15 px-3 py-1">83.8% Python</span>
              <span className="rounded-full border border-[#ff4d1c]/40 bg-[#ff4d1c]/12 px-3 py-1 text-[#ff8a6b]">
                16.2% Rust
              </span>
              <span className="rounded-full border border-emerald-400/30 bg-emerald-500/10 px-3 py-1 text-emerald-300">
                50/50 pytest · 6/6 cargo
              </span>
            </div>
          </div>
        </div>

        <div className="divide-y divide-white/10 border-t border-b border-white/10">
          {BENCHMARKS.map((row) => (
            <div
              key={row.workload}
              data-bench-row
              className="grid grid-cols-1 md:grid-cols-12 gap-3 md:gap-6 items-center py-5 hover:bg-white/[0.03] transition-colors px-3 -mx-3 rounded-xl"
            >
              <div className="md:col-span-4">
                <div className="text-sm sm:text-[15px] font-medium text-[#f7f6f2]">{row.workload}</div>
                <div className="font-mono-tech text-[11px] text-white/42 mt-0.5">{row.note}</div>
              </div>
              <div className="md:col-span-5">
                <div className="h-2 w-full rounded-full bg-white/10 overflow-hidden">
                  <div
                    data-bench-bar
                    className={`h-full rounded-full will-change-transform ${
                      row.highlight
                        ? "bg-gradient-to-r from-[#ff4d1c] to-[#ff8a4c]"
                        : "bg-[#f7f6f2]/88"
                    }`}
                    style={{ width: `${row.barPct}%`, transform: "scaleX(0)" }}
                  />
                </div>
              </div>
              <div className="md:col-span-3 flex items-center justify-between md:justify-end gap-5 font-mono-tech text-xs tabular-nums">
                <span className="text-white/42">
                  {row.pythonMs} → {row.rustMs} ms
                </span>
                <span
                  data-bench-num
                  data-target={row.speedup}
                  className={`text-sm font-semibold min-w-[64px] text-right ${
                    row.highlight ? "text-[#ff6a40]" : "text-[#f7f6f2]"
                  }`}
                >
                  {row.speedup.toFixed(2)}x
                </span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
