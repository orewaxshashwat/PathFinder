"use client";

import { AlertCircle, BookOpen, Code2, FileCode2, X } from "lucide-react";
import { useEffect } from "react";
import type { EvidenceChunk, RepoBlueprint } from "@/types/api";
import { type EvidenceSelection, findFileInBlueprints } from "./types";

interface EvidenceDrawerProps {
  isDark: boolean;
  selection: EvidenceSelection | null;
  blueprints: RepoBlueprint[];
  onClose: () => void;
  onSelect: (sel: EvidenceSelection) => void;
}

export function EvidenceDrawer({
  isDark,
  selection,
  blueprints,
  onClose,
  onSelect,
}: EvidenceDrawerProps) {
  useEffect(() => {
    if (!selection) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selection, onClose]);

  if (!selection) return null;

  const openPath = (p: string) => {
    const found = findFileInBlueprints(blueprints, p);
    if (found) {
      onSelect({ kind: "file", ...found });
    }
  };

  return (
    <>
      <div
        aria-hidden="true"
        onClick={onClose}
        className="fixed inset-0 z-40 bg-black/35 backdrop-blur-[2px] lg:hidden"
      />
      <aside
        role="complementary"
        aria-label="Evidence proof drawer"
        className={`fixed right-0 top-14 bottom-0 z-50 w-full max-w-md border-l p-5 overflow-y-auto shadow-2xl transition-colors ${
          isDark
            ? "border-white/12 bg-[#1c1d21]/95 backdrop-blur-2xl text-white"
            : "border-black/10 bg-[#f9f9fb]/95 backdrop-blur-2xl text-[#0d0d10]"
        }`}
      >
        <div className="flex items-start justify-between gap-3 border-b border-current/10 pb-3.5 mb-4">
          <div className="flex items-center gap-2 min-w-0">
            {selection.kind === "file" ? (
              <FileCode2 className="h-4 w-4 text-sky-400 shrink-0" />
            ) : selection.kind === "missing" ? (
              <AlertCircle className="h-4 w-4 text-amber-400 shrink-0" />
            ) : (
              <BookOpen className="h-4 w-4 text-emerald-400 shrink-0" />
            )}
            <div className="min-w-0">
              <div className="font-mono-tech text-[10px] uppercase tracking-[0.16em] opacity-55">
                {selection.kind === "file"
                  ? "AST File Proof"
                  : selection.kind === "missing"
                    ? "Unattached Reference"
                    : "Retrieved Evidence Proof"}
              </div>
              <h3 className="text-sm font-semibold truncate">
                {selection.kind === "file"
                  ? selection.profile.path
                  : selection.kind === "chunk"
                    ? selection.chunk.citation
                    : selection.kind === "chunks"
                      ? selection.title
                      : selection.label}
              </h3>
            </div>
          </div>
          <button
            type="button"
            aria-label="Close evidence drawer"
            onClick={onClose}
            className={`rounded-full p-1.5 transition cursor-pointer ${
              isDark ? "hover:bg-white/10" : "hover:bg-black/[0.06]"
            }`}
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {selection.kind === "chunk" && <ChunkProofView chunk={selection.chunk} isDark={isDark} />}

        {selection.kind === "chunks" && (
          <div className="space-y-3">
            {selection.chunks.map((c) => (
              <button
                key={c.chunk_id}
                type="button"
                onClick={() => onSelect({ kind: "chunk", chunk: c })}
                className={`w-full text-left rounded-2xl border p-3 transition cursor-pointer ${
                  isDark
                    ? "border-white/12 bg-[#141518] hover:border-white/30"
                    : "border-black/10 bg-white hover:border-black/25"
                }`}
              >
                <div className="font-mono-tech text-[10px] text-emerald-500 mb-1">
                  {c.citation} · RRF {c.rrf_score.toFixed(4)}
                </div>
                <p className="text-xs line-clamp-3 opacity-80">{c.snippet || c.content}</p>
              </button>
            ))}
          </div>
        )}

        {selection.kind === "file" && (
          <div className="space-y-5 text-xs">
            <div className="grid grid-cols-2 gap-2.5">
              <MetaBox label="Repository" value={selection.repoLabel} isDark={isDark} />
              <MetaBox label="Language" value={selection.profile.language} isDark={isDark} />
              <MetaBox label="Lines" value={String(selection.profile.line_count)} isDark={isDark} />
              <MetaBox label="Blob SHA" value={selection.profile.sha.slice(0, 10)} isDark={isDark} mono />
            </div>

            <div className="space-y-2">
              <h4 className="inline-flex items-center gap-1.5 font-mono-tech text-[10px] uppercase tracking-[0.14em] opacity-60">
                <Code2 className="h-3.5 w-3.5" />
                AST Symbols ({selection.profile.symbols.length})
              </h4>
              {selection.profile.symbols.length === 0 ? (
                <p className="opacity-45">No symbols extracted.</p>
              ) : (
                <ul className="space-y-1.5">
                  {selection.profile.symbols.map((sym, i) => (
                    <li
                      key={`${sym.name}-${i}`}
                      className={`flex items-center justify-between gap-2 rounded-xl border px-3 py-1.5 ${
                        isDark ? "border-white/10 bg-[#141518]" : "border-black/8 bg-white"
                      }`}
                    >
                      <span className="font-mono-tech font-medium truncate">{sym.name}</span>
                      <span className="font-mono-tech text-[10px] opacity-50 shrink-0 tabular-nums">
                        {sym.kind} · L{sym.line_start}
                        {sym.line_end ? `–${sym.line_end}` : ""}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            {selection.profile.internal_imports.length > 0 && (
              <div className="space-y-2">
                <h4 className="font-mono-tech text-[10px] uppercase tracking-[0.14em] opacity-60">
                  Imports ({selection.profile.internal_imports.length})
                </h4>
                <div className="flex flex-wrap gap-1.5">
                  {selection.profile.internal_imports.map((imp) => (
                    <button
                      key={imp}
                      type="button"
                      onClick={() => openPath(imp)}
                      className={`rounded-full border px-2.5 py-0.5 font-mono-tech text-[10px] cursor-pointer transition ${
                        isDark
                          ? "border-white/12 bg-white/[0.05] hover:border-white/35"
                          : "border-black/10 bg-white hover:border-black/30"
                      }`}
                    >
                      {imp}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {selection.dependents.length > 0 && (
              <div className="space-y-2">
                <h4 className="font-mono-tech text-[10px] uppercase tracking-[0.14em] opacity-60">
                  Imported By ({selection.dependents.length})
                </h4>
                <div className="flex flex-wrap gap-1.5">
                  {selection.dependents.map((dep) => (
                    <button
                      key={dep}
                      type="button"
                      onClick={() => openPath(dep)}
                      className={`rounded-full border px-2.5 py-0.5 font-mono-tech text-[10px] cursor-pointer transition ${
                        isDark
                          ? "border-sky-400/25 bg-sky-500/10 text-sky-200 hover:bg-sky-500/20"
                          : "border-sky-600/20 bg-sky-500/[0.08] text-sky-900 hover:bg-sky-500/15"
                      }`}
                    >
                      {dep}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {selection.kind === "missing" && (
          <div
            className={`rounded-2xl border p-4 text-xs leading-relaxed ${
              isDark
                ? "border-amber-400/25 bg-amber-500/10 text-amber-100"
                : "border-amber-600/20 bg-amber-500/[0.08] text-amber-900"
            }`}
          >
            {selection.detail}
          </div>
        )}
      </aside>
    </>
  );
}

function ChunkProofView({ chunk, isDark }: { chunk: EvidenceChunk; isDark: boolean }) {
  return (
    <div className="space-y-4 text-xs">
      <div className="grid grid-cols-2 gap-2.5">
        <MetaBox label="File / Source" value={chunk.filename} isDark={isDark} />
        <MetaBox label="Location" value={chunk.page_or_slide ? `Page / Slide ${chunk.page_or_slide}` : "Full text"} isDark={isDark} />
        <MetaBox label="RRF Score" value={chunk.rrf_score.toFixed(4)} isDark={isDark} mono />
        <MetaBox
          label="FTS / Vector Rank"
          value={`${chunk.fts_rank ?? "—"} / ${chunk.vector_rank ?? "—"}`}
          isDark={isDark}
          mono
        />
      </div>
      {chunk.sha256 && (
        <MetaBox label="Source SHA-256" value={chunk.sha256.slice(0, 20)} isDark={isDark} mono />
      )}
      <div>
        <div className="font-mono-tech text-[10px] uppercase tracking-[0.14em] opacity-55 mb-1.5">
          Retrieved Excerpt
        </div>
        <pre
          className={`whitespace-pre-wrap break-words rounded-2xl border p-3.5 font-mono-tech text-[11px] leading-relaxed ${
            isDark
              ? "border-white/10 bg-[#121316] text-white/85"
              : "border-black/10 bg-white text-[#0d0d10]"
          }`}
        >
          {chunk.content || chunk.snippet}
        </pre>
      </div>
    </div>
  );
}

function MetaBox({
  label,
  value,
  isDark,
  mono,
}: {
  label: string;
  value: string;
  isDark: boolean;
  mono?: boolean;
}) {
  return (
    <div
      className={`rounded-xl border p-2.5 min-w-0 ${
        isDark ? "border-white/10 bg-[#141518]" : "border-black/8 bg-white"
      }`}
    >
      <div className="font-mono-tech text-[9px] uppercase tracking-[0.12em] opacity-45">{label}</div>
      <div className={`mt-0.5 truncate font-medium ${mono ? "font-mono-tech text-[11px]" : "text-xs"}`}>
        {value}
      </div>
    </div>
  );
}
