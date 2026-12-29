"use client";

import { AnimatePresence, motion } from "framer-motion";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { ArrowLeft, ArrowRight, ArrowUpRight, Compass, Lock, ShieldCheck } from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { useTheme } from "@/context/theme";
import { BenchmarksBand } from "./BenchmarksBand";
import { CapabilityShowcase } from "./CapabilityShowcase";
import { FloatingNav } from "./FloatingNav";
import { GALLERY_CARDS } from "./galleryData";
import { LenisProvider } from "./LenisProvider";
import { KineticWords, MagneticWrap } from "./MotionPrimitives";
import { RulerTicks } from "./RulerTicks";
import { ScrubHeadline } from "./ScrubHeadline";
import { WorkbenchFanPreview } from "./WorkbenchFanPreview";

gsap.registerPlugin(ScrollTrigger);

// Strictly lazy-loaded client-only WebGL scenes (zero SSR cost, fast Vercel initial load).
const HeroField3D = dynamic(() => import("./HeroField3D"), { ssr: false });
const MosaicShowcase3D = dynamic(() => import("./MosaicShowcase3D"), { ssr: false });
const GalleryRibbon3D = dynamic(() => import("./GalleryRibbon3D"), { ssr: false });

const SHIELD_LAYERS = [
  { num: "01", title: "Ground Truth Before AI", body: "Profiles GitHub trees, manifests, AST symbols & import graphs at 0 tokens before prompting any model." },
  { num: "02", title: "Balanced Hybrid Retrieval", body: "SQLite FTS5 (BM25) + SHA-256 isolated Chroma fused via RRF (k=60) with min_per_doc guarantees." },
  { num: "03", title: "Deterministic Grounding Audit", body: "Mechanically verifies every cited path, symbol, doc, and URL into a real Grounding Score." },
  { num: "04", title: "Verified-Only Knowledge Cache", body: "Only public runs scoring ≥ 0.75 enter cache. Blob-SHA delta diffs catch stale commits automatically." },
];

