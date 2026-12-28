"use client";

import { ArrowUpRight, Compass } from "lucide-react";
import Link from "next/link";

interface FloatingNavProps {
  isDarkSection: boolean;
  activeSection?: string;
}

const NAV_ITEMS = [
  { id: "thesis", label: "Thesis", href: "#thesis" },
  { id: "capabilities", label: "Capabilities", href: "#capabilities" },
  { id: "gallery", label: "Gallery", href: "#gallery" },
  { id: "benchmarks", label: "Benchmarks", href: "#benchmarks" },
];

/** Floating frosted-glass pill nav with vermilion accent dot and rapid dark/light inversion. */
export function FloatingNav({ isDarkSection, activeSection }: FloatingNavProps) {
  return (
    <header className="fixed top-5 inset-x-0 z-50 flex justify-center px-4 pointer-events-none">
      <nav
        aria-label="Primary navigation"
        className={`pointer-events-auto flex items-center gap-2 sm:gap-5 rounded-full px-3 sm:px-4 py-2 transition-all duration-200 ${
          isDarkSection ? "glass-pill-dark text-[#f7f6f2]" : "glass-pill-light text-[#101012]"
        }`}
      >
        <a
          href="#top"
          className="flex items-center gap-2 pl-1 pr-2 font-semibold tracking-tight text-sm group"
        >
          <span
            className={`flex h-6 w-6 items-center justify-center rounded-md transition-colors duration-200 group-hover:bg-[#ff4d1c] group-hover:text-white ${
              isDarkSection ? "bg-[#f7f6f2] text-[#070709]" : "bg-[#101012] text-[#f3f1ec]"
            }`}
          >
            <Compass className="h-3.5 w-3.5" strokeWidth={2.2} />
          </span>
          <span className="hidden sm:inline">pathfinder</span>
        </a>

        <div className="hidden md:flex items-center gap-5 text-[13px] font-medium">
          {NAV_ITEMS.map((item) => {
            const isActive = activeSection === item.id;
            return (
              <a
                key={item.href}
                href={item.href}
                className={`relative py-0.5 transition-colors duration-200 ${
                  isActive
                    ? isDarkSection
                      ? "text-white"
                      : "text-[#101012]"
                    : isDarkSection
                      ? "text-white/55 hover:text-white"
                      : "text-[#101012]/55 hover:text-[#101012]"
                }`}
              >
                {item.label}
                <span
                  aria-hidden="true"
                  className={`absolute -bottom-0.5 left-1/2 h-[3px] w-[3px] -translate-x-1/2 rounded-full bg-[#ff4d1c] transition-all duration-200 ${
                    isActive ? "opacity-100 scale-100" : "opacity-0 scale-0"
                  }`}
                />
              </a>
            );
          })}
        </div>

        <Link
          href="/workbench"
          className={`group inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-[12px] sm:text-[13px] font-medium transition-all duration-200 hover:bg-[#ff4d1c] hover:text-white hover:scale-[1.03] active:scale-[0.98] ${
            isDarkSection
              ? "bg-[#f7f6f2] text-[#070709]"
              : "bg-[#101012] text-[#f3f1ec]"
          }`}
        >
          <span>Open Workbench</span>
          <ArrowUpRight className="h-3.5 w-3.5 transition-transform duration-200 group-hover:translate-x-0.5 group-hover:-translate-y-0.5" />
        </Link>
      </nav>
    </header>
  );
}
