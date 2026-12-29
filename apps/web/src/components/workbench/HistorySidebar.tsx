"use client";

import { BookOpen, Code2, Clock, RefreshCw, Search } from "lucide-react";
import { useMemo, useState } from "react";
import type { RunCreatedResponse, RunSummaryItem } from "@/types/api";
import { RunComposer } from "./RunComposer";
import { formatRelativeTime, statusBadgeClasses } from "./types";

interface HistorySidebarProps {
  isDark: boolean;
  pane: "composer" | "history";
  onPaneChange: (pane: "composer" | "history") => void;
  runs: RunSummaryItem[];
  loadingRuns: boolean;
  runsError: string | null;
  activeRunId: string | null;
  onSelectRun: (runId: string) => void;
  onRefreshRuns: () => void;
  onRunCreated: (created: RunCreatedResponse) => void;
}

export function HistorySidebar({
  isDark,
  pane,
  onPaneChange,
  runs,
  loadingRuns,
  runsError,
  activeRunId,
  onSelectRun,
  onRefreshRuns,
  onRunCreated,
}: HistorySidebarProps) {
  const [search, setSearch] = useState("");

  const filteredRuns = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return runs;
    return runs.filter(
      (r) =>
        r.query.toLowerCase().includes(q) ||
        r.id.toLowerCase().includes(q) ||
        (r.repo_url ?? "").toLowerCase().includes(q),
    );
  }, [runs, search]);

  return (
    <aside
      className={`flex flex-col border-b lg:border-b-0 lg:border-r lg:h-[calc(100vh-3.5rem)] lg:sticky lg:top-14 transition-colors ${
        isDark
          ? "border-white/10 bg-[#18191c]"
          : "border-black/10 bg-[#f4f4f5]"
      }`}
    >
      {/* Composer / History tab bar */}
      <div className={`flex items-center gap-1 border-b p-2.5 ${isDark ? "border-white/10" : "border-black/10"}`}>
        {(
          [
            { id: "composer", label: "Composer" },
            { id: "history", label: `History (${runs.length})` },
          ] as const
        ).map((tab) => {
          const active = pane === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => onPaneChange(tab.id)}
              className={`flex-1 rounded-xl py-1.5 font-mono-tech text-[10px] uppercase tracking-[0.14em] transition cursor-pointer ${
                active
                  ? isDark
                    ? "bg-white/[0.12] text-white border border-white/16"
                    : "bg-white text-[#0d0d10] border border-black/10 shadow-sm"
                  : isDark
                    ? "text-white/45 hover:text-white/80"
                    : "text-black/45 hover:text-black/80"
              }`}
            >
              {tab.label}
            </button>
          );
        })}
      </div>

      <div className="flex-1 overflow-y-auto p-3.5">
        {pane === "composer" ? (
          <RunComposer isDark={isDark} onRunCreated={onRunCreated} />
        ) : (
          <div className="space-y-3">
            <div className="flex items-center gap-1.5">
              <div className="relative flex-1">
                <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 opacity-40" />
                <input
                  type="text"
                  placeholder="Filter runs…"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  className={`w-full rounded-xl border pl-8 pr-3 py-1.5 text-xs focus:outline-none ${
                    isDark
                      ? "border-white/12 bg-[#141518] text-white placeholder:text-white/30 focus:border-white/30"
                      : "border-black/12 bg-white text-[#0d0d10] placeholder:text-black/35 focus:border-black/30"
                  }`}
                />
              </div>
              <button
                type="button"
                aria-label="Refresh run history"
                onClick={onRefreshRuns}
                className={`rounded-xl border p-2 transition cursor-pointer ${
                  isDark
                    ? "border-white/12 text-white/60 hover:text-white"
                    : "border-black/12 text-black/60 hover:text-black"
                }`}
              >
                <RefreshCw className={`h-3.5 w-3.5 ${loadingRuns ? "animate-spin" : ""}`} />
              </button>
            </div>

            {runsError && (
              <div
                className={`rounded-xl border p-2.5 text-[11px] ${
                  isDark
                    ? "border-amber-400/25 bg-amber-500/10 text-amber-200"
                    : "border-amber-600/25 bg-amber-500/10 text-amber-900"
                }`}
              >
                {runsError}
              </div>
            )}

            {filteredRuns.length === 0 ? (
              <div
                className={`rounded-2xl border border-dashed p-6 text-center text-xs ${
                  isDark ? "border-white/12 text-white/45" : "border-black/12 text-black/45"
                }`}
              >
                {loadingRuns ? "Loading runs…" : search ? "No matching runs." : "No runs recorded yet. Launch one from Composer."}
              </div>
            ) : (
              <ul className="space-y-2">
                {filteredRuns.map((run) => {
                  const selected = run.id === activeRunId;
                  const score =
                    typeof run.grounding_score === "number" ? run.grounding_score : null;
                  return (
                    <li key={run.id}>
                      <button
                        type="button"
                        onClick={() => onSelectRun(run.id)}
                        className={`w-full text-left rounded-2xl border p-3 transition cursor-pointer ${
                          selected
                            ? isDark
                              ? "border-white/28 bg-white/[0.09] shadow-sm"
                              : "border-black/22 bg-white shadow-sm"
                            : isDark
                              ? "border-white/10 bg-[#202126]/60 hover:bg-[#202126] hover:border-white/18"
                              : "border-black/8 bg-white/75 hover:bg-white hover:border-black/15"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2 mb-1.5">
                          <span
                            className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono-tech text-[9px] uppercase tracking-[0.1em] ${statusBadgeClasses(run.status, isDark)}`}
                          >
                            {run.status}
                          </span>
                          <span
                            className={`inline-flex items-center gap-1 font-mono-tech text-[10px] ${
                              isDark ? "text-white/40" : "text-black/45"
                            }`}
                          >
                            {run.mode === "codebase" ? (
                              <Code2 className="h-3 w-3" />
                            ) : (
                              <BookOpen className="h-3 w-3" />
                            )}
                            {score !== null && (
                              <span
                                className={
                                  score >= 0.75
                                    ? isDark
                                      ? "text-emerald-300"
                                      : "text-emerald-700"
                                    : isDark
                                      ? "text-amber-300"
                                      : "text-amber-700"
                                }
                              >
                                {(score * 100).toFixed(0)}%
                              </span>
                            )}
                          </span>
                        </div>
                        <p className="text-xs font-medium leading-snug line-clamp-2">{run.query}</p>
                        <div
                          className={`mt-2 flex items-center justify-between gap-2 font-mono-tech text-[10px] ${
                            isDark ? "text-white/38" : "text-black/40"
                          }`}
                        >
                          <span className="truncate">{run.id.slice(0, 8)}</span>
                          <span className="inline-flex items-center gap-1 shrink-0">
                            <Clock className="h-2.5 w-2.5" />
                            {formatRelativeTime(run.created_at)}
                          </span>
                        </div>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        )}
      </div>
    </aside>
  );
}
