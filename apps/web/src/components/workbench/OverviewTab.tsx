"use client";

import {
  CheckCircle2,
  Cpu,
  Database,
  Download,
  ExternalLink,
  FileCode2,
  FileDown,
  GitCompare,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { getExportBibtexUrl, getExportPdfUrl } from "@/lib/api";
import type { Deliverable, RepoBlueprint } from "@/types/api";
import {
  type EvidenceSelection,
  cacheStatusLabel,
  findFileInBlueprints,
  findSymbolInBlueprints,
  safeHref,
  shortenPath,
} from "./types";

interface OverviewTabProps {
  isDark: boolean;
  runId: string;
  deliverable: Deliverable;
  blueprints: RepoBlueprint[];
  onSelectEvidence: (sel: EvidenceSelection) => void;
}

export function OverviewTab({
  isDark,
  runId,
  deliverable,
  blueprints,
  onSelectEvidence,
}: OverviewTabProps) {
  const report = deliverable.grounding_report;
  const score = report?.grounding_score ?? deliverable.grounding_score ?? 0;
  const pct = Math.max(0, Math.min(100, score * 100));
  const passed = report ? report.passed_cache_gate : score >= 0.75;
  const cache = deliverable.knowledge_cache;

  const radius = 36;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = circumference * (1 - pct / 100);

  const openPath = (path: string) => {
    const found = findFileInBlueprints(blueprints, path);
    if (found) {
      onSelectEvidence({ kind: "file", ...found });
    } else {
      onSelectEvidence({
        kind: "missing",
        label: path,
        detail: "This path was referenced in the grounding audit, but no profiled AST snapshot is attached to this run.",
      });
    }
  };

  const openSymbol = (symbol: string) => {
    const found = findSymbolInBlueprints(blueprints, symbol);
    if (found) {
      onSelectEvidence({ kind: "file", ...found });
    } else {
      onSelectEvidence({
        kind: "missing",
        label: symbol,
        detail: "This symbol was checked by the grounding audit, but its defining file is not present in the attached RepoBlueprint.",
      });
    }
  };

  return (
    <div className="space-y-5">
      {/* Top hero: Grounding Score gauge + exports + telemetry */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <div
          className={`xl:col-span-5 rounded-3xl p-5 flex items-center gap-5 ${
            isDark ? "glass-slab-dark" : "glass-slab-light"
          }`}
        >
          <div className="relative h-24 w-24 shrink-0">
            <svg viewBox="0 0 96 96" className="h-24 w-24 -rotate-90">
              <circle
                cx="48"
                cy="48"
                r={radius}
                fill="none"
                strokeWidth="7"
                className={isDark ? "stroke-white/10" : "stroke-black/10"}
              />
              <circle
                cx="48"
                cy="48"
                r={radius}
                fill="none"
                strokeWidth="7"
                strokeLinecap="round"
                strokeDasharray={circumference}
                strokeDashoffset={strokeDashoffset}
                className={passed ? "stroke-emerald-500" : "stroke-amber-500"}
              />
            </svg>
            <div className="absolute inset-0 flex flex-col items-center justify-center">
              <span className="text-xl font-semibold tabular-nums tracking-tight">
                {pct.toFixed(0)}%
              </span>
              <span className="font-mono-tech text-[9px] opacity-50">SCORE</span>
            </div>
          </div>

          <div className="min-w-0 space-y-1.5">
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-mono-tech text-[10px] uppercase tracking-[0.12em] ${
                passed
                  ? isDark
                    ? "border-emerald-400/30 bg-emerald-500/15 text-emerald-300"
                    : "border-emerald-600/25 bg-emerald-500/10 text-emerald-800"
                  : isDark
                    ? "border-amber-400/30 bg-amber-500/15 text-amber-300"
                    : "border-amber-600/25 bg-amber-500/10 text-amber-800"
              }`}
            >
              {passed ? <ShieldCheck className="h-3 w-3" /> : <ShieldAlert className="h-3 w-3" />}
              {passed ? "Cache Gate Passed (≥0.75)" : "Below Cache Gate"}
            </span>
            <h3 className="text-base font-semibold tracking-tight">Deterministic Grounding Audit</h3>
            {report && (
              <p className={`font-mono-tech text-[11px] tabular-nums ${isDark ? "text-white/55" : "text-black/55"}`}>
                {report.verified_claims} / {report.total_claims} claims verified
              </p>
            )}
          </div>
        </div>

        <div
          className={`xl:col-span-7 rounded-3xl p-5 flex flex-col justify-between gap-4 ${
            isDark ? "glass-slab-dark" : "glass-slab-light"
          }`}
        >
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
            <div>
              <div className={`font-mono-tech text-[10px] uppercase tracking-[0.12em] ${isDark ? "text-white/45" : "text-black/45"}`}>
                Provider
              </div>
              <div className="mt-1 inline-flex items-center gap-1.5 text-sm font-medium">
                <Cpu className="h-3.5 w-3.5 opacity-60" />
                <span>{deliverable.provider_used || "deterministic"}</span>
              </div>
              {deliverable.model_used && (
                <div className="font-mono-tech text-[10px] opacity-50 truncate">{deliverable.model_used}</div>
              )}
            </div>
            <div>
              <div className={`font-mono-tech text-[10px] uppercase tracking-[0.12em] ${isDark ? "text-white/45" : "text-black/45"}`}>
                Retrieval
              </div>
              <div className="mt-1 text-sm font-medium">{deliverable.retrieval_mode || "hybrid"}</div>
              <div className="font-mono-tech text-[10px] opacity-50 tabular-nums">
                {deliverable.evidence?.length ?? 0} chunks · {blueprints.length} repo{blueprints.length === 1 ? "" : "s"}
              </div>
            </div>
            <div>
              <div className={`font-mono-tech text-[10px] uppercase tracking-[0.12em] ${isDark ? "text-white/45" : "text-black/45"}`}>
                Fallback
              </div>
              <div className="mt-1 text-sm font-medium">
                {deliverable.degraded ? "Degraded" : deliverable.fallback_used ? "Yes" : "None"}
              </div>
              <div className="font-mono-tech text-[10px] opacity-50">
                {deliverable.response_language || "English"}
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 pt-2 border-t border-current/10">
            <a
              href={getExportPdfUrl(runId)}
              target="_blank"
              rel="noopener noreferrer"
              className={`inline-flex items-center gap-1.5 rounded-full px-4 py-2 text-xs font-medium transition ${
                isDark
                  ? "bg-white text-[#18191c] hover:bg-white/90"
                  : "bg-[#0d0d10] text-white hover:bg-black/85"
              }`}
            >
              <FileDown className="h-3.5 w-3.5" />
              <span>Export PDF</span>
            </a>
            <a
              href={getExportBibtexUrl(runId)}
              target="_blank"
              rel="noopener noreferrer"
              className={`inline-flex items-center gap-1.5 rounded-full border px-4 py-2 text-xs font-medium transition ${
                isDark
                  ? "border-white/18 text-white/85 hover:bg-white/[0.08]"
                  : "border-black/15 text-[#0d0d10] hover:bg-black/[0.05]"
              }`}
            >
              <Download className="h-3.5 w-3.5" />
              <span>Export BibTeX (.bib)</span>
            </a>
          </div>
        </div>
      </div>

      {/* Knowledge Cache + Blob-SHA Deltas */}
      {cache && (
        <div
          className={`rounded-3xl p-5 space-y-3 ${
            isDark ? "glass-slab-dark" : "glass-slab-light"
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Database className="h-4 w-4 opacity-70" />
              <h4 className="text-sm font-semibold">Knowledge Cache</h4>
              <span
                className={`rounded-full border px-2.5 py-0.5 font-mono-tech text-[10px] uppercase tracking-[0.1em] ${
                  isDark ? "border-white/14 bg-white/[0.06]" : "border-black/10 bg-white/80"
                }`}
              >
                {cacheStatusLabel(cache.status)}
              </span>
            </div>
            {cache.similarity_score > 0 && (
              <span className="font-mono-tech text-[11px] opacity-65 tabular-nums">
                similarity {(cache.similarity_score * 100).toFixed(1)}%
              </span>
            )}
          </div>
          <p className={`text-xs leading-relaxed ${isDark ? "text-white/65" : "text-black/65"}`}>
            {cache.reason}
          </p>

          {cache.repo_deltas?.length > 0 && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
              {cache.repo_deltas.map((delta) => (
                <div
                  key={`${delta.repo_url}-${delta.new_commit_sha}`}
                  className={`rounded-2xl border p-3 text-xs space-y-1.5 ${
                    isDark ? "border-white/10 bg-[#141518]/75" : "border-black/8 bg-white/75"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 font-mono-tech text-[10px]">
                    <span className="inline-flex items-center gap-1 truncate font-medium">
                      <GitCompare className="h-3 w-3 shrink-0 opacity-65" />
                      {delta.repo_url.replace("https://github.com/", "")}
                    </span>
                    <span className="opacity-50 shrink-0">
                      {delta.old_commit_sha.slice(0, 7)} → {delta.new_commit_sha.slice(0, 7)}
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-2 font-mono-tech text-[10px] tabular-nums">
                    <span className="text-emerald-500">+{delta.added_files.length} added</span>
                    <span className="text-amber-500">~{delta.modified_files.length} modified</span>
                    <span className="text-rose-500">-{delta.removed_files.length} removed</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Grounding verified vs unverified chip matrix */}
      {report && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <ClaimGroup
            title="File Paths"
            verified={report.verified_paths}
            unverified={report.unverified_paths}
            isDark={isDark}
            onClickItem={openPath}
            formatItem={(p) => shortenPath(p, 34)}
            icon={<FileCode2 className="h-3.5 w-3.5 opacity-60" />}
          />
          <ClaimGroup
            title="AST Symbols"
            verified={report.verified_symbols}
            unverified={report.unverified_symbols}
            isDark={isDark}
            onClickItem={openSymbol}
            icon={<FileCode2 className="h-3.5 w-3.5 opacity-60" />}
          />
          <UrlClaimGroup
            title="External URLs"
            verified={report.verified_urls}
            unverified={report.unverified_urls}
            isDark={isDark}
          />
          <ClaimGroup
            title="Cited Documents"
            verified={report.verified_docs}
            unverified={report.unverified_docs}
            isDark={isDark}
          />
        </div>
      )}

      {report && report.notes?.length > 0 && (
        <div
          className={`rounded-2xl border p-4 space-y-1.5 text-xs ${
            isDark ? "border-white/10 bg-[#141518]/65 text-white/70" : "border-black/10 bg-white/70 text-black/70"
          }`}
        >
          <div className="font-mono-tech text-[10px] uppercase tracking-[0.14em] opacity-55">
            Verifier Notes
          </div>
          <ul className="list-disc pl-4 space-y-1">
            {report.notes.map((n, i) => (
              <li key={i}>{n}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function ClaimGroup({
  title,
  verified,
  unverified,
  isDark,
  onClickItem,
  formatItem,
  icon,
}: {
  title: string;
  verified: string[];
  unverified: string[];
  isDark: boolean;
  onClickItem?: (item: string) => void;
  formatItem?: (item: string) => string;
  icon?: React.ReactNode;
}) {
  return (
    <div
      className={`rounded-3xl p-4 space-y-3 ${isDark ? "glass-slab-dark" : "glass-slab-light"}`}
    >
      <div className="flex items-center justify-between">
        <span className="inline-flex items-center gap-1.5 text-xs font-semibold">
          {icon}
          {title}
        </span>
        <span className="font-mono-tech text-[10px] tabular-nums opacity-60">
          {verified.length} ok · {unverified.length} unverified
        </span>
      </div>
      {verified.length === 0 && unverified.length === 0 ? (
        <p className="text-[11px] opacity-45">None referenced in this run.</p>
      ) : (
        <div className="flex flex-wrap gap-1.5">
          {verified.map((item) => {
            const label = formatItem ? formatItem(item) : item;
            return onClickItem ? (
              <button
                key={`v-${item}`}
                type="button"
                title={item}
                onClick={() => onClickItem(item)}
                className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 font-mono-tech text-[10px] transition cursor-pointer ${
                  isDark
                    ? "border-emerald-400/25 bg-emerald-500/10 text-emerald-200 hover:bg-emerald-500/20"
                    : "border-emerald-600/20 bg-emerald-500/[0.08] text-emerald-900 hover:bg-emerald-500/15"
                }`}
              >
                <CheckCircle2 className="h-2.5 w-2.5 shrink-0" />
                {label}
              </button>
            ) : (
              <span
                key={`v-${item}`}
                className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 font-mono-tech text-[10px] ${
                  isDark
                    ? "border-emerald-400/25 bg-emerald-500/10 text-emerald-200"
                    : "border-emerald-600/20 bg-emerald-500/[0.08] text-emerald-900"
                }`}
              >
                <CheckCircle2 className="h-2.5 w-2.5 shrink-0" />
                {label}
              </span>
            );
          })}
          {unverified.map((item) => {
            const label = formatItem ? formatItem(item) : item;
            return (
              <span
                key={`u-${item}`}
                title={item}
                className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 font-mono-tech text-[10px] ${
                  isDark
                    ? "border-rose-400/25 bg-rose-500/10 text-rose-200"
                    : "border-rose-600/20 bg-rose-500/[0.08] text-rose-900"
                }`}
              >
                <XCircle className="h-2.5 w-2.5 shrink-0" />
                {label}
              </span>
            );
          })}
        </div>
      )}
    </div>
  );
}

