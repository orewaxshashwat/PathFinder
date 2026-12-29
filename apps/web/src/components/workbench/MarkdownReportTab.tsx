"use client";

import { Check, Copy } from "lucide-react";
import { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { safeHref } from "./types";

interface MarkdownReportTabProps {
  isDark: boolean;
  markdown: string;
}

/**
 * XSS-safe Markdown renderer (react-markdown + remark-gfm, zero dangerouslySetInnerHTML).
 * All links are validated through `safeHref()` so untrusted protocols never render.
 */
export function MarkdownReportTab({ isDark, markdown }: MarkdownReportTabProps) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(markdown);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard API may be blocked in insecure contexts.
    }
  };

  if (!markdown.trim()) {
    return (
      <div
        className={`rounded-3xl border border-dashed p-10 text-center text-xs ${
          isDark ? "border-white/14 text-white/45" : "border-black/14 text-black/45"
        }`}
      >
        No Markdown report attached to this run yet.
      </div>
    );
  }

  return (
    <div className={`rounded-3xl p-5 sm:p-7 space-y-4 ${isDark ? "glass-slab-dark" : "glass-slab-light"}`}>
      <div className="flex items-center justify-between border-b border-current/10 pb-3">
        <span className="font-mono-tech text-[10px] uppercase tracking-[0.16em] opacity-55">
          Verified Markdown Report
        </span>
        <button
          type="button"
          onClick={handleCopy}
          className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 font-mono-tech text-[10px] uppercase tracking-[0.1em] transition cursor-pointer ${
            isDark
              ? "border-white/16 hover:bg-white/[0.08]"
              : "border-black/12 hover:bg-black/[0.05]"
          }`}
        >
          {copied ? <Check className="h-3 w-3 text-emerald-500" /> : <Copy className="h-3 w-3" />}
          {copied ? "Copied" : "Copy MD"}
        </button>
      </div>

      <article className="space-y-3 text-sm leading-relaxed break-words">
        <ReactMarkdown
          remarkPlugins={[remarkGfm]}
          components={{
            h1: (props) => <h1 className="text-2xl font-semibold tracking-tight pt-2" {...props} />,
            h2: (props) => <h2 className="text-xl font-semibold tracking-tight pt-3 border-b border-current/10 pb-1" {...props} />,
            h3: (props) => <h3 className="text-base font-semibold tracking-tight pt-2" {...props} />,
            p: (props) => <p className={isDark ? "text-white/80" : "text-black/80"} {...props} />,
            ul: (props) => <ul className="list-disc pl-5 space-y-1" {...props} />,
            ol: (props) => <ol className="list-decimal pl-5 space-y-1" {...props} />,
            blockquote: (props) => (
              <blockquote
                className={`border-l-2 pl-4 italic ${
                  isDark ? "border-white/25 text-white/65" : "border-black/25 text-black/65"
                }`}
                {...props}
              />
            ),
            table: (props) => (
              <div className="overflow-x-auto my-3">
                <table className="w-full text-left border-collapse text-xs" {...props} />
              </div>
            ),
            th: (props) => (
              <th
                className={`border-b py-2 pr-3 font-mono-tech text-[10px] uppercase tracking-[0.1em] ${
                  isDark ? "border-white/15" : "border-black/15"
                }`}
                {...props}
              />
            ),
            td: (props) => (
              <td
                className={`border-b py-2 pr-3 align-top ${
                  isDark ? "border-white/[0.08]" : "border-black/[0.08]"
                }`}
                {...props}
              />
            ),
            a: ({ href, children }) => {
              const safe = safeHref(href);
              if (!safe) return <span>{children}</span>;
              return (
                <a
                  href={safe}
                  target="_blank"
                  rel="noopener noreferrer"
                  className={isDark ? "text-sky-300 underline underline-offset-4" : "text-sky-700 underline underline-offset-4"}
                >
                  {children}
                </a>
              );
            },
            code: ({ className, children }) => {
              const isBlock = Boolean(className?.includes("language-"));
              if (isBlock) {
                return (
                  <code
                    className={`block overflow-x-auto rounded-2xl border p-3.5 font-mono-tech text-xs leading-relaxed ${
                      isDark
                        ? "border-white/10 bg-[#121316] text-white/85"
                        : "border-black/10 bg-[#f4f4f5] text-[#0d0d10]"
                    }`}
                  >
                    {children}
                  </code>
                );
              }
              return (
                <code
                  className={`rounded-md px-1.5 py-0.5 font-mono-tech text-[12px] ${
                    isDark ? "bg-white/10 text-white" : "bg-black/[0.07] text-[#0d0d10]"
                  }`}
                >
                  {children}
                </code>
              );
            },
          }}
        >
          {markdown}
        </ReactMarkdown>
      </article>
    </div>
  );
}
