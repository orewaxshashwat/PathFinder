"use client";

import { ArrowLeft, Compass, KeyRound, Plus, RefreshCw } from "lucide-react";
import Link from "next/link";
import { ThemeToggleButton } from "@/components/landing/MotionPrimitives";
import { useSecrets } from "@/context/secrets";
import type { HealthResponse } from "@/types/api";

interface WorkbenchTopBarProps {
  isDark: boolean;
  health: HealthResponse | null;
  healthError: string | null;
  checkingHealth: boolean;
  onRefreshHealth: () => void;
  onOpenSecrets: () => void;
  onNewRun: () => void;
}

export function WorkbenchTopBar({
  isDark,
  health,
  healthError,
  checkingHealth,
  onRefreshHealth,
  onOpenSecrets,
  onNewRun,
}: WorkbenchTopBarProps) {
  const { hasByok, hasGithubToken } = useSecrets();
  const hasAnySecret = hasByok || hasGithubToken;

  const providers = health?.providers ? Object.entries(health.providers) : [];

  return (
    <header
      className={`sticky top-0 z-30 flex h-14 items-center justify-between gap-3 border-b px-4 sm:px-6 backdrop-blur-xl transition-colors ${
        isDark
          ? "border-white/10 bg-[#18191c]/82 text-white"
          : "border-black/10 bg-[#f4f4f5]/85 text-[#0d0d10]"
      }`}
    >
      <div className="flex items-center gap-3 min-w-0">
        <Link
          href="/"
          className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium transition shrink-0 ${
            isDark
              ? "border-white/14 text-white/75 hover:border-white/35 hover:text-white"
              : "border-black/12 text-black/70 hover:border-black/30 hover:text-black"
          }`}
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">Showcase</span>
        </Link>

        <div className="flex items-center gap-2 min-w-0">
          <div
            className={`flex h-7 w-7 items-center justify-center rounded-lg shrink-0 ${
              isDark ? "bg-white text-[#18191c]" : "bg-[#0d0d10] text-white"
            }`}
          >
            <Compass className="h-3.5 w-3.5" strokeWidth={2} />
          </div>
          <span className="font-semibold tracking-tight text-sm truncate">pathfinder workbench</span>
        </div>

        <button
          type="button"
          onClick={onRefreshHealth}
          title={healthError ? `Backend offline: ${healthError}` : "Re-check FastAPI /health"}
          className={`hidden md:inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-mono-tech text-[10px] uppercase tracking-[0.12em] transition cursor-pointer shrink-0 ${
            health?.status === "ok"
              ? isDark
                ? "border-emerald-400/25 bg-emerald-500/10 text-emerald-300"
                : "border-emerald-600/20 bg-emerald-500/10 text-emerald-800"
              : health
                ? isDark
                  ? "border-amber-400/25 bg-amber-500/10 text-amber-300"
                  : "border-amber-600/20 bg-amber-500/10 text-amber-800"
                : isDark
                  ? "border-rose-400/25 bg-rose-500/10 text-rose-300"
                  : "border-rose-600/20 bg-rose-500/10 text-rose-800"
          }`}
        >
          <span
            className={`h-1.5 w-1.5 rounded-full ${
              health?.status === "ok"
                ? "bg-emerald-400"
                : health
                  ? "bg-amber-400"
                  : "bg-rose-400"
            }`}
          />
          <span>
            {checkingHealth
              ? "CHECKING"
              : health
                ? `${health.status} · v${health.version}`
                : "API OFFLINE"}
          </span>
          <RefreshCw className={`h-2.5 w-2.5 ${checkingHealth ? "animate-spin" : "opacity-60"}`} />
        </button>

        {providers.length > 0 && (
          <div className="hidden xl:flex items-center gap-1">
            {providers.map(([name, ready]) => (
              <span
                key={name}
                title={`${name}: ${ready ? "configured" : "not configured"}`}
                className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono-tech text-[9px] uppercase tracking-[0.1em] ${
                  ready
                    ? isDark
                      ? "border-white/14 bg-white/[0.06] text-white/80"
                      : "border-black/12 bg-white text-black/80"
                    : isDark
                      ? "border-white/8 text-white/28"
                      : "border-black/8 text-black/30"
                }`}
              >
                <span className={`h-1 w-1 rounded-full ${ready ? "bg-emerald-400" : "bg-current opacity-40"}`} />
                {name}
              </span>
            ))}
          </div>
        )}
      </div>

      <div className="flex items-center gap-2 shrink-0">
        <button
          type="button"
          onClick={onOpenSecrets}
          className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 font-mono-tech text-[10px] uppercase tracking-[0.12em] transition cursor-pointer ${
            hasAnySecret
              ? isDark
                ? "border-emerald-400/35 bg-emerald-500/12 text-emerald-200 hover:bg-emerald-500/20"
                : "border-emerald-600/30 bg-emerald-500/10 text-emerald-900 hover:bg-emerald-500/15"
              : isDark
                ? "border-white/14 bg-white/[0.04] text-white/75 hover:bg-white/[0.09]"
                : "border-black/12 bg-black/[0.03] text-black/70 hover:bg-black/[0.07]"
          }`}
        >
          <KeyRound className="h-3 w-3" />
          <span className="hidden sm:inline">
            {hasAnySecret
              ? `${hasByok && hasGithubToken ? "BYOK + PAT" : hasByok ? "BYOK" : "PAT"}`
              : "Keys"}
          </span>
          {hasAnySecret && <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />}
        </button>

        <ThemeToggleButton surfaceDark={isDark} />

        <button
          type="button"
          onClick={onNewRun}
          className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium transition cursor-pointer ${
            isDark
              ? "bg-white text-[#18191c] hover:bg-white/90"
              : "bg-[#0d0d10] text-white hover:bg-black/85"
          }`}
        >
          <Plus className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">New Run</span>
        </button>
      </div>
    </header>
  );
}
