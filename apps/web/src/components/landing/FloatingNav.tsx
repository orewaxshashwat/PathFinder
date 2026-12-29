"use client";

import { motion } from "framer-motion";
import { ArrowUpRight, Compass } from "lucide-react";
import Link from "next/link";
import { MagneticWrap, ThemeToggleButton } from "./MotionPrimitives";

interface FloatingNavProps {
  isDarkSection: boolean;
  activeSection: string;
}

const NAV_ITEMS = [
  { id: "thesis", label: "Thesis", href: "#thesis" },
  { id: "capabilities", label: "Capabilities", href: "#capabilities" },
  { id: "mosaic", label: "Field", href: "#mosaic" },
  { id: "gallery", label: "Gallery", href: "#gallery" },
  { id: "benchmarks", label: "Benchmarks", href: "#benchmarks" },
];

/**
 * Premotio-style floating frosted-glass pill nav with spring `layoutId` active indicator,
 * live White ↔ Solid Black theme switcher, and magnetic Launch CTA.
 */
export function FloatingNav({ isDarkSection, activeSection }: FloatingNavProps) {
  return (
    <header className="fixed top-5 inset-x-0 z-50 flex justify-center px-4 pointer-events-none">
      <nav
        aria-label="Primary navigation"
        className={`pointer-events-auto flex items-center gap-2 sm:gap-4 rounded-full px-2.5 sm:px-3.5 py-2 transition-all duration-200 ${
          isDarkSection ? "glass-pill-dark text-white" : "glass-pill-light text-[#0d0d10]"
        }`}
      >
        <a
          href="#top"
          className="flex items-center gap-2 pl-1 pr-2 font-semibold tracking-tight text-sm"
        >
          <span
            className={`flex h-6 w-6 items-center justify-center rounded-md transition-colors duration-200 ${
              isDarkSection ? "bg-white text-black" : "bg-[#0d0d10] text-white"
            }`}
          >
            <Compass className="h-3.5 w-3.5" strokeWidth={2.2} />
          </span>
          <span className="hidden sm:inline">pathfinder</span>
        </a>

        <div className="hidden md:flex items-center gap-1 text-[13px] font-medium">
          {NAV_ITEMS.map((item) => {
            const isActive = activeSection === item.id;
            return (
              <a
                key={item.id}
                href={item.href}
                className={`relative rounded-full px-3 py-1 transition-colors duration-200 ${
                  isDarkSection
                    ? isActive
                      ? "text-white"
                      : "text-white/60 hover:text-white"
                    : isActive
                      ? "text-[#0d0d10]"
                      : "text-black/55 hover:text-black"
                }`}
              >
                {isActive && (
                  <motion.span
                    layoutId="nav-active-pill"
                    transition={{ type: "spring", stiffness: 380, damping: 32 }}
                    className={`absolute inset-0 -z-10 rounded-full ${
                      isDarkSection ? "bg-white/14" : "bg-black/[0.08]"
                    }`}
                  />
                )}
                {item.label}
              </a>
            );
          })}
        </div>

        <div className="flex items-center gap-2 pl-1">
          <ThemeToggleButton surfaceDark={isDarkSection} />

          <MagneticWrap strength={0.18}>
            <Link
              href="/workbench"
              className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-[12px] sm:text-[13px] font-medium transition-colors duration-200 ${
                isDarkSection
                  ? "bg-white text-black hover:bg-white/90"
                  : "bg-[#0d0d10] text-white hover:bg-black/85"
              }`}
            >
              <span>Open Workbench</span>
              <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
          </MagneticWrap>
        </div>
      </nav>
    </header>
  );
}
