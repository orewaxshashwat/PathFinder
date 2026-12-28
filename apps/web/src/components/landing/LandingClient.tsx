"use client";

import { AnimatePresence, motion } from "framer-motion";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { ArrowLeft, ArrowRight, ArrowUpRight, Compass, Lock, ShieldCheck } from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { BenchmarksBand } from "./BenchmarksBand";
import { CapabilityShowcase } from "./CapabilityShowcase";
import { FloatingNav } from "./FloatingNav";
import { GALLERY_CARDS } from "./galleryData";
import { LenisProvider } from "./LenisProvider";
import { RulerTicks } from "./RulerTicks";
import { ScrubHeadline } from "./ScrubHeadline";

gsap.registerPlugin(ScrollTrigger);

// Lazy-load WebGL scenes client-side only for fast SSR and clean Vercel builds.
const HeroField3D = dynamic(() => import("./HeroField3D"), { ssr: false });
const GalleryRibbon3D = dynamic(() => import("./GalleryRibbon3D"), { ssr: false });

const SHIELD_LAYERS = [
  { num: "01", title: "Ground Truth Before AI", body: "Profiles GitHub trees, manifests, AST symbols & import graphs at 0 tokens before prompting any model." },
  { num: "02", title: "Balanced Hybrid Retrieval", body: "SQLite FTS5 (BM25) + SHA-256 isolated Chroma fused via RRF (k=60) with min_per_doc guarantees." },
  { num: "03", title: "Deterministic Grounding Audit", body: "Mechanically verifies every cited path, symbol, doc, and URL into a real Grounding Score." },
  { num: "04", title: "Verified-Only Knowledge Cache", body: "Only public runs scoring ≥ 0.75 enter cache. Blob-SHA delta diffs catch stale commits automatically." },
];