export function LandingClient() {
  const { theme } = useTheme();
  const isDarkTheme = theme === "dark";

  const [preloaderDone, setPreloaderDone] = useState(false);
  const [loadCount, setLoadCount] = useState(0);
  const [enteredDarkZone, setEnteredDarkZone] = useState(false);
  const [activeSection, setActiveSection] = useState<string>("thesis");
  const [activeCardIdx, setActiveCardIdx] = useState(0);

  const mosaicWrapRef = useRef<HTMLDivElement>(null);
  const mosaicProgressRef = useRef<number>(0);
  const galleryWrapRef = useRef<HTMLDivElement>(null);
  const galleryProgressRef = useRef<number>(0);
  const footerRef = useRef<HTMLElement>(null);

  // In Solid Black theme, the entire site is pitch black; in White theme, only #gallery & <footer> invert.
  const surfaceDark = isDarkTheme || enteredDarkZone;

  // Brief crisp editorial preloader (Premotio nod) — skipped under reduced motion.
  useEffect(() => {
    const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (prefersReduced) {
      setLoadCount(100);
      setPreloaderDone(true);
      return;
    }
    const start = performance.now();
    const duration = 640;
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

  // Track active section for FloatingNav spring `layoutId` pill highlight.
  useEffect(() => {
    const ids = ["thesis", "capabilities", "mosaic", "gallery", "benchmarks"];
    const observers: IntersectionObserver[] = [];
    ids.forEach((id) => {
      const node = document.getElementById(id);
      if (!node) return;
      const io = new IntersectionObserver(
        (entries) => {
          if (entries.some((e) => e.isIntersecting)) {
            setActiveSection(id);
          }
        },
        { rootMargin: "-35% 0px -45% 0px", threshold: 0.01 },
      );
      io.observe(node);
      observers.push(io);
    });
    return () => observers.forEach((o) => o.disconnect());
  }, []);

  // Track dark bands (#gallery and <footer>) directly from live viewport bounds so pinned
  // GSAP spacers never desync the floating pill nav or corner micro-HUDs in White mode.
  useEffect(() => {
    let rafId = 0;
    const checkDarkBounds = () => {
      rafId = 0;
      const probeY = 64; // Matches floating nav height so transition aligns with top edge.
      const galleryRect = galleryWrapRef.current?.getBoundingClientRect();
      const footerRect = footerRef.current?.getBoundingClientRect();
      const overGallery = Boolean(galleryRect && galleryRect.top <= probeY && galleryRect.bottom > probeY);
      const overFooter = Boolean(footerRect && footerRect.top <= probeY && footerRect.bottom > probeY);
      setEnteredDarkZone(overGallery || overFooter);
    };
    const onScrollOrResize = () => {
      if (!rafId) rafId = window.requestAnimationFrame(checkDarkBounds);
    };
    checkDarkBounds();
    window.addEventListener("scroll", onScrollOrResize, { passive: true });
    window.addEventListener("resize", onScrollOrResize);
    return () => {
      if (rafId) window.cancelAnimationFrame(rafId);
      window.removeEventListener("scroll", onScrollOrResize);
      window.removeEventListener("resize", onScrollOrResize);
    };
  }, []);

  // Pin Premotio 3D diagonal mosaic band so scrolling unfolds the 12 shader cards through space.
  useEffect(() => {
    const wrap = mosaicWrapRef.current;
    if (!wrap) return;
    const trigger = ScrollTrigger.create({
      trigger: wrap,
      start: "top top",
      end: "+=160%",
      pin: true,
      scrub: 0.35,
      anticipatePin: 1,
      onUpdate: (self) => {
        mosaicProgressRef.current = self.progress;
      },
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
      scrub: 0.35,
      anticipatePin: 1,
      onUpdate: (self) => {
        galleryProgressRef.current = self.progress;
      },
    });
    const refreshTimer = window.setTimeout(() => ScrollTrigger.refresh(), 250);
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

  const heroScrim = isDarkTheme
    ? "radial-gradient(ellipse 62% 44% at 50% 52%, rgba(24,25,28,0.84) 0%, rgba(24,25,28,0.46) 56%, rgba(24,25,28,0) 100%)"
    : "radial-gradient(ellipse 68% 46% at 50% 52%, rgba(244,244,245,0.92) 0%, rgba(244,244,245,0.68) 55%, rgba(244,244,245,0) 100%)";

  return (
    <LenisProvider>
      <div
        id="top"
        className={`relative min-h-screen transition-colors duration-300 ${
          isDarkTheme ? "bg-[#18191c] text-white" : "bg-[#f4f4f5] text-[#0d0d10]"
        }`}
      >
        {/* Brief Premotio-inspired preloader */}
        <AnimatePresence>
          {!preloaderDone && (
            <motion.div
              key="preloader"
              initial={{ opacity: 1 }}
              exit={{ opacity: 0, transition: { duration: 0.45, ease: [0.22, 1, 0.36, 1] } }}
              className={`fixed inset-0 z-[100] flex flex-col items-center justify-center ${
                isDarkTheme ? "bg-[#18191c] text-white" : "bg-[#f4f4f5] text-[#0d0d10]"
              }`}
            >
              <motion.div
                initial={{ scale: 0.86, opacity: 0 }}
                animate={{ scale: 1, opacity: 1 }}
                transition={{ duration: 0.35 }}
                className={`flex h-16 w-16 items-center justify-center rounded-2xl shadow-2xl ${
                  isDarkTheme ? "bg-white text-black" : "bg-[#0d0d10] text-white"
                }`}
              >
                <Compass className="h-8 w-8" strokeWidth={1.9} />
              </motion.div>
              <div
                className={`mt-6 font-mono-tech text-xs tracking-[0.26em] uppercase ${
                  isDarkTheme ? "text-white/45" : "text-black/45"
                }`}
              >
                pathfinder 2.0
              </div>
              <div className="mt-2 font-mono-tech text-2xl font-medium tabular-nums">
                {String(loadCount).padStart(3, "0")}
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Floating frosted-glass pill nav with theme switch + active indicator */}
        <FloatingNav isDarkSection={surfaceDark} activeSection={activeSection} />

        {/* Fixed bottom corner micro-HUD (Jesper Landberg) */}
        <div
          aria-hidden="true"
          className={`pointer-events-none fixed bottom-4 left-5 z-40 hidden sm:flex items-center gap-2 rounded-full px-3 py-1 font-mono-tech text-[10px] uppercase tracking-[0.2em] transition-all duration-200 ${
            surfaceDark
              ? "glass-pill-dark text-white/75"
              : "glass-pill-light text-black/65"
          }`}
        >
          <span className="inline-block h-1.5 w-1.5 rounded-full bg-emerald-500" />
          <span>{surfaceDark ? "RUST · PYO3 V2" : "PATHFINDER 2.0"}</span>
        </div>
        <div
          aria-hidden="true"
          className={`pointer-events-none fixed bottom-4 right-5 z-40 hidden sm:flex items-center gap-2 rounded-full px-3 py-1 font-mono-tech text-[10px] uppercase tracking-[0.2em] transition-all duration-200 ${
            surfaceDark
              ? "glass-pill-dark text-white/75"
              : "glass-pill-light text-black/65"
          }`}
        >
          <span>PY 83.8% · RS 16.2%</span>
          <span className="opacity-40">·</span>
          <span>50/50 PASS</span>
        </div>

        {/* 1. HERO — Premotio editorial canvas (White OR Matte Charcoal) + GLSL shader cards */}
        <section
          className={`relative flex min-h-screen flex-col justify-between overflow-hidden px-6 md:px-14 lg:px-20 pt-32 pb-20 transition-colors duration-300 ${
            isDarkTheme ? "bg-[#18191c] editorial-grain-dark" : "bg-[#f4f4f5] editorial-grain-light"
          }`}
        >
          <HeroField3D theme={theme} />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 z-[1]"
            style={{ background: heroScrim }}
          />
          <RulerTicks tone={isDarkTheme ? "dark" : "light"} />

          <div className="relative z-10 flex items-center justify-between font-mono-tech text-[11px] uppercase tracking-[0.2em] max-w-7xl mx-auto w-full">
            <span
              className={`rounded-full px-3 py-1 ${
                isDarkTheme ? "glass-pill-dark text-white/70" : "glass-pill-light text-black/60"
              }`}
            >
              Verifiable Research-to-Code
            </span>
            <span
              className={`hidden sm:inline rounded-full px-3 py-1 ${
                isDarkTheme ? "glass-pill-dark text-white/70" : "glass-pill-light text-black/60"
              }`}
            >
              FastAPI · LangGraph · Rust PyO3
            </span>
          </div>

          <div className="relative z-10 mx-auto max-w-7xl w-full my-auto py-16">
            <div className="grid grid-cols-1 lg:grid-cols-12 items-end gap-8">
              <div className="lg:col-span-8">
                <KineticWords
                  delay={0.35}
                  className={`text-[clamp(3.2rem,8.4vw,8.1rem)] font-semibold tracking-[-0.045em] leading-[0.95] ${
                    isDarkTheme ? "text-white" : "text-[#0d0d10]"
                  }`}
                  lines={[
                    ["Read", "first."],
                    [
                      <span key="prove" className={isDarkTheme ? "text-white/38" : "text-black/35"}>
                        Prove
                      </span>,
                      <span key="the" className={isDarkTheme ? "text-white/38" : "text-black/35"}>
                        the
                      </span>,
                      <span
                        key="plan"
                        className={`inline-flex items-center justify-center rounded-full border px-6 sm:px-8 pb-[0.12em] pt-[0.02em] leading-[1.02] align-baseline backdrop-blur-sm ${
                          isDarkTheme
                            ? "border-white/25 bg-white/[0.08] text-white"
                            : "border-black/20 bg-white/80 text-[#0d0d10]"
                        }`}
                      >
                        plan
                      </span>,
                    ],
                  ]}
                />
              </div>

              <motion.div
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.75, delay: 0.55, ease: [0.22, 1, 0.36, 1] }}
                className="lg:col-span-4 space-y-6 lg:pb-3"
              >
                <p
                  className={`text-sm sm:text-[15px] leading-relaxed max-w-sm ${
                    isDarkTheme ? "text-white/62" : "text-black/65"
                  }`}
                >
                  Most AI tools skim a summary and invent paths, citations, and advice. PathFinder maps real repositories, balances multi-paper evidence, catches gaps, and audits every claim deterministically.
                </p>
                <div className="flex flex-wrap items-center gap-3">
                  <MagneticWrap strength={0.22}>
                    <Link
                      href="/workbench"
                      className={`inline-flex items-center gap-2 rounded-full px-6 py-3 text-sm font-medium transition-transform active:scale-[0.98] ${
                        isDarkTheme
                          ? "bg-white text-black hover:bg-white/90"
                          : "bg-[#0d0d10] text-white hover:bg-black/85"
                      }`}
                    >
                      <span>Launch Workbench</span>
                      <ArrowUpRight className="h-4 w-4" />
                    </Link>
                  </MagneticWrap>
                  <MagneticWrap strength={0.16}>
                    <a
                      href="#gallery"
                      className={`inline-flex items-center gap-2 rounded-full border px-5 py-3 text-sm font-medium backdrop-blur-sm transition-colors ${
                        isDarkTheme
                          ? "border-white/20 bg-white/[0.06] text-white hover:bg-white/[0.14]"
                          : "border-black/15 bg-white/65 text-[#0d0d10] hover:bg-white"
                      }`}
                    >
                      <span>Explore 3D Stack</span>
                      <ArrowRight className="h-4 w-4" />
                    </a>
                  </MagneticWrap>
                </div>
              </motion.div>
            </div>
          </div>

          <div
            className={`relative z-10 flex items-center justify-between font-mono-tech text-[10px] uppercase tracking-[0.2em] max-w-7xl mx-auto w-full ${
              isDarkTheme ? "text-white/45" : "text-black/45"
            }`}
          >
            <span>↓ Scroll to unfold shaders &amp; pipeline</span>
            <span className="inline-flex items-center gap-1.5">
              <Lock className="h-3 w-3" />
              RAM-only BYOK &amp; GitHub PAT
            </span>
          </div>
        </section>

        {/* 2. THESIS — Scroll-scrubbed word opacity + 4-Layer Anti-Hallucination Shield */}
        <section
          id="thesis"
          className={`relative border-t py-28 sm:py-36 px-6 md:px-14 lg:px-20 transition-colors duration-300 ${
            isDarkTheme ? "bg-[#18191c] text-white border-white/10" : "bg-[#f4f4f5] text-[#0d0d10] border-black/10"
          }`}
        >
          <RulerTicks tone={isDarkTheme ? "dark" : "light"} />
          <div className="mx-auto max-w-6xl">
            <p
              className={`font-mono-tech text-[11px] uppercase tracking-[0.22em] mb-6 ${
                isDarkTheme ? "text-white/45" : "text-black/45"
              }`}
            >
              The Anti-Bluff Thesis
            </p>
            <ScrubHeadline
              tone={isDarkTheme ? "dark" : "light"}
              className={`text-[clamp(2.3rem,5.4vw,4.9rem)] font-semibold tracking-[-0.04em] leading-[1.02] ${
                isDarkTheme ? "text-white" : "text-[#0d0d10]"
              }`}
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

            <div className="relative mt-20">
              {/* Subtle refracted light & architectural grid behind the glass panes so blur visibly reads as glass */}
              <div aria-hidden="true" className="pointer-events-none absolute -inset-x-6 -inset-y-8 overflow-hidden rounded-[40px]">
                <div
                  className={`absolute left-[6%] top-1/2 -translate-y-1/2 h-52 w-52 rounded-full blur-3xl ${
                    isDarkTheme ? "bg-sky-400/20" : "bg-sky-400/25"
                  }`}
                />
                <div
                  className={`absolute left-[38%] top-[18%] h-48 w-60 rounded-full blur-3xl ${
                    isDarkTheme ? "bg-white/14" : "bg-slate-400/28"
                  }`}
                />
                <div
                  className={`absolute right-[8%] bottom-[12%] h-52 w-56 rounded-full blur-3xl ${
                    isDarkTheme ? "bg-emerald-400/18" : "bg-emerald-400/22"
                  }`}
                />
                <div
                  className="absolute inset-0 opacity-45"
                  style={{
                    backgroundImage: isDarkTheme
                      ? "linear-gradient(to right, rgba(255,255,255,0.08) 1px, transparent 1px), linear-gradient(to bottom, rgba(255,255,255,0.08) 1px, transparent 1px)"
                      : "linear-gradient(to right, rgba(13,13,16,0.07) 1px, transparent 1px), linear-gradient(to bottom, rgba(13,13,16,0.07) 1px, transparent 1px)",
                    backgroundSize: "36px 36px",
                    maskImage: "radial-gradient(ellipse 88% 85% at 50% 50%, black 35%, transparent 100%)",
                  }}
                />
              </div>

              <div className="relative z-10 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
                {SHIELD_LAYERS.map((layer) => (
                  <div
                    key={layer.num}
                    className={`group relative overflow-hidden rounded-3xl p-6 sm:p-7 transition-all duration-300 hover:-translate-y-1 flex flex-col justify-between min-h-[225px] ${
                      isDarkTheme ? "glass-slab-dark" : "glass-slab-light"
                    }`}
                  >
                    {/* Diagonal optical specular sheen sweeping across the pane on hover */}
                    <div
                      aria-hidden="true"
                      className="pointer-events-none absolute inset-0 -translate-x-full group-hover:translate-x-full transition-transform duration-1000 ease-out"
                      style={{
                        background: isDarkTheme
                          ? "linear-gradient(115deg, transparent 25%, rgba(255,255,255,0.12) 50%, transparent 75%)"
                          : "linear-gradient(115deg, transparent 25%, rgba(255,255,255,0.72) 50%, transparent 75%)",
                      }}
                    />

                    {/* Subtle top-left glass reflection arc */}
                    <div
                      aria-hidden="true"
                      className="pointer-events-none absolute -top-10 -left-10 h-28 w-28 rounded-full blur-2xl"
                      style={{
                        background: isDarkTheme ? "rgba(255,255,255,0.08)" : "rgba(255,255,255,0.75)",
                      }}
                    />

                    <div
                      className={`relative z-10 flex items-center justify-between font-mono-tech text-[11px] ${
                        isDarkTheme ? "text-white/55" : "text-black/50"
                      }`}
                    >
                      <span>LAYER {layer.num}</span>
                      <ShieldCheck className="h-3.5 w-3.5 opacity-75" />
                    </div>
                    <div className="relative z-10 mt-8">
                      <h3
                        className={`text-lg font-semibold tracking-[-0.02em] ${
                          isDarkTheme
                            ? "text-white"
                            : "text-[#0d0d10]/90 [text-shadow:0_1px_0_rgba(255,255,255,0.85)]"
                        }`}
                      >
                        {layer.title}
                      </h3>
                      <p
                        className={`mt-2 text-[13px] leading-relaxed ${
                          isDarkTheme
                            ? "text-white/62"
                            : "text-black/62 [text-shadow:0_1px_0_rgba(255,255,255,0.65)]"
                        }`}
                      >
                        {layer.body}
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </section>

        {/* 3. INTERACTIVE CAPABILITY STACK (Premotio Library vibe) */}
        <CapabilityShowcase theme={theme} />

        {/* 4. PINNED 3D DIAGONAL CARD MOSAIC (Premotio signature spatial transition) */}
        <section
          id="mosaic"
          ref={mosaicWrapRef}
          className={`relative h-screen w-full overflow-hidden border-t transition-colors duration-300 ${
            isDarkTheme ? "bg-[#18191c] text-white border-white/10" : "bg-[#f4f4f5] text-[#0d0d10] border-black/10"
          }`}
        >
          {/* Ambient refraction orbs + masked architectural grid so WebGL glass cards show depth */}
          <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
            <div
              className={`absolute left-[14%] top-[16%] h-[28rem] w-[28rem] rounded-full blur-[110px] ${
                isDarkTheme ? "bg-sky-400/20" : "bg-sky-400/26"
              }`}
            />
            <div
              className={`absolute left-[42%] top-[44%] h-[26rem] w-[30rem] rounded-full blur-[120px] ${
                isDarkTheme ? "bg-violet-400/16" : "bg-slate-400/26"
              }`}
            />
            <div
              className={`absolute right-[12%] bottom-[12%] h-[28rem] w-[28rem] rounded-full blur-[110px] ${
                isDarkTheme ? "bg-emerald-400/18" : "bg-emerald-400/22"
              }`}
            />
            <div
              className="absolute inset-0 opacity-55"
              style={{
                backgroundImage: isDarkTheme
                  ? "linear-gradient(to right, rgba(255,255,255,0.085) 1px, transparent 1px), linear-gradient(to bottom, rgba(255,255,255,0.085) 1px, transparent 1px)"
                  : "linear-gradient(to right, rgba(13,13,16,0.07) 1px, transparent 1px), linear-gradient(to bottom, rgba(13,13,16,0.07) 1px, transparent 1px)",
                backgroundSize: "48px 48px",
                maskImage: "radial-gradient(ellipse 82% 76% at 50% 50%, black 32%, transparent 100%)",
              }}
            />
          </div>

          <RulerTicks tone={isDarkTheme ? "dark" : "light"} />
          <MosaicShowcase3D theme={theme} progressRef={mosaicProgressRef} />

          <div className="pointer-events-none relative z-10 flex h-full flex-col justify-between px-6 md:px-14 lg:px-20 pt-24 pb-16">
            <div className="flex items-center justify-between font-mono-tech text-[10px] uppercase tracking-[0.24em]">
              <span
                className={`rounded-full px-3 py-1 ${
                  isDarkTheme ? "glass-pill-dark text-white/70" : "glass-pill-light text-black/60"
                }`}
              >
                Spatial System Field · 12 Artifacts
              </span>
              <span
                className={`hidden sm:inline rounded-full px-3 py-1 ${
                  isDarkTheme ? "glass-pill-dark text-white/70" : "glass-pill-light text-black/60"
                }`}
              >
                GLSL Bend · Velocity Chroma
              </span>
            </div>

            <div className="flex justify-center">
              <p
                className={`rounded-full px-4 py-1.5 font-mono-tech text-[10px] uppercase tracking-[0.22em] ${
                  isDarkTheme ? "glass-pill-dark text-white/75" : "glass-pill-light text-black/65"
                }`}
              >
                Keep scrolling to twist the pipeline field
              </p>
            </div>
          </div>
        </section>

        {/* 5. WORKBENCH MOCKUP FRAMED BEHIND FANNED CARDS (Premotio editor showcase) */}
        <WorkbenchFanPreview theme={theme} />

        {/* 6. PINNED 3D GALLERY RIBBON (Jesper Landberg pitch-black gallery) */}
        <section
          id="gallery"
          ref={galleryWrapRef}
          className={`relative h-screen w-full overflow-hidden text-white transition-colors duration-300 ${
            isDarkTheme ? "bg-[#18191c]" : "bg-black"
          }`}
        >
          <RulerTicks tone="dark" />
          <GalleryRibbon3D
            theme={theme}
            progressRef={galleryProgressRef}
            onActiveChange={handleActiveCardChange}
          />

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

        {/* 7. RUST PYO3 V2 BENCHMARKS (follows active White / Solid Black theme) */}
        <BenchmarksBand theme={theme} />

        {/* 8. DRAMATIC BLACK FINALE CTA & OVERSIZED WORDMARK (Premotio footer) */}
        <footer
          ref={footerRef}
          className={`relative overflow-hidden text-white pt-28 pb-16 px-6 md:px-14 lg:px-20 border-t border-white/10 transition-colors duration-300 ${
            isDarkTheme ? "bg-[#18191c]" : "bg-black"
          }`}
        >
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
                <MagneticWrap strength={0.22}>
                  <Link
                    href="/workbench"
                    className="inline-flex items-center justify-center gap-2 rounded-full bg-white px-7 py-3.5 text-sm font-medium text-black transition-colors hover:bg-white/90"
                  >
                    <span>Open Workbench</span>
                    <ArrowUpRight className="h-4 w-4" />
                  </Link>
                </MagneticWrap>
                <MagneticWrap strength={0.16}>
                  <a
                    href="https://github.com/orewaxshashwat/PathFinder"
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center justify-center gap-2 rounded-full border border-white/20 px-6 py-3.5 text-sm font-medium text-white transition-colors hover:border-white/50"
                  >
                    <span>GitHub Repo</span>
                    <ArrowUpRight className="h-4 w-4" />
                  </a>
                </MagneticWrap>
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
    </LenisProvider>
  );
}
