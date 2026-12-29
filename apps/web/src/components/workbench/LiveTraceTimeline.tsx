"use client";

import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Database,
  GitBranch,
  Globe,
  Loader2,
  Play,
  Sparkles,
  XCircle,
} from "lucide-react";
import { useState } from "react";
import type { RunStatus, TraceEventItem } from "@/types/api";

interface LiveTraceTimelineProps {
  isDark: boolean;
  events: TraceEventItem[];
  status: RunStatus;
  streaming: boolean;
  streamError: string | null;
  errorMessage?: string | null;
  onResume?: () => void;
  resuming?: boolean;
}

function eventIcon(type: string) {
  switch (type) {
    case "cache_checked":
    case "knowledge_cached":
      return Database;
    case "repo_profiled":
      return GitBranch;
    case "urls_fetched":
    case "web_searched":
      return Globe;
    case "rag_indexed":
      return Sparkles;
    case "run_completed":
      return CheckCircle2;
    case "stage_warning":
      return AlertTriangle;
    case "run_failed":
      return XCircle;
    default:
      return Play;
  }
}

export function LiveTraceTimeline({
  isDark,
  events,
  status,
  streaming,
  streamError,
  errorMessage,
  onResume,
  resuming,
}: LiveTraceTimelineProps) {
  const [expandedSeq, setExpandedSeq] = useState<number | null>(null);
  const [collapsed, setCollapsed] = useState(false);

  const isRunning = status === "queued" || status === "running" || streaming;
  const canResume = (status === "degraded" || status === "failed") && Boolean(onResume);

  return (
    <section
      className={`rounded-3xl p-4 sm:p-5 transition-colors ${
        isDark ? "glass-slab-dark" : "glass-slab-light"
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <button
          type="button"
          onClick={() => setCollapsed((v) => !v)}
          className="inline-flex items-center gap-2 text-left cursor-pointer"
        >
          {collapsed ? <ChevronRight className="h-4 w-4 opacity-60" /> : <ChevronDown className="h-4 w-4 opacity-60" />}
          <span className="font-mono-tech text-[11px] uppercase tracking-[0.18em] font-medium">
            Execution Trace
          </span>
          <span
            className={`rounded-full border px-2 py-0.5 font-mono-tech text-[10px] tabular-nums ${
              isDark ? "border-white/12 text-white/55" : "border-black/10 text-black/55"
            }`}
          >
            {events.length} event{events.length === 1 ? "" : "s"}
          </span>
          {isRunning && (
            <span className="inline-flex items-center gap-1.5 font-mono-tech text-[10px] text-sky-400">
              <Loader2 className="h-3 w-3 animate-spin" />
              SSE LIVE
            </span>
          )}
        </button>

        {canResume && (
          <button
            type="button"
            disabled={resuming}
            onClick={onResume}
            className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 font-mono-tech text-[10px] uppercase tracking-[0.12em] transition cursor-pointer disabled:opacity-50 ${
              isDark
                ? "border-amber-400/35 bg-amber-500/12 text-amber-200 hover:bg-amber-500/20"
                : "border-amber-600/30 bg-amber-500/10 text-amber-900 hover:bg-amber-500/15"
            }`}
          >
            {resuming ? <Loader2 className="h-3 w-3 animate-spin" /> : <Play className="h-3 w-3" />}
            Resume Checkpoint
          </button>
        )}
      </div>

      {(errorMessage || streamError) && (
        <div
          className={`mt-3 rounded-xl border p-2.5 text-xs ${
            isDark
              ? "border-rose-400/30 bg-rose-500/12 text-rose-200"
              : "border-rose-600/25 bg-rose-500/10 text-rose-900"
          }`}
        >
          {errorMessage || streamError}
        </div>
      )}

      {!collapsed && (
        <ol className="mt-4 space-y-2 max-h-72 overflow-y-auto pr-1">
          {events.length === 0 ? (
            <li
              className={`font-mono-tech text-xs py-2 ${
                isDark ? "text-white/45" : "text-black/45"
              }`}
            >
              Waiting for first SSE frame…
            </li>
          ) : (
            events.map((ev) => {
              const Icon = eventIcon(ev.event_type);
              const hasPayload = ev.payload && Object.keys(ev.payload).length > 0;
              const isExpanded = expandedSeq === ev.seq;
              const isWarn = ev.event_type === "stage_warning";
              const isErr = ev.event_type === "run_failed";
              const isDone = ev.event_type === "run_completed";

              return (
                <li
                  key={ev.seq}
                  className={`rounded-2xl border px-3 py-2 text-xs transition ${
                    isErr
                      ? isDark
                        ? "border-rose-400/25 bg-rose-500/10"
                        : "border-rose-600/20 bg-rose-500/[0.07]"
                      : isWarn
                        ? isDark
                          ? "border-amber-400/25 bg-amber-500/10"
                          : "border-amber-600/20 bg-amber-500/[0.07]"
                        : isDone
                          ? isDark
                            ? "border-emerald-400/25 bg-emerald-500/10"
                            : "border-emerald-600/20 bg-emerald-500/[0.07]"
                          : isDark
                            ? "border-white/10 bg-[#141518]/65"
                            : "border-black/8 bg-white/70"
                  }`}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-start gap-2.5 min-w-0">
                      <Icon
                        className={`h-3.5 w-3.5 shrink-0 mt-0.5 ${
                          isErr
                            ? "text-rose-400"
                            : isWarn
                              ? "text-amber-400"
                              : isDone
                                ? "text-emerald-400"
                                : "opacity-60"
                        }`}
                      />
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-mono-tech text-[10px] opacity-45 tabular-nums">
                            #{String(ev.seq).padStart(2, "0")}
                          </span>
                          <span className="font-mono-tech text-[10px] uppercase tracking-[0.1em] font-medium">
                            {ev.event_type}
                          </span>
                          {ev.node_name && (
                            <span
                              className={`rounded px-1.5 py-0.5 font-mono-tech text-[9px] ${
                                isDark ? "bg-white/10 text-white/70" : "bg-black/[0.06] text-black/65"
                              }`}
                            >
                              {ev.node_name}
                            </span>
                          )}
                        </div>
                        <p className={`mt-0.5 leading-snug ${isDark ? "text-white/80" : "text-black/80"}`}>
                          {ev.message}
                        </p>
                      </div>
                    </div>

                    {hasPayload && (
                      <button
                        type="button"
                        onClick={() => setExpandedSeq(isExpanded ? null : ev.seq)}
                        className={`shrink-0 rounded-full border px-2 py-0.5 font-mono-tech text-[9px] uppercase tracking-[0.1em] cursor-pointer ${
                          isDark
                            ? "border-white/12 text-white/55 hover:text-white"
                            : "border-black/10 text-black/55 hover:text-black"
                        }`}
                      >
                        {isExpanded ? "Hide" : "JSON"}
                      </button>
                    )}
                  </div>

                  {isExpanded && hasPayload && (
                    <pre
                      className={`mt-2 overflow-x-auto rounded-xl border p-2.5 font-mono-tech text-[10px] leading-relaxed ${
                        isDark
                          ? "border-white/10 bg-[#0f1013] text-white/75"
                          : "border-black/10 bg-[#f4f4f5] text-black/75"
                      }`}
                    >
                      {JSON.stringify(ev.payload, null, 2)}
                    </pre>
                  )}
                </li>
              );
            })
          )}
        </ol>
      )}
    </section>
  );
}
