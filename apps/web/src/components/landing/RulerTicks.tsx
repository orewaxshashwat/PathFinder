"use client";

interface RulerTicksProps {
  tone?: "light" | "dark";
}

const TICK_COUNT = 28;

/** Premotio-inspired vertical ruler ticks with subtle Swiss vermilion major markers. */
export function RulerTicks({ tone = "light" }: RulerTicksProps) {
  const color = tone === "dark" ? "bg-white/20" : "bg-[#101012]/16";
  const colorMajor = tone === "dark" ? "bg-[#ff4d1c]/70" : "bg-[#ff4d1c]/60";

  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-y-8 inset-x-0 z-10 hidden md:block">
      <div className="absolute left-4 inset-y-0 flex flex-col justify-between items-start">
        {Array.from({ length: TICK_COUNT }).map((_, i) => (
          <span
            key={`l-${i}`}
            className={`block h-px transition-colors duration-300 ${
              i % 7 === 0 ? `w-4 ${colorMajor}` : i % 3 === 0 ? `w-2.5 ${color}` : `w-1.5 ${color}`
            }`}
          />
        ))}
      </div>
      <div className="absolute right-4 inset-y-0 flex flex-col justify-between items-end">
        {Array.from({ length: TICK_COUNT }).map((_, i) => (
          <span
            key={`r-${i}`}
            className={`block h-px transition-colors duration-300 ${
              i % 7 === 0 ? `w-4 ${colorMajor}` : i % 3 === 0 ? `w-2.5 ${color}` : `w-1.5 ${color}`
            }`}
          />
        ))}
      </div>
    </div>
  );
}
