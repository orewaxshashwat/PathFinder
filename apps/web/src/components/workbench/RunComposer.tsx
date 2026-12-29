"use client";

import {
  AlertCircle,
  BookOpen,
  Code2,
  FileText,
  GitBranch,
  Loader2,
  Lock,
  Plus,
  RefreshCw,
  Send,
  Trash2,
  Upload,
} from "lucide-react";
import { useRef, useState, type DragEvent } from "react";
import { useSecrets } from "@/context/secrets";
import { createRunJson, createRunUpload } from "@/lib/api";
import type { RunCreatedResponse, RunMode } from "@/types/api";
import {
  ALLOWED_EXTENSIONS,
  MAX_REPOS_PER_RUN,
  MAX_UPLOAD_BYTES,
  formatBytes,
} from "./types";

const LANGUAGES = ["English", "Hindi", "Spanish", "French", "German", "Japanese", "Chinese"];

interface RunComposerProps {
  isDark: boolean;
  onRunCreated: (created: RunCreatedResponse) => void;
}

export function RunComposer({ isDark, onRunCreated }: RunComposerProps) {
  const { secrets, hasGithubToken } = useSecrets();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [mode, setMode] = useState<RunMode>("codebase");
  const [query, setQuery] = useState("");
  const [repoUrls, setRepoUrls] = useState<string[]>([""]);
  const [docUrl, setDocUrl] = useState("");
  const [language, setLanguage] = useState("English");
  const [isPrivateRepo, setIsPrivateRepo] = useState(false);
  const [forceRefresh, setForceRefresh] = useState(false);
  const [files, setFiles] = useState<File[]>([]);
  const [dragActive, setDragActive] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const totalBytes = files.reduce((sum, f) => sum + f.size, 0);
  const usagePct = Math.min(100, (totalBytes / MAX_UPLOAD_BYTES) * 100);

  const addFiles = (incoming: FileList | File[]) => {
    setError(null);
    const list = Array.from(incoming);
    const next = [...files];
    let running = totalBytes;

    for (const file of list) {
      const lower = file.name.toLowerCase();
      if (!ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext))) {
        setError(`Unsupported file "${file.name}". Allowed: PDF, TXT, PPTX.`);
        return;
      }
      if (next.some((f) => f.name === file.name && f.size === file.size)) {
        continue;
      }
      running += file.size;
      if (running > MAX_UPLOAD_BYTES) {
        setError(`Uploads exceed the ${formatBytes(MAX_UPLOAD_BYTES)} total limit.`);
        return;
      }
      next.push(file);
    }
    setFiles(next);
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragActive(false);
    if (e.dataTransfer.files?.length) {
      addFiles(e.dataTransfer.files);
    }
  };

  const updateRepo = (idx: number, val: string) => {
    setRepoUrls((prev) => prev.map((item, i) => (i === idx ? val : item)));
  };

  const addRepoField = () => {
    if (repoUrls.length >= MAX_REPOS_PER_RUN) return;
    setRepoUrls((prev) => [...prev, ""]);
  };

  const removeRepoField = (idx: number) => {
    setRepoUrls((prev) => (prev.length === 1 ? [""] : prev.filter((_, i) => i !== idx)));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    const cleanQuery = query.trim();
    if (cleanQuery.length < 3) {
      setError("Enter a question or analysis goal (at least 3 characters).");
      return;
    }

    const cleanRepos = repoUrls
      .map((u) => u.trim())
      .filter(Boolean)
      .slice(0, MAX_REPOS_PER_RUN);

    for (const url of cleanRepos) {
      if (!url.startsWith("https://github.com/") && !url.startsWith("https://www.github.com/")) {
        setError(`Repo URL must start with https://github.com/<owner>/<repo> ("${url}").`);
        return;
      }
    }

    if (docUrl.trim() && !docUrl.trim().startsWith("https://")) {
      setError("Document URL must use HTTPS.");
      return;
    }

    setSubmitting(true);
    try {
      const created =
        files.length > 0
          ? await createRunUpload(
              {
                query: cleanQuery,
                mode,
                responseLanguage: language,
                repoUrls: cleanRepos,
                docUrl: docUrl.trim() || undefined,
                isPrivateRepo,
                forceRefresh,
                files,
              },
              secrets,
            )
          : await createRunJson(
              {
                mode,
                query: cleanQuery,
                repo_url: cleanRepos[0] ?? null,
                repo_urls: cleanRepos,
                doc_url: docUrl.trim() || null,
                is_private_repo: isPrivateRepo,
                force_refresh: forceRefresh,
                response_language: language,
              },
              secrets,
            );
      onRunCreated(created);
      setFiles([]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start run.");
    } finally {
      setSubmitting(false);
    }
  };

  const inputCls = isDark
    ? "w-full rounded-xl border border-white/12 bg-[#141518] px-3 py-2 text-xs text-white placeholder:text-white/30 focus:border-white/35 focus:outline-none"
    : "w-full rounded-xl border border-black/12 bg-white px-3 py-2 text-xs text-[#0d0d10] placeholder:text-black/35 focus:border-black/30 focus:outline-none";

  const labelCls = `block font-mono-tech text-[10px] uppercase tracking-[0.14em] mb-1.5 ${
    isDark ? "text-white/50" : "text-black/50"
  }`;

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      {/* Mode segmented toggle */}
      <div>
        <span className={labelCls}>Pipeline Mode</span>
        <div
          className={`grid grid-cols-2 gap-1 rounded-xl border p-1 ${
            isDark ? "border-white/12 bg-[#141518]" : "border-black/10 bg-black/[0.04]"
          }`}
        >
          {(
            [
              { id: "codebase", label: "Codebase", Icon: Code2 },
              { id: "literature", label: "Literature", Icon: BookOpen },
            ] as const
          ).map(({ id, label, Icon }) => {
            const active = mode === id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => setMode(id)}
                className={`inline-flex items-center justify-center gap-1.5 rounded-lg py-2 text-xs font-medium transition cursor-pointer ${
                  active
                    ? isDark
                      ? "bg-white text-[#18191c] shadow-sm"
                      : "bg-[#0d0d10] text-white shadow-sm"
                    : isDark
                      ? "text-white/60 hover:text-white"
                      : "text-black/60 hover:text-black"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                <span>{label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Query */}
      <div>
        <div className="flex items-center justify-between mb-1.5">
          <label htmlFor="wb-query" className={`${labelCls} mb-0`}>
            Question / Goal
          </label>
          <span className={`font-mono-tech text-[10px] tabular-nums ${isDark ? "text-white/35" : "text-black/35"}`}>
            {query.trim().length} chars
          </span>
        </div>
        <textarea
          id="wb-query"
          rows={3}
          placeholder={
            mode === "codebase"
              ? "Map gaps between this repo and the attached paper, or plan a safe refactor…"
              : "Compare assumptions, contradictions, and missing proofs across these papers…"
          }
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className={`${inputCls} resize-y min-h-[82px] leading-relaxed`}
        />
      </div>

      {/* GitHub Repos (up to 3) */}
      <div className="space-y-2">
        <div className="flex items-center justify-between">
          <span className={`${labelCls} mb-0 inline-flex items-center gap-1`}>
            <GitBranch className="h-3 w-3" />
            GitHub Repos ({repoUrls.filter((r) => r.trim()).length}/{MAX_REPOS_PER_RUN})
          </span>
          {repoUrls.length < MAX_REPOS_PER_RUN && (
            <button
              type="button"
              onClick={addRepoField}
              className={`inline-flex items-center gap-1 font-mono-tech text-[10px] uppercase tracking-[0.1em] transition cursor-pointer ${
                isDark ? "text-white/55 hover:text-white" : "text-black/55 hover:text-black"
              }`}
            >
              <Plus className="h-3 w-3" />
              Add repo
            </button>
          )}
        </div>
        {repoUrls.map((url, idx) => (
          <div key={idx} className="flex items-center gap-1.5">
            <input
              type="url"
              placeholder="https://github.com/owner/repo"
              value={url}
              onChange={(e) => updateRepo(idx, e.target.value)}
              className={`${inputCls} font-mono-tech text-[11px]`}
            />
            {repoUrls.length > 1 && (
              <button
                type="button"
                aria-label="Remove repository URL"
                onClick={() => removeRepoField(idx)}
                className={`rounded-lg border p-2 transition cursor-pointer shrink-0 ${
                  isDark
                    ? "border-white/12 text-white/50 hover:text-rose-300"
                    : "border-black/10 text-black/45 hover:text-rose-700"
                }`}
              >
                <Trash2 className="h-3 w-3" />
              </button>
            )}
          </div>
        ))}
      </div>

      {/* Doc URL */}
      <div>
        <label htmlFor="wb-doc-url" className={labelCls}>
          Reference URL (Optional HTTPS)
        </label>
        <input
          id="wb-doc-url"
          type="url"
          placeholder="https://arxiv.org/abs/…"
          value={docUrl}
          onChange={(e) => setDocUrl(e.target.value)}
          className={`${inputCls} font-mono-tech text-[11px]`}
        />
      </div>

      {/* Drag & drop uploads */}
      <div>
        <div className="flex items-center justify-between mb-1.5">
          <span className={`${labelCls} mb-0`}>Files (.pdf, .txt, .pptx)</span>
          <span className={`font-mono-tech text-[10px] tabular-nums ${isDark ? "text-white/40" : "text-black/45"}`}>
            {formatBytes(totalBytes)} / 20 MB
          </span>
        </div>

        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={handleDrop}
          onClick={() => fileInputRef.current?.click()}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === " ") {
              e.preventDefault();
              fileInputRef.current?.click();
            }
          }}
          className={`flex flex-col items-center justify-center rounded-2xl border border-dashed px-4 py-4 text-center transition cursor-pointer ${
            dragActive
              ? isDark
                ? "border-emerald-400/60 bg-emerald-500/10"
                : "border-emerald-600/50 bg-emerald-500/[0.08]"
              : isDark
                ? "border-white/18 bg-[#141518]/80 hover:border-white/35"
                : "border-black/18 bg-white/70 hover:border-black/35"
          }`}
        >
          <Upload className="h-4 w-4 opacity-60 mb-1.5" />
          <p className="text-[11px] font-medium">Drop papers, slides, or notes</p>
          <p className={`text-[10px] font-mono-tech mt-0.5 ${isDark ? "text-white/40" : "text-black/45"}`}>
            or click to browse · max 20 MB total
          </p>
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept=".pdf,.txt,.pptx"
            className="hidden"
            onChange={(e) => {
              if (e.target.files?.length) addFiles(e.target.files);
              e.target.value = "";
            }}
          />
        </div>

        {totalBytes > 0 && (
          <div className={`mt-2 h-1 w-full rounded-full overflow-hidden ${isDark ? "bg-white/10" : "bg-black/10"}`}>
            <div
              className="h-full rounded-full bg-emerald-500 transition-all"
              style={{ width: `${usagePct}%` }}
            />
          </div>
        )}

        {files.length > 0 && (
          <ul className="mt-2 space-y-1.5">
            {files.map((f, i) => (
              <li
                key={`${f.name}-${i}`}
                className={`flex items-center justify-between gap-2 rounded-lg border px-2.5 py-1.5 text-[11px] ${
                  isDark ? "border-white/10 bg-white/[0.03]" : "border-black/10 bg-white"
                }`}
              >
                <span className="inline-flex items-center gap-1.5 min-w-0">
                  <FileText className="h-3 w-3 shrink-0 opacity-60" />
                  <span className="truncate">{f.name}</span>
                </span>
                <div className="flex items-center gap-2 shrink-0">
                  <span className="font-mono-tech text-[10px] opacity-50 tabular-nums">
                    {formatBytes(f.size)}
                  </span>
                  <button
                    type="button"
                    aria-label={`Remove ${f.name}`}
                    onClick={() => setFiles((prev) => prev.filter((_, idx) => idx !== i))}
                    className="opacity-50 hover:opacity-100 hover:text-rose-400 cursor-pointer"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* Language + cache controls */}
      <div className="grid grid-cols-1 gap-2.5">
        <div>
          <label htmlFor="wb-lang" className={labelCls}>
            Response Language
          </label>
          <select
            id="wb-lang"
            value={language}
            onChange={(e) => setLanguage(e.target.value)}
            className={inputCls}
          >
            {LANGUAGES.map((lang) => (
              <option key={lang} value={lang}>
                {lang}
              </option>
            ))}
          </select>
        </div>

        <label
          className={`flex items-center justify-between gap-3 rounded-xl border px-3 py-2 cursor-pointer transition ${
            isPrivateRepo
              ? isDark
                ? "border-amber-400/35 bg-amber-500/10"
                : "border-amber-600/30 bg-amber-500/[0.08]"
              : isDark
                ? "border-white/10 bg-[#141518]"
                : "border-black/10 bg-white"
          }`}
        >
          <span className="min-w-0">
            <span className="flex items-center gap-1.5 text-xs font-medium">
              <Lock className="h-3 w-3 opacity-70" />
              Private repository
            </span>
            <span className={`block text-[10px] mt-0.5 ${isDark ? "text-white/45" : "text-black/45"}`}>
              Bypasses Knowledge Cache{!hasGithubToken ? " · add PAT in Keys" : ""}
            </span>
          </span>
          <input
            type="checkbox"
            checked={isPrivateRepo}
            onChange={(e) => setIsPrivateRepo(e.target.checked)}
            className="h-3.5 w-3.5 accent-amber-500"
          />
        </label>

        <label
          className={`flex items-center justify-between gap-3 rounded-xl border px-3 py-2 cursor-pointer transition ${
            isDark ? "border-white/10 bg-[#141518]" : "border-black/10 bg-white"
          }`}
        >
          <span className="min-w-0">
            <span className="flex items-center gap-1.5 text-xs font-medium">
              <RefreshCw className="h-3 w-3 opacity-70" />
              Force refresh
            </span>
            <span className={`block text-[10px] mt-0.5 ${isDark ? "text-white/45" : "text-black/45"}`}>
              Skip cached runs &amp; re-profile fresh
            </span>
          </span>
          <input
            type="checkbox"
            checked={forceRefresh}
            onChange={(e) => setForceRefresh(e.target.checked)}
            className="h-3.5 w-3.5 accent-emerald-500"
          />
        </label>
      </div>

      {error && (
        <div
          className={`flex items-start gap-2 rounded-xl border p-2.5 text-xs ${
            isDark
              ? "border-rose-400/30 bg-rose-500/12 text-rose-200"
              : "border-rose-600/25 bg-rose-500/10 text-rose-900"
          }`}
        >
          <AlertCircle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
          <span className="break-words">{error}</span>
        </div>
      )}

      <button
        type="submit"
        disabled={submitting}
        className={`w-full inline-flex items-center justify-center gap-2 rounded-full py-2.5 text-xs font-semibold transition cursor-pointer disabled:opacity-55 ${
          isDark
            ? "bg-white text-[#18191c] hover:bg-white/90"
            : "bg-[#0d0d10] text-white hover:bg-black/85"
        }`}
      >
        {submitting ? (
          <>
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
            <span>Starting pipeline…</span>
          </>
        ) : (
          <>
            <Send className="h-3.5 w-3.5" />
            <span>{files.length > 0 ? `Run with ${files.length} file${files.length > 1 ? "s" : ""}` : "Run PathFinder"}</span>
          </>
        )}
      </button>
    </form>
  );
}
