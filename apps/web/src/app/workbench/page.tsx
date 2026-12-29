"use client";

import { ArrowLeft, Compass, Lock, Server, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ThemeToggleButton } from "@/components/landing/MotionPrimitives";
import { useTheme } from "@/context/theme";
import { API_BASE_URL, fetchHealth } from "@/lib/api";
import type { HealthResponse } from "@/types/api";

/**
 * Interim M6b workbench shell verifying live `/health` connectivity, theme switching,
 * and RAM-only posture. M6c + M6d expand this into the full interactive research workbench.
 */
export default function WorkbenchPreviewPage() {
  const { theme } = useTheme();
  const isDark = theme === "dark";

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [checking, setChecking] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    fetchHealth(controller.signal)
      .then((data) => {
        setHealth(data);
        setError(null);
      })
      .catch((err) => {
        if (!controller.signal.aborted) {
          setError(err instanceof Error ? err.message : "Backend offline");
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setChecking(false);
      });
    return () => controller.abort();
  }, []);

  return (
    <div
      className={`min-h-screen px-6 md:px-14 lg:px-20 py-10 transition-colors duration-300 ${
        isDark ? "bg-[#18191c] text-white" : "bg-[#f4f4f5] text-[#0d0d10]"
      }`}
    >
      <div className="mx-auto max-w-5xl">
        <header
          className={`flex items-center justify-between border-b pb-6 ${
            isDark ? "border-white/12" : "border-black/10"
          }`}
        >
          <Link
            href="/"
            className={`inline-flex items-center gap-2 rounded-full border px-4 py-1.5 text-sm transition ${
              isDark
                ? "border-white/15 text-white/80 hover:text-white hover:border-white/40"
                : "border-black/15 text-black/75 hover:text-black hover:border-black/40"
            }`}
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            <span>Back to Showcase</span>
          </Link>
          <div className="flex items-center gap-3">
            <ThemeToggleButton surfaceDark={isDark} />
            <div className="flex items-center gap-2 font-semibold tracking-tight text-sm">
              <Compass className="h-4 w-4" />
              <span>pathfinder workbench</span>
            </div>
          </div>
        </header>

        <main className="py-16 space-y-8">
          <div>
            <p className={`font-mono-tech text-[11px] uppercase tracking-[0.22em] mb-3 ${isDark ? "text-white/45" : "text-black/45"}`}>
              Milestone 6a + 6b · Live Backend Probe
            </p>
            <h1 className="text-4xl sm:text-5xl font-semibold tracking-[-0.035em] leading-[1.05]">
              Workbench shell ready.
            </h1>
            <p className={`mt-4 max-w-2xl text-sm sm:text-base leading-relaxed ${isDark ? "text-white/60" : "text-black/60"}`}>
              Typed REST client (<code className="font-mono-tech">src/lib/api.ts</code>), custom <code className="font-mono-tech">fetch</code> SSE reader (<code className="font-mono-tech">src/lib/sse.ts</code>), and RAM-only <code className="font-mono-tech">SecretsProvider</code> are wired. Once you approve the upgraded <code className="font-mono-tech">/</code> showcase, M6c + M6d will plug in the full composer, live trace timeline, Gap Matrix, Evidence Drawer, and Blast-Radius Graph.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div
              className={`rounded-2xl border p-5 space-y-2 ${
                isDark ? "border-white/12 bg-white/[0.03]" : "border-black/10 bg-white"
              }`}
            >
              <div className={`flex items-center justify-between font-mono-tech text-[11px] ${isDark ? "text-white/50" : "text-black/50"}`}>
                <span>FASTAPI /HEALTH</span>
                <Server className="h-3.5 w-3.5" />
              </div>
              {checking ? (
                <div className="text-sm opacity-60">Checking {API_BASE_URL}…</div>
              ) : health ? (
                <div>
                  <div className="text-lg font-semibold text-emerald-500">
                    {health.status.toUpperCase()} · v{health.version}
                  </div>
                  <div className="mt-1 font-mono-tech text-[11px] opacity-60">
                    SQLite: {health.checks.sqlite ? "ok" : "down"} · Chroma: {health.checks.chroma ? "ok" : "down"}
                  </div>
                </div>
              ) : (
                <div>
                  <div className={`text-lg font-semibold ${isDark ? "text-amber-300" : "text-amber-700"}`}>
                    Not running locally
                  </div>
                  <div className="mt-1 font-mono-tech text-[11px] opacity-60 break-words">
                    {error} — start <span>uvicorn app.main:app --port 8000</span>
                  </div>
                </div>
              )}
            </div>

            <div
              className={`rounded-2xl border p-5 space-y-2 ${
                isDark ? "border-white/12 bg-white/[0.03]" : "border-black/10 bg-white"
              }`}
            >
              <div className={`flex items-center justify-between font-mono-tech text-[11px] ${isDark ? "text-white/50" : "text-black/50"}`}>
                <span>SECRET STORAGE</span>
                <Lock className="h-3.5 w-3.5" />
              </div>
              <div className="text-lg font-semibold">RAM-Only Active</div>
              <div className="font-mono-tech text-[11px] opacity-60">
                No localStorage, sessionStorage, or cookies
              </div>
            </div>

            <div
              className={`rounded-2xl border p-5 space-y-2 ${
                isDark ? "border-white/12 bg-white/[0.03]" : "border-black/10 bg-white"
              }`}
            >
              <div className={`flex items-center justify-between font-mono-tech text-[11px] ${isDark ? "text-white/50" : "text-black/50"}`}>
                <span>NEXT STEP</span>
                <ShieldCheck className="h-3.5 w-3.5" />
              </div>
              <div className="text-lg font-semibold">M6c + M6d</div>
              <div className="font-mono-tech text-[11px] opacity-60">
                Composer · SSE · Gap Matrix · Graph
              </div>
            </div>
          </div>
        </main>
      </div>
    </div>
  );
}
