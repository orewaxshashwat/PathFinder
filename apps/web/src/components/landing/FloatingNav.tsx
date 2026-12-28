"use client";

import { ArrowUpRight, Compass } from "lucide-react";
import Link from "next/link";

interface FloatingNavProps {
  isDarkSection: boolean;
}

const NAV_ITEMS = [
  { label: "Thesis", href: "#thesis" },
  { label: "Capabilities", href: "#capabilities" },
  { label: "Gallery", href: "#gallery" },
  { label: "Benchmarks", href: "#benchmarks" },
];

/** Signature Premotio floating frosted-glass pill nav that adapts across light/dark zones. */
export function FloatingNav({ isDarkSection }: FloatingNavProps) {
  return (
    <header className="fixed top-5 inset-x-0 z-50 flex justify-center px-4 pointer-events-none">
      <nav
        aria-label="Primary navigation"
        className={`pointer-events-auto flex items-center gap-2 sm:gap-5 rounded-full px-3 sm:px-4 py-2 transition-all duration-200 ${
          isDarkSection ? "glass-pill-dark text-white" : "glass-pill-light text-[#0d0d10]"
        }`}
      >
        <a
          href="#top"
          className="flex items-center gap-2 pl-1 pr-2 font-semibold tracking-tight text-sm"
        >
          <span
            className={`flex h-6 w-6 items-center justify-center rounded-md transition-colors duration-500 ${
              isDarkSection ? "bg-white text-black" : "bg-[#0d0d10] text-white"
            }`}
          >
            <Compass className="h-3.5 w-3.5" strokeWidth={2.2} />
          </span>
          <span className="hidden sm:inline">pathfinder</span>
        </a>

        <div className="hidden md:flex items-center gap-5 text-[13px] font-medium">
          {NAV_ITEMS.map((item) => (
            <a
              key={item.href}
              href={item.href}
              className={`transition-colors duration-300 ${
                isDarkSection
                  ? "text-white/65 hover:text-white"
                  : "text-black/60 hover:text-black"
              }`}
            >
              {item.label}
            </a>
          ))}
        </div>

        <Link
          href="/workbench"
          className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-[12px] sm:text-[13px] font-medium transition-all duration-300 hover:scale-[1.03] active:scale-[0.98] ${
            isDarkSection
              ? "bg-white text-black hover:bg-white/90"
              : "bg-[#0d0d10] text-white hover:bg-black/85"
          }`}
        >
          <span>Open Workbench</span>
          <ArrowUpRight className="h-3.5 w-3.5" />
        </Link>
      </nav>
    </header>
  );
}
