"use client";

import { AnimatePresence, motion, useMotionValue, useSpring } from "framer-motion";
import { Moon, Sun } from "lucide-react";
import { useRef, type ReactNode } from "react";
import { useTheme } from "@/context/theme";

/**
 * Premotio-inspired kinetic entrance headline:
 * masked vertical letter/word roll with precision cubic easing.
 */
export function KineticWords({
  lines,
  className = "",
  delay = 0.08,
}: {
  lines: Array<ReactNode[]>;
  className?: string;
  delay?: number;
}) {
  return (
    <h1 className={className}>
      {lines.map((segments, lineIdx) => (
        <span key={lineIdx} className="block">
          {segments.map((seg, segIdx) => (
            <span
              key={segIdx}
              className="inline-block overflow-hidden align-bottom pb-[0.1em] -mb-[0.1em] mr-[0.22em] last:mr-0"
            >
              <motion.span
                className="inline-block will-change-transform"
                initial={{ y: "112%", opacity: 0.25 }}
                animate={{ y: "0%", opacity: 1 }}
                transition={{
                  duration: 0.88,
                  delay: delay + lineIdx * 0.12 + segIdx * 0.06,
                  ease: [0.19, 1, 0.22, 1],
                }}
              >
                {seg}
              </motion.span>
            </span>
          ))}
        </span>
      ))}
    </h1>
  );
}

/** Tactile spring-damped magnetic wrapper for pill CTAs and primary buttons. */
export function MagneticWrap({
  children,
  strength = 0.22,
  className = "",
}: {
  children: ReactNode;
  strength?: number;
  className?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const rawX = useMotionValue(0);
  const rawY = useMotionValue(0);
  const x = useSpring(rawX, { stiffness: 260, damping: 20, mass: 0.35 });
  const y = useSpring(rawY, { stiffness: 260, damping: 20, mass: 0.35 });

  const onMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const el = ref.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const dx = e.clientX - (rect.left + rect.width / 2);
    const dy = e.clientY - (rect.top + rect.height / 2);
    rawX.set(dx * strength);
    rawY.set(dy * strength);
  };

  const onLeave = () => {
    rawX.set(0);
    rawY.set(0);
  };

  return (
    <motion.div
      ref={ref}
      onPointerMove={onMove}
      onPointerLeave={onLeave}
      style={{ x, y }}
      className={`inline-block ${className}`}
    >
      {children}
    </motion.div>
  );
}

/** Animated White ↔ Solid Black theme switch pill embedded in the frosted navbar. */
export function ThemeToggleButton({ surfaceDark }: { surfaceDark: boolean }) {
  const { theme, toggleTheme } = useTheme();
  const isDarkTheme = theme === "dark";

  return (
    <button
      type="button"
      onClick={toggleTheme}
      aria-label={isDarkTheme ? "Switch to white theme" : "Switch to solid black theme"}
      title={isDarkTheme ? "Switch to White Theme" : "Switch to Solid Black Theme"}
      className={`relative inline-flex h-8 items-center gap-1.5 rounded-full border px-2.5 text-[11px] font-mono-tech uppercase tracking-[0.14em] transition-colors duration-200 cursor-pointer ${
        surfaceDark
          ? "border-white/15 bg-white/[0.06] text-white/80 hover:bg-white/[0.14] hover:text-white"
          : "border-black/12 bg-black/[0.04] text-black/70 hover:bg-black/[0.09] hover:text-black"
      }`}
    >
      <span className="relative flex h-3.5 w-3.5 items-center justify-center overflow-hidden">
        <AnimatePresence mode="wait" initial={false}>
          {isDarkTheme ? (
            <motion.span
              key="sun"
              initial={{ y: 10, opacity: 0, rotate: -45 }}
              animate={{ y: 0, opacity: 1, rotate: 0 }}
              exit={{ y: -10, opacity: 0, rotate: 45 }}
              transition={{ duration: 0.22 }}
              className="flex items-center justify-center"
            >
              <Sun className="h-3.5 w-3.5" strokeWidth={2} />
            </motion.span>
          ) : (
            <motion.span
              key="moon"
              initial={{ y: 10, opacity: 0, rotate: 45 }}
              animate={{ y: 0, opacity: 1, rotate: 0 }}
              exit={{ y: -10, opacity: 0, rotate: -45 }}
              transition={{ duration: 0.22 }}
              className="flex items-center justify-center"
            >
              <Moon className="h-3.5 w-3.5" strokeWidth={2} />
            </motion.span>
          )}
        </AnimatePresence>
      </span>
      <span className="hidden lg:inline">{isDarkTheme ? "White" : "Black"}</span>
    </button>
  );
}
