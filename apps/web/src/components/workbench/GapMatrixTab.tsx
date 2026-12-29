"use client";

import { ArrowRight, CheckCircle2, ExternalLink, HelpCircle, Link2, MinusCircle } from "lucide-react";
import { useMemo, useState } from "react";
import type { CoverageStatus, EvidenceChunk, GapReport, GapType, RepoBlueprint } from "@/types/api";
import {
  type EvidenceSelection,
  findFileInBlueprints,
  safeHref,
} from "./types";

interface GapMatrixTabProps {
  isDark: boolean;
  gapReport: GapReport;
  evidence: EvidenceChunk[];
  blueprints: RepoBlueprint[];
  onSelectEvidence: (sel: EvidenceSelection) => void;
}

const GAP_FILTERS: Array<{ id: "all" | GapType; label: string }> = [
  { id: "all", label: "All" },
  { id: "coverage", label: "Coverage" },
  { id: "prerequisite", label: "Prerequisite" },
  { id: "contradiction", label: "Contradiction" },
  { id: "implementation", label: "Implementation" },
];

function CoverageCell({ status, isDark }: { status: CoverageStatus | undefined; isDark: boolean }) {
  if (status === "covered") {
    return (
      <span
        className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono-tech text-[10px] ${
          isDark
            ? "border-emerald-400/25 bg-emerald-500/12 text-emerald-300"
            : "border-emerald-600/20 bg-emerald-500/10 text-emerald-800"
        }`}
      >
        <CheckCircle2 className="h-2.5 w-2.5" />
        covered
      </span>
    );
  }
  if (status === "assumed") {
    return (
      <span
        className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono-tech text-[10px] ${
          isDark
            ? "border-amber-400/25 bg-amber-500/12 text-amber-300"
            : "border-amber-600/20 bg-amber-500/10 text-amber-800"
        }`}
      >
        <HelpCircle className="h-2.5 w-2.5" />
        assumed
      </span>
    );
  }
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono-tech text-[10px] ${
        isDark
          ? "border-rose-400/25 bg-rose-500/12 text-rose-300"
          : "border-rose-600/20 bg-rose-500/10 text-rose-800"
      }`}
    >
      <MinusCircle className="h-2.5 w-2.5" />
      missing
    </span>
  );
}

export function GapMatrixTab({
  isDark,
  gapReport,
  evidence,
  blueprints,
  onSelectEvidence,
}: GapMatrixTabProps) {
  const [filter, setFilter] = useState<"all" | GapType>("all");

  const filteredGaps = useMemo(() => {
    if (filter === "all") return gapReport.gaps;
    return gapReport.gaps.filter((g) => g.gap_type === filter);
  }, [gapReport.gaps, filter]);

  const openEvidenceRef = (ref: string) => {
    const fileMatch = findFileInBlueprints(blueprints, ref);
    if (fileMatch) {
      onSelectEvidence({ kind: "file", ...fileMatch });
      return;
    }
    const q = ref.toLowerCase();
    const matchedChunks = evidence.filter(
      (c) =>
        c.chunk_id.toLowerCase() === q ||
        c.citation.toLowerCase().includes(q) ||
        c.filename.toLowerCase().includes(q) ||
        c.title.toLowerCase().includes(q),
    );
    if (matchedChunks.length === 1) {
      onSelectEvidence({ kind: "chunk", chunk: matchedChunks[0] });
    } else if (matchedChunks.length > 1) {
      onSelectEvidence({ kind: "chunks", title: `Evidence matching "${ref}"`, chunks: matchedChunks });
    } else {
      onSelectEvidence({
        kind: "missing",
        label: ref,
        detail: "No indexed evidence chunk or profiled file matched this reference directly.",
      });
    }
  };

  return (
    <div className="space-y-5">
      {/* Executive summary */}
      <div className={`rounded-3xl p-5 ${isDark ? "glass-slab-dark" : "glass-slab-light"}`}>
        <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
          <h3 className="text-base font-semibold tracking-tight">Cross-Source Gap Analysis</h3>
          <span className="font-mono-tech text-[10px] uppercase tracking-[0.12em] opacity-55">
            {gapReport.compared_sources.length} source{gapReport.compared_sources.length === 1 ? "" : "s"} ·{" "}
            {gapReport.gaps.length} gap{gapReport.gaps.length === 1 ? "" : "s"}
          </span>
        </div>
        <p className={`text-sm leading-relaxed ${isDark ? "text-white/75" : "text-black/75"}`}>
          {gapReport.summary}
        </p>
      </div>

      {/* Concept Matrix Heatmap */}
      {gapReport.concept_matrix.length > 0 && gapReport.compared_sources.length > 0 && (
        <div className={`rounded-3xl p-5 space-y-3 overflow-hidden ${isDark ? "glass-slab-dark" : "glass-slab-light"}`}>
          <h4 className="text-sm font-semibold">Concept Coverage Matrix</h4>
          <div className="overflow-x-auto -mx-2 px-2">
            <table className="w-full text-left border-collapse min-w-[520px]">
              <thead>
                <tr className={`border-b font-mono-tech text-[10px] uppercase tracking-[0.12em] ${isDark ? "border-white/10 text-white/45" : "border-black/10 text-black/45"}`}>
                  <th className="py-2.5 pr-4">Concept</th>
                  <th className="py-2.5 pr-4">Kind</th>
                  {gapReport.compared_sources.map((src) => (
                    <th key={src} className="py-2.5 px-2 whitespace-nowrap">
                      {src.replace(/^https:\/\/github\.com\//, "")}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className={`divide-y text-xs ${isDark ? "divide-white/[0.08]" : "divide-black/[0.06]"}`}>
                {gapReport.concept_matrix.map((row) => (
                  <tr key={`${row.concept}-${row.kind}`}>
                    <td className="py-2.5 pr-4 font-medium">{row.concept}</td>
                    <td className="py-2.5 pr-4 font-mono-tech text-[10px] opacity-55">{row.kind}</td>
                    {gapReport.compared_sources.map((src) => (
                      <td key={src} className="py-2.5 px-2">
                        <CoverageCell status={row.source_status?.[src]} isDark={isDark} />
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Filterable Gap Cards */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h4 className="text-sm font-semibold">Identified Gaps</h4>
          <div className="flex flex-wrap gap-1.5">
            {GAP_FILTERS.map((f) => {
              const active = filter === f.id;
              return (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => setFilter(f.id)}
                  className={`rounded-full border px-3 py-1 font-mono-tech text-[10px] uppercase tracking-[0.12em] transition cursor-pointer ${
                    active
                      ? isDark
                        ? "border-white/30 bg-white text-[#18191c]"
                        : "border-[#0d0d10] bg-[#0d0d10] text-white"
                      : isDark
                        ? "border-white/12 text-white/60 hover:text-white"
                        : "border-black/12 text-black/60 hover:text-black"
                  }`}
                >
                  {f.label}
                </button>
              );
            })}
          </div>
        </div>

        {filteredGaps.length === 0 ? (
          <div
            className={`rounded-2xl border border-dashed p-6 text-center text-xs ${
              isDark ? "border-white/12 text-white/45" : "border-black/12 text-black/45"
            }`}
          >
            No gaps match this filter.
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3">
            {filteredGaps.map((gap, i) => (
              <article
                key={`${gap.title}-${i}`}
                className={`rounded-3xl p-4 sm:p-5 space-y-3 ${isDark ? "glass-slab-dark" : "glass-slab-light"}`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span
                      className={`rounded-full border px-2 py-0.5 font-mono-tech text-[9px] uppercase tracking-[0.1em] ${
                        gap.severity === "high"
                          ? isDark
                            ? "border-rose-400/30 bg-rose-500/15 text-rose-300"
                            : "border-rose-600/25 bg-rose-500/10 text-rose-800"
                          : gap.severity === "medium"
                            ? isDark
                              ? "border-amber-400/30 bg-amber-500/15 text-amber-300"
                              : "border-amber-600/25 bg-amber-500/10 text-amber-800"
                            : isDark
                              ? "border-sky-400/30 bg-sky-500/15 text-sky-300"
                              : "border-sky-600/25 bg-sky-500/10 text-sky-800"
                      }`}
                    >
                      {gap.severity}
                    </span>
                    <span
                      className={`rounded-full border px-2 py-0.5 font-mono-tech text-[9px] uppercase tracking-[0.1em] ${
                        isDark ? "border-white/14 bg-white/[0.06] text-white/75" : "border-black/10 bg-white text-black/70"
                      }`}
                    >
                      {gap.gap_type}
                    </span>
                    <span
                      className={`rounded-full border px-2 py-0.5 font-mono-tech text-[9px] uppercase tracking-[0.1em] ${
                        gap.origin === "llm_verified"
                          ? isDark
                            ? "border-violet-400/30 bg-violet-500/12 text-violet-200"
                            : "border-violet-600/25 bg-violet-500/10 text-violet-900"
                          : isDark
                            ? "border-emerald-400/30 bg-emerald-500/12 text-emerald-200"
                            : "border-emerald-600/25 bg-emerald-500/10 text-emerald-900"
                      }`}
                    >
                      {gap.origin}
                    </span>
                  </div>
                  {gap.affected_sources.length > 0 && (
                    <span className="font-mono-tech text-[10px] opacity-50">
                      {gap.affected_sources.join(" ↔ ")}
                    </span>
                  )}
                </div>

                <div>
                  <h5 className="text-sm sm:text-[15px] font-semibold tracking-tight">{gap.title}</h5>
                  <p className={`mt-1 text-xs leading-relaxed ${isDark ? "text-white/72" : "text-black/72"}`}>
                    {gap.missing_piece}
                  </p>
                </div>

                <div
                  className={`rounded-2xl border p-3 text-xs ${
                    isDark ? "border-white/10 bg-[#141518]/65" : "border-black/8 bg-white/75"
                  }`}
                >
                  <span className="font-mono-tech text-[9px] uppercase tracking-[0.12em] opacity-50 block mb-1">
                    Bridge Action
                  </span>
                  <span>{gap.bridge_action}</span>
                </div>

                {gap.evidence_refs.length > 0 && (
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-mono-tech text-[9px] uppercase tracking-[0.12em] opacity-45 mr-1">
                      Proof:
                    </span>
                    {gap.evidence_refs.map((ref) => (
                      <button
                        key={ref}
                        type="button"
                        onClick={() => openEvidenceRef(ref)}
                        className={`rounded-full border px-2.5 py-0.5 font-mono-tech text-[10px] transition cursor-pointer ${
                          isDark
                            ? "border-white/14 bg-white/[0.06] text-white/80 hover:border-white/35"
                            : "border-black/12 bg-white text-black/80 hover:border-black/30"
                        }`}
                      >
                        {ref}
                      </button>
                    ))}
                  </div>
                )}

                {gap.bridge_links.length > 0 && (
                  <div className="space-y-1.5 pt-1">
                    <div className="font-mono-tech text-[9px] uppercase tracking-[0.12em] opacity-50 flex items-center gap-1">
                      <Link2 className="h-3 w-3" />
                      Suggested TinySearch Bridge Links
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      {gap.bridge_links.map((link) => {
                        const href = safeHref(link.url);
                        if (!href) return null;
                        return (
                          <a
                            key={link.url}
                            href={href}
                            target="_blank"
                            rel="noopener noreferrer"
                            className={`flex flex-col gap-0.5 rounded-2xl border p-2.5 text-xs transition ${
                              isDark
                                ? "border-sky-400/20 bg-sky-500/[0.07] hover:border-sky-400/40"
                                : "border-sky-600/20 bg-sky-500/[0.06] hover:border-sky-600/40"
                            }`}
                          >
                            <span className="inline-flex items-center gap-1.5 font-medium">
                              <span className="truncate flex-1">{link.title}</span>
                              <ExternalLink className="h-3 w-3 shrink-0 opacity-65" />
                            </span>
                            {link.snippet && (
                              <span className={`text-[11px] line-clamp-2 ${isDark ? "text-white/55" : "text-black/55"}`}>
                                {link.snippet}
                              </span>
                            )}
                          </a>
                        );
                      })}
                    </div>
                  </div>
                )}
              </article>
            ))}
          </div>
        )}
      </div>

      {/* Ordered Bridge Path / Reading Order */}
      {gapReport.bridge_path.length > 0 && (
        <div className={`rounded-3xl p-5 space-y-3 ${isDark ? "glass-slab-dark" : "glass-slab-light"}`}>
          <h4 className="text-sm font-semibold">Ordered Bridge Path / Reading Order</h4>
          <ol className="space-y-2.5">
            {gapReport.bridge_path.map((step) => (
              <li
                key={step.order}
                className={`flex items-start gap-3 rounded-2xl border p-3 ${
                  isDark ? "border-white/10 bg-[#141518]/65" : "border-black/8 bg-white/75"
                }`}
              >
                <span
                  className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full font-mono-tech text-[11px] font-medium ${
                    isDark ? "bg-white text-[#18191c]" : "bg-[#0d0d10] text-white"
                  }`}
                >
                  {step.order}
                </span>
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2 text-xs sm:text-sm font-semibold">
                    <span>{step.title}</span>
                    <ArrowRight className="h-3 w-3 opacity-40" />
                    <span className="font-mono-tech text-[10px] font-normal opacity-60">
                      {step.source_or_topic}
                    </span>
                  </div>
                  <p className={`mt-1 text-xs leading-relaxed ${isDark ? "text-white/65" : "text-black/65"}`}>
                    {step.rationale}
                  </p>
                </div>
              </li>
            ))}
          </ol>
        </div>
      )}
    </div>
  );
}
