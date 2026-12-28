"use client";

import { ArrowLeft, Compass, Lock, Server, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { API_BASE_URL, fetchHealth } from "@/lib/api";
import type { HealthResponse } from "@/types/api";

/**
 * Interim M6b workbench shell verifying live `/health` connectivity and RAM-only posture.
 * M6c + M6d replace this with the full composer, live SSE timeline, Grounding Audit,
 * Gap Matrix, Click-to-Proof Evidence Drawer, and interactive Blast-Radius Graph.
 */
export default function WorkbenchPreviewPage() {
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
    <div className="min-h-screen bg-[#070709] text-[#f7f6f2] px-6 md:px-14 lg:px-20 py-10">
      <div className="mx-auto max-w-5xl">
        <header className="flex items-center justify-between border-b border-white/10 pb-6">
          <Link
            href="/"
            className="inline-flex items-center gap-2 rounded-full border border-white/15 px-4 py-1.5 text-sm text-white/80 hover:text-white hover:border-[#ff4d1c] transition"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            <span>Back to Showcase</span>
          </Link>
          <div className="flex items-center gap-2 font-semibold tracking-tight text-sm">
            <span className="flex h-6 w-6 items-center justify-center rounded-md bg-[#ff4d1c] text-white">
              <Compass className="h-3.5 w-3.5" />
            </span>
            <span>pathfinder workbench</span>
          </div>
        </header>

        <main className="py-16 space-y-8">
          <div>
            <p className="font-mono-tech text-[11px] uppercase tracking-[0.22em] text-white/45 mb-3">
              Milestone 6a + 6b · Live Backend Probe
            </p>
            <h1 className="text-4xl sm:text-5xl font-semibold tracking-[-0.035em] leading-[1.05]">
              Workbench shell ready.
            </h1>
            <p className="mt-4 max-w-2xl text-sm sm:text-base leading-relaxed text-white/60">
              Typed REST client (<code className="font-mono-tech text-white/80">src/lib/api.ts</code>), custom <code className="font-mono-tech text-white/80">fetch</code> SSE reader (<code className="font-mono-tech text-white/80">src/lib/sse.ts</code>), and RAM-only <code className="font-mono-tech text-white/80">SecretsProvider</code> are wired. Once you approve the visual feel of <code className="font-mono-tech text-white/80">/</code>, we will plug in the full composer, live trace timeline, Gap Matrix, Evidence Drawer, and Blast-Radius Graph here (M6c + M6d).
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="rounded-2xl border border-white/12 bg-white/[0.03] p-5 space-y-2">
              <div className="flex items-center justify-between text-white/50 font-mono-tech text-[11px]">
                <span>FASTAPI /HEALTH</span>
                <Server className="h-3.5 w-3.5" />
              </div>
              {checking ? (
                <div className="text-sm text-white/50">Checking {API_BASE_URL}…</div>
              ) : health ? (
                <div>
                  <div className="text-lg font-semibold text-emerald-400">
                    {health.status.toUpperCase()} · v{health.version}
                  </div>
                  <div className="mt-1 font-mono-tech text-[11px] text-white/50">
                    SQLite: {health.checks.sqlite ? "ok" : "down"} · Chroma: {health.checks.chroma ? "ok" : "down"}
                  </div>
                </div>
              ) : (
                <div>
                  <div className="text-lg font-semibold text-amber-300">Not running locally</div>
                  <div className="mt-1 font-mono-tech text-[11px] text-white/45 break-words">
                    {error} — start <span className="text-white/75">uvicorn app.main:app --port 8000</span>
                  </div>
                </div>
              )}
            </div>

            <div className="rounded-2xl border border-white/12 bg-white/[0.03] p-5 space-y-2">
              <div className="flex items-center justify-between text-white/50 font-mono-tech text-[11px]">
                <span>SECRET STORAGE</span>
                <Lock className="h-3.5 w-3.5" />
              </div>
              <div className="text-lg font-semibold text-white">RAM-Only Active</div>
              <div className="font-mono-tech text-[11px] text-white/50">
                No localStorage, sessionStorage, or cookies
              </div>
            </div>

            <div className="rounded-2xl border border-white/12 bg-white/[0.03] p-5 space-y-2">
              <div className="flex items-center justify-between text-white/50 font-mono-tech text-[11px]">
                <span>NEXT STEP</span>
                <ShieldCheck className="h-3.5 w-3.5" />
              </div>
              <div className="text-lg font-semibold text-white">M6c + M6d</div>
              <div className="font-mono-tech text-[11px] text-white/50">
                Composer · SSE · Gap Matrix · Graph
              </div>
            </div>
          </div>
        </main>
      </div>
    </div>
  );
}