function UrlClaimGroup({
  title,
  verified,
  unverified,
  isDark,
}: {
  title: string;
  verified: string[];
  unverified: string[];
  isDark: boolean;
}) {
  return (
    <div
      className={`rounded-3xl p-4 space-y-3 ${isDark ? "glass-slab-dark" : "glass-slab-light"}`}
    >
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold">{title}</span>
        <span className="font-mono-tech text-[10px] tabular-nums opacity-60">
          {verified.length} ok · {unverified.length} unverified
        </span>
      </div>
      {verified.length === 0 && unverified.length === 0 ? (
        <p className="text-[11px] opacity-45">None referenced in this run.</p>
      ) : (
        <div className="flex flex-col gap-1.5">
          {verified.map((u) => {
            const href = safeHref(u);
            return href ? (
              <a
                key={`vu-${u}`}
                href={href}
                target="_blank"
                rel="noopener noreferrer"
                className={`inline-flex items-center gap-1.5 rounded-xl border px-2.5 py-1.5 font-mono-tech text-[10px] truncate transition ${
                  isDark
                    ? "border-emerald-400/25 bg-emerald-500/10 text-emerald-200 hover:bg-emerald-500/20"
                    : "border-emerald-600/20 bg-emerald-500/[0.08] text-emerald-900 hover:bg-emerald-500/15"
                }`}
              >
                <CheckCircle2 className="h-2.5 w-2.5 shrink-0" />
                <span className="truncate flex-1">{u}</span>
                <ExternalLink className="h-2.5 w-2.5 shrink-0 opacity-70" />
              </a>
            ) : null;
          })}
          {unverified.map((u) => (
            <span
              key={`uu-${u}`}
              className={`inline-flex items-center gap-1.5 rounded-xl border px-2.5 py-1.5 font-mono-tech text-[10px] truncate ${
                isDark
                  ? "border-rose-400/25 bg-rose-500/10 text-rose-200"
                  : "border-rose-600/20 bg-rose-500/[0.08] text-rose-900"
              }`}
            >
              <XCircle className="h-2.5 w-2.5 shrink-0" />
              <span className="truncate">{u}</span>
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
