"use client";

import { Eye, EyeOff, KeyRound, Lock, ShieldCheck, Trash2, X } from "lucide-react";
import { useEffect, useState } from "react";
import { useSecrets } from "@/context/secrets";

const PROVIDER_OPTIONS = [
  { value: "", label: "Auto (server priority)" },
  { value: "gemini", label: "Google Gemini" },
  { value: "groq", label: "Groq" },
  { value: "openrouter", label: "OpenRouter" },
  { value: "ollama", label: "Ollama (local)" },
] as const;

interface SecretsModalProps {
  open: boolean;
  onClose: () => void;
  isDark: boolean;
}

/**
 * Ephemeral BYOK & GitHub PAT modal wired exclusively to RAM-only `SecretsProvider`.
 * Nothing entered here touches localStorage, sessionStorage, cookies, or query strings.
 */
export function SecretsModal({ open, onClose, isDark }: SecretsModalProps) {
  const { secrets, setSecrets, clearSecrets, hasByok, hasGithubToken } = useSecrets();
  const [showLlmKey, setShowLlmKey] = useState(false);
  const [showGhToken, setShowGhToken] = useState(false);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  const inputCls = isDark
    ? "w-full rounded-xl border border-white/14 bg-[#141518] px-3.5 py-2.5 text-sm text-white placeholder:text-white/30 focus:border-white/35 focus:outline-none"
    : "w-full rounded-xl border border-black/12 bg-white px-3.5 py-2.5 text-sm text-[#0d0d10] placeholder:text-black/35 focus:border-black/35 focus:outline-none";

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/55 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="secrets-modal-title"
      onClick={onClose}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className={`relative w-full max-w-md rounded-3xl p-6 transition-colors ${
          isDark
            ? "glass-slab-dark bg-[#202126]/92 text-white"
            : "glass-slab-light bg-white/92 text-[#0d0d10]"
        }`}
      >
        <div className="flex items-start justify-between gap-4">
          <div className="flex items-center gap-2.5">
            <div
              className={`flex h-9 w-9 items-center justify-center rounded-xl border ${
                isDark ? "border-white/15 bg-white/[0.06]" : "border-black/10 bg-black/[0.04]"
              }`}
            >
              <KeyRound className="h-4 w-4" />
            </div>
            <div>
              <h2 id="secrets-modal-title" className="text-base font-semibold tracking-tight">
                RAM-Only Credentials
              </h2>
              <p className={`text-[11px] font-mono-tech ${isDark ? "text-white/50" : "text-black/50"}`}>
                BYOK LLM Key &amp; GitHub PAT
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close credentials modal"
            className={`rounded-full p-1.5 transition cursor-pointer ${
              isDark ? "hover:bg-white/10 text-white/60" : "hover:bg-black/[0.06] text-black/60"
            }`}
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div
          className={`mt-4 flex items-start gap-2.5 rounded-2xl border p-3 text-xs leading-relaxed ${
            isDark
              ? "border-emerald-400/20 bg-emerald-500/10 text-emerald-200/90"
              : "border-emerald-600/20 bg-emerald-500/[0.08] text-emerald-900"
          }`}
        >
          <ShieldCheck className="h-4 w-4 shrink-0 mt-0.5 text-emerald-500" />
          <span>
            Keys stay strictly inside React memory and travel only as{" "}
            <code className="font-mono-tech">X-LLM-Api-Key</code> /{" "}
            <code className="font-mono-tech">X-GitHub-Token</code> headers. Zero{" "}
            <code className="font-mono-tech">localStorage</code>, cookies, or DB writes — refreshing clears everything.
          </span>
        </div>

        <div className="mt-5 space-y-4">
          <div>
            <label
              htmlFor="byok-provider"
              className={`block text-[11px] font-mono-tech uppercase tracking-[0.14em] mb-1.5 ${
                isDark ? "text-white/55" : "text-black/55"
              }`}
            >
              LLM Provider Override
            </label>
            <select
              id="byok-provider"
              value={secrets.llmProvider}
              onChange={(e) => setSecrets({ llmProvider: e.target.value })}
              className={inputCls}
            >
              {PROVIDER_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="byok-key"
              className={`block text-[11px] font-mono-tech uppercase tracking-[0.14em] mb-1.5 ${
                isDark ? "text-white/55" : "text-black/55"
              }`}
            >
              LLM API Key (Optional)
            </label>
            <div className="relative">
              <input
                id="byok-key"
                type={showLlmKey ? "text" : "password"}
                autoComplete="off"
                spellCheck={false}
                placeholder="AIza… / gsk_… / sk-or-…"
                value={secrets.llmApiKey}
                onChange={(e) => setSecrets({ llmApiKey: e.target.value })}
                className={`${inputCls} pr-10 font-mono-tech text-xs`}
              />
              <button
                type="button"
                aria-label={showLlmKey ? "Hide API key" : "Show API key"}
                onClick={() => setShowLlmKey((v) => !v)}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 opacity-55 hover:opacity-90 cursor-pointer"
              >
                {showLlmKey ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
          </div>

          <div>
            <label
              htmlFor="gh-pat"
              className={`block text-[11px] font-mono-tech uppercase tracking-[0.14em] mb-1.5 ${
                isDark ? "text-white/55" : "text-black/55"
              }`}
            >
              GitHub PAT (Private Repos / Higher Limits)
            </label>
            <div className="relative">
              <input
                id="gh-pat"
                type={showGhToken ? "text" : "password"}
                autoComplete="off"
                spellCheck={false}
                placeholder="github_pat_… or ghp_…"
                value={secrets.githubToken}
                onChange={(e) => setSecrets({ githubToken: e.target.value })}
                className={`${inputCls} pr-10 font-mono-tech text-xs`}
              />
              <button
                type="button"
                aria-label={showGhToken ? "Hide GitHub token" : "Show GitHub token"}
                onClick={() => setShowGhToken((v) => !v)}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 opacity-55 hover:opacity-90 cursor-pointer"
              >
                {showGhToken ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
          </div>
        </div>

        <div className="mt-6 flex items-center justify-between gap-3">
          <button
            type="button"
            disabled={!hasByok && !hasGithubToken && !secrets.llmProvider}
            onClick={clearSecrets}
            className={`inline-flex items-center gap-1.5 rounded-full border px-3.5 py-2 text-xs font-medium transition cursor-pointer disabled:opacity-35 disabled:cursor-not-allowed ${
              isDark
                ? "border-white/14 text-white/75 hover:bg-white/[0.08]"
                : "border-black/12 text-black/75 hover:bg-black/[0.05]"
            }`}
          >
            <Trash2 className="h-3.5 w-3.5" />
            <span>Wipe RAM</span>
          </button>

          <button
            type="button"
            onClick={onClose}
            className={`inline-flex items-center gap-1.5 rounded-full px-5 py-2 text-xs font-semibold transition cursor-pointer ${
              isDark
                ? "bg-white text-[#18191c] hover:bg-white/90"
                : "bg-[#0d0d10] text-white hover:bg-black/85"
            }`}
          >
            <Lock className="h-3.5 w-3.5" />
            <span>Done</span>
          </button>
        </div>
      </div>
    </div>
  );
}