export function LandingClient() {
  const [preloaderDone, setPreloaderDone] = useState(false);
  const [loadCount, setLoadCount] = useState(0);
  const [isDarkSection, setIsDarkSection] = useState(false);
  const [activeCardIdx, setActiveCardIdx] = useState(0);

  const galleryWrapRef = useRef<HTMLDivElement>(null);
  const galleryProgressRef = useRef<number>(0);
  const darkSentinelRef = useRef<HTMLDivElement>(null);

  // Brief crisp editorial preloader (Premotio nod) — skipped under reduced motion.
  useEffect(() => {
    const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (prefersReduced) {
      setLoadCount(100);
      setPreloaderDone(true);
      return;
    }
    const start = performance.now();
    const duration = 680;
    let raf = 0;
    const step = (now: number) => {
      const pct = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - pct, 3);
      setLoadCount(Math.round(eased * 100));
      if (pct < 1) {
        raf = requestAnimationFrame(step);
      } else {
        setTimeout(() => setPreloaderDone(true), 120);
      }
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, []);

  // Track dark zone entry to auto-invert the floating glass pill & corner micro-HUD.
  useEffect(() => {
    const el = darkSentinelRef.current;
    if (!el) return;
    const trigger = ScrollTrigger.create({
      trigger: el,
      start: "top 68%",
      end: "bottom top",
      onEnter: () => setIsDarkSection(true),
      onLeaveBack: () => setIsDarkSection(false),
    });
    return () => trigger.kill();
  }, []);

  // Pin the pitch-black Jesper Landberg gallery so vertical scroll drives horizontal 3D ribbon travel.
  useEffect(() => {
    const wrap = galleryWrapRef.current;
    if (!wrap) return;
    const trigger = ScrollTrigger.create({
      trigger: wrap,
      start: "top top",
      end: "+=260%",
      pin: true,
      scrub: 0.4,
      anticipatePin: 1,
      onUpdate: (self) => {
        galleryProgressRef.current = self.progress;
      },
    });
    const refreshTimer = window.setTimeout(() => ScrollTrigger.refresh(), 200);
    return () => {
      window.clearTimeout(refreshTimer);
      trigger.kill();
    };
  }, []);

  const handleActiveCardChange = useCallback((idx: number) => {
    setActiveCardIdx(idx);
  }, []);

  const jumpToCard = (idx: number) => {
    const clamped = Math.max(0, Math.min(GALLERY_CARDS.length - 1, idx));
    const wrap = galleryWrapRef.current;
    if (!wrap) return;
    const targetProgress = clamped / (GALLERY_CARDS.length - 1);
    galleryProgressRef.current = targetProgress;
    const st = ScrollTrigger.getAll().find((t) => t.trigger === wrap);
    if (st) {
      window.scrollTo({
        top: st.start + (st.end - st.start) * targetProgress,
        behavior: "smooth",
      });
    }
  };

  const activeCard = GALLERY_CARDS[activeCardIdx] ?? GALLERY_CARDS[0];

  return (
    <LenisProvider>
      <div id="top" className="relative min-h-screen bg-[#f4f4f5] text-[#0d0d10]">
        {/* Brief Premotio-inspired preloader */}
        <AnimatePresence>
          {!preloaderDone && (
            <motion.div
              key="preloader"
              initial={{ opacity: 1 }}
              exit={{ opacity: 0, transition: { duration: 0.45, ease: [0.22, 1, 0.36, 1] } }}
              className="fixed inset-0 z-[100] flex flex-col items-center justify-center bg-[#f4f4f5] text-[#0d0d10]"
            >
              <motion.div
                initial={{ scale: 0.88, opacity: 0 }}
                animate={{ scale: 1, opacity: 1 }}
                transition={{ duration: 0.35 }}
                className="flex h-16 w-16 items-center justify-center rounded-2xl bg-[#0d0d10] text-white shadow-2xl"
              >
                <Compass className="h-8 w-8" strokeWidth={1.9} />
              </motion.div>
              <div className="mt-6 font-mono-tech text-xs tracking-[0.26em] uppercase text-black/45">
                pathfinder 2.0
              </div>
              <div className="mt-2 font-mono-tech text-2xl font-medium tabular-nums">
                {String(loadCount).padStart(3, "0")}
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Floating frosted-glass pill nav (Premotio) */}
        <FloatingNav isDarkSection={isDarkSection} />

        {/* Fixed bottom corner micro-HUD (Jesper Landberg) with frosted backing for legibility */}
        <div
          aria-hidden="true"
          className={`pointer-events-none fixed bottom-4 left-5 z-40 hidden sm:flex items-center gap-2 rounded-full px-3 py-1 font-mono-tech text-[10px] uppercase tracking-[0.2em] transition-all duration-200 ${
            isDarkSection
              ? "glass-pill-dark text-white/75"
              : "glass-pill-light text-black/65"
          }`}
        >
          <span className="inline-block h-1.5 w-1.5 rounded-full bg-emerald-500" />
          <span>{isDarkSection ? "RUST · PYO3 V2" : "PATHFINDER 2.0"}</span>
        </div>
        <div
          aria-hidden="true"
          className={`pointer-events-none fixed bottom-4 right-5 z-40 hidden sm:flex items-center gap-2 rounded-full px-3 py-1 font-mono-tech text-[10px] uppercase tracking-[0.2em] transition-all duration-200 ${
            isDarkSection
              ? "glass-pill-dark text-white/75"
              : "glass-pill-light text-black/65"
          }`}
        >
          <span>PY 83.8% · RS 16.2%</span>
          <span className="opacity-40">·</span>
          <span>50/50 PASS</span>
        </div>

        {/* 1. LIGHT HERO — Premotio editorial canvas + orbital WebGL proof cards */}
        <section className="relative flex min-h-screen flex-col justify-between overflow-hidden bg-[#f4f4f5] editorial-grain px-6 md:px-14 lg:px-20 pt-32 pb-20">
          <HeroField3D />
          {/* Soft radial scrim keeps central display typography razor-sharp over orbital WebGL cards */}
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 z-[1]"
            style={{
              background:
                "radial-gradient(ellipse 68% 46% at 50% 52%, rgba(244,244,245,0.92) 0%, rgba(244,244,245,0.68) 55%, rgba(244,244,245,0) 100%)",
            }}
          />
          <RulerTicks tone="light" />

          <div className="relative z-10 flex items-center justify-between font-mono-tech text-[11px] uppercase tracking-[0.2em] max-w-7xl mx-auto w-full">
            <span className="rounded-full glass-pill-light px-3 py-1 text-black/60">Verifiable Research-to-Code</span>
            <span className="hidden sm:inline rounded-full glass-pill-light px-3 py-1 text-black/60">FastAPI · LangGraph · Rust PyO3</span>
          </div>

          <div className="relative z-10 mx-auto max-w-7xl w-full my-auto py-16">
            <motion.div
              initial={{ opacity: 0, y: 24 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.75, delay: 0.15, ease: [0.22, 1, 0.36, 1] }}
              className="grid grid-cols-1 lg:grid-cols-12 items-end gap-8"
            >
              <div className="lg:col-span-8">
                <h1 className="text-[clamp(3.2rem,8.4vw,8.1rem)] font-semibold tracking-[-0.045em] leading-[0.95] text-[#0d0d10]">
                  Read first.
                  <br />
                  <span className="text-black/35">Prove the</span>{" "}
                  <span className="inline-flex items-center justify-center rounded-full border border-black/20 bg-white/80 px-6 sm:px-8 pb-[0.12em] pt-[0.02em] leading-[1.02] align-baseline backdrop-blur-sm">
                    plan
                  </span>
                </h1>
              </div>

              <div className="lg:col-span-4 space-y-6 lg:pb-3">
                <p className="text-sm sm:text-[15px] leading-relaxed text-black/65 max-w-sm">
                  Most AI tools skim a summary and invent paths, citations, and advice. PathFinder maps real repositories, balances multi-paper evidence, catches gaps, and audits every claim deterministically.
                </p>
                <div className="flex flex-wrap items-center gap-3">
                  <Link
                    href="/workbench"
                    className="inline-flex items-center gap-2 rounded-full bg-[#0d0d10] px-6 py-3 text-sm font-medium text-white transition-transform hover:scale-[1.03] active:scale-[0.98]"
                  >
                    <span>Launch Workbench</span>
                    <ArrowUpRight className="h-4 w-4" />
                  </Link>
                  <a
                    href="#gallery"
                    className="inline-flex items-center gap-2 rounded-full border border-black/15 bg-white/60 backdrop-blur-sm px-5 py-3 text-sm font-medium text-[#0d0d10] transition-colors hover:bg-white"
                  >
                    <span>Explore 3D Stack</span>
                    <ArrowRight className="h-4 w-4" />
                  </a>
                </div>
              </div>
            </motion.div>
          </div>

          <div className="relative z-10 flex items-center justify-between font-mono-tech text-[10px] uppercase tracking-[0.2em] text-black/45 max-w-7xl mx-auto w-full">
            <span>↓ Scroll to inspect pipeline</span>
            <span className="inline-flex items-center gap-1.5">
              <Lock className="h-3 w-3" />
              RAM-only BYOK &amp; GitHub PAT
            </span>
          </div>
        </section>

        {/* 2. THESIS — Scroll-scrubbed word opacity + 4-Layer Anti-Hallucination Shield */}
        <section
          id="thesis"
          className="relative bg-[#f4f4f5] border-t border-black/10 py-28 sm:py-36 px-6 md:px-14 lg:px-20"
        >
          <RulerTicks tone="light" />
          <div className="mx-auto max-w-6xl">
            <p className="font-mono-tech text-[11px] uppercase tracking-[0.22em] text-black/45 mb-6">
              The Anti-Bluff Thesis
            </p>
            <ScrubHeadline
              tone="light"
              className="text-[clamp(2.3rem,5.4vw,4.9rem)] font-semibold tracking-[-0.04em] leading-[1.02] text-[#0d0d10]"
              words={[
                "Start",
                "with",
                "the",
                "proof.",
                "Let",
                "static",
                "code,",
                "balanced",
                "papers,",
                "and",
                "deterministic",
                "checks",
                "surround",
                "the",
                "model.",
              ]}
            />

            <div className="mt-20 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-px bg-black/10 rounded-3xl overflow-hidden border border-black/10">
              {SHIELD_LAYERS.map((layer) => (
                <div
                  key={layer.num}
                  className="bg-[#f4f4f5] p-6 sm:p-7 hover:bg-white transition-colors duration-300 flex flex-col justify-between min-h-[210px]"
                >
                  <div className="flex items-center justify-between font-mono-tech text-[11px] text-black/45">
                    <span>LAYER {layer.num}</span>
                    <ShieldCheck className="h-3.5 w-3.5 text-black/60" />
                  </div>
                  <div className="mt-8">
                    <h3 className="text-lg font-semibold tracking-[-0.02em] text-[#0d0d10]">
                      {layer.title}
                    </h3>
                    <p className="mt-2 text-[13px] leading-relaxed text-black/55">
                      {layer.body}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* 3. INTERACTIVE CAPABILITY STACK (Premotio Library vibe) */}
        <CapabilityShowcase />

        {/* === LIGHT -> PITCH-BLACK INVERSION BOUNDARY === */}
        <div ref={darkSentinelRef} className="bg-black text-white">
          {/* 4. PINNED 3D GALLERY RIBBON (Jesper Landberg vibe) */}
          <section
            id="gallery"
            ref={galleryWrapRef}
            className="relative h-screen w-full overflow-hidden bg-black text-white"
          >
            <RulerTicks tone="dark" />
            <GalleryRibbon3D
              progressRef={galleryProgressRef}
              onActiveChange={handleActiveCardChange}
            />

            {/* Top gallery micro header */}
            <div className="pointer-events-none absolute top-24 inset-x-0 z-20 flex items-end justify-between px-6 md:px-14 lg:px-20">
              <div>
                <p className="font-mono-tech text-[10px] uppercase tracking-[0.24em] text-white/45">
                  Interactive Architecture Gallery
                </p>
                <p className="mt-1 text-lg sm:text-xl font-medium tracking-[-0.02em] text-white">
                  Scroll to glide through the 6 core subsystems
                </p>
              </div>
              <div className="hidden sm:block text-right font-mono-tech text-xs text-white/55 tabular-nums">
                <span className="text-white">{activeCard.index}</span> / 06 — {activeCard.title}
              </div>
            </div>

            {/* Bottom ribbon controls (clickable dot nav + prev/next arrows) */}
            <div className="absolute bottom-14 sm:bottom-16 inset-x-0 z-20 flex items-center justify-center gap-4 px-6">
              <button
                type="button"
                aria-label="Previous subsystem"
                onClick={() => jumpToCard(activeCardIdx - 1)}
                disabled={activeCardIdx === 0}
                className="flex h-9 w-9 items-center justify-center rounded-full border border-white/20 bg-black/55 backdrop-blur-md text-white transition hover:border-white/60 disabled:opacity-30 cursor-pointer"
              >
                <ArrowLeft className="h-4 w-4" />
              </button>

              <div className="flex items-center gap-2 rounded-full border border-white/15 bg-black/55 backdrop-blur-md px-3.5 py-2">
                {GALLERY_CARDS.map((card, i) => (
                  <button
                    key={card.id}
                    type="button"
                    aria-label={`Jump to ${card.title}`}
                    onClick={() => jumpToCard(i)}
                    className={`h-1.5 rounded-full transition-all duration-300 cursor-pointer ${
                      i === activeCardIdx ? "w-7 bg-white" : "w-1.5 bg-white/30 hover:bg-white/60"
                    }`}
                  />
                ))}
              </div>

              <button
                type="button"
                aria-label="Next subsystem"
                onClick={() => jumpToCard(activeCardIdx + 1)}
                disabled={activeCardIdx === GALLERY_CARDS.length - 1}
                className="flex h-9 w-9 items-center justify-center rounded-full border border-white/20 bg-black/55 backdrop-blur-md text-white transition hover:border-white/60 disabled:opacity-30 cursor-pointer"
              >
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>
          </section>

          {/* 5. RUST PYO3 V2 BENCHMARKS */}
          <BenchmarksBand />

          {/* 6. DRAMATIC BLACK FINALE CTA & OVERSIZED WORDMARK (Premotio footer) */}
          <footer className="relative overflow-hidden bg-black text-white pt-28 pb-16 px-6 md:px-14 lg:px-20 border-t border-white/10">
            <div className="mx-auto max-w-7xl">
              <div className="flex flex-col lg:flex-row lg:items-end lg:justify-between gap-10 pb-24 border-b border-white/10">
                <div className="max-w-3xl">
                  <p className="font-mono-tech text-[11px] uppercase tracking-[0.22em] text-white/45 mb-5">
                    Ready for Milestone 6
                  </p>
                  <ScrubHeadline
                    tone="dark"
                    className="text-[clamp(2.8rem,6.6vw,6.2rem)] font-semibold tracking-[-0.045em] leading-[0.94] text-white"
                    words={["Put", "your", "repo", "in.", "See", "what's", "real."]}
                  />
                </div>
                <div className="flex flex-col sm:flex-row gap-3 shrink-0">
                  <Link
                    href="/workbench"
                    className="inline-flex items-center justify-center gap-2 rounded-full bg-white px-7 py-3.5 text-sm font-medium text-black transition-transform hover:scale-[1.03] active:scale-[0.98]"
                  >
                    <span>Open Workbench</span>
                    <ArrowUpRight className="h-4 w-4" />
                  </Link>
                  <a
                    href="https://github.com/orewaxshashwat/PathFinder"
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center justify-center gap-2 rounded-full border border-white/20 px-6 py-3.5 text-sm font-medium text-white transition-colors hover:border-white/50"
                  >
                    <span>GitHub Repo</span>
                    <ArrowUpRight className="h-4 w-4" />
                  </a>
                </div>
              </div>

              <div className="grid grid-cols-2 md:grid-cols-4 gap-8 py-14 text-sm">
                <div className="space-y-3">
                  <div className="font-mono-tech text-[10px] uppercase tracking-[0.2em] text-white/40">
                    Engine
                  </div>
                  <ul className="space-y-2 text-white/65">
                    <li>Python 3.14 · FastAPI</li>
                    <li>Bounded LangGraph</li>
                    <li>SQLite WAL + FTS5</li>
                    <li>ChromaDB (SHA-256)</li>
                  </ul>
                </div>
                <div className="space-y-3">
                  <div className="font-mono-tech text-[10px] uppercase tracking-[0.2em] text-white/40">
                    Native Core
                  </div>
                  <ul className="space-y-2 text-white/65">
                    <li>Rust PyO3 v2 (16.2%)</li>
                    <li>rayon · petgraph · sha2</li>
                    <li>Lazy PyDict FFI</li>
                    <li>6/6 cargo unit tests</li>
                  </ul>
                </div>
                <div className="space-y-3">
                  <div className="font-mono-tech text-[10px] uppercase tracking-[0.2em] text-white/40">
                    Security
                  </div>
                  <ul className="space-y-2 text-white/65">
                    <li>RAM-only BYOK &amp; PAT</li>
                    <li>Private cache bypass</li>
                    <li>SSRF HTTPS + DNS guard</li>
                    <li>20 MB signature upload</li>
                  </ul>
                </div>
                <div className="space-y-3">
                  <div className="font-mono-tech text-[10px] uppercase tracking-[0.2em] text-white/40">
                    Verification
                  </div>
                  <ul className="space-y-2 text-white/65">
                    <li>50/50 pytest passing</li>
                    <li>8/8 Rust benchmarks</li>
                    <li>evals/run_evals.py PASS</li>
                    <li>Contract v2.0.0-m4+m5.5</li>
                  </ul>
                </div>
              </div>

              {/* Oversized Premotio footer wordmark */}
              <div className="select-none pt-6 flex items-end justify-between gap-6 border-t border-white/10">
                <div className="text-[clamp(3.6rem,14.5vw,13.5rem)] font-bold tracking-[-0.06em] leading-[0.82] text-white">
                  pathfinder
                </div>
                <div className="hidden md:flex h-16 w-16 lg:h-24 lg:w-24 shrink-0 items-center justify-center rounded-3xl bg-white text-black mb-2">
                  <Compass className="h-9 w-9 lg:h-12 lg:w-12" strokeWidth={1.8} />
                </div>
              </div>
            </div>
          </footer>
        </div>
      </div>
    </LenisProvider>
  );
}
