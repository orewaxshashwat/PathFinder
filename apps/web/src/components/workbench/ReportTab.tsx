"use client";

import { AlertTriangle, CheckSquare, ExternalLink, FileCode2, Sparkles } from "lucide-react";
import type { LiteratureReport, RepoBlueprint, SoftwarePlan } from "@/types/api";
import {
  type EvidenceSelection,
  findFileInBlueprints,
  findSymbolInBlueprints,
  safeHref,
  shortenPath,
} from "./types";

interface ReportTabProps {
  isDark: boolean;
  softwarePlan?: SoftwarePlan | null;
  literatureReport?: LiteratureReport | null;
  blueprints: RepoBlueprint[];
  onSelectEvidence: (sel: EvidenceSelection) => void;
}

export function ReportTab({
  isDark,
  softwarePlan,
  literatureReport,
  blueprints,
  onSelectEvidence,
}: ReportTabProps) {
  const openFile = (path: string) => {
    const found = findFileInBlueprints(blueprints, path);
    onSelectEvidence(
      found
        ? { kind: "file", ...found }
        : { kind: "missing", label: path, detail: "No profiled AST snapshot attached for this file path." },
    );
  };

  const openSymbol = (sym: string) => {
    const found = findSymbolInBlueprints(blueprints, sym);
    onSelectEvidence(
      found
        ? { kind: "file", ...found }
        : { kind: "missing", label: sym, detail: "No profiled file containing this symbol was attached." },
    );
  };

  if (!softwarePlan && !literatureReport) {
    return (
      <div
        className={`rounded-3xl border border-dashed p-10 text-center text-xs ${
          isDark ? "border-white/14 text-white/45" : "border-black/14 text-black/45"
        }`}
      >
        No structured Software Plan or Literature Report is attached to this run yet.
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {softwarePlan && (
        <>
          <div className={`rounded-3xl p-5 space-y-2 ${isDark ? "glass-slab-dark" : "glass-slab-light"}`}>
            <h3 className="text-base font-semibold tracking-tight">Implementation Plan</h3>
            <p className={`text-sm leading-relaxed ${isDark ? "text-white/75" : "text-black/75"}`}>
              {softwarePlan.summary}
            </p>
          </div>

          {softwarePlan.target_changes.length > 0 && (
            <div className="space-y-3">
              <h4 className="text-sm font-semibold">Target Changes (Click to Inspect AST)</h4>
              <div className="grid grid-cols-1 gap-3">
                {softwarePlan.target_changes.map((chg, i) => (
                  <div
                    key={`${chg.file_path}-${i}`}
                    className={`rounded-3xl p-4 space-y-2.5 ${isDark ? "glass-slab-dark" : "glass-slab-light"}`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <button
                        type="button"
                        onClick={() => openFile(chg.file_path)}
                        className={`inline-flex items-center gap-1.5 font-mono-tech text-xs font-medium underline-offset-4 hover:underline cursor-pointer ${
                          isDark ? "text-sky-300" : "text-sky-700"
                        }`}
                      >
                        <FileCode2 className="h-3.5 w-3.5 shrink-0" />
                        <span>{chg.file_path}</span>
                      </button>
                      <span className="font-mono-tech text-[10px] uppercase tracking-[0.1em] opacity-55">
                        Risk: {chg.risk}
                      </span>
                    </div>
                    <p className={`text-xs leading-relaxed ${isDark ? "text-white/72" : "text-black/72"}`}>
                      {chg.change_summary}
                    </p>
                    {chg.symbols.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {chg.symbols.map((sym) => (
                          <button
                            key={sym}
                            type="button"
                            onClick={() => openSymbol(sym)}
                            className={`rounded-full border px-2.5 py-0.5 font-mono-tech text-[10px] transition cursor-pointer ${
                              isDark
                                ? "border-white/14 bg-white/[0.06] text-white/80 hover:border-white/35"
                                : "border-black/12 bg-white text-black/80 hover:border-black/30"
                            }`}
                          >
                            {sym}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {softwarePlan.diff_blueprint.length > 0 && (
              <div className={`rounded-3xl p-4 space-y-2.5 ${isDark ? "glass-slab-dark" : "glass-slab-light"}`}>
                <h4 className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase font-mono-tech tracking-[0.12em]">
                  <Sparkles className="h-3.5 w-3.5 opacity-60" />
                  Diff Blueprint
                </h4>
                <ol className={`list-decimal pl-4 space-y-1.5 text-xs leading-relaxed ${isDark ? "text-white/75" : "text-black/75"}`}>
                  {softwarePlan.diff_blueprint.map((step, i) => (
                    <li key={i}>{step}</li>
                  ))}
                </ol>
              </div>
            )}

            {softwarePlan.test_specs.length > 0 && (
              <div className={`rounded-3xl p-4 space-y-2.5 ${isDark ? "glass-slab-dark" : "glass-slab-light"}`}>
                <h4 className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase font-mono-tech tracking-[0.12em]">
                  <CheckSquare className="h-3.5 w-3.5 opacity-60" />
                  Test Specifications
                </h4>
                <ul className={`list-disc pl-4 space-y-1.5 text-xs leading-relaxed ${isDark ? "text-white/75" : "text-black/75"}`}>
                  {softwarePlan.test_specs.map((spec, i) => (
                    <li key={i}>{spec}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          {softwarePlan.risks.length > 0 && (
            <div className={`rounded-3xl p-4 space-y-2 ${isDark ? "glass-slab-dark" : "glass-slab-light"}`}>
              <h4 className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase font-mono-tech tracking-[0.12em] text-amber-500">
                <AlertTriangle className="h-3.5 w-3.5" />
                Risks
              </h4>
              <ul className={`list-disc pl-4 space-y-1 text-xs ${isDark ? "text-white/72" : "text-black/72"}`}>
                {softwarePlan.risks.map((r, i) => (
                  <li key={i}>{r}</li>
                ))}
              </ul>
            </div>
          )}

          {softwarePlan.blast_radius_files.length > 0 && (
            <div className={`rounded-3xl p-4 space-y-2.5 ${isDark ? "glass-slab-dark" : "glass-slab-light"}`}>
              <h4 className="text-xs font-semibold uppercase font-mono-tech tracking-[0.12em] opacity-70">
                Impacted Files ({softwarePlan.blast_radius_files.length})
              </h4>
              <div className="flex flex-wrap gap-1.5">
                {softwarePlan.blast_radius_files.map((fp) => (
                  <button
                    key={fp}
                    type="button"
                    title={fp}
                    onClick={() => openFile(fp)}
                    className={`rounded-full border px-2.5 py-0.5 font-mono-tech text-[10px] transition cursor-pointer ${
                      isDark
                        ? "border-amber-400/25 bg-amber-500/10 text-amber-200 hover:bg-amber-500/20"
                        : "border-amber-600/20 bg-amber-500/[0.08] text-amber-900 hover:bg-amber-500/15"
                    }`}
                  >
                    {shortenPath(fp, 34)}
                  </button>
                ))}
              </div>
            </div>
          )}
        </>
      )}

      {literatureReport && (
        <>
          <div className={`rounded-3xl p-5 space-y-2 ${isDark ? "glass-slab-dark" : "glass-slab-light"}`}>
            <h3 className="text-base font-semibold tracking-tight">Literature Synthesis</h3>
            <p className={`text-sm leading-relaxed ${isDark ? "text-white/75" : "text-black/75"}`}>
              {literatureReport.executive_summary}
            </p>
          </div>

          {literatureReport.key_findings.length > 0 && (
            <div className={`rounded-3xl p-5 space-y-2.5 ${isDark ? "glass-slab-dark" : "glass-slab-light"}`}>
              <h4 className="text-sm font-semibold">Key Findings</h4>
              <ul className={`list-disc pl-5 space-y-1.5 text-xs leading-relaxed ${isDark ? "text-white/75" : "text-black/75"}`}>
                {literatureReport.key_findings.map((f, i) => (
                  <li key={i}>{f}</li>
                ))}
              </ul>
            </div>
          )}

          {literatureReport.comparison_table.length > 0 && (
            <div className={`rounded-3xl p-5 space-y-3 overflow-hidden ${isDark ? "glass-slab-dark" : "glass-slab-light"}`}>
              <h4 className="text-sm font-semibold">Paper Comparison Table</h4>
              <div className="overflow-x-auto -mx-2 px-2">
                <table className="w-full text-left border-collapse min-w-[680px] text-xs">
                  <thead>
                    <tr className={`border-b font-mono-tech text-[10px] uppercase tracking-[0.12em] ${isDark ? "border-white/10 text-white/45" : "border-black/10 text-black/45"}`}>
                      <th className="py-2 pr-3">Source</th>
                      <th className="py-2 px-3">Method / Focus</th>
                      <th className="py-2 px-3">Assumptions</th>
                      <th className="py-2 px-3">Strengths / Metrics</th>
                      <th className="py-2 pl-3">Limitations</th>
                    </tr>
                  </thead>
                  <tbody className={`divide-y ${isDark ? "divide-white/[0.08]" : "divide-black/[0.06]"}`}>
                    {literatureReport.comparison_table.map((row, i) => (
                      <tr key={`${row.source}-${i}`} className="align-top">
                        <td className="py-3 pr-3 font-medium">{row.source}</td>
                        <td className="py-3 px-3 opacity-80">{row.method_or_focus}</td>
                        <td className="py-3 px-3 opacity-80">{row.key_assumptions}</td>
                        <td className="py-3 px-3 opacity-80">{row.strengths_or_metrics}</td>
                        <td className="py-3 pl-3 opacity-80">{row.limitations}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {literatureReport.open_questions.length > 0 && (
            <div className={`rounded-3xl p-5 space-y-2 ${isDark ? "glass-slab-dark" : "glass-slab-light"}`}>
              <h4 className="text-sm font-semibold">Open Questions</h4>
              <ul className={`list-disc pl-5 space-y-1.5 text-xs ${isDark ? "text-white/75" : "text-black/75"}`}>
                {literatureReport.open_questions.map((q, i) => (
                  <li key={i}>{q}</li>
                ))}
              </ul>
            </div>
          )}

          {literatureReport.cited_urls.length > 0 && (
            <div className={`rounded-3xl p-5 space-y-2 ${isDark ? "glass-slab-dark" : "glass-slab-light"}`}>
              <h4 className="text-sm font-semibold">Cited URLs</h4>
              <div className="flex flex-col gap-1.5">
                {literatureReport.cited_urls.map((u) => {
                  const href = safeHref(u);
                  if (!href) return null;
                  return (
                    <a
                      key={u}
                      href={href}
                      target="_blank"
                      rel="noopener noreferrer"
                      className={`inline-flex items-center gap-2 rounded-xl border px-3 py-1.5 font-mono-tech text-[11px] truncate transition ${
                        isDark
                          ? "border-white/12 bg-[#141518]/65 hover:border-white/30"
                          : "border-black/10 bg-white/75 hover:border-black/25"
                      }`}
                    >
                      <span className="truncate flex-1">{u}</span>
                      <ExternalLink className="h-3 w-3 shrink-0 opacity-60" />
                    </a>
                  );
                })}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
